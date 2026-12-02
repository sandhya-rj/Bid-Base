"""Canonical Knowledge Graph, Entity Resolution Queue, Conflict, Quality, and GraphRAG endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_workspace_membership, require_roles
from app.db.session import get_db
from app.models.company import CompanyProfile
from app.models.graph import KnowledgeNode
from app.models.kg_canonical import EntityResolutionCandidate, KnowledgeConflict
from app.models.user import RoleEnum, WorkspaceMembership
from app.schemas.kg import (
    ConflictResolutionRequest,
    EntityResolutionCandidateOut,
    GraphRagQueryRequest,
    KnowledgeConflictOut,
    NodeUpdateRequest,
    ResolutionDecisionRequest,
)
from app.services.audit.trail import record_audit_event
from app.services.graph.knowledge_graph import sync_company_knowledge_graph
from app.services.kg.cross_graph_linker import (
    detect_cross_document_conflicts,
    link_company_and_opportunity_graphs,
    resolve_knowledge_conflict,
)
from app.services.kg.entity_resolver import resolve_er_candidate, run_entity_resolution
from app.services.kg.graphrag_service import query_graphrag_proof_paths
from app.services.kg.quality_engine import compute_graph_quality_metrics
from app.services.kg.temporal_store import (
    query_bitemporal_graph,
    sync_workspace_to_neo4j,
)

router = APIRouter(
    prefix="/workspaces/{workspace_id}/kg",
    tags=["knowledge-graph"],
)


@router.get("/graph")
async def get_canonical_graph(
    workspace_id: uuid.UUID,
    scope: str = Query(default="all", pattern="^(all|company|opportunity|conflicts)$"),
    as_of: datetime | None = Query(default=None),
    include_superseded: bool = Query(default=False),
    membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await query_bitemporal_graph(
        db,
        workspace_id=workspace_id,
        scope=scope,
        as_of=as_of,
        include_superseded=include_superseded,
    )


@router.post("/rebuild")
async def rebuild_canonical_graph(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(
        require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    company = (
        await db.execute(
            select(CompanyProfile).where(CompanyProfile.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()
    if company is not None:
        await sync_company_knowledge_graph(db, company)

    er_res = await run_entity_resolution(db, workspace_id)
    link_res = await link_company_and_opportunity_graphs(db, workspace_id)
    conflict_res = await detect_cross_document_conflicts(db, workspace_id)
    await db.commit()

    neo4j_res = await sync_workspace_to_neo4j(db, workspace_id)
    quality = await compute_graph_quality_metrics(db, workspace_id)
    return {
        "entity_resolution": er_res,
        "cross_graph": link_res,
        "conflicts": conflict_res,
        "neo4j": neo4j_res,
        "quality": quality,
    }


@router.patch("/nodes/{node_id}")
async def update_graph_node(
    workspace_id: uuid.UUID,
    node_id: uuid.UUID,
    payload: NodeUpdateRequest,
    membership: WorkspaceMembership = Depends(
        require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    node = (
        await db.execute(
            select(KnowledgeNode).where(
                KnowledgeNode.id == node_id,
                KnowledgeNode.workspace_id == workspace_id,
            )
        )
    ).scalar_one_or_none()
    if node is None:
        raise HTTPException(status_code=404, detail="Graph node not found")
    if payload.label is not None:
        node.label = payload.label
    if payload.verification_status is not None:
        node.verification_status = payload.verification_status
    if payload.properties is not None:
        node.properties_json = {**node.properties_json, **payload.properties}
    await record_audit_event(
        db,
        workspace_id=workspace_id,
        entity_type="knowledge_node",
        entity_id=str(node.id),
        action="verify_or_edit",
        named_rule="KG_NODE_GOVERNANCE",
        evidence_ids=[str(node.id)],
        provenance={"verification_status": node.verification_status},
        actor_user_id=membership.user_id,
        payload=payload.model_dump(exclude_unset=True),
    )
    await db.commit()
    return {
        "id": str(node.id),
        "label": node.label,
        "verification_status": node.verification_status,
    }


@router.get("/resolution-queue", response_model=list[EntityResolutionCandidateOut])
async def list_er_queue(
    workspace_id: uuid.UUID,
    status_filter: str = Query(default="pending"),
    membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[EntityResolutionCandidate]:
    stmt = select(EntityResolutionCandidate).where(
        EntityResolutionCandidate.workspace_id == workspace_id
    )
    if status_filter != "all":
        stmt = stmt.where(EntityResolutionCandidate.status == status_filter)
    return list((await db.execute(stmt)).scalars().all())


@router.post("/resolution-queue/{candidate_id}/resolve", response_model=EntityResolutionCandidateOut)
async def resolve_er_queue_item(
    workspace_id: uuid.UUID,
    candidate_id: uuid.UUID,
    payload: ResolutionDecisionRequest,
    membership: WorkspaceMembership = Depends(
        require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)
    ),
    db: AsyncSession = Depends(get_db),
) -> EntityResolutionCandidate:
    try:
        cand = await resolve_er_candidate(
            db,
            workspace_id=workspace_id,
            candidate_id=candidate_id,
            action=payload.action,
            rationale=payload.rationale,
            actor_user_id=membership.user_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    await db.commit()
    await db.refresh(cand)
    return cand


@router.get("/conflicts", response_model=list[KnowledgeConflictOut])
async def list_conflicts(
    workspace_id: uuid.UUID,
    status_filter: str = Query(default="open"),
    membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[KnowledgeConflict]:
    stmt = select(KnowledgeConflict).where(KnowledgeConflict.workspace_id == workspace_id)
    if status_filter != "all":
        stmt = stmt.where(KnowledgeConflict.status == status_filter)
    return list((await db.execute(stmt)).scalars().all())


@router.post("/conflicts/{conflict_id}/resolve", response_model=KnowledgeConflictOut)
async def resolve_conflict_item(
    workspace_id: uuid.UUID,
    conflict_id: uuid.UUID,
    payload: ConflictResolutionRequest,
    membership: WorkspaceMembership = Depends(
        require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)
    ),
    db: AsyncSession = Depends(get_db),
) -> KnowledgeConflict:
    try:
        conf = await resolve_knowledge_conflict(
            db,
            workspace_id=workspace_id,
            conflict_id=conflict_id,
            choice=payload.choice,
            rationale=payload.rationale,
            actor_user_id=membership.user_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    await db.commit()
    await db.refresh(conf)
    return conf


@router.get("/quality")
async def get_graph_quality(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await compute_graph_quality_metrics(db, workspace_id)


@router.post("/graphrag/query")
async def run_graphrag_query(
    workspace_id: uuid.UUID,
    payload: GraphRagQueryRequest,
    membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await query_graphrag_proof_paths(
        db,
        workspace_id=workspace_id,
        question=payload.question,
        max_hops=payload.max_hops,
    )
