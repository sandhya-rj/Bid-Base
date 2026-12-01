"""Stage 1 company onboarding, Evidence Vault, readiness, and Knowledge Graph endpoints."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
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
    CapabilityCreate,
    CapabilityOut,
    CertificationCreate,
    CertificationOut,
    CompanyProfileOut,
    CompanyProfileUpsert,
    CompanyReadinessOut,
    EvidenceDocumentOut,
    KnowledgeGraphOut,
)
from app.services.audit.trail import record_audit_event
from app.services.company_readiness import evaluate_company_readiness
from app.services.graph.knowledge_graph import (
    get_graph_payload,
    sync_company_knowledge_graph,
)
from app.services.ingestion.extractor import extract_document_text
from app.services.prism_state import record_fact
from app.services.storage import save_workspace_file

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


@router.post(
    "/documents",
    response_model=EvidenceDocumentOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_evidence_document(
    workspace_id: uuid.UUID,
    file: UploadFile = File(...),
    doc_type: str = Form(...),
    title: str = Form(...),
    issued_date: date | None = Form(default=None),
    expiry_date: date | None = Form(default=None),
    membership: WorkspaceMembership = Depends(
        require_roles(
            RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER, RoleEnum.PROPOSAL_LEAD
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> EvidenceDocument:
    """Upload, extract, hash, and link an Evidence Vault document."""
    company = await _get_company_or_404(db, workspace_id)
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )

    filename = file.filename or "document.bin"
    extracted = extract_document_text(raw_bytes, filename=filename)
    storage_path, sha256_hash, byte_len = save_workspace_file(
        workspace_id, "evidence", filename, raw_bytes
    )

    verification_status = (
        "expired"
        if expiry_date is not None and expiry_date < date.today()
        else "verified"
    )

    doc = EvidenceDocument(
        company_id=company.id,
        workspace_id=workspace_id,
        doc_type=doc_type,
        title=title,
        filename=filename,
        content_type=file.content_type or "application/octet-stream",
        storage_path=storage_path,
        sha256_hash=sha256_hash,
        extracted_text=extracted.text,
        issued_date=issued_date,
        expiry_date=expiry_date,
        verification_status=verification_status,
        metadata_json={
            "file_type": extracted.file_type,
            "page_count": extracted.page_count,
            "used_ocr": extracted.used_ocr,
            "byte_length": byte_len,
            **extracted.metadata,
        },
    )
    db.add(doc)
    await db.flush()

    fact = await record_fact(
        db,
        workspace_id=workspace_id,
        fact_class=FactClassEnum.COMPANY_PROFILE_FACT,
        entity_type="evidence_document",
        entity_id=str(doc.id),
        fact_key=f"document:{doc.doc_type}",
        fact_value={
            "title": doc.title,
            "filename": doc.filename,
            "sha256_hash": doc.sha256_hash,
            "expiry_date": doc.expiry_date.isoformat() if doc.expiry_date else None,
            "verification_status": doc.verification_status,
        },
        provenance_uri=storage_path,
        source_document_id=str(doc.id),
    )

    await sync_company_knowledge_graph(db, company)
    await record_audit_event(
        db,
        workspace_id=workspace_id,
        entity_type="evidence_document",
        entity_id=str(doc.id),
        action="EVIDENCE_DOCUMENT_INGEST",
        named_rule="RULE_EVIDENCE_DOCUMENT_INGEST",
        evidence_ids=[str(doc.id), str(fact.id)],
        provenance={"storage_path": storage_path, "sha256_hash": sha256_hash},
        payload={
            "doc_type": doc_type,
            "title": title,
            "verification_status": verification_status,
        },
        actor_user_id=membership.user_id,
    )
    await db.commit()
    await db.refresh(doc)
    return doc


@router.get("/documents", response_model=list[EvidenceDocumentOut])
async def list_evidence_documents(
    workspace_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[EvidenceDocument]:
    """List Evidence Vault documents for the workspace company."""
    company = await _get_company_or_404(db, workspace_id)
    rows = (
        await db.execute(
            select(EvidenceDocument)
            .where(EvidenceDocument.company_id == company.id)
            .order_by(EvidenceDocument.created_at.desc())
        )
    ).scalars().all()
    return list(rows)


@router.post(
    "/certifications",
    response_model=CertificationOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_certification(
    workspace_id: uuid.UUID,
    payload: CertificationCreate,
    membership: WorkspaceMembership = Depends(
        require_roles(
            RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER, RoleEnum.PROPOSAL_LEAD
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> CompanyCertification:
    """Register a company certification optionally linked to a vault document."""
    company = await _get_company_or_404(db, workspace_id)
    if payload.evidence_document_id is not None:
        ev = (
            await db.execute(
                select(EvidenceDocument.id).where(
                    EvidenceDocument.id == payload.evidence_document_id,
                    EvidenceDocument.company_id == company.id,
                )
            )
        ).scalar_one_or_none()
        if ev is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Linked evidence document not found in this workspace",
            )

    is_active = (
        payload.expiry_date is None or payload.expiry_date >= date.today()
    )
    cert = CompanyCertification(
        company_id=company.id,
        evidence_document_id=payload.evidence_document_id,
        cert_name=payload.cert_name,
        cert_code=payload.cert_code,
        issuer=payload.issuer,
        issued_date=payload.issued_date,
        expiry_date=payload.expiry_date,
        is_active=is_active,
    )
    db.add(cert)
    await db.flush()

    fact = await record_fact(
        db,
        workspace_id=workspace_id,
        fact_class=FactClassEnum.COMPANY_PROFILE_FACT,
        entity_type="certification",
        entity_id=str(cert.id),
        fact_key=f"cert:{cert.cert_code or cert.cert_name}",
        fact_value={
            "cert_name": cert.cert_name,
            "cert_code": cert.cert_code,
            "is_active": cert.is_active,
            "expiry_date": cert.expiry_date.isoformat() if cert.expiry_date else None,
        },
        provenance_uri=f"api://workspaces/{workspace_id}/company/certifications/{cert.id}",
        source_document_id=(
            str(cert.evidence_document_id) if cert.evidence_document_id else None
        ),
    )

    await sync_company_knowledge_graph(db, company)
    await record_audit_event(
        db,
        workspace_id=workspace_id,
        entity_type="certification",
        entity_id=str(cert.id),
        action="CERTIFICATION_CREATE",
        named_rule="RULE_CERTIFICATION_REGISTER",
        evidence_ids=[str(cert.id), str(fact.id)],
        provenance={"evidence_document_id": str(cert.evidence_document_id)},
        payload={"cert_name": cert.cert_name, "is_active": cert.is_active},
        actor_user_id=membership.user_id,
    )
    await db.commit()
    await db.refresh(cert)
    return cert


@router.get("/certifications", response_model=list[CertificationOut])
async def list_certifications(
    workspace_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[CompanyCertification]:
    """List company certifications."""
    company = await _get_company_or_404(db, workspace_id)
    rows = (
        await db.execute(
            select(CompanyCertification)
            .where(CompanyCertification.company_id == company.id)
            .order_by(CompanyCertification.created_at.desc())
        )
    ).scalars().all()
    return list(rows)


@router.post(
    "/capabilities",
    response_model=CapabilityOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_capability(
    workspace_id: uuid.UUID,
    payload: CapabilityCreate,
    membership: WorkspaceMembership = Depends(
        require_roles(
            RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER, RoleEnum.PROPOSAL_LEAD
        )
    ),
    db: AsyncSession = Depends(get_db),
) -> CompanyCapability:
    """Register a company capability or past performance record."""
    company = await _get_company_or_404(db, workspace_id)
    if payload.evidence_document_id is not None:
        ev = (
            await db.execute(
                select(EvidenceDocument.id).where(
                    EvidenceDocument.id == payload.evidence_document_id,
                    EvidenceDocument.company_id == company.id,
                )
            )
        ).scalar_one_or_none()
        if ev is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Linked evidence document not found in this workspace",
            )

    cap = CompanyCapability(
        company_id=company.id,
        evidence_document_id=payload.evidence_document_id,
        name=payload.name,
        category=payload.category,
        description=payload.description,
        naics_codes=payload.naics_codes,
        past_performance_value_usd=payload.past_performance_value_usd,
    )
    db.add(cap)
    await db.flush()

    fact = await record_fact(
        db,
        workspace_id=workspace_id,
        fact_class=FactClassEnum.COMPANY_PROFILE_FACT,
        entity_type="capability",
        entity_id=str(cap.id),
        fact_key=f"capability:{cap.name}",
        fact_value={
            "name": cap.name,
            "category": cap.category,
            "naics_codes": cap.naics_codes,
            "past_performance_value_usd": (
                str(cap.past_performance_value_usd)
                if cap.past_performance_value_usd is not None
                else None
            ),
        },
        provenance_uri=f"api://workspaces/{workspace_id}/company/capabilities/{cap.id}",
        source_document_id=(
            str(cap.evidence_document_id) if cap.evidence_document_id else None
        ),
    )

    await sync_company_knowledge_graph(db, company)
    await record_audit_event(
        db,
        workspace_id=workspace_id,
        entity_type="capability",
        entity_id=str(cap.id),
        action="CAPABILITY_CREATE",
        named_rule="RULE_CAPABILITY_REGISTER",
        evidence_ids=[str(cap.id), str(fact.id)],
        provenance={"evidence_document_id": str(cap.evidence_document_id)},
        payload={"name": cap.name, "category": cap.category},
        actor_user_id=membership.user_id,
    )
    await db.commit()
    await db.refresh(cap)
    return cap


@router.get("/capabilities", response_model=list[CapabilityOut])
async def list_capabilities(
    workspace_id: uuid.UUID,
    _membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[CompanyCapability]:
    """List company capabilities and past performance records."""
    company = await _get_company_or_404(db, workspace_id)
    rows = (
        await db.execute(
            select(CompanyCapability)
            .where(CompanyCapability.company_id == company.id)
            .order_by(CompanyCapability.created_at.desc())
        )
    ).scalars().all()
    return list(rows)
