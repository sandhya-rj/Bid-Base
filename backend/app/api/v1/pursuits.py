"""Stage 4 Convergence Guard qualification, bookmarking, and Go/No-Go gate endpoints."""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_workspace_membership, require_roles
from app.db.session import get_db
from app.models.company import (
    CompanyCapability,
    CompanyCertification,
    CompanyProfile,
    EvidenceDocument,
)
from app.models.opportunity import Opportunity, OpportunityAttachment
from app.models.prism import AuthorityStatusEnum, PrismFact
from app.models.pursuit import Pursuit, PursuitStageEnum
from app.models.user import RoleEnum, WorkspaceMembership
from app.schemas.matching import (
    GoNoGoDecisionRequest,
    PursuitBookmarkRequest,
    PursuitOut,
)
from app.services.audit.trail import record_audit_event
from app.services.guard.convergence import ConvergenceGuard
from app.services.prism_state import record_derived_assessment
from app.services.retrieval.hybrid import HybridOpportunityMatcher
from app.services.rules.eligibility import DeterministicEligibilityEngine

router = APIRouter(
    prefix="/workspaces/{workspace_id}/pursuits",
    tags=["pursuits"],
)


async def _get_or_create_pursuit(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
    company_id: uuid.UUID | None = None,
) -> Pursuit:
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
            status_code=status.HTTP_404_NOT_FOUND, detail="Opportunity not found"
        )

    pursuit = (
        await db.execute(
            select(Pursuit).where(
                Pursuit.workspace_id == workspace_id,
                Pursuit.opportunity_id == opportunity_id,
            )
        )
    ).scalar_one_or_none()
    if pursuit is None:
        pursuit = Pursuit(
            workspace_id=workspace_id,
            opportunity_id=opportunity_id,
            company_id=company_id,
            stage=PursuitStageEnum.NEW.value,
        )
        db.add(pursuit)
        await db.flush()
    return pursuit


