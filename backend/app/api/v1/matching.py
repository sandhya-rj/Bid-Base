"""Stage 3 Ranked Opportunity Feed and hybrid + deterministic match breakdown endpoints."""

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_workspace_membership
from app.db.session import get_db
from app.models.company import (
    CompanyCapability,
    CompanyCertification,
    CompanyProfile,
)
from app.models.opportunity import Opportunity, OpportunityAttachment
from app.models.pursuit import Pursuit
from app.models.user import WorkspaceMembership
from app.schemas.matching import RankedOpportunityOut
from app.services.retrieval.hybrid import HybridOpportunityMatcher
from app.services.rules.eligibility import DeterministicEligibilityEngine

router = APIRouter(
    prefix="/workspaces/{workspace_id}/matches",
    tags=["matches"],
)


async def _load_company_context(
    db: AsyncSession, workspace_id: uuid.UUID
) -> tuple[CompanyProfile, list[CompanyCertification], list[CompanyCapability]]:
    company = (
        await db.execute(
            select(CompanyProfile).where(CompanyProfile.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()
    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company profile must be onboarded before ranking opportunities",
        )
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
    return company, certs, caps


@router.get("/ranked", response_model=list[RankedOpportunityOut])
async def get_ranked_matches(
    workspace_id: uuid.UUID,
    q: str | None = Query(default=None),
    agency: str | None = Query(default=None),
    naics: str | None = Query(default=None),
    set_aside: str | None = Query(default=None),
    eligible_only: bool = Query(default=False),
    bookmarked_only: bool = Query(default=False),
    min_score: Decimal | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[RankedOpportunityOut]:
    """Return opportunities ranked by Hybrid Retrieval with explicit deterministic eligibility."""
    company, certs, caps = await _load_company_context(db, workspace_id)

    stmt = select(Opportunity).where(Opportunity.workspace_id == workspace_id)
    if q:
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Opportunity.title.ilike(pat),
                Opportunity.description_text.ilike(pat),
                Opportunity.solicitation_number.ilike(pat),
            )
        )
    if agency:
        stmt = stmt.where(Opportunity.agency_name.ilike(f"%{agency.strip()}%"))
    if naics:
        stmt = stmt.where(Opportunity.naics_code.ilike(f"{naics.strip()}%"))
    if set_aside:
        stmt = stmt.where(Opportunity.set_aside_code == set_aside.strip())

    opps = list((await db.execute(stmt)).scalars().all())
    if not opps:
        return []

    opp_ids = [o.id for o in opps]
    atts = (
        await db.execute(
            select(OpportunityAttachment).where(
                OpportunityAttachment.opportunity_id.in_(opp_ids)
            )
        )
    ).scalars().all()
    att_texts: dict[str, list[str]] = {}
    for a in atts:
        if a.extracted_text:
            att_texts.setdefault(str(a.opportunity_id), []).append(a.extracted_text)

    pursuits = (
        await db.execute(
            select(Pursuit).where(
                Pursuit.workspace_id == workspace_id,
                Pursuit.opportunity_id.in_(opp_ids),
            )
        )
    ).scalars().all()
    pursuit_by_opp = {p.opportunity_id: p for p in pursuits}

    matcher = HybridOpportunityMatcher()
    scores = matcher.rank(company, caps, opps, attachments_by_opp=att_texts)
    rules_engine = DeterministicEligibilityEngine()

    ranked_rows: list[RankedOpportunityOut] = []
    for opp in opps:
        s = scores[str(opp.id)]
        combined_att = "\n".join(att_texts.get(str(opp.id), []))
        elig = rules_engine.evaluate(
            company, certs, opp, attachments_text=combined_att
        )
        pursuit = pursuit_by_opp.get(opp.id)
        is_bookmarked = bool(pursuit.bookmarked) if pursuit else False

        if eligible_only and not elig.eligible:
            continue
        if bookmarked_only and not is_bookmarked:
            continue
        if min_score is not None and s.semantic_score_100 < min_score:
            continue

        ranked_rows.append(
            RankedOpportunityOut(
                opportunity_id=opp.id,
                notice_id=opp.notice_id,
                solicitation_number=opp.solicitation_number,
                title=opp.title,
                agency_name=opp.agency_name,
                naics_code=opp.naics_code,
                set_aside_code=opp.set_aside_code,
                set_aside_label=opp.set_aside_label,
                response_deadline=opp.response_deadline,
                estimated_value_usd=opp.estimated_value_usd,
                is_vehicle_ceiling=opp.is_vehicle_ceiling,
                ui_link=opp.ui_link,
                semantic_score_100=s.semantic_score_100,
                rrf_score=s.rrf_score,
                bm25_rank=s.bm25_rank,
                dense_rank=s.dense_rank,
                rerank_score=s.rerank_score,
                reranker_model=s.reranker_model,
                eligible=elig.eligible,
                overall_status=elig.overall_status,
                hard_failures=elig.hard_failures,
                warnings=elig.warnings,
                passed_rules=elig.passed_rules,
                bookmarked=is_bookmarked,
                pursuit_stage=pursuit.stage if pursuit else "new",
                go_no_go_decision=pursuit.go_no_go_decision if pursuit else None,
            )
        )

    ranked_rows.sort(
        key=lambda r: (r.eligible, r.semantic_score_100),
        reverse=True,
    )
    return ranked_rows[:limit]


@router.get("/{opportunity_id}/breakdown", response_model=RankedOpportunityOut)
async def get_match_breakdown(
    workspace_id: uuid.UUID,
    opportunity_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> RankedOpportunityOut:
    """Return hybrid retrieval + deterministic rule breakdown for a single opportunity."""
    company, certs, caps = await _load_company_context(db, workspace_id)
    all_opps = list(
        (
            await db.execute(
                select(Opportunity).where(Opportunity.workspace_id == workspace_id)
            )
        )
        .scalars()
        .all()
    )
    target = next((o for o in all_opps if o.id == opportunity_id), None)
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Opportunity not found"
        )

    atts = (
        await db.execute(
            select(OpportunityAttachment).where(
                OpportunityAttachment.opportunity_id == target.id
            )
        )
    ).scalars().all()
    att_text = "\n".join(a.extracted_text for a in atts if a.extracted_text)

    matcher = HybridOpportunityMatcher()
    scores = matcher.rank(
        company, caps, all_opps, attachments_by_opp={str(target.id): [att_text]}
    )
    s = scores[str(target.id)]
    elig = DeterministicEligibilityEngine().evaluate(
        company, certs, target, attachments_text=att_text
    )
    pursuit = (
        await db.execute(
            select(Pursuit).where(
                Pursuit.workspace_id == workspace_id,
                Pursuit.opportunity_id == target.id,
            )
        )
    ).scalar_one_or_none()

    return RankedOpportunityOut(
        opportunity_id=target.id,
        notice_id=target.notice_id,
        solicitation_number=target.solicitation_number,
        title=target.title,
        agency_name=target.agency_name,
        naics_code=target.naics_code,
        set_aside_code=target.set_aside_code,
        set_aside_label=target.set_aside_label,
        response_deadline=target.response_deadline,
        estimated_value_usd=target.estimated_value_usd,
        is_vehicle_ceiling=target.is_vehicle_ceiling,
        ui_link=target.ui_link,
        semantic_score_100=s.semantic_score_100,
        rrf_score=s.rrf_score,
        bm25_rank=s.bm25_rank,
        dense_rank=s.dense_rank,
        rerank_score=s.rerank_score,
        reranker_model=s.reranker_model,
        eligible=elig.eligible,
        overall_status=elig.overall_status,
        hard_failures=elig.hard_failures,
        warnings=elig.warnings,
        passed_rules=elig.passed_rules,
        bookmarked=bool(pursuit.bookmarked) if pursuit else False,
        pursuit_stage=pursuit.stage if pursuit else "new",
        go_no_go_decision=pursuit.go_no_go_decision if pursuit else None,
    )
