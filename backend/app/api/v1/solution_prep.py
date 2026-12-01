"""Stage 5 Solution Prep endpoints: requirement decomposition, mapping, WBS, and Decimal costing."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_workspace_membership, require_roles
from app.db.session import get_db
from app.models.company import (
    CompanyCapability,
    CompanyProfile,
    EvidenceDocument,
)
from app.models.opportunity import Opportunity, OpportunityAttachment
from app.models.proposal import SolutionPlan, SolutionRequirement
from app.models.pursuit import Pursuit
from app.models.user import RoleEnum, WorkspaceMembership
from app.schemas.proposal import (
    SolutionPlanOut,
    SolutionPlanUpsert,
    SolutionRequirementOut,
    SolutionRequirementUpdate,
)
from app.services.audit.trail import record_audit_event
from app.services.costing.engine import calculate_cost_model
from app.services.proposals.requirement_extractor import (
    decompose_opportunity_requirements,
)

router = APIRouter(
    prefix="/workspaces/{workspace_id}/pursuits/{pursuit_id}/solution",
    tags=["solution-prep"],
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


@router.post("/decompose", response_model=list[SolutionRequirementOut])
async def decompose_requirements(
    workspace_id: uuid.UUID,
    pursuit_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(
        require_roles(
            RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER, RoleEnum.PROPOSAL_LEAD
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> list[SolutionRequirement]:
    """Decompose solicitation requirements and auto-map to verified company capabilities."""
    pursuit = await _get_pursuit_or_404(db, workspace_id, pursuit_id)
    opp = (
        await db.execute(
            select(Opportunity).where(Opportunity.id == pursuit.opportunity_id)
        )
    ).scalar_one()
    atts = (
        await db.execute(
            select(OpportunityAttachment).where(
                OpportunityAttachment.opportunity_id == opp.id
            )
        )
    ).scalars().all()
    att_text = "\n".join(a.extracted_text for a in atts if a.extracted_text)

    company = (
        await db.execute(
            select(CompanyProfile).where(CompanyProfile.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()
    caps: list[CompanyCapability] = []
    docs: list[EvidenceDocument] = []
    if company is not None:
        caps = list(
            (
                await db.execute(
                    select(CompanyCapability).where(
                        CompanyCapability.company_id == company.id
                    )
                )
            )
            .scalars()
            .all()
        )
        docs = list(
            (
                await db.execute(
                    select(EvidenceDocument).where(
                        EvidenceDocument.company_id == company.id
                    )
                )
            )
            .scalars()
            .all()
        )

    await db.execute(
        delete(SolutionRequirement).where(
            SolutionRequirement.pursuit_id == pursuit.id
        )
    )
    decomposed = decompose_opportunity_requirements(opp, att_text, caps, docs)
    created: list[SolutionRequirement] = []
    for item in decomposed:
        row = SolutionRequirement(
            pursuit_id=pursuit.id,
            workspace_id=workspace_id,
            **item,
        )
        db.add(row)
        created.append(row)
    await db.flush()

    await record_audit_event(
        db,
        workspace_id=workspace_id,
        entity_type="pursuit",
        entity_id=str(pursuit.id),
        action="REQUIREMENTS_DECOMPOSE",
        named_rule="RULE_REQUIREMENTS_DECOMPOSE",
        evidence_ids=[str(opp.id)],
        provenance={"notice_id": opp.notice_id},
        payload={"requirement_count": len(created)},
        actor_user_id=membership.user_id,
    )
    await db.commit()
    for r in created:
        await db.refresh(r)
    return created


@router.get("/requirements", response_model=list[SolutionRequirementOut])
async def list_requirements(
    workspace_id: uuid.UUID,
    pursuit_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[SolutionRequirement]:
    """List decomposed Stage 5 requirements for a pursuit."""
    await _get_pursuit_or_404(db, workspace_id, pursuit_id)
    rows = (
        await db.execute(
            select(SolutionRequirement)
            .where(SolutionRequirement.pursuit_id == pursuit_id)
            .order_by(SolutionRequirement.created_at.asc())
        )
    ).scalars().all()
    return list(rows)


@router.patch("/requirements/{req_id}", response_model=SolutionRequirementOut)
async def update_requirement_mapping(
    workspace_id: uuid.UUID,
    pursuit_id: uuid.UUID,
    req_id: uuid.UUID,
    payload: SolutionRequirementUpdate,
    _membership: WorkspaceMembership = Depends(
        require_roles(
            RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER, RoleEnum.PROPOSAL_LEAD
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> SolutionRequirement:
    """Update capability/new-build/partner mapping or compliance status."""
    await _get_pursuit_or_404(db, workspace_id, pursuit_id)
    req = (
        await db.execute(
            select(SolutionRequirement).where(
                SolutionRequirement.id == req_id,
                SolutionRequirement.pursuit_id == pursuit_id,
            )
        )
    ).scalar_one_or_none()
    if req is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Requirement not found"
        )
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(req, k, v)
    await db.commit()
    await db.refresh(req)
    return req


@router.put("/plan", response_model=SolutionPlanOut)
async def upsert_solution_plan(
    workspace_id: uuid.UUID,
    pursuit_id: uuid.UUID,
    payload: SolutionPlanUpsert,
    membership: WorkspaceMembership = Depends(
        require_roles(
            RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER, RoleEnum.PROPOSAL_LEAD
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> SolutionPlan:
    """Save WBS/staffing and compute exact Decimal costing rollup."""
    pursuit = await _get_pursuit_or_404(db, workspace_id, pursuit_id)
    breakdown = calculate_cost_model(payload.cost_model)

    plan = (
        await db.execute(
            select(SolutionPlan).where(SolutionPlan.pursuit_id == pursuit.id)
        )
    ).scalar_one_or_none()

    wbs_json = [item.model_dump(mode="json") for item in payload.wbs_items]
    cost_in_json = payload.cost_model.model_dump(mode="json")
    cost_out_json = breakdown.model_dump(mode="json")

    if plan is None:
        plan = SolutionPlan(
            pursuit_id=pursuit.id,
            workspace_id=workspace_id,
            wbs_items_json=wbs_json,
            staffing_json=payload.staffing,
            cost_input_json=cost_in_json,
            cost_breakdown_json=cost_out_json,
            total_cost_usd=breakdown.total_cost_usd,
            target_price_usd=breakdown.target_price_usd,
            actual_margin_pct=breakdown.actual_margin_pct,
            far_52_219_14_compliant=breakdown.far_52_219_14_compliant,
        )
        db.add(plan)
    else:
        plan.wbs_items_json = wbs_json
        plan.staffing_json = payload.staffing
        plan.cost_input_json = cost_in_json
        plan.cost_breakdown_json = cost_out_json
        plan.total_cost_usd = breakdown.total_cost_usd
        plan.target_price_usd = breakdown.target_price_usd
        plan.actual_margin_pct = breakdown.actual_margin_pct
        plan.far_52_219_14_compliant = breakdown.far_52_219_14_compliant
    await db.flush()

    await record_audit_event(
        db,
        workspace_id=workspace_id,
        entity_type="solution_plan",
        entity_id=str(plan.id),
        action="SOLUTION_COSTING_COMPUTED",
        named_rule="RULE_SOLUTION_COSTING_COMPUTED",
        evidence_ids=[str(pursuit.id)],
        provenance={"engine": "decimal_costing_engine"},
        payload={
            "total_cost_usd": str(breakdown.total_cost_usd),
            "target_price_usd": str(breakdown.target_price_usd),
            "actual_margin_pct": str(breakdown.actual_margin_pct),
            "far_52_219_14_compliant": breakdown.far_52_219_14_compliant,
        },
        actor_user_id=membership.user_id,
    )
    await db.commit()
    await db.refresh(plan)
    return plan


@router.get("/plan", response_model=SolutionPlanOut)
async def get_solution_plan(
    workspace_id: uuid.UUID,
    pursuit_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> SolutionPlan:
    """Return Stage 5 SolutionPlan."""
    await _get_pursuit_or_404(db, workspace_id, pursuit_id)
    plan = (
        await db.execute(
            select(SolutionPlan).where(SolutionPlan.pursuit_id == pursuit_id)
        )
    ).scalar_one_or_none()
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Solution plan not found"
        )
    return plan
