"""NetworkX + relational Knowledge Graph service for Company and Opportunity graphs."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import networkx as nx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.company import (
    CompanyCapability,
    CompanyCertification,
    CompanyProfile,
    EvidenceDocument,
)
from app.models.graph import KnowledgeEdge, KnowledgeNode
from app.models.opportunity import (
    Opportunity,
    OpportunityAttachment,
    OpportunityVersion,
)


async def upsert_node(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    graph_scope: str,
    node_type: str,
    external_key: str,
    label: str,
    properties: dict[str, Any] | None = None,
) -> KnowledgeNode:
    """Create or update a KnowledgeNode keyed by (workspace, scope, type, external_key)."""
    existing = (
        await db.execute(
            select(KnowledgeNode).where(
                KnowledgeNode.workspace_id == workspace_id,
                KnowledgeNode.graph_scope == graph_scope,
                KnowledgeNode.node_type == node_type,
                KnowledgeNode.external_key == external_key,
            )
        )
    ).scalar_one_or_none()

    if existing is not None:
        existing.label = label
        existing.properties_json = dict(properties or {})
        await db.flush()
        return existing

    node = KnowledgeNode(
        workspace_id=workspace_id,
        graph_scope=graph_scope,
        node_type=node_type,
        external_key=external_key,
        label=label,
        properties_json=dict(properties or {}),
    )
    db.add(node)
    await db.flush()
    return node


async def upsert_edge(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    source_node_id: uuid.UUID,
    target_node_id: uuid.UUID,
    edge_type: str,
    weight: Decimal = Decimal("1.0000"),
    properties: dict[str, Any] | None = None,
) -> KnowledgeEdge:
    """Create or update a directed KnowledgeEdge."""
    existing = (
        await db.execute(
            select(KnowledgeEdge).where(
                KnowledgeEdge.workspace_id == workspace_id,
                KnowledgeEdge.source_node_id == source_node_id,
                KnowledgeEdge.target_node_id == target_node_id,
                KnowledgeEdge.edge_type == edge_type,
            )
        )
    ).scalar_one_or_none()

    if existing is not None:
        existing.weight = weight
        existing.properties_json = dict(properties or {})
        await db.flush()
        return existing

    edge = KnowledgeEdge(
        workspace_id=workspace_id,
        source_node_id=source_node_id,
        target_node_id=target_node_id,
        edge_type=edge_type,
        weight=weight,
        properties_json=dict(properties or {}),
    )
    db.add(edge)
    await db.flush()
    return edge


async def sync_company_knowledge_graph(
    db: AsyncSession,
    company: CompanyProfile,
) -> dict[str, Any]:
    """Synchronize the Company Knowledge Graph from profile, vault docs, certs, and capabilities."""
    ws_id = company.workspace_id
    scope = "company"

    company_node = await upsert_node(
        db,
        workspace_id=ws_id,
        graph_scope=scope,
        node_type="company",
        external_key=str(company.id),
        label=company.legal_name,
        properties={
            "uei": company.uei,
            "sam_registered": company.sam_registered,
            "annual_turnover_usd": str(company.annual_turnover_usd),
        },
    )

    for code in company.naics_codes:
        n_node = await upsert_node(
            db,
            workspace_id=ws_id,
            graph_scope=scope,
            node_type="naics",
            external_key=str(code),
            label=f"NAICS {code}",
        )
        await upsert_edge(
            db,
            workspace_id=ws_id,
            source_node_id=company_node.id,
            target_node_id=n_node.id,
            edge_type="COVERS_NAICS",
        )

    for psc in company.psc_codes:
        p_node = await upsert_node(
            db,
            workspace_id=ws_id,
            graph_scope=scope,
            node_type="psc",
            external_key=str(psc),
            label=f"PSC {psc}",
        )
        await upsert_edge(
            db,
            workspace_id=ws_id,
            source_node_id=company_node.id,
            target_node_id=p_node.id,
            edge_type="COVERS_PSC",
        )

    for sa in company.set_aside_eligibilities:
        sa_node = await upsert_node(
            db,
            workspace_id=ws_id,
            graph_scope=scope,
            node_type="set_aside",
            external_key=str(sa),
            label=str(sa),
        )
        await upsert_edge(
            db,
            workspace_id=ws_id,
            source_node_id=company_node.id,
            target_node_id=sa_node.id,
            edge_type="ELIGIBLE_FOR_SET_ASIDE",
        )

    docs = (
        await db.execute(
            select(EvidenceDocument).where(EvidenceDocument.company_id == company.id)
        )
    ).scalars().all()
    doc_nodes: dict[uuid.UUID, KnowledgeNode] = {}
    for doc in docs:
        d_node = await upsert_node(
            db,
            workspace_id=ws_id,
            graph_scope=scope,
            node_type="evidence_document",
            external_key=str(doc.id),
            label=doc.title,
            properties={
                "doc_type": doc.doc_type,
                "verification_status": doc.verification_status,
                "sha256_hash": doc.sha256_hash,
                "expiry_date": doc.expiry_date.isoformat() if doc.expiry_date else None,
            },
        )
        doc_nodes[doc.id] = d_node
        await upsert_edge(
            db,
            workspace_id=ws_id,
            source_node_id=company_node.id,
            target_node_id=d_node.id,
            edge_type="HAS_DOCUMENT",
        )

    certs = (
        await db.execute(
            select(CompanyCertification).where(CompanyCertification.company_id == company.id)
        )
    ).scalars().all()
    for cert in certs:
        c_node = await upsert_node(
            db,
            workspace_id=ws_id,
            graph_scope=scope,
            node_type="certification",
            external_key=str(cert.id),
            label=cert.cert_name,
            properties={
                "cert_code": cert.cert_code,
                "is_active": cert.is_active,
                "expiry_date": cert.expiry_date.isoformat() if cert.expiry_date else None,
            },
        )
        await upsert_edge(
            db,
            workspace_id=ws_id,
            source_node_id=company_node.id,
            target_node_id=c_node.id,
            edge_type="HAS_CERT",
        )
        if cert.evidence_document_id and cert.evidence_document_id in doc_nodes:
            await upsert_edge(
                db,
                workspace_id=ws_id,
                source_node_id=c_node.id,
                target_node_id=doc_nodes[cert.evidence_document_id].id,
                edge_type="EVIDENCED_BY",
            )

    caps = (
        await db.execute(
            select(CompanyCapability).where(CompanyCapability.company_id == company.id)
        )
    ).scalars().all()
    for cap in caps:
        cap_node = await upsert_node(
            db,
            workspace_id=ws_id,
            graph_scope=scope,
            node_type="capability",
            external_key=str(cap.id),
            label=cap.name,
            properties={
                "category": cap.category,
                "naics_codes": cap.naics_codes,
                "past_performance_value_usd": (
                    str(cap.past_performance_value_usd)
                    if cap.past_performance_value_usd is not None
                    else None
                ),
            },
        )
        await upsert_edge(
            db,
            workspace_id=ws_id,
            source_node_id=company_node.id,
            target_node_id=cap_node.id,
            edge_type="HAS_CAPABILITY",
        )
        if cap.evidence_document_id and cap.evidence_document_id in doc_nodes:
            await upsert_edge(
                db,
                workspace_id=ws_id,
                source_node_id=cap_node.id,
                target_node_id=doc_nodes[cap.evidence_document_id].id,
                edge_type="EVIDENCED_BY",
            )

    return await get_graph_payload(db, ws_id, graph_scope=scope)


async def load_networkx_graph(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    graph_scope: str | None = None,
) -> nx.MultiDiGraph:
    """Load persisted KnowledgeNodes and KnowledgeEdges into a NetworkX MultiDiGraph."""
    node_stmt = select(KnowledgeNode).where(KnowledgeNode.workspace_id == workspace_id)
    if graph_scope is not None:
        node_stmt = node_stmt.where(KnowledgeNode.graph_scope == graph_scope)
    nodes = (await db.execute(node_stmt)).scalars().all()
    node_ids = {n.id for n in nodes}

    edges_all = (
        await db.execute(
            select(KnowledgeEdge).where(KnowledgeEdge.workspace_id == workspace_id)
        )
    ).scalars().all()

    graph = nx.MultiDiGraph()
    for n in nodes:
        graph.add_node(
            str(n.id),
            graph_scope=n.graph_scope,
            node_type=n.node_type,
            external_key=n.external_key,
            label=n.label,
            properties=n.properties_json,
        )
    for e in edges_all:
        if e.source_node_id in node_ids and e.target_node_id in node_ids:
            graph.add_edge(
                str(e.source_node_id),
                str(e.target_node_id),
                edge_id=str(e.id),
                edge_type=e.edge_type,
                weight=str(e.weight),
                properties=e.properties_json,
            )
    return graph


async def get_graph_payload(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    graph_scope: str | None = None,
) -> dict[str, Any]:
    """Return serializable graph nodes, edges, and NetworkX summary metrics."""
    graph = await load_networkx_graph(db, workspace_id, graph_scope=graph_scope)
    nodes = [
        {
            "id": nid,
            "graph_scope": attrs["graph_scope"],
            "node_type": attrs["node_type"],
            "external_key": attrs["external_key"],
            "label": attrs["label"],
            "properties": attrs["properties"],
        }
        for nid, attrs in graph.nodes(data=True)
    ]
    edges = [
        {
            "id": attrs["edge_id"],
            "source_node_id": u,
            "target_node_id": v,
            "edge_type": attrs["edge_type"],
            "weight": attrs["weight"],
            "properties": attrs["properties"],
        }
        for u, v, attrs in graph.edges(data=True)
    ]
    components = (
        nx.number_weakly_connected_components(graph)
        if graph.number_of_nodes() > 0
        else 0
    )
    return {
        "nodes": nodes,
        "edges": edges,
        "node_count": graph.number_of_nodes(),
        "edge_count": graph.number_of_edges(),
        "connected_components": components,
    }


def find_impacted_nodes(
    graph: nx.MultiDiGraph,
    node_id: str,
    max_depth: int = 2,
) -> list[str]:
    """Return node IDs reachable within max_depth hops from node_id."""
    if node_id not in graph:
        return []
    lengths = nx.single_source_shortest_path_length(graph, node_id, cutoff=max_depth)
    return [nid for nid in lengths if nid != node_id]


async def sync_opportunity_knowledge_graph(
    db: AsyncSession,
    opportunity: Opportunity,
    latest_version: OpportunityVersion | None = None,
    attachments: list[OpportunityAttachment] | None = None,
) -> None:
    """Synchronize Opportunity Knowledge Graph nodes and edges for a notice."""
    ws_id = opportunity.workspace_id
    scope = "opportunity"

    opp_node = await upsert_node(
        db,
        workspace_id=ws_id,
        graph_scope=scope,
        node_type="opportunity",
        external_key=opportunity.notice_id,
        label=opportunity.title[:255],
        properties={
            "solicitation_number": opportunity.solicitation_number,
            "status": opportunity.status,
            "version_number": opportunity.version_number,
            "response_deadline": (
                opportunity.response_deadline.isoformat()
                if opportunity.response_deadline
                else None
            ),
        },
    )

    if opportunity.agency_name:
        agency_node = await upsert_node(
            db,
            workspace_id=ws_id,
            graph_scope=scope,
            node_type="agency",
            external_key=opportunity.agency_code or opportunity.agency_name[:128],
            label=opportunity.agency_name[:255],
        )
        await upsert_edge(
            db,
            workspace_id=ws_id,
            source_node_id=opp_node.id,
            target_node_id=agency_node.id,
            edge_type="POSTED_BY",
        )

    if opportunity.naics_code:
        naics_node = await upsert_node(
            db,
            workspace_id=ws_id,
            graph_scope=scope,
            node_type="naics",
            external_key=opportunity.naics_code,
            label=f"NAICS {opportunity.naics_code}",
        )
        await upsert_edge(
            db,
            workspace_id=ws_id,
            source_node_id=opp_node.id,
            target_node_id=naics_node.id,
            edge_type="REQUIRES_NAICS",
        )

    if opportunity.set_aside_code:
        sa_node = await upsert_node(
            db,
            workspace_id=ws_id,
            graph_scope=scope,
            node_type="set_aside",
            external_key=opportunity.set_aside_code,
            label=opportunity.set_aside_label or opportunity.set_aside_code,
        )
        await upsert_edge(
            db,
            workspace_id=ws_id,
            source_node_id=opp_node.id,
            target_node_id=sa_node.id,
            edge_type="SET_ASIDE",
        )

    if latest_version is not None and latest_version.version_number > 1:
        am_node = await upsert_node(
            db,
            workspace_id=ws_id,
            graph_scope=scope,
            node_type="amendment",
            external_key=f"{opportunity.notice_id}:v{latest_version.version_number}",
            label=f"v{latest_version.version_number} ({latest_version.change_type})",
            properties=latest_version.diff_summary_json,
        )
        await upsert_edge(
            db,
            workspace_id=ws_id,
            source_node_id=opp_node.id,
            target_node_id=am_node.id,
            edge_type="AMENDED_BY",
        )

    for att in attachments or []:
        att_node = await upsert_node(
            db,
            workspace_id=ws_id,
            graph_scope=scope,
            node_type="attachment",
            external_key=str(att.id),
            label=att.filename[:255],
            properties={
                "file_type": att.file_type,
                "extract_status": att.extract_status,
            },
        )
        await upsert_edge(
            db,
            workspace_id=ws_id,
            source_node_id=opp_node.id,
            target_node_id=att_node.id,
            edge_type="HAS_ATTACHMENT",
        )
