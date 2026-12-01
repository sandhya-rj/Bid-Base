"""Workspace audit trail verification and PRISM Shared State inspection endpoints."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_workspace_membership
from app.db.session import get_db
from app.models.audit import ImmutableAuditRecord
from app.models.prism import AuthorityStatusEnum, DerivedAssessment, PrismFact
from app.models.user import WorkspaceMembership
from app.services.audit.trail import verify_audit_chain

router = APIRouter(
    prefix="/workspaces/{workspace_id}/audit",
    tags=["audit"],
)


@router.get("/")
async def list_audit_records(
    workspace_id: uuid.UUID,
    entity_type: str | None = Query(default=None),
    entity_id: str | None = Query(default=None),
    action: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """List immutable audit trail records for a workspace."""
    stmt = select(ImmutableAuditRecord).where(
        ImmutableAuditRecord.workspace_id == workspace_id
    )
    if entity_type is not None:
        stmt = stmt.where(ImmutableAuditRecord.entity_type == entity_type)
    if entity_id is not None:
        stmt = stmt.where(ImmutableAuditRecord.entity_id == entity_id)
    if action is not None:
        stmt = stmt.where(ImmutableAuditRecord.action == action)

    stmt = stmt.order_by(ImmutableAuditRecord.created_at.desc()).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": str(r.id),
            "workspace_id": str(r.workspace_id),
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
            "action": r.action,
            "named_rule": r.named_rule,
            "evidence_ids": r.evidence_ids_json,
            "provenance": r.provenance_json,
            "payload": r.payload_json,
            "previous_hash": r.previous_hash,
            "record_sha256": r.record_sha256,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/verify")
async def verify_workspace_audit_chain(
    workspace_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Verify the cryptographic SHA-256 hash chain for the workspace."""
    return await verify_audit_chain(db, workspace_id)


@router.get("/prism/facts")
async def list_prism_facts(
    workspace_id: uuid.UUID,
    entity_type: str | None = Query(default=None),
    entity_id: str | None = Query(default=None),
    include_superseded: bool = Query(default=False),
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """Inspect PRISM source_fact and company_profile_fact records."""
    stmt = select(PrismFact).where(PrismFact.workspace_id == workspace_id)
    if not include_superseded:
        stmt = stmt.where(
            PrismFact.authority_status == AuthorityStatusEnum.CURRENT.value
        )
    if entity_type is not None:
        stmt = stmt.where(PrismFact.entity_type == entity_type)
    if entity_id is not None:
        stmt = stmt.where(PrismFact.entity_id == entity_id)
    stmt = stmt.order_by(PrismFact.created_at.desc())
    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": str(r.id),
            "fact_class": r.fact_class,
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
            "fact_key": r.fact_key,
            "fact_value": r.fact_value_json,
            "provenance_uri": r.provenance_uri,
            "source_document_id": r.source_document_id,
            "content_sha256": r.content_sha256,
            "authority_status": r.authority_status,
            "superseded_by_id": str(r.superseded_by_id) if r.superseded_by_id else None,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/prism/assessments")
async def list_prism_assessments(
    workspace_id: uuid.UUID,
    target_entity_type: str | None = Query(default=None),
    target_entity_id: str | None = Query(default=None),
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """Inspect PRISM derived_assessment records."""
    stmt = select(DerivedAssessment).where(
        DerivedAssessment.workspace_id == workspace_id
    )
    if target_entity_type is not None:
        stmt = stmt.where(DerivedAssessment.target_entity_type == target_entity_type)
    if target_entity_id is not None:
        stmt = stmt.where(DerivedAssessment.target_entity_id == target_entity_id)
    stmt = stmt.order_by(DerivedAssessment.created_at.desc())
    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": str(r.id),
            "assessment_type": r.assessment_type,
            "target_entity_type": r.target_entity_type,
            "target_entity_id": r.target_entity_id,
            "source_fact_ids": r.source_fact_ids_json,
            "confidence_score": (
                str(r.confidence_score) if r.confidence_score is not None else None
            ),
            "convergence_branch": r.convergence_branch,
            "requirement_status": r.requirement_status,
            "named_rule": r.named_rule,
            "payload": r.payload_json,
            "assessment_sha256": r.assessment_sha256,
            "created_by_agent": r.created_by_agent,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]
