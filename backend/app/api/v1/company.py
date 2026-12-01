"""Stage 1 company onboarding, Evidence Vault, readiness, and Knowledge Graph endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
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
from app.models.prism import FactClassEnum
from app.models.user import RoleEnum, WorkspaceMembership
from app.schemas.company import (
    CompanyProfileOut,
    CompanyProfileUpsert,
    CompanyReadinessOut,
    KnowledgeGraphOut,
)
from app.services.audit.trail import record_audit_event
from app.services.company_readiness import evaluate_company_readiness
from app.services.graph.knowledge_graph import (
    get_graph_payload,
    sync_company_knowledge_graph,
)
from app.services.prism_state import record_fact

router = APIRouter(
    prefix="/workspaces/{workspace_id}/company",
    tags=["company"],
)


async def _get_company_or_404(
    db: AsyncSession, workspace_id: uuid.UUID
) -> CompanyProfile:
    company = (
        await db.execute(
            select(CompanyProfile).where(CompanyProfile.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()
    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company profile has not been onboarded for this workspace",
        )
    return company


@router.put("/profile", response_model=CompanyProfileOut)
async def upsert_company_profile(
    workspace_id: uuid.UUID,
    payload: CompanyProfileUpsert,
    membership: WorkspaceMembership = Depends(
        require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)
    ),
    db: AsyncSession = Depends(get_db),
) -> CompanyProfile:
    """Create or update the supplier company profile, PRISM facts, and Knowledge Graph."""
    company = (
        await db.execute(
            select(CompanyProfile).where(CompanyProfile.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()

    if company is None:
        company = CompanyProfile(workspace_id=workspace_id, **payload.model_dump())
        db.add(company)
        await db.flush()
    else:
        for field_name, value in payload.model_dump().items():
            setattr(company, field_name, value)
        await db.flush()

    facts_to_record = {
        "legal_name": company.legal_name,
        "uei": company.uei,
        "naics_codes": company.naics_codes,
        "psc_codes": company.psc_codes,
        "annual_turnover_usd": str(company.annual_turnover_usd),
        "sam_registered": company.sam_registered,
        "sam_expiry_date": (
            company.sam_expiry_date.isoformat() if company.sam_expiry_date else None
        ),
        "set_aside_eligibilities": company.set_aside_eligibilities,
    }
    fact_ids: list[str] = []
    for key, val in facts_to_record.items():
        fact = await record_fact(
            db,
            workspace_id=workspace_id,
            fact_class=FactClassEnum.COMPANY_PROFILE_FACT,
            entity_type="company",
            entity_id=str(company.id),
            fact_key=key,
            fact_value=val,
            provenance_uri=f"api://workspaces/{workspace_id}/company/profile",
        )
        fact_ids.append(str(fact.id))

    await sync_company_knowledge_graph(db, company)
    await record_audit_event(
        db,
        workspace_id=workspace_id,
        entity_type="company",
        entity_id=str(company.id),
        action="COMPANY_PROFILE_UPSERT",
        named_rule="RULE_COMPANY_PROFILE_UPSERT",
        evidence_ids=fact_ids,
        provenance={"source": "company_onboarding_api"},
        payload={"legal_name": company.legal_name, "uei": company.uei},
        actor_user_id=membership.user_id,
    )
    await db.commit()
    await db.refresh(company)
    return company


@router.get("/profile", response_model=CompanyProfileOut)
async def get_company_profile(
    workspace_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> CompanyProfile:
    """Return the workspace's supplier company profile."""
    return await _get_company_or_404(db, workspace_id)


@router.get("/readiness", response_model=CompanyReadinessOut)
async def get_company_readiness(
    workspace_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Evaluate deterministic Stage 1 readiness, expiry, and missing-document flags."""
    company = await _get_company_or_404(db, workspace_id)
    documents = list(
        (
            await db.execute(
                select(EvidenceDocument).where(EvidenceDocument.company_id == company.id)
            )
        )
        .scalars()
        .all()
    )
    certifications = list(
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
    capabilities = list(
        (
            await db.execute(
                select(CompanyCapability).where(CompanyCapability.company_id == company.id)
            )
        )
        .scalars()
        .all()
    )
    return evaluate_company_readiness(
        company, documents, certifications, capabilities
    )


@router.get("/graph", response_model=KnowledgeGraphOut)
async def get_company_graph(
    workspace_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return the Company Knowledge Graph nodes, edges, and NetworkX metrics."""
    await _get_company_or_404(db, workspace_id)
    return await get_graph_payload(db, workspace_id, graph_scope="company")
