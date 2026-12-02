"""Cross-Graph Linker (Company KG <-> Opportunity KG) and Cross-Document Conflict Detector."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.company import CompanyProfile
from app.models.graph import KnowledgeEdge, KnowledgeNode
from app.models.kg_canonical import KnowledgeConflict
from app.models.onboarding import CompanyFinancialRecord, CompanyPastPerformance
from app.services.audit.trail import record_audit_event


async def _ensure_edge(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    source_id: uuid.UUID,
    target_id: uuid.UUID,
    edge_type: str,
    text_span: str,
    source_type: str = "derived_assessment",
    confidence: Decimal = Decimal("0.9200"),
    document_id: uuid.UUID | None = None,
    page_number: int | None = None,
) -> bool:
    existing = (
        await db.execute(
            select(KnowledgeEdge).where(
                KnowledgeEdge.workspace_id == workspace_id,
                KnowledgeEdge.source_node_id == source_id,
                KnowledgeEdge.target_node_id == target_id,
                KnowledgeEdge.edge_type == edge_type,
                KnowledgeEdge.valid_to.is_(None),
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return False
    db.add(
        KnowledgeEdge(
            workspace_id=workspace_id,
            source_node_id=source_id,
            target_node_id=target_id,
            edge_type=edge_type,
            weight=confidence,
            document_id=document_id,
            page_number=page_number,
            text_span=text_span,
            source_type=source_type,
            confidence=confidence,
            verification_status="AUTO_VERIFIED",
        )
    )
    return True


async def link_company_and_opportunity_graphs(
    db: AsyncSession,
    workspace_id: uuid.UUID,
) -> dict[str, int]:
    """Create validated cross-graph edges between Company KG and Opportunity KG."""
    nodes = (
        await db.execute(
            select(KnowledgeNode).where(
                KnowledgeNode.workspace_id == workspace_id,
                KnowledgeNode.valid_to.is_(None),
            )
        )
    ).scalars().all()

    company_nodes = [n for n in nodes if n.graph_scope == "company"]
    opp_nodes = [n for n in nodes if n.graph_scope == "opportunity"]
    if not company_nodes or not opp_nodes:
        return {"cross_edges_created": 0}

    created = 0
    comp_naics = {n.external_key.replace("NAICS:", ""): n for n in company_nodes if "naics" in n.node_type.lower()}
    comp_sa = {n.external_key.upper(): n for n in company_nodes if "set_aside" in n.node_type.lower()}
    comp_certs = [n for n in company_nodes if "certification" in n.node_type.lower()]
    comp_caps = [n for n in company_nodes if "capability" in n.node_type.lower()]
    comp_contracts = [n for n in company_nodes if "contract" in n.node_type.lower() or "past_performance" in n.node_type.lower()]
    comp_agencies = {n.label.lower(): n for n in company_nodes if n.node_type.lower() == "agency"}

    opp_only = [n for n in opp_nodes if n.node_type.lower() == "opportunity"]
    opp_naics = {n.external_key.replace("NAICS:", ""): n for n in opp_nodes if "naics" in n.node_type.lower()}

    # Link matching NAICS between company & opportunity
    for code, cnode in comp_naics.items():
        if code in opp_naics:
            if await _ensure_edge(
                db,
                workspace_id=workspace_id,
                source_id=opp_naics[code].id,
                target_id=cnode.id,
                edge_type="SATISFIED_BY_CAPABILITY",
                text_span=f"Company NAICS {code} satisfies opportunity NAICS {code}",
                document_id=cnode.document_id,
                page_number=cnode.page_number,
            ):
                created += 1

    # Link matching agency past performance & certifications to opportunities
    edges = (
        await db.execute(
            select(KnowledgeEdge).where(
                KnowledgeEdge.workspace_id == workspace_id,
                KnowledgeEdge.valid_to.is_(None),
            )
        )
    ).scalars().all()

    opp_to_agency: dict[uuid.UUID, list[KnowledgeNode]] = {}
    node_by_id = {n.id: n for n in nodes}
    for e in edges:
        if e.edge_type in ("POSTED_BY", "ISSUED_SOLICITATION", "AWARDED_BY"):
            src, tgt = node_by_id.get(e.source_node_id), node_by_id.get(e.target_node_id)
            if src and tgt and tgt.node_type.lower() == "agency":
                opp_to_agency.setdefault(src.id, []).append(tgt)

    for opp in opp_only:
        opp_text = f"{opp.label} {(opp.properties_json or {}).get('solicitation_number', '')}".lower()
        # Certification matches
        for cert in comp_certs:
            tok = cert.label.lower().split(":")[0].split()[0]
            if tok and tok in opp_text:
                if await _ensure_edge(
                    db,
                    workspace_id=workspace_id,
                    source_id=opp.id,
                    target_id=cert.id,
                    edge_type="SATISFIED_BY_CERTIFICATION",
                    text_span=f"Opportunity matches active certification {cert.label}",
                    document_id=cert.document_id,
                    page_number=cert.page_number,
                ):
                    created += 1
        # Past performance / agency alignment
        for ag in opp_to_agency.get(opp.id, []):
            if ag.label.lower() in comp_agencies or any(
                ag.label.lower() in (c.text_span or "").lower() for c in comp_contracts
            ):
                for cnode in comp_contracts[:3]:
                    if await _ensure_edge(
                        db,
                        workspace_id=workspace_id,
                        source_id=opp.id,
                        target_id=cnode.id,
                        edge_type="PROVEN_BY_PAST_PERFORMANCE",
                        text_span=f"Past performance {cnode.label} aligns with agency {ag.label}",
                        document_id=cnode.document_id,
                        page_number=cnode.page_number,
                    ):
                        created += 1

        # Capability keyword overlap
        for cap in comp_caps:
            words = [w for w in cap.label.lower().split() if len(w) >= 5]
            if any(w in opp_text for w in words):
                if await _ensure_edge(
                    db,
                    workspace_id=workspace_id,
                    source_id=opp.id,
                    target_id=cap.id,
                    edge_type="SATISFIED_BY_CAPABILITY",
                    text_span=f"Capability {cap.label} aligns with solicitation {opp.label}",
                    document_id=cap.document_id,
                    page_number=cap.page_number,
                ):
                    created += 1

    # Also ensure company past performance records link to canonical agency nodes
    pp_rows = (
        await db.execute(
            select(CompanyPastPerformance).where(
                CompanyPastPerformance.workspace_id == workspace_id,
                CompanyPastPerformance.archived_at.is_(None),
            )
        )
    ).scalars().all()
    all_agencies = [n for n in nodes if n.node_type.lower() == "agency"]
    for pp in pp_rows:
        for ag in all_agencies:
            if ag.label.lower() in pp.agency_name.lower() or pp.agency_name.lower() in ag.label.lower():
                for cnode in comp_contracts:
                    if pp.contract_number.upper() in cnode.external_key.upper():
                        if await _ensure_edge(
                            db,
                            workspace_id=workspace_id,
                            source_id=cnode.id,
                            target_id=ag.id,
                            edge_type="AWARDED_BY",
                            text_span=f"Contract {pp.contract_number} awarded by {ag.label}",
                            document_id=cnode.document_id,
                            page_number=cnode.page_number,
                        ):
                            created += 1

    await db.flush()
    return {"cross_edges_created": created}


async def detect_cross_document_conflicts(
    db: AsyncSession,
    workspace_id: uuid.UUID,
) -> dict[str, int]:
    """Detect contradictions across FinancialRecord, Registration, and Profile without overwriting facts."""
    nodes = (
        await db.execute(
            select(KnowledgeNode).where(
                KnowledgeNode.workspace_id == workspace_id,
                KnowledgeNode.valid_to.is_(None),
            )
        )
    ).scalars().all()
    company = (
        await db.execute(
            select(CompanyProfile).where(CompanyProfile.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()

    conflicts_created = 0

    # 1. FinancialRecord turnover contradictions (e.g. $8,500,000.00 vs $6,200,000.00)
    fin_nodes = [n for n in nodes if n.node_type == "FinancialRecord"]
    for i in range(len(fin_nodes)):
        for j in range(i + 1, len(fin_nodes)):
            a, b = fin_nodes[i], fin_nodes[j]
            fy_a = (a.properties_json or {}).get("fiscal_year")
            fy_b = (b.properties_json or {}).get("fiscal_year")
            val_a = str((a.properties_json or {}).get("annual_revenue_usd") or "")
            val_b = str((b.properties_json or {}).get("annual_revenue_usd") or "")
            if fy_a == fy_b and val_a and val_b and val_a != val_b:
                existing = (
                    await db.execute(
                        select(KnowledgeConflict).where(
                            KnowledgeConflict.workspace_id == workspace_id,
                            KnowledgeConflict.left_node_id.in_([a.id, b.id]),
                            KnowledgeConflict.right_node_id.in_([a.id, b.id]),
                        )
                    )
                ).scalar_one_or_none()
                if existing is None:
                    db.add(
                        KnowledgeConflict(
                            workspace_id=workspace_id,
                            conflict_type="financial_turnover_mismatch",
                            field_name=f"FY{fy_a} annual_revenue_usd",
                            left_node_id=a.id,
                            right_node_id=b.id,
                            left_value=val_a,
                            right_value=val_b,
                            left_provenance_json={"document_id": str(a.document_id), "page": a.page_number, "span": a.text_span},
                            right_provenance_json={"document_id": str(b.document_id), "page": b.page_number, "span": b.text_span},
                            status="open",
                        )
                    )
                    await _ensure_edge(
                        db,
                        workspace_id=workspace_id,
                        source_id=a.id,
                        target_id=b.id,
                        edge_type="CONFLICTS_WITH",
                        text_span=f"FY{fy_a} turnover mismatch: ${val_a} vs ${val_b}",
                    )
                    conflicts_created += 1

    # Also compare extracted FinancialRecord against CompanyProfile.annual_turnover_usd
    if company is not None and company.annual_turnover_usd > Decimal("0"):
        for fn in fin_nodes:
            val_str = str((fn.properties_json or {}).get("annual_revenue_usd") or "")
            if not val_str:
                continue
            if Decimal(val_str) != company.annual_turnover_usd:
                existing = (
                    await db.execute(
                        select(KnowledgeConflict).where(
                            KnowledgeConflict.workspace_id == workspace_id,
                            KnowledgeConflict.left_node_id == fn.id,
                            KnowledgeConflict.conflict_type == "profile_vs_document_turnover",
                        )
                    )
                ).scalar_one_or_none()
                if existing is None:
                    db.add(
                        KnowledgeConflict(
                            workspace_id=workspace_id,
                            conflict_type="profile_vs_document_turnover",
                            field_name="annual_turnover_usd",
                            left_node_id=fn.id,
                            right_node_id=None,
                            left_value=val_str,
                            right_value=str(company.annual_turnover_usd),
                            left_provenance_json={"document_id": str(fn.document_id), "page": fn.page_number, "span": fn.text_span},
                            right_provenance_json={"source": "company_profile"},
                            status="open",
                        )
                    )
                    conflicts_created += 1

    await db.flush()
    return {"conflicts_created": conflicts_created}


async def resolve_knowledge_conflict(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    conflict_id: uuid.UUID,
    choice: str,
    rationale: str,
    actor_user_id: uuid.UUID,
) -> KnowledgeConflict:
    """Resolve an open KnowledgeConflict without deleting original evidence."""
    conflict = (
        await db.execute(
            select(KnowledgeConflict).where(
                KnowledgeConflict.id == conflict_id,
                KnowledgeConflict.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if conflict is None:
        raise ValueError("Conflict not found")

    if choice == "accept_left" and conflict.left_node_id:
        if conflict.field_name == "annual_turnover_usd" or "annual_revenue_usd" in conflict.field_name:
            comp = (await db.execute(select(CompanyProfile).where(CompanyProfile.workspace_id == workspace_id))).scalar_one_or_none()
            if comp:
                comp.annual_turnover_usd = Decimal(conflict.left_value)
    elif choice == "accept_right":
        if conflict.field_name == "annual_turnover_usd" or "annual_revenue_usd" in conflict.field_name:
            comp = (await db.execute(select(CompanyProfile).where(CompanyProfile.workspace_id == workspace_id))).scalar_one_or_none()
            if comp:
                comp.annual_turnover_usd = Decimal(conflict.right_value)

    conflict.status = "resolved"
    conflict.resolution_choice = choice
    conflict.rationale = rationale
    conflict.resolved_by_user_id = actor_user_id
    conflict.resolved_at = datetime.now(timezone.utc)

    await record_audit_event(
        db,
        workspace_id=workspace_id,
        entity_type="knowledge_conflict",
        entity_id=str(conflict.id),
        action=f"conflict_{choice}",
        named_rule="HITL_CONFLICT_RESOLUTION",
        evidence_ids=[str(i) for i in (conflict.left_node_id, conflict.right_node_id) if i],
        provenance={"choice": choice, "rationale": rationale},
        actor_user_id=actor_user_id,
        payload={"field": conflict.field_name, "left": conflict.left_value, "right": conflict.right_value},
    )
    await db.flush()
    return conflict
