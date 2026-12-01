"""Stage 8 Post-Submission tracking, manual receipt logging, deliverables, and KG feedback."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_workspace_membership, require_roles
from app.db.session import get_db
from app.models.company import CompanyCapability, CompanyProfile
from app.models.opportunity import Opportunity
from app.models.prism import FactClassEnum
from app.models.proposal import (
    ContractDeliverable,
    PostSubmissionEvent,
    ProposalPackage,
    SubmissionReceipt,
)
from app.models.pursuit import Pursuit, PursuitStageEnum
from app.models.user import RoleEnum, WorkspaceMembership
from app.schemas.proposal import (
    ContractDeliverableCreate,
    ContractDeliverableOut,
    ContractDeliverableUpdate,
    PostSubmissionEventCreate,
    PostSubmissionEventOut,
    SubmissionReceiptCreate,
    SubmissionReceiptOut,
)
from app.services.audit.trail import record_audit_event
from app.services.graph.knowledge_graph import sync_company_knowledge_graph
from app.services.prism_state import record_fact

router = APIRouter(
    prefix="/workspaces/{workspace_id}/pursuits/{pursuit_id}/post-submission",
    tags=["post-submission"],
)


async def _get_pursuit_or_404(
    db: AsyncSession, workspace_id: uuid.UUID, pursuit_id: uuid.UUID
) -> Pursuit:
    pursuit = (
        await db.execute(
            select(Pursuit).where(
                Pursuit.workspace_id == workspace_id,
                Pursuit.id == pursuit_id,
            )
        )
    ).scalar_one_or_none()
    if pursuit is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Pursuit not found"
        )
    return pursuit


@router.post(
    "/receipt",
    response_model=SubmissionReceiptOut,
    status_code=status.HTTP_201_CREATED,
)
async def log_manual_submission_receipt(
    workspace_id: uuid.UUID,
    pursuit_id: uuid.UUID,
    payload: SubmissionReceiptCreate,
    membership: WorkspaceMembership = Depends(
        require_roles(
            RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER, RoleEnum.APPROVER
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> SubmissionReceipt:
    """Log the human's manual SAM.gov portal submission confirmation receipt."""
    pursuit = await _get_pursuit_or_404(db, workspace_id, pursuit_id)
    pkg = (
        await db.execute(
            select(ProposalPackage).where(ProposalPackage.pursuit_id == pursuit.id)
        )
    ).scalar_one_or_none()
    if pkg is None or pkg.status not in {"approved_locked", "submitted"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Proposal must be approved and locked before logging manual submission",
        )

    receipt = SubmissionReceipt(
        pursuit_id=pursuit.id,
        workspace_id=workspace_id,
        portal_name=payload.portal_name,
        confirmation_number=payload.confirmation_number,
        submitted_at=payload.submitted_at or datetime.now(UTC),
        submitted_by_user_id=membership.user_id,
        bundle_sha256=pkg.lock_sha256 or "",
        notes=payload.notes,
    )
    db.add(receipt)
    pkg.status = "submitted"
    pursuit.stage = PursuitStageEnum.SUBMITTED.value
    await db.flush()

    await record_audit_event(
        db,
        workspace_id=workspace_id,
        entity_type="submission_receipt",
        entity_id=str(receipt.id),
        action="MANUAL_SUBMISSION_RECEIPT",
        named_rule="RULE_MANUAL_SUBMISSION_RECEIPT",
        evidence_ids=[str(pkg.id), str(pursuit.id)],
        provenance={"portal": payload.portal_name},
        payload={
            "confirmation_number": payload.confirmation_number,
            "bundle_sha256": receipt.bundle_sha256,
        },
        actor_user_id=membership.user_id,
    )
    await db.commit()
    await db.refresh(receipt)
    return receipt


