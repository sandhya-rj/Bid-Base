"""Bi-temporal canonical Knowledge Graph store and tenant-scoped Neo4j synchronization."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

import networkx as nx
from neo4j import AsyncGraphDatabase
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.graph import KnowledgeEdge, KnowledgeNode


async def sync_workspace_to_neo4j(
    db: AsyncSession,
    workspace_id: uuid.UUID,
) -> dict[str, Any]:
    """Project canonical PostgreSQL KnowledgeNodes & KnowledgeEdges into Neo4j scoped by tenant_id."""
    settings = get_settings()
    nodes = (
        await db.execute(
            select(KnowledgeNode).where(KnowledgeNode.workspace_id == workspace_id)
        )
    ).scalars().all()
    edges = (
        await db.execute(
            select(KnowledgeEdge).where(KnowledgeEdge.workspace_id == workspace_id)
        )
    ).scalars().all()

    driver = None
    try:
        driver = AsyncGraphDatabase.driver(
            settings.NEO4J_URI,
            auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD),
        )
        async with driver.session() as session:
            # Ensure constraint/index idempotently
            await session.run(
                "CREATE INDEX bb_node_tenant_id IF NOT EXISTS FOR (n:CanonicalEntity) ON (n.tenant_id, n.node_id)"
            )
            tenant_str = str(workspace_id)
            for n in nodes:
                await session.run(
                    """
                    MERGE (e:CanonicalEntity {tenant_id: $tenant_id, node_id: $node_id})
                    SET e.canonical_id = $canonical_id,
                        e.graph_scope = $graph_scope,
                        e.node_type = $node_type,
                        e.external_key = $external_key,
                        e.label = $label,
                        e.aliases = $aliases,
                        e.document_id = $document_id,
                        e.document_version = $document_version,
                        e.page_number = $page_number,
                        e.text_span = $text_span,
                        e.source_type = $source_type,
                        e.confidence = $confidence,
                        e.verification_status = $verification_status,
                        e.valid_from = $valid_from,
                        e.valid_to = $valid_to,
                        e.recorded_at = $recorded_at,
                        e.superseded_by_id = $superseded_by_id,
                        e.properties_json = $properties_json
                    """,
                    tenant_id=tenant_str,
                    node_id=str(n.id),
                    canonical_id=str(n.canonical_id or n.id),
                    graph_scope=n.graph_scope,
                    node_type=n.node_type,
                    external_key=n.external_key,
                    label=n.label,
                    aliases=list(n.aliases_json or []),
                    document_id=str(n.document_id) if n.document_id else None,
                    document_version=n.document_version,
                    page_number=n.page_number,
                    text_span=n.text_span,
                    source_type=n.source_type,
                    confidence=float(n.confidence),
                    verification_status=n.verification_status,
                    valid_from=n.valid_from.isoformat() if n.valid_from else None,
                    valid_to=n.valid_to.isoformat() if n.valid_to else None,
                    recorded_at=n.recorded_at.isoformat() if n.recorded_at else None,
                    superseded_by_id=str(n.superseded_by_id) if n.superseded_by_id else None,
                    properties_json=json.dumps(n.properties_json or {}, default=str),
                )

            for e in edges:
                await session.run(
                    """
                    MATCH (s:CanonicalEntity {tenant_id: $tenant_id, node_id: $src_id})
                    MATCH (t:CanonicalEntity {tenant_id: $tenant_id, node_id: $tgt_id})
                    MERGE (s)-[r:CANONICAL_REL {tenant_id: $tenant_id, edge_id: $edge_id}]->(t)
                    SET r.edge_type = $edge_type,
                        r.weight = $weight,
                        r.document_id = $document_id,
                        r.document_version = $document_version,
                        r.page_number = $page_number,
                        r.text_span = $text_span,
                        r.source_type = $source_type,
                        r.confidence = $confidence,
                        r.verification_status = $verification_status,
                        r.valid_from = $valid_from,
                        r.valid_to = $valid_to,
                        r.recorded_at = $recorded_at,
                        r.superseded_by_id = $superseded_by_id
                    """,
                    tenant_id=tenant_str,
                    edge_id=str(e.id),
                    src_id=str(e.source_node_id),
                    tgt_id=str(e.target_node_id),
                    edge_type=e.edge_type,
                    weight=float(e.weight),
                    document_id=str(e.document_id) if e.document_id else None,
                    document_version=e.document_version,
                    page_number=e.page_number,
                    text_span=e.text_span,
                    source_type=e.source_type,
                    confidence=float(e.confidence),
                    verification_status=e.verification_status,
                    valid_from=e.valid_from.isoformat() if e.valid_from else None,
                    valid_to=e.valid_to.isoformat() if e.valid_to else None,
                    recorded_at=e.recorded_at.isoformat() if e.recorded_at else None,
                    superseded_by_id=str(e.superseded_by_id) if e.superseded_by_id else None,
                )
        return {"neo4j_synced": True, "nodes_synced": len(nodes), "edges_synced": len(edges)}
    except Exception as exc:
        return {"neo4j_synced": False, "reason": str(exc), "nodes_synced": 0, "edges_synced": 0}
    finally:
        if driver is not None:
            await driver.close()


async def query_bitemporal_graph(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    scope: str = "all",
    as_of: datetime | None = None,
    include_superseded: bool = False,
) -> dict[str, Any]:
    """Query canonical KG filtered by scope, point-in-time (as_of), and supersession flag."""
    node_stmt = select(KnowledgeNode).where(KnowledgeNode.workspace_id == workspace_id)
    if scope in ("company", "opportunity"):
        node_stmt = node_stmt.where(KnowledgeNode.graph_scope == scope)

    nodes_raw = (await db.execute(node_stmt)).scalars().all()
    edges_raw = (
        await db.execute(
            select(KnowledgeEdge).where(KnowledgeEdge.workspace_id == workspace_id)
        )
    ).scalars().all()

    def _is_active(valid_from: datetime, valid_to: datetime | None) -> bool:
        if include_superseded:
            return True
        if as_of is not None:
            return valid_from <= as_of and (valid_to is None or valid_to > as_of)
        return valid_to is None

    visible_nodes = [n for n in nodes_raw if _is_active(n.valid_from, n.valid_to)]
    if scope == "conflicts":
        conflict_edges = [e for e in edges_raw if e.edge_type in ("CONFLICTS_WITH", "MISSING_EVIDENCE_FOR", "SUPERSEDES")]
        c_node_ids = {e.source_node_id for e in conflict_edges} | {e.target_node_id for e in conflict_edges}
        visible_nodes = [n for n in nodes_raw if n.id in c_node_ids]
        visible_edges = conflict_edges
    else:
        node_ids = {n.id for n in visible_nodes}
        visible_edges = [
            e
            for e in edges_raw
            if e.source_node_id in node_ids
            and e.target_node_id in node_ids
            and _is_active(e.valid_from, e.valid_to)
        ]

    g = nx.MultiDiGraph()
    for n in visible_nodes:
        g.add_node(str(n.id))
    for e in visible_edges:
        g.add_edge(str(e.source_node_id), str(e.target_node_id))

    components = nx.number_weakly_connected_components(g) if g.number_of_nodes() > 0 else 0

    return {
        "nodes": [
            {
                "id": str(n.id),
                "canonical_id": str(n.canonical_id or n.id),
                "graph_scope": n.graph_scope,
                "node_type": n.node_type,
                "external_key": n.external_key,
                "label": n.label,
                "aliases": list(n.aliases_json or []),
                "original_mentions": list(n.original_mentions_json or []),
                "properties": dict(n.properties_json or {}),
                "document_id": str(n.document_id) if n.document_id else None,
                "document_version": n.document_version,
                "page_number": n.page_number,
                "text_span": n.text_span,
                "bbox": n.bbox_json,
                "source_type": n.source_type,
                "confidence": str(n.confidence),
                "verification_status": n.verification_status,
                "valid_from": n.valid_from.isoformat() if n.valid_from else None,
                "valid_to": n.valid_to.isoformat() if n.valid_to else None,
                "recorded_at": n.recorded_at.isoformat() if n.recorded_at else None,
                "superseded_by_id": str(n.superseded_by_id) if n.superseded_by_id else None,
            }
            for n in visible_nodes
        ],
        "edges": [
            {
                "id": str(e.id),
                "source_node_id": str(e.source_node_id),
                "target_node_id": str(e.target_node_id),
                "edge_type": e.edge_type,
                "weight": str(e.weight),
                "properties": dict(e.properties_json or {}),
                "document_id": str(e.document_id) if e.document_id else None,
                "document_version": e.document_version,
                "page_number": e.page_number,
                "text_span": e.text_span,
                "source_type": e.source_type,
                "confidence": str(e.confidence),
                "verification_status": e.verification_status,
                "valid_from": e.valid_from.isoformat() if e.valid_from else None,
                "valid_to": e.valid_to.isoformat() if e.valid_to else None,
                "recorded_at": e.recorded_at.isoformat() if e.recorded_at else None,
                "superseded_by_id": str(e.superseded_by_id) if e.superseded_by_id else None,
            }
            for e in visible_edges
        ],
        "node_count": len(visible_nodes),
        "edge_count": len(visible_edges),
        "connected_components": components,
    }
