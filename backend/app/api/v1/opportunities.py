"""Opportunities list, detail, version history, attachments, and Knowledge Graph endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_workspace_membership
from app.db.session import get_db
from app.models.opportunity import (
    Opportunity,
    OpportunityAttachment,
    OpportunityVersion,
)
from app.models.user import WorkspaceMembership
from app.schemas.company import KnowledgeGraphOut
from app.schemas.opportunity import (
    OpportunityAttachmentOut,
    OpportunityDetailOut,
    OpportunityOut,
    OpportunityVersionOut,
)
from app.services.graph.knowledge_graph import get_graph_payload

router = APIRouter(
    prefix="/workspaces/{workspace_id}/opportunities",
    tags=["opportunities"],
)


@router.get("/", response_model=list[OpportunityOut])
async def list_opportunities(
    workspace_id: uuid.UUID,
    q: str | None = Query(default=None),
    agency: str | None = Query(default=None),
    naics: str | None = Query(default=None),
    set_aside: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    active_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[Opportunity]:
    """List and filter ingested opportunities for a workspace."""
    stmt = select(Opportunity).where(Opportunity.workspace_id == workspace_id)
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Opportunity.title.ilike(pattern),
                Opportunity.description_text.ilike(pattern),
                Opportunity.solicitation_number.ilike(pattern),
                Opportunity.notice_id.ilike(pattern),
            )
        )
    if agency:
        stmt = stmt.where(Opportunity.agency_name.ilike(f"%{agency.strip()}%"))
    if naics:
        stmt = stmt.where(Opportunity.naics_code.ilike(f"{naics.strip()}%"))
    if set_aside:
        stmt = stmt.where(Opportunity.set_aside_code == set_aside.strip())
    if status_filter:
        stmt = stmt.where(Opportunity.status == status_filter.strip())
    if active_only:
        stmt = stmt.where(Opportunity.active.is_(True))

    stmt = (
        stmt.order_by(Opportunity.posted_date.desc().nullslast(), Opportunity.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    return list((await db.execute(stmt)).scalars().all())


@router.get("/graph/summary", response_model=KnowledgeGraphOut)
async def get_opportunity_graph_summary(
    workspace_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return the Opportunity Knowledge Graph nodes, edges, and NetworkX metrics."""
    return await get_graph_payload(db, workspace_id, graph_scope="opportunity")


async def _get_opp_or_404(
    db: AsyncSession, workspace_id: uuid.UUID, opportunity_id: uuid.UUID
) -> Opportunity:
    opp = (
        await db.execute(
            select(Opportunity).where(
                Opportunity.workspace_id == workspace_id,
                Opportunity.id == opportunity_id,
            )
        )
    ).scalar_one_or_none()
    if opp is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Opportunity not found",
        )
    return opp


@router.get("/{opportunity_id}", response_model=OpportunityDetailOut)
async def get_opportunity_detail(
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> OpportunityDetailOut:
    """Return full opportunity detail including amendment history and attachments."""
    opp = await _get_opp_or_404(db, workspace_id, opportunity_id)
    versions = (
        (
            await db.execute(
                select(OpportunityVersion)
                .where(OpportunityVersion.opportunity_id == opp.id)
                .order_by(OpportunityVersion.version_number.desc())
            )
        )
        .scalars()
        .all()
    )
    attachments = (
        (
            await db.execute(
                select(OpportunityAttachment)
                .where(OpportunityAttachment.opportunity_id == opp.id)
                .order_by(OpportunityAttachment.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    base_data = OpportunityOut.model_validate(opp).model_dump()
    return OpportunityDetailOut(
        **base_data,
        description_text=opp.description_text,
        versions=[OpportunityVersionOut.model_validate(v) for v in versions],
        attachments=[OpportunityAttachmentOut.model_validate(a) for a in attachments],
    )


@router.get("/{opportunity_id}/versions", response_model=list[OpportunityVersionOut])
async def list_opportunity_versions(
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[OpportunityVersion]:
    """List amendment/version history for an opportunity."""
    opp = await _get_opp_or_404(db, workspace_id, opportunity_id)
    rows = (
        await db.execute(
            select(OpportunityVersion)
            .where(OpportunityVersion.opportunity_id == opp.id)
            .order_by(OpportunityVersion.version_number.desc())
        )
    ).scalars().all()
    return list(rows)


@router.get(
    "/{opportunity_id}/attachments",
    response_model=list[OpportunityAttachmentOut],
)
async def list_opportunity_attachments(
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[OpportunityAttachment]:
    """List downloaded and text-extracted attachments for an opportunity."""
    opp = await _get_opp_or_404(db, workspace_id, opportunity_id)
    rows = (
        await db.execute(
            select(OpportunityAttachment)
            .where(OpportunityAttachment.opportunity_id == opp.id)
            .order_by(OpportunityAttachment.created_at.asc())
        )
    ).scalars().all()
    return list(rows)
