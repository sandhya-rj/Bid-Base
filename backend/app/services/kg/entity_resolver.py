"""3-Tier Canonical Entity Resolution Engine (Deterministic + Splink Fellegi-Sunter + HITL)."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import pandas as pd
from rapidfuzz import fuzz
from splink import DuckDBAPI, Linker, SettingsCreator, block_on
import splink.comparison_library as cl
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.graph import KnowledgeEdge, KnowledgeNode
from app.models.kg_canonical import EntityResolutionCandidate
from app.services.audit.trail import record_audit_event

_CORP_SUFFIX_RE = re.compile(
    r"\b(incorporated|inc|corporation|corp|company|co|limited|ltd|llc|llp|plc|holdings|holding|the)\b",
    re.IGNORECASE,
)

# Canonical Federal Agency Hierarchy Map: pattern -> (canonical_key, canonical_label, parent_key | None)
_AGENCY_RULES: list[tuple[re.Pattern[str], str, str, str | None]] = [
    (re.compile(r"(cybersecurity\s+and\s+infrastructure|cisa)", re.I), "dhs_cisa", "DHS CISA", "department_of_homeland_security"),
    (re.compile(r"(federal\s+emergency\s+management|fema)", re.I), "dhs_fema", "DHS FEMA", "department_of_homeland_security"),
    (re.compile(r"(homeland\s+security|^\s*dhs\s*$)", re.I), "department_of_homeland_security", "Department of Homeland Security", None),
    (re.compile(r"(veterans\s+affairs|^\s*va\b)", re.I), "department_of_veterans_affairs", "Department of Veterans Affairs", None),
    (re.compile(r"(defense\s+information\s+systems|disa)", re.I), "dod_disa", "DISA", "department_of_defense"),
    (re.compile(r"(u\.?s\.?\s*army|united\s+states\s+army|dept\s+of\s+the\s+army)", re.I), "u.s._army", "U.S. Army", "department_of_defense"),
    (re.compile(r"(dept\s+of\s+defense|department\s+of\s+defense|^\s*dod\s*$)", re.I), "department_of_defense", "Department of Defense", None),
]


def normalize_core_name(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", name.lower())
    cleaned = _CORP_SUFFIX_RE.sub(" ", cleaned)
    return " ".join(cleaned.split())


def canonicalize_agency_label(raw_label: str) -> tuple[str, str, str | None]:
    """Map fragmented SAM.gov / PDF agency strings to (canonical_key, canonical_label, parent_key)."""
    for pat, key, label, parent in _AGENCY_RULES:
        if pat.search(raw_label):
            return key, label, parent
    norm_key = re.sub(r"[^a-z0-9]+", "_", raw_label.lower()).strip("_")[:128] or "agency"
    return norm_key, " ".join(raw_label.split())[:255], None


async def _merge_nodes(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    canonical: KnowledgeNode,
    duplicate: KnowledgeNode,
    *,
    reason: str,
) -> None:
    """Merge duplicate into canonical, rewiring all edges and preserving aliases/mentions."""
    if canonical.id == duplicate.id:
        return

    aliases = list(canonical.aliases_json or [canonical.label])
    for item in [duplicate.label, *(duplicate.aliases_json or [])]:
        if item and item not in aliases:
            aliases.append(item)
    canonical.aliases_json = aliases

    mentions = list(canonical.original_mentions_json or [])
    for m in [duplicate.label, *(duplicate.original_mentions_json or [])]:
        if m and m not in mentions:
            mentions.append(m)
    canonical.original_mentions_json = mentions
    canonical.canonical_id = canonical.id
    canonical.properties_json = {**duplicate.properties_json, **canonical.properties_json}

    # Rewire outgoing & incoming edges from duplicate -> canonical
    edges = (
        await db.execute(
            select(KnowledgeEdge).where(KnowledgeEdge.workspace_id == workspace_id)
        )
    ).scalars().all()
    for e in edges:
        if e.source_node_id == duplicate.id:
            e.source_node_id = canonical.id
        if e.target_node_id == duplicate.id:
            e.target_node_id = canonical.id

    # Mark duplicate as superseded / resolved rather than losing provenance
    duplicate.canonical_id = canonical.id
    duplicate.valid_to = datetime.now(timezone.utc)
    duplicate.superseded_by_id = canonical.id
    await db.flush()


async def run_entity_resolution(
    db: AsyncSession,
    workspace_id: uuid.UUID,
) -> dict[str, Any]:
    """Execute 3-tier entity resolution (deterministic + Splink probabilistic + HITL queue)."""
    nodes = (
        await db.execute(
            select(KnowledgeNode).where(
                KnowledgeNode.workspace_id == workspace_id,
                KnowledgeNode.valid_to.is_(None),
            )
        )
    ).scalars().all()

    auto_merged = 0
    queued_hitl = 0
    agencies_collapsed = 0

    # --- Tier 1A: Canonicalize Agencies across both company & opportunity scopes ---
    agency_nodes = [n for n in nodes if n.node_type.lower() == "agency"]
    canonical_agencies: dict[str, KnowledgeNode] = {}
    for ag in agency_nodes:
        ckey, clabel, _parent_key = canonicalize_agency_label(ag.label)
        if ckey not in canonical_agencies:
            ag.label = clabel
            ag.canonical_id = ag.id
            if clabel not in (ag.aliases_json or []):
                ag.aliases_json = [*(ag.aliases_json or []), clabel]
            canonical_agencies[ckey] = ag
        else:
            target = canonical_agencies[ckey]
            await _merge_nodes(db, workspace_id, target, ag, reason="tier1_agency_canonical")
            agencies_collapsed += 1
            auto_merged += 1

    # --- Tier 1B: Exact UEI / CAGE deterministic merge for LegalEntity / company ---
    company_nodes = [
        n
        for n in nodes
        if n.valid_to is None and n.node_type in ("LegalEntity", "company")
    ]
    by_uei: dict[str, KnowledgeNode] = {}
    for cn in company_nodes:
        uei = (cn.properties_json or {}).get("uei")
        if not uei:
            continue
        uei = str(uei).strip().upper()
        if uei not in by_uei:
            cn.canonical_id = cn.id
            by_uei[uei] = cn
        else:
            role_a = (by_uei[uei].properties_json or {}).get("entity_role", "company")
            role_b = (cn.properties_json or {}).get("entity_role", "company")
            if {role_a, role_b} & {"parent_company", "subsidiary"} and role_a != role_b:
                continue
            await _merge_nodes(db, workspace_id, by_uei[uei], cn, reason="tier1_exact_uei")
            auto_merged += 1

    # --- Tier 2: Splink Fellegi-Sunter probabilistic linkage on remaining active LegalEntity/company ---
    active_companies = [
        n
        for n in company_nodes
        if n.valid_to is None
    ]
    if len(active_companies) >= 2:
        rows = [
            {
                "unique_id": str(n.id),
                "entity_name": n.label,
                "core_name": normalize_core_name(n.label),
                "uei": (n.properties_json or {}).get("uei"),
                "cage_code": (n.properties_json or {}).get("cage_code"),
                "entity_role": (n.properties_json or {}).get("entity_role", "company"),
            }
            for n in active_companies
        ]
        df = pd.DataFrame(rows)
        settings = SettingsCreator(
            link_type="dedupe_only",
            unique_id_column_name="unique_id",
            probability_two_random_records_match=0.10,
            blocking_rules_to_generate_predictions=[block_on("entity_role")],
            comparisons=[
                cl.ExactMatch("uei").configure(m_probabilities=[0.95, 0.05], u_probabilities=[0.001, 0.999]),
                cl.ExactMatch("cage_code").configure(m_probabilities=[0.90, 0.10], u_probabilities=[0.002, 0.998]),
                cl.JaroWinklerAtThresholds("core_name", [0.92, 0.80]).configure(
                    m_probabilities=[0.78, 0.14, 0.05, 0.03],
                    u_probabilities=[0.005, 0.02, 0.05, 0.925],
                ),
                cl.JaroWinklerAtThresholds("entity_name", [0.90, 0.78]).configure(
                    m_probabilities=[0.65, 0.18, 0.10, 0.07],
                    u_probabilities=[0.005, 0.02, 0.06, 0.915],
                ),
            ],
        )
        db_api = DuckDBAPI()
        linker = Linker(db_api.register(df), settings, log_level="ERROR")
        preds = linker.inference.predict(threshold_match_probability=0.50).as_pandas_dataframe()

        node_by_id = {str(n.id): n for n in active_companies}
        for _, row in preds.iterrows():
            l_id, r_id = str(row["unique_id_l"]), str(row["unique_id_r"])
            left, right = node_by_id.get(l_id), node_by_id.get(r_id)
            if not left or not right or left.valid_to is not None or right.valid_to is not None:
                continue

            l_uei = (left.properties_json or {}).get("uei")
            r_uei = (right.properties_json or {}).get("uei")
            if l_uei and r_uei and l_uei != r_uei:
                continue

            l_role = (left.properties_json or {}).get("entity_role", "company")
            r_role = (right.properties_json or {}).get("entity_role", "company")
            if {l_role, r_role} & {"parent_company", "subsidiary"} and l_role != r_role:
                continue

            prob = float(row["match_probability"])
            jw_core = round(fuzz.token_sort_ratio(normalize_core_name(left.label), normalize_core_name(right.label)) / 100.0, 4)

            if prob >= 0.85 and jw_core >= 0.82:
                # Prefer node with UEI or earlier creation
                canon, dup = (left, right) if (l_uei or not r_uei) else (right, left)
                await _merge_nodes(db, workspace_id, canon, dup, reason="tier2_splink_auto")
                auto_merged += 1
            elif 0.50 <= prob < 0.85 or (prob >= 0.85 and jw_core < 0.82):
                existing_cand = (
                    await db.execute(
                        select(EntityResolutionCandidate).where(
                            EntityResolutionCandidate.workspace_id == workspace_id,
                            EntityResolutionCandidate.source_node_id.in_([left.id, right.id]),
                            EntityResolutionCandidate.target_node_id.in_([left.id, right.id]),
                        )
                    )
                ).scalar_one_or_none()
                if existing_cand is None:
                    db.add(
                        EntityResolutionCandidate(
                            workspace_id=workspace_id,
                            source_node_id=left.id,
                            target_node_id=right.id,
                            entity_type="LegalEntity",
                            match_probability=Decimal(f"{prob:.4f}"),
                            feature_weights_json={
                                "splink_probability": round(prob, 4),
                                "core_name_similarity": jw_core,
                                "left_label": left.label,
                                "right_label": right.label,
                            },
                            status="pending",
                        )
                    )
                    queued_hitl += 1

    await db.flush()
    return {
        "auto_merged": auto_merged,
        "agencies_collapsed": agencies_collapsed,
        "queued_hitl": queued_hitl,
    }


async def resolve_er_candidate(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    candidate_id: uuid.UUID,
    action: str,
    rationale: str,
    actor_user_id: uuid.UUID,
) -> EntityResolutionCandidate:
    """Apply HITL entity resolution decision: merge | keep_separate | link_parent_subsidiary."""
    cand = (
        await db.execute(
            select(EntityResolutionCandidate).where(
                EntityResolutionCandidate.id == candidate_id,
                EntityResolutionCandidate.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if cand is None:
        raise ValueError("Entity resolution candidate not found")

    src = (await db.execute(select(KnowledgeNode).where(KnowledgeNode.id == cand.source_node_id))).scalar_one()
    tgt = (await db.execute(select(KnowledgeNode).where(KnowledgeNode.id == cand.target_node_id))).scalar_one()

    if action == "merge":
        await _merge_nodes(db, workspace_id, src, tgt, reason="tier3_hitl_merge")
    elif action == "link_parent_subsidiary":
        db.add(
            KnowledgeEdge(
                workspace_id=workspace_id,
                source_node_id=tgt.id,
                target_node_id=src.id,
                edge_type="HAS_PARENT",
                source_type="derived_assessment",
                confidence=Decimal("1.0000"),
                verification_status="HUMAN_VERIFIED",
                text_span=rationale,
            )
        )

    cand.status = "resolved"
    cand.resolution_action = action
    cand.rationale = rationale
    cand.resolved_by_user_id = actor_user_id
    cand.resolved_at = datetime.now(timezone.utc)

    await record_audit_event(
        db,
        workspace_id=workspace_id,
        entity_type="entity_resolution_candidate",
        entity_id=str(cand.id),
        action=f"er_{action}",
        named_rule="HITL_ENTITY_RESOLUTION",
        evidence_ids=[str(src.id), str(tgt.id)],
        provenance={"action": action, "rationale": rationale},
        actor_user_id=actor_user_id,
        payload={"source_node": src.label, "target_node": tgt.label},
    )
    await db.flush()
    return cand
