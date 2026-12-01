"""Source Health Console configuration, sync trigger, and run history endpoints."""

import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_workspace_membership, require_roles
from app.db.session import get_db
from app.models.opportunity import IngestionRun, Opportunity
from app.models.user import RoleEnum, WorkspaceMembership
from app.schemas.opportunity import (
    IngestionRunOut,
    SourceHealthOut,
    SourceMonitorConfigOut,
    SourceMonitorConfigUpsert,
    SyncTriggerRequest,
)
from app.services.ingestion.pipeline import (
    get_or_create_sam_config,
    run_workspace_sync,
)
from app.services.ingestion.quota import remaining_quota, requests_spent_today

router = APIRouter(
    prefix="/workspaces/{workspace_id}/sources",
    tags=["sources"],
)


@router.put("/sam/config", response_model=SourceMonitorConfigOut)
async def upsert_sam_config(
    workspace_id: uuid.UUID,
    payload: SourceMonitorConfigUpsert,
    _membership: WorkspaceMembership = Depends(
        require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)
    ),
    db: AsyncSession = Depends(get_db),
) -> object:
    """Configure SAM.gov monitoring filters, mode, and quota limits."""
    cfg = await get_or_create_sam_config(db, workspace_id)
    for field_name, value in payload.model_dump().items():
        setattr(cfg, field_name, value)
    await db.commit()
    await db.refresh(cfg)
    return cfg


@router.get("/sam/health", response_model=SourceHealthOut)
async def get_sam_source_health(
    workspace_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> SourceHealthOut:
    """Return live Source Health Console telemetry and last_sync_timestamp."""
    cfg = await get_or_create_sam_config(db, workspace_id)
    spent = await requests_spent_today(db, workspace_id, source_name="sam_gov")
    rem = await remaining_quota(
        db, workspace_id, cfg.daily_quota_limit, source_name="sam_gov"
    )
    total_opps = (
        await db.execute(
            select(func.count(Opportunity.id)).where(
                Opportunity.workspace_id == workspace_id
            )
        )
    ).scalar_one()
    active_opps = (
        await db.execute(
            select(func.count(Opportunity.id)).where(
                Opportunity.workspace_id == workspace_id,
                Opportunity.active.is_(True),
            )
        )
    ).scalar_one()
    runs = (
        (
            await db.execute(
                select(IngestionRun)
                .where(IngestionRun.workspace_id == workspace_id)
                .order_by(IngestionRun.started_at.desc())
                .limit(10)
            )
        )
        .scalars()
        .all()
    )

    return SourceHealthOut(
        source_name=cfg.source_name,
        status=cfg.last_sync_status,
        last_sync_timestamp=cfg.last_sync_at,
        mode=cfg.mode,
        is_enabled=cfg.is_enabled,
        daily_quota_limit=cfg.daily_quota_limit,
        requests_spent_today=spent,
        quota_remaining=rem,
        total_opportunities=int(total_opps or 0),
        active_opportunities=int(active_opps or 0),
        recent_runs=[IngestionRunOut.model_validate(r) for r in runs],
    )


@router.post("/sam/sync", response_model=IngestionRunOut)
async def trigger_sam_sync(
    workspace_id: uuid.UUID,
    payload: SyncTriggerRequest = SyncTriggerRequest(),
    membership: WorkspaceMembership = Depends(
        require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)
    ),
    db: AsyncSession = Depends(get_db),
) -> IngestionRun:
    """Trigger an on-demand resumable SAM.gov ingestion run."""
    return await run_workspace_sync(
        db,
        workspace_id=workspace_id,
        mode_override=payload.mode,
        max_records_override=payload.max_records,
        fetch_attachments=payload.fetch_attachments,
        actor_user_id=membership.user_id,
    )


@router.get("/sam/runs", response_model=list[IngestionRunOut])
async def list_sam_runs(
    workspace_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[IngestionRun]:
    """List recent SAM.gov ingestion runs."""
    rows = (
        await db.execute(
            select(IngestionRun)
            .where(IngestionRun.workspace_id == workspace_id)
            .order_by(IngestionRun.started_at.desc())
            .limit(25)
        )
    ).scalars().all()
    return list(rows)
