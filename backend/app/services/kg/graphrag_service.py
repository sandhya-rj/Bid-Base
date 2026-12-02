"""Downstream GraphRAG proof-path retrieval service over the resolved 18-class ontology."""

from __future__ import annotations

import re
import uuid
from typing import Any

import networkx as nx
from neo4j import AsyncGraphDatabase
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.graph import KnowledgeEdge, KnowledgeNode


async def _query_neo4j_proof_nodes(
    workspace_id: uuid.UUID,
    keywords: list[str],
    limit: int = 12,
) -> list[str]:
    """Optional Neo4j tenant-scoped Cypher seed search; falls back cleanly if unavailable."""
    settings = get_settings()
    driver = None
    try:
        driver = AsyncGraphDatabase.driver(
            settings.NEO4J_URI,
            auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD),
        )
        async with driver.session() as session:
            res = await session.run(
                """
                MATCH (n:CanonicalEntity {tenant_id: $tenant_id})
                WHERE n.valid_to IS NULL
                  AND any(kw IN $keywords WHERE toLower(n.label) CONTAINS kw OR toLower(coalesce(n.text_span, '')) CONTAINS kw)
                RETURN n.node_id AS node_id
                LIMIT $limit
                """,
                tenant_id=str(workspace_id),
                keywords=keywords,
                limit=limit,
            )
            records = await res.data()
            return [str(r["node_id"]) for r in records if r.get("node_id")]
    except Exception:
        return []
    finally:
        if driver is not None:
            await driver.close()


async def query_graphrag_proof_paths(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    question: str,
    max_hops: int = 2,
) -> dict[str, Any]:
    """Retrieve grounded multi-hop proof paths & page citations for a procurement question."""
    tokens = [
        t
        for t in re.findall(r"[a-z0-9]{3,}", question.lower())
        if t not in {"which", "what", "that", "with", "from", "this", "prove", "active", "does", "have", "for", "and", "the"}
    ]
    if not tokens:
        tokens = ["iso", "certification", "contract", "company"]

    nodes = (
        await db.execute(
            select(KnowledgeNode).where(
                KnowledgeNode.workspace_id == workspace_id,
                KnowledgeNode.valid_to.is_(None),
            )
        )
    ).scalars().all()
    edges = (
        await db.execute(
            select(KnowledgeEdge).where(
                KnowledgeEdge.workspace_id == workspace_id,
                KnowledgeEdge.valid_to.is_(None),
            )
        )
    ).scalars().all()

    node_by_id = {str(n.id): n for n in nodes}
    g = nx.MultiDiGraph()
    for n in nodes:
        g.add_node(str(n.id))
    for e in edges:
        sid, tid = str(e.source_node_id), str(e.target_node_id)
        if sid in node_by_id and tid in node_by_id:
            g.add_edge(sid, tid, edge=e)

    # Seed matching via Neo4j + deterministic lexical scoring
    neo4j_seeds = await _query_neo4j_proof_nodes(workspace_id, tokens)
    scored_seeds: list[tuple[int, str]] = []
    for nid, n in node_by_id.items():
        hay = f"{n.label} {n.node_type} {n.text_span or ''} {' '.join(n.aliases_json or [])}".lower()
        score = sum(1 for t in tokens if t in hay)
        if nid in neo4j_seeds:
            score += 2
        if score > 0:
            scored_seeds.append((score, nid))
    scored_seeds.sort(key=lambda x: x[0], reverse=True)
    seed_ids = [nid for _, nid in scored_seeds[:6]]

    proof_paths: list[dict[str, Any]] = []
    citations: list[dict[str, Any]] = []
    seen_citations: set[tuple[str | None, int | None, str | None]] = set()

    undirected = g.to_undirected()
    for sid in seed_ids:
        seed_node = node_by_id[sid]
        lengths = nx.single_source_shortest_path_length(undirected, sid, cutoff=max_hops)
        hop_edges: list[dict[str, Any]] = []
        for e in edges:
            es, et = str(e.source_node_id), str(e.target_node_id)
            if es in lengths and et in lengths:
                s_node = node_by_id.get(es)
                t_node = node_by_id.get(et)
                if s_node and t_node:
                    hop_edges.append(
                        {
                            "source_id": es,
                            "source_label": s_node.label,
                            "source_type": s_node.node_type,
                            "edge_type": e.edge_type,
                            "target_id": et,
                            "target_label": t_node.label,
                            "target_type": t_node.node_type,
                            "document_id": str(e.document_id) if e.document_id else None,
                            "page_number": e.page_number,
                            "text_span": e.text_span,
                        }
                    )
        for nid in lengths:
            n = node_by_id.get(nid)
            if n and (n.document_id or n.text_span):
                ckey = (str(n.document_id) if n.document_id else None, n.page_number, n.text_span)
                if ckey not in seen_citations:
                    seen_citations.add(ckey)
                    citations.append(
                        {
                            "node_id": str(n.id),
                            "node_type": n.node_type,
                            "label": n.label,
                            "document_id": str(n.document_id) if n.document_id else None,
                            "document_version": n.document_version,
                            "page_number": n.page_number,
                            "text_span": n.text_span,
                        }
                    )
        proof_paths.append(
            {
                "seed_node_id": sid,
                "seed_label": seed_node.label,
                "seed_type": seed_node.node_type,
                "hops": hop_edges[:12],
            }
        )

    if not proof_paths:
        summary = "No verified canonical graph entities matched the query. Upload supporting evidence or rebuild the Knowledge Graph."
    else:
        labels = ", ".join(p["seed_label"] for p in proof_paths[:4])
        summary = f"Found {len(proof_paths)} grounded proof cluster(s) anchored on: {labels}."

    return {
        "question": question,
        "summary": summary,
        "proof_paths": proof_paths,
        "citations": citations[:15],
        "neo4j_assisted": bool(neo4j_seeds),
    }
