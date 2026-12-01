"""Stage 6-7 Proposal Studio, Hybrid Evaluator, Human Approval Lock, and DOCX/PDF/XLSX export."""

import hashlib
import json
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Response, status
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
from app.models.opportunity import Opportunity
from app.models.prism import AuthorityStatusEnum, PrismFact
from app.models.proposal import ProposalPackage, SolutionPlan, SolutionRequirement
from app.models.pursuit import Pursuit, PursuitStageEnum
from app.models.user import RoleEnum, WorkspaceMembership
from app.schemas.proposal import (
    ApproveLockRequest,
    ProposalPackageOut,
    ProposalSectionEdit,
)
from app.services.audit.trail import record_audit_event
from app.services.prism_state import record_derived_assessment
from app.services.proposals.drafter import generate_cited_proposal_package
from app.services.proposals.evaluator import evaluate_proposal_package
from app.services.proposals.exporters import (
    export_compliance_and_costing_xlsx,
    export_proposal_docx,
    export_proposal_pdf,
)

router = APIRouter(
    prefix="/workspaces/{workspace_id}/pursuits/{pursuit_id}/proposal",
    tags=["proposals"],
)


async def _load_proposal_context(
    db: AsyncSession, workspace_id: uuid.UUID, pursuit_id: uuid.UUID
) -> tuple[
    Pursuit,
    Opportunity,
    CompanyProfile,
    list[EvidenceDocument],
    list[CompanyCertification],
    list[CompanyCapability],
    list[SolutionRequirement],
    SolutionPlan | None,
]:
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
    opp = (
        await db.execute(
            select(Opportunity).where(Opportunity.id == pursuit.opportunity_id)
        )
    ).scalar_one()
    company = (
        await db.execute(
            select(CompanyProfile).where(CompanyProfile.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()
    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Company profile not found"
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
    reqs = list(
        (
            await db.execute(
                select(SolutionRequirement)
                .where(SolutionRequirement.pursuit_id == pursuit.id)
                .order_by(SolutionRequirement.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    plan = (
        await db.execute(
            select(SolutionPlan).where(SolutionPlan.pursuit_id == pursuit.id)
        )
    ).scalar_one_or_none()
    return pursuit, opp, company, docs, certs, caps, reqs, plan


@router.post("/generate", response_model=ProposalPackageOut)
async def generate_proposal(
    workspace_id: uuid.UUID,
    pursuit_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(
        require_roles(
            RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER, RoleEnum.PROPOSAL_LEAD
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> ProposalPackage:
    """Generate inline-cited 5-section proposal + Compliance Matrix + Hybrid Eval."""
    pursuit, opp, company, docs, certs, caps, reqs, plan = await _load_proposal_context(
        db, workspace_id, pursuit_id
    )
    existing = (
        await db.execute(
            select(ProposalPackage).where(ProposalPackage.pursuit_id == pursuit.id)
        )
    ).scalar_one_or_none()
    if existing is not None and existing.status in {"approved_locked", "submitted"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Proposal package is locked after human approval and cannot be regenerated",
        )

    sections, matrix = generate_cited_proposal_package(
        company=company,
        documents=docs,
        certifications=certs,
        capabilities=caps,
        opportunity=opp,
        requirements=reqs,
        solution_plan=plan,
    )
    eval_report = evaluate_proposal_package(
        sections=sections,
        compliance_matrix=matrix,
        requirements=reqs,
        solution_plan=plan,
    )

    if existing is None:
        pkg = ProposalPackage(
            pursuit_id=pursuit.id,
            workspace_id=workspace_id,
            version_number=1,
            status="draft",
            sections_json=sections,
            compliance_matrix_json=matrix,
            evaluator_report_json=eval_report,
        )
        db.add(pkg)
    else:
        existing.version_number += 1
        existing.sections_json = sections
        existing.compliance_matrix_json = matrix
        existing.evaluator_report_json = eval_report
        pkg = existing
    await db.flush()

    facts = (
        await db.execute(
            select(PrismFact.id).where(
                PrismFact.workspace_id == workspace_id,
                PrismFact.authority_status == AuthorityStatusEnum.CURRENT.value,
            )
        )
    ).scalars().all()
    if facts:
        await record_derived_assessment(
            db,
            workspace_id=workspace_id,
            assessment_type="proposal_eval",
            target_entity_type="proposal_package",
            target_entity_id=str(pkg.id),
            source_fact_ids=[str(fid) for fid in facts[:20]],
            named_rule="RULE_PROPOSAL_HYBRID_EVAL",
            payload=eval_report,
            created_by_agent="hybrid_evaluator",
        )

    await record_audit_event(
        db,
        workspace_id=workspace_id,
        entity_type="proposal_package",
        entity_id=str(pkg.id),
        action="PROPOSAL_GENERATE",
        named_rule="RULE_PROPOSAL_GENERATE",
        evidence_ids=[str(opp.id)],
        provenance={"version": pkg.version_number},
        payload={"overall_score_100": eval_report["overall_score_100"]},
        actor_user_id=membership.user_id,
    )
    await db.commit()
    await db.refresh(pkg)
    return pkg


@router.get("/", response_model=ProposalPackageOut)
async def get_proposal(
    workspace_id: uuid.UUID,
    pursuit_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> ProposalPackage:
    """Return the current ProposalPackage for a pursuit."""
    pkg = (
        await db.execute(
            select(ProposalPackage).where(
                ProposalPackage.workspace_id == workspace_id,
                ProposalPackage.pursuit_id == pursuit_id,
            )
        )
    ).scalar_one_or_none()
    if pkg is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Proposal package not found"
        )
    return pkg


@router.patch("/sections/{section_key}", response_model=ProposalPackageOut)
async def edit_proposal_section(
    workspace_id: uuid.UUID,
    pursuit_id: uuid.UUID,
    section_key: str,
    payload: ProposalSectionEdit,
    _membership: WorkspaceMembership = Depends(
        require_roles(
            RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER, RoleEnum.PROPOSAL_LEAD
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> ProposalPackage:
    """Edit a proposal section and re-run Hybrid Evaluator."""
    pkg = await get_proposal(workspace_id, pursuit_id, _membership, db)
    if pkg.status in {"approved_locked", "submitted"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Proposal package is locked after human approval",
        )
    sections = dict(pkg.sections_json)
    if section_key not in sections:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown proposal section '{section_key}'",
        )
    sec = dict(sections[section_key])
    sec["content"] = payload.content
    sections[section_key] = sec
    pkg.sections_json = sections

    reqs = list(
        (
            await db.execute(
                select(SolutionRequirement).where(
                    SolutionRequirement.pursuit_id == pursuit_id
                )
            )
        )
        .scalars()
        .all()
    )
    plan = (
        await db.execute(
            select(SolutionPlan).where(SolutionPlan.pursuit_id == pursuit_id)
        )
    ).scalar_one_or_none()
    pkg.evaluator_report_json = evaluate_proposal_package(
        sections=sections,
        compliance_matrix=pkg.compliance_matrix_json,
        requirements=reqs,
        solution_plan=plan,
    )
    await db.commit()
    await db.refresh(pkg)
    return pkg


@router.post("/evaluate", response_model=ProposalPackageOut)
async def re_evaluate_proposal(
    workspace_id: uuid.UUID,
    pursuit_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> ProposalPackage:
    """Re-run Hybrid Evaluator on the current proposal package."""
    pkg = await get_proposal(workspace_id, pursuit_id, _membership, db)
    reqs = list(
        (
            await db.execute(
                select(SolutionRequirement).where(
                    SolutionRequirement.pursuit_id == pursuit_id
                )
            )
        )
        .scalars()
        .all()
    )
    plan = (
        await db.execute(
            select(SolutionPlan).where(SolutionPlan.pursuit_id == pursuit_id)
        )
    ).scalar_one_or_none()
    pkg.evaluator_report_json = evaluate_proposal_package(
        sections=pkg.sections_json,
        compliance_matrix=pkg.compliance_matrix_json,
        requirements=reqs,
        solution_plan=plan,
    )
    await db.commit()
    await db.refresh(pkg)
    return pkg


@router.post("/approve-lock", response_model=ProposalPackageOut)
async def approve_and_lock_proposal(
    workspace_id: uuid.UUID,
    pursuit_id: uuid.UUID,
    payload: ApproveLockRequest,
    membership: WorkspaceMembership = Depends(
        require_roles(RoleEnum.ADMIN, RoleEnum.APPROVER)
    ),
    db: AsyncSession = Depends(get_db),
) -> ProposalPackage:
    """Stage 7 Human Approval Gate: lock package and write SHA-256 Immutable Audit Record."""
    pkg = await get_proposal(workspace_id, pursuit_id, membership, db)
    pursuit = (
        await db.execute(select(Pursuit).where(Pursuit.id == pursuit_id))
    ).scalar_one()

    canonical_bundle = json.dumps(
        {
            "pursuit_id": str(pursuit_id),
            "version": pkg.version_number,
            "sections": pkg.sections_json,
            "compliance_matrix": pkg.compliance_matrix_json,
            "checklist": payload.checklist,
        },
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    lock_sha256 = hashlib.sha256(canonical_bundle).hexdigest()

    audit_rec = await record_audit_event(
        db,
        workspace_id=workspace_id,
        entity_type="proposal_package",
        entity_id=str(pkg.id),
        action="APPROVE_AND_LOCK",
        named_rule="RULE_HUMAN_APPROVAL_LOCK",
        evidence_ids=[str(pkg.id), str(pursuit.id)],
        provenance={"approved_by": str(membership.user_id)},
        payload={
            "lock_sha256": lock_sha256,
            "checklist": payload.checklist,
            "approval_notes": payload.approval_notes,
        },
        actor_user_id=membership.user_id,
    )

    pkg.status = "approved_locked"
    pkg.approved_by_user_id = membership.user_id
    pkg.approved_at = datetime.now(UTC)
    pkg.approval_checklist_json = payload.checklist
    pkg.lock_sha256 = lock_sha256
    pkg.audit_record_id = audit_rec.id

    pursuit.stage = PursuitStageEnum.APPROVED_LOCKED.value
    pursuit.locked_audit_hash = lock_sha256

    await db.commit()
    await db.refresh(pkg)
    return pkg


@router.get("/export/{fmt}")
async def export_proposal_bundle(
    workspace_id: uuid.UUID,
    pursuit_id: uuid.UUID,
    fmt: str,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Export submission bundle as DOCX, PDF, or XLSX."""
    pkg = await get_proposal(workspace_id, pursuit_id, _membership, db)
    _pursuit, opp, company, _docs, _certs, _caps, reqs, plan = (
        await _load_proposal_context(db, workspace_id, pursuit_id)
    )
    fmt_lower = fmt.lower()
    slug = (opp.solicitation_number or opp.notice_id or "bidbase")[:40]

    if fmt_lower == "docx":
        data = export_proposal_docx(pkg, opp, company, plan)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="bidbase_{slug}.docx"'},
        )
    if fmt_lower == "pdf":
        data = export_proposal_pdf(pkg, opp, company, plan)
        return Response(
            content=data,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="bidbase_{slug}.pdf"'},
        )
    if fmt_lower == "xlsx":
        data = export_compliance_and_costing_xlsx(pkg, plan, reqs)
        return Response(
            content=data,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="bidbase_{slug}.xlsx"'},
        )
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Unsupported export format; expected docx, pdf, or xlsx",
    )