@router.get("/", response_model=list[PursuitOut])
async def list_pursuits(
    workspace_id: uuid.UUID,
    stage: str | None = Query(default=None),
    bookmarked: bool | None = Query(default=None),
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[Pursuit]:
    """List workspace pursuits."""
    stmt = select(Pursuit).where(Pursuit.workspace_id == workspace_id)
    if stage is not None:
        stmt = stmt.where(Pursuit.stage == stage)
    if bookmarked is not None:
        stmt = stmt.where(Pursuit.bookmarked.is_(bookmarked))
    stmt = stmt.order_by(Pursuit.updated_at.desc())
    return list((await db.execute(stmt)).scalars().all())


@router.post("/{opportunity_id}/bookmark", response_model=PursuitOut)
async def toggle_bookmark(
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
    payload: PursuitBookmarkRequest,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> Pursuit:
    """Bookmark or unbookmark an opportunity."""
    pursuit = await _get_or_create_pursuit(db, workspace_id, opportunity_id)
    pursuit.bookmarked = payload.bookmarked
    if payload.bookmarked and pursuit.stage == PursuitStageEnum.NEW.value:
        pursuit.stage = PursuitStageEnum.INTERESTED.value
    await db.commit()
    await db.refresh(pursuit)
    return pursuit


@router.post("/{opportunity_id}/qualify", response_model=PursuitOut)
async def qualify_opportunity(
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(
        require_roles(
            RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER, RoleEnum.PROPOSAL_LEAD
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> Pursuit:
    """Run Eligibility Engine + Convergence Guard and persist Bid Justification Report."""
    company = (
        await db.execute(
            select(CompanyProfile).where(CompanyProfile.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()
    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company profile must be onboarded before qualification",
        )

    pursuit = await _get_or_create_pursuit(
        db, workspace_id, opportunity_id, company_id=company.id
    )
    opp = (
        await db.execute(select(Opportunity).where(Opportunity.id == opportunity_id))
    ).scalar_one()
    certs = list(
        (
            await db.execute(
                select(CompanyCertification).where(
                    CompanyCertification.company_id == company.id
                )
            )
        )
        .scalars()
        .all()
    )
    caps = list(
        (
            await db.execute(
                select(CompanyCapability).where(CompanyCapability.company_id == company.id)
            )
        )
        .scalars()
        .all()
    )
    docs = list(
        (
            await db.execute(
                select(EvidenceDocument).where(EvidenceDocument.company_id == company.id)
            )
        )
        .scalars()
        .all()
    )
    atts = list(
        (
            await db.execute(
                select(OpportunityAttachment).where(
                    OpportunityAttachment.opportunity_id == opp.id
                )
            )
        )
        .scalars()
        .all()
    )
    att_text = "\n".join(a.extracted_text for a in atts if a.extracted_text)

    # Load current PRISM fact IDs for strict provenance grounding
    facts = (
        await db.execute(
            select(PrismFact).where(
                PrismFact.workspace_id == workspace_id,
                PrismFact.authority_status == AuthorityStatusEnum.CURRENT.value,
            )
        )
    ).scalars().all()
    fact_map = {f.entity_id: str(f.id) for f in facts}
    source_fact_ids = [str(f.id) for f in facts]

    scores = HybridOpportunityMatcher().rank(
        company, caps, [opp], attachments_by_opp={str(opp.id): [att_text]}
    )
    score = scores[str(opp.id)]
    elig = DeterministicEligibilityEngine().evaluate(
        company, certs, opp, attachments_text=att_text
    )
    report = ConvergenceGuard().evaluate(
        company=company,
        documents=docs,
        certifications=certs,
        capabilities=caps,
        opportunity=opp,
        eligibility=elig,
        attachments_text=att_text,
        fact_ids_by_entity=fact_map,
    )

    pursuit.company_id = company.id
    pursuit.stage = PursuitStageEnum.EVALUATING.value
    pursuit.semantic_score = score.semantic_score_100
    pursuit.rrf_score = score.rrf_score
    pursuit.eligible = elig.eligible
    pursuit.eligibility_json = elig.model_dump(mode="json")
    pursuit.convergence_branch = report.branch.value
    pursuit.confidence_score = report.confidence_score
    pursuit.justification_report_json = report.model_dump(mode="json")
    await db.flush()

    if source_fact_ids:
        await record_derived_assessment(
            db,
            workspace_id=workspace_id,
            assessment_type="convergence_qualification",
            target_entity_type="pursuit",
            target_entity_id=str(pursuit.id),
            source_fact_ids=source_fact_ids,
            confidence_score=report.confidence_score,
            convergence_branch=report.branch.value,
            requirement_status=(
                "VERIFIED" if report.branch.value == "proceed" else "HUMAN_DECISION_REQUIRED"
            ),
            named_rule="RULE_CONVERGENCE_QUALIFICATION",
            payload={
                "eligible": elig.eligible,
                "overall_status": elig.overall_status,
                "recommended_action": report.recommended_action,
            },
            created_by_agent="convergence_guard",
        )

    await record_audit_event(
        db,
        workspace_id=workspace_id,
        entity_type="pursuit",
        entity_id=str(pursuit.id),
        action="CONVERGENCE_QUALIFICATION",
        named_rule="RULE_CONVERGENCE_QUALIFICATION",
        evidence_ids=source_fact_ids[:10],
        provenance={"opportunity_id": str(opp.id), "notice_id": opp.notice_id},
        payload={
            "eligible": elig.eligible,
            "branch": report.branch.value,
            "confidence_score": str(report.confidence_score),
            "recommended_action": report.recommended_action,
        },
        actor_user_id=membership.user_id,
    )
    await db.commit()
    await db.refresh(pursuit)
    return pursuit


@router.post("/{opportunity_id}/decision", response_model=PursuitOut)
async def record_go_no_go_decision(
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
    payload: GoNoGoDecisionRequest,
    membership: WorkspaceMembership = Depends(
        require_roles(
            RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER, RoleEnum.APPROVER
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> Pursuit:
    """Record human Pursue / Hold / No-Bid decision and advance pipeline stage."""
    pursuit = await _get_or_create_pursuit(db, workspace_id, opportunity_id)
    pursuit.go_no_go_decision = payload.decision
    pursuit.decision_rationale = payload.rationale
    pursuit.decision_by_user_id = membership.user_id
    pursuit.decision_at = datetime.now(UTC)

    if payload.decision == "pursue":
        pursuit.stage = PursuitStageEnum.DRAFTING.value
    elif payload.decision == "hold":
        pursuit.stage = PursuitStageEnum.EVALUATING.value
    else:
        pursuit.stage = PursuitStageEnum.NO_BID.value

    await record_audit_event(
        db,
        workspace_id=workspace_id,
        entity_type="pursuit",
        entity_id=str(pursuit.id),
        action="GO_NO_GO_DECISION",
        named_rule="RULE_GO_NO_GO_DECISION",
        evidence_ids=[str(opportunity_id)],
        provenance={"decision_by": str(membership.user_id)},
        payload={
            "decision": payload.decision,
            "stage": pursuit.stage,
            "rationale": payload.rationale,
        },
        actor_user_id=membership.user_id,
    )
    await db.commit()
    await db.refresh(pursuit)
    return pursuit