@router.get("/receipts", response_model=list[SubmissionReceiptOut])
async def list_submission_receipts(
    workspace_id: uuid.UUID,
    pursuit_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[SubmissionReceipt]:
    """List manual portal submission receipts for a pursuit."""
    await _get_pursuit_or_404(db, workspace_id, pursuit_id)
    rows = (
        await db.execute(
            select(SubmissionReceipt)
            .where(SubmissionReceipt.pursuit_id == pursuit_id)
            .order_by(SubmissionReceipt.submitted_at.desc())
        )
    ).scalars().all()
    return list(rows)


@router.post(
    "/events",
    response_model=PostSubmissionEventOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_post_submission_event(
    workspace_id: uuid.UUID,
    pursuit_id: uuid.UUID,
    payload: PostSubmissionEventCreate,
    membership: WorkspaceMembership = Depends(
        require_roles(
            RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER, RoleEnum.APPROVER
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> PostSubmissionEvent:
    """Record post-submission amendments, Q&A clarifications, or award outcome."""
    pursuit = await _get_pursuit_or_404(db, workspace_id, pursuit_id)
    ev = PostSubmissionEvent(
        pursuit_id=pursuit.id,
        workspace_id=workspace_id,
        event_type=payload.event_type,
        title=payload.title,
        details=payload.details,
        event_date=payload.event_date or datetime.now(UTC),
        metadata_json=payload.metadata_json,
    )
    db.add(ev)

    if payload.event_type == "award_won":
        pursuit.stage = PursuitStageEnum.WON.value
    elif payload.event_type == "award_lost":
        pursuit.stage = PursuitStageEnum.LOST.value

    await db.flush()
    await record_audit_event(
        db,
        workspace_id=workspace_id,
        entity_type="pursuit",
        entity_id=str(pursuit.id),
        action="POST_SUBMISSION_EVENT",
        named_rule="RULE_POST_SUBMISSION_TRACKING",
        evidence_ids=[str(ev.id)],
        provenance={"event_type": payload.event_type},
        payload={"title": payload.title, "stage": pursuit.stage},
        actor_user_id=membership.user_id,
    )
    await db.commit()
    await db.refresh(ev)
    return ev


@router.get("/events", response_model=list[PostSubmissionEventOut])
async def list_post_submission_events(
    workspace_id: uuid.UUID,
    pursuit_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[PostSubmissionEvent]:
    """List post-submission events for a pursuit."""
    await _get_pursuit_or_404(db, workspace_id, pursuit_id)
    rows = (
        await db.execute(
            select(PostSubmissionEvent)
            .where(PostSubmissionEvent.pursuit_id == pursuit_id)
            .order_by(PostSubmissionEvent.event_date.desc())
        )
    ).scalars().all()
    return list(rows)


@router.post(
    "/deliverables",
    response_model=ContractDeliverableOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_deliverable(
    workspace_id: uuid.UUID,
    pursuit_id: uuid.UUID,
    payload: ContractDeliverableCreate,
    _membership: WorkspaceMembership = Depends(
        require_roles(
            RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER, RoleEnum.PROPOSAL_LEAD
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> ContractDeliverable:
    """Create a contract deliverable milestone for a won pursuit."""
    pursuit = await _get_pursuit_or_404(db, workspace_id, pursuit_id)
    row = ContractDeliverable(
        pursuit_id=pursuit.id,
        workspace_id=workspace_id,
        title=payload.title,
        milestone_code=payload.milestone_code,
        due_date=payload.due_date,
        deliverable_value_usd=payload.deliverable_value_usd,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


@router.get("/deliverables", response_model=list[ContractDeliverableOut])
async def list_deliverables(
    workspace_id: uuid.UUID,
    pursuit_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[ContractDeliverable]:
    """List contract deliverables for a pursuit."""
    await _get_pursuit_or_404(db, workspace_id, pursuit_id)
    rows = (
        await db.execute(
            select(ContractDeliverable)
            .where(ContractDeliverable.pursuit_id == pursuit_id)
            .order_by(ContractDeliverable.created_at.asc())
        )
    ).scalars().all()
    return list(rows)


@router.patch("/deliverables/{deliverable_id}", response_model=ContractDeliverableOut)
async def update_deliverable_status(
    workspace_id: uuid.UUID,
    pursuit_id: uuid.UUID,
    deliverable_id: uuid.UUID,
    payload: ContractDeliverableUpdate,
    membership: WorkspaceMembership = Depends(
        require_roles(
            RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER, RoleEnum.APPROVER
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> ContractDeliverable:
    """Update deliverable status; accepted deliverables feed back into Company Knowledge Graph."""
    pursuit = await _get_pursuit_or_404(db, workspace_id, pursuit_id)
    row = (
        await db.execute(
            select(ContractDeliverable).where(
                ContractDeliverable.id == deliverable_id,
                ContractDeliverable.pursuit_id == pursuit.id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Deliverable not found"
        )

    row.status = payload.status
    if payload.status == "accepted" and not row.fed_back_to_kg:
        company = (
            await db.execute(
                select(CompanyProfile).where(CompanyProfile.workspace_id == workspace_id)
            )
        ).scalar_one_or_none()
        opp = (
            await db.execute(
                select(Opportunity).where(Opportunity.id == pursuit.opportunity_id)
            )
        ).scalar_one()

        if company is not None:
            cap = CompanyCapability(
                company_id=company.id,
                name=f"Delivered: {row.title}",
                category="past_performance",
                description=(
                    f"Completed milestone {row.milestone_code} under {opp.title} "
                    f"({opp.solicitation_number or opp.notice_id})."
                ),
                naics_codes=[opp.naics_code] if opp.naics_code else [],
                past_performance_value_usd=row.deliverable_value_usd,
            )
            db.add(cap)
            await db.flush()

            await record_fact(
                db,
                workspace_id=workspace_id,
                fact_class=FactClassEnum.COMPANY_PROFILE_FACT,
                entity_type="capability",
                entity_id=str(cap.id),
                fact_key=f"delivered:{row.milestone_code}",
                fact_value={
                    "title": row.title,
                    "notice_id": opp.notice_id,
                    "value_usd": (
                        str(row.deliverable_value_usd)
                        if row.deliverable_value_usd is not None
                        else None
                    ),
                },
                provenance_uri=f"post-submission://pursuits/{pursuit.id}/deliverables/{row.id}",
            )
            await sync_company_knowledge_graph(db, company)
            row.fed_back_to_kg = True

            await record_audit_event(
                db,
                workspace_id=workspace_id,
                entity_type="contract_deliverable",
                entity_id=str(row.id),
                action="KG_DELIVERABLE_FEEDBACK",
                named_rule="RULE_KG_DELIVERABLE_FEEDBACK",
                evidence_ids=[str(cap.id), str(pursuit.id)],
                provenance={"milestone_code": row.milestone_code},
                payload={"capability_id": str(cap.id), "fed_back_to_kg": True},
                actor_user_id=membership.user_id,
            )

    await db.commit()
    await db.refresh(row)
    return row
