"""7-Metric Graph-Quality Telemetry Engine for Bid Base Canonical Knowledge Graph."""

from __future__ import annotations

import uuid
from typing import Any

import networkx as nx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.company import EvidenceDocument
from app.models.graph import KnowledgeEdge, KnowledgeNode
from app.models.kg_canonical import EntityResolutionCandidate, KnowledgeConflict


async def compute_graph_quality_metrics(
    db: AsyncSession,
    workspace_id: uuid.UUID,
) -> dict[str, Any]:
    """Compute the 7 live Graph-Quality Engine metrics for the workspace."""
    docs = (
        await db.execute(
            select(EvidenceDocument).where(
                EvidenceDocument.workspace_id == workspace_id,
                EvidenceDocument.is_current.is_(True),
                EvidenceDocument.archived_at.is_(None),
            )
        )
    ).scalars().all()

    all_nodes = (
        await db.execute(
            select(KnowledgeNode).where(KnowledgeNode.workspace_id == workspace_id)
        )
    ).scalars().all()
    active_nodes = [n for n in all_nodes if n.valid_to is None]
    superseded_nodes = [n for n in all_nodes if n.valid_to is not None and n.superseded_by_id is not None]

    active_edges = (
        await db.execute(
            select(KnowledgeEdge).where(
                KnowledgeEdge.workspace_id == workspace_id,
                KnowledgeEdge.valid_to.is_(None),
            )
        )
    ).scalars().all()

    pending_er = (
        await db.execute(
            select(func.count(EntityResolutionCandidate.id)).where(
                EntityResolutionCandidate.workspace_id == workspace_id,
                EntityResolutionCandidate.status == "pending",
            )
        )
    ).scalar_one()

    open_conflicts = (
        await db.execute(
            select(func.count(KnowledgeConflict.id)).where(
                KnowledgeConflict.workspace_id == workspace_id,
                KnowledgeConflict.status == "open",
            )
        )
    ).scalar_one()

    # 1. Document-processing coverage (%)
    if docs:
        processed = sum(1 for d in docs if d.extraction_status == "completed")
        doc_coverage_pct = round((processed / len(docs)) * 100.0, 2)
    else:
        doc_coverage_pct = 100.0 if active_nodes else 0.0

    # 2. Entity-resolution precision & duplicate reduction rate (%)
    total_mentions = len(all_nodes)
    dup_reduced = len(superseded_nodes)
    duplicate_reduction_rate_pct = (
        round((dup_reduced / total_mentions) * 100.0, 2) if total_mentions > 0 else 0.0
    )
    er_precision_pct = round(
        max(0.0, 100.0 - (pending_er / max(len(active_nodes), 1)) * 100.0), 2
    ) if active_nodes else 100.0

    # 3. Relationship extraction validation accuracy (%)
    if active_edges:
        valid_rels = sum(1 for e in active_edges if e.verification_status in ("AUTO_VERIFIED", "HUMAN_VERIFIED"))
        rel_accuracy_pct = round((valid_rels / len(active_edges)) * 100.0, 2)
    else:
        rel_accuracy_pct = 100.0

    # 4. Orphaned entities count (degree == 0) & 6. Disconnected components
    g = nx.Graph()
    for n in active_nodes:
        g.add_node(str(n.id))
    active_ids = {n.id for n in active_nodes}
    for e in active_edges:
        if e.source_node_id in active_ids and e.target_node_id in active_ids:
            g.add_edge(str(e.source_node_id), str(e.target_node_id))

    orphans = sum(1 for _, deg in g.degree() if deg == 0)
    components = nx.number_connected_components(g) if g.number_of_nodes() > 0 else 0

    # 5. Missing-provenance rate (%) — target 0%
    # Every vault_document node/edge must have document_id + page_number + text_span;
    # user_input / derived_assessment nodes/edges must have source_type and (text_span or external_key).
    vault_nodes = [n for n in active_nodes if n.source_type == "vault_document"]
    vault_edges = [e for e in active_edges if e.source_type == "vault_document"]
    total_prov_items = len(vault_nodes) + len(vault_edges)
    if total_prov_items > 0:
        missing_prov = sum(
            1 for n in vault_nodes if not (n.document_id and n.page_number and (n.text_span or "").strip())
        ) + sum(
            1 for e in vault_edges if not (e.document_id and e.page_number and (e.text_span or "").strip())
        )
        missing_provenance_rate_pct = round((missing_prov / total_prov_items) * 100.0, 2)
    else:
        missing_provenance_rate_pct = 0.0

    return {
        "document_processing_coverage_pct": doc_coverage_pct,
        "entity_resolution_precision_pct": er_precision_pct,
        "duplicate_reduction_rate_pct": duplicate_reduction_rate_pct,
        "relationship_validation_accuracy_pct": rel_accuracy_pct,
        "orphaned_entities_count": orphans,
        "missing_provenance_rate_pct": missing_provenance_rate_pct,
        "disconnected_components_count": components,
        "unresolved_ambiguous_identities_count": int(pending_er),
        "open_conflicts_count": int(open_conflicts),
        "active_node_count": len(active_nodes),
        "active_edge_count": len(active_edges),
    }
