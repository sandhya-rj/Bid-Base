"""Enterprise 8-stage onboarding, Docling Evidence Vault, and full-CRUD company intelligence APIs."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_workspace_membership, require_roles
from app.core.encryption import encrypt_str
from app.db.session import get_db
from app.models.company import (
    CompanyCapability,
    CompanyCertification,
    CompanyProfile,
    EvidenceDocument,
)
from app.models.graph import KnowledgeEdge, KnowledgeNode
from app.models.onboarding import (
    CompanyAddress,
    CompanyClassification,
    CompanyFinancialRecord,
    CompanyLegalEntity,
    CompanyOffering,
    CompanyOwnershipRecord,
    CompanyPastPerformance,
    CompanyPersonnel,
    CompanySubcontractor,
    ComplianceRuleConfig,
    OnboardingSession,
)
from app.models.user import RoleEnum, WorkspaceMembership
from app.schemas.company import CapabilityOut, CertificationOut, EvidenceDocumentOut
from app.schemas.onboarding import (
    AddressCreate,
    AddressOut,
    AddressUpdate,
    ArchiveRequest,
    CapabilityUpdate,
    CertificationRenewRequest,
    CertificationUpdate,
    ClassificationCreate,
    ClassificationOut,
    ClassificationUpdate,
    ComplianceRuleCreate,
    ComplianceRuleOut,
    DocumentUpdateRequest,
    EnrichmentConfirmRequest,
    EnrichmentLookupRequest,
    FinancialRecordCreate,
    FinancialRecordOut,
    FinancialRecordUpdate,
    LegalEntityCreate,
    LegalEntityOut,
    LegalEntityUpdate,
    MemberRoleUpdate,
    OfferingCreate,
    OfferingOut,
    OfferingUpdate,
    OnboardingSessionOut,
    OnboardingSessionUpdate,
    OwnershipCreate,
    OwnershipOut,
    OwnershipUpdate,
    PastPerformanceCreate,
    PastPerformanceOut,
    PastPerformanceUpdate,
    PersonnelCreate,
    PersonnelOut,
    PersonnelUpdate,
    SubcontractorCreate,
    SubcontractorOut,
    SubcontractorUpdate,
)
from app.services.audit.trail import record_audit_event
from app.services.onboarding.enrichment import enrich_legal_entity
from app.services.onboarding.readiness_engine import compute_enterprise_readiness
from app.services.vault.docling_graph_extractor import extract_ontology_from_parsed_document
from app.services.vault.docling_service import (
    parse_vault_document,
    read_decrypted_evidence_bytes,
    simhash_similarity,
    store_encrypted_evidence_bytes,
)

router = APIRouter(
    prefix="/workspaces/{workspace_id}/onboarding",
    tags=["onboarding"],
)


def _hash_payload(data: Any) -> str:
    raw = json.dumps(data, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


async def _audit(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    entity_type: str,
    entity_id: str,
    action: str,
    named_rule: str,
    actor_user_id: uuid.UUID | None,
    payload: dict[str, Any] | None = None,
    evidence_ids: list[str] | None = None,
    provenance: dict[str, Any] | None = None,
) -> None:
    await record_audit_event(
        db,
        workspace_id=workspace_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        named_rule=named_rule,
        evidence_ids=evidence_ids or [],
        provenance=provenance or {"source": "onboarding_api", "entity_type": entity_type},
        actor_user_id=actor_user_id,
        payload=payload,
    )


async def _ensure_company(db: AsyncSession, workspace_id: uuid.UUID) -> CompanyProfile:
    company = (
        await db.execute(
            select(CompanyProfile).where(CompanyProfile.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()
    if company is None:
        company = CompanyProfile(
            workspace_id=workspace_id,
            legal_name="New Enterprise Workspace",
        )
        db.add(company)
        await db.flush()
    return company


async def _persist_extracted_bundle(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    doc: EvidenceDocument,
    bundle: Any,
) -> dict[str, int]:
    """Persist extracted ontology entities & edges with strict page/span provenance."""
    node_map: dict[tuple[str, str], KnowledgeNode] = {}
    nodes_written = 0
    edges_written = 0

    for ent in bundle.entities:
        existing = (
            await db.execute(
                select(KnowledgeNode).where(
                    KnowledgeNode.workspace_id == workspace_id,
                    KnowledgeNode.graph_scope == "company",
                    KnowledgeNode.node_type == ent.node_type,
                    KnowledgeNode.external_key == ent.external_key,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            node = KnowledgeNode(
                workspace_id=workspace_id,
                graph_scope="company",
                node_type=ent.node_type,
                external_key=ent.external_key,
                label=ent.label[:255],
                properties_json=dict(ent.properties),
                aliases_json=[ent.label[:255]],
                original_mentions_json=[ent.text_span[:300]],
                document_id=doc.id,
                document_version=doc.version_number,
                page_number=ent.page_number,
                text_span=ent.text_span,
                bbox_json=ent.bbox,
                source_type="vault_document",
                confidence=ent.confidence,
                verification_status="AUTO_VERIFIED",
            )
            db.add(node)
            await db.flush()
            node.canonical_id = node.id
            nodes_written += 1
        else:
            node = existing
            if ent.label not in node.aliases_json:
                node.aliases_json = [*node.aliases_json, ent.label[:255]]
            if ent.text_span[:300] not in node.original_mentions_json:
                node.original_mentions_json = [*node.original_mentions_json, ent.text_span[:300]]
            if not node.document_id:
                node.document_id = doc.id
                node.document_version = doc.version_number
                node.page_number = ent.page_number
                node.text_span = ent.text_span
            node.properties_json = {**node.properties_json, **ent.properties}
        node_map[(ent.node_type, ent.external_key)] = node

    for edge in bundle.edges:
        src = node_map.get((edge.source_type_name, edge.source_key))
        tgt = node_map.get((edge.target_type_name, edge.target_key))
        if src is None or tgt is None:
            continue
        existing_edge = (
            await db.execute(
                select(KnowledgeEdge).where(
                    KnowledgeEdge.workspace_id == workspace_id,
                    KnowledgeEdge.source_node_id == src.id,
                    KnowledgeEdge.target_node_id == tgt.id,
                    KnowledgeEdge.edge_type == edge.edge_type,
                    KnowledgeEdge.valid_to.is_(None),
                )
            )
        ).scalar_one_or_none()
        if existing_edge is None:
            db.add(
                KnowledgeEdge(
                    workspace_id=workspace_id,
                    source_node_id=src.id,
                    target_node_id=tgt.id,
                    edge_type=edge.edge_type,
                    weight=edge.confidence,
                    document_id=doc.id,
                    document_version=doc.version_number,
                    page_number=edge.page_number,
                    text_span=edge.text_span,
                    source_type="vault_document",
                    confidence=edge.confidence,
                    verification_status="AUTO_VERIFIED",
                )
            )
            edges_written += 1

    await db.flush()
    return {"nodes_written": nodes_written, "edges_written": edges_written}


# --- Stage Session & Enrichment ---


@router.get("/session", response_model=OnboardingSessionOut)
async def get_onboarding_session(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> OnboardingSession:
    session = (
        await db.execute(
            select(OnboardingSession).where(OnboardingSession.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()
    if session is None:
        session = OnboardingSession(workspace_id=workspace_id, current_stage=1, completed_stages_json=[])
        db.add(session)
        await db.commit()
        await db.refresh(session)
    return session


@router.put("/session", response_model=OnboardingSessionOut)
async def update_onboarding_session(
    workspace_id: uuid.UUID,
    payload: OnboardingSessionUpdate,
    membership: WorkspaceMembership = Depends(
        require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)
    ),
    db: AsyncSession = Depends(get_db),
) -> OnboardingSession:
    session = (
        await db.execute(
            select(OnboardingSession).where(OnboardingSession.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()
    if session is None:
        session = OnboardingSession(workspace_id=workspace_id)
        db.add(session)
    session.current_stage = payload.current_stage
    session.completed_stages_json = sorted(set(payload.completed_stages))
    session.status = payload.status
    if payload.status == "completed" and session.launched_at is None:
        session.launched_at = datetime.now(timezone.utc)
    await db.flush()
    await _audit(
        db,
        workspace_id=workspace_id,
        entity_type="onboarding_session",
        entity_id=str(session.id),
        action="update",
        named_rule="ONBOARDING_STAGE_PROGRESS",
        actor_user_id=membership.user_id,
        payload=payload.model_dump(),
    )
    await db.commit()
    await db.refresh(session)
    return session


@router.post("/enrichment/lookup")
async def lookup_entity_enrichment(
    workspace_id: uuid.UUID,
    payload: EnrichmentLookupRequest,
    membership: WorkspaceMembership = Depends(
        require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    result = await enrich_legal_entity(
        legal_name=payload.legal_name,
        uei=payload.uei,
        cage_code=payload.cage_code,
        naics_codes=payload.naics_codes,
    )
    session = (
        await db.execute(
            select(OnboardingSession).where(OnboardingSession.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()
    if session is None:
        session = OnboardingSession(workspace_id=workspace_id)
        db.add(session)
    session.enrichment_pending_json = result
    await db.commit()
    return result


@router.post("/enrichment/confirm")
async def confirm_entity_enrichment(
    workspace_id: uuid.UUID,
    payload: EnrichmentConfirmRequest,
    membership: WorkspaceMembership = Depends(
        require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)
    ),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    session = (
        await db.execute(
            select(OnboardingSession).where(OnboardingSession.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()
    if payload.action == "dismiss":
        if session:
            session.enrichment_pending_json = {}
            await db.commit()
        return {"status": "dismissed"}

    company = await _ensure_company(db, workspace_id)
    pending_fields = (session.enrichment_pending_json or {}).get("fields", {}) if session else {}
    source_label = (session.enrichment_pending_json or {}).get("source", "user_confirmed") if session else "user_confirmed"

    legal_name = payload.legal_name or pending_fields.get("legal_name") or company.legal_name
    uei = (payload.uei or pending_fields.get("uei") or company.uei)
    cage_code = (payload.cage_code or pending_fields.get("cage_code") or company.cage_code)
    sam_status = payload.sam_status or pending_fields.get("sam_status") or "active"
    sam_expiry = payload.sam_expiry_date
    if sam_expiry is None and pending_fields.get("sam_expiry_date"):
        try:
            sam_expiry = date.fromisoformat(str(pending_fields["sam_expiry_date"])[:10])
        except ValueError:
            sam_expiry = None

    company.legal_name = legal_name
    company.uei = uei.upper() if uei else None
    company.cage_code = cage_code.upper() if cage_code else None
    company.sam_registered = sam_status.lower() == "active"
    if sam_expiry:
        company.sam_expiry_date = sam_expiry

    primary_le = (
        await db.execute(
            select(CompanyLegalEntity).where(
                CompanyLegalEntity.workspace_id == workspace_id,
                CompanyLegalEntity.entity_role == "company",
                CompanyLegalEntity.archived_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if primary_le is None:
        primary_le = CompanyLegalEntity(
            workspace_id=workspace_id,
            company_id=company.id,
            entity_role="company",
            legal_name=legal_name,
        )
        db.add(primary_le)
    primary_le.legal_name = legal_name
    primary_le.uei = company.uei
    primary_le.cage_code = company.cage_code
    primary_le.sam_status = sam_status
    primary_le.sam_expiry_date = sam_expiry
    primary_le.incorporation_state = payload.incorporation_state or pending_fields.get("incorporation_state")
    primary_le.verification_status = "VERIFIED" if company.uei else "PARTIAL"
    primary_le.source_attribution = source_label

    if session:
        session.enrichment_confirmed_at = datetime.now(timezone.utc)
        session.enrichment_pending_json = {}

    await db.flush()
    await _audit(
        db,
        workspace_id=workspace_id,
        entity_type="company_legal_entity",
        entity_id=str(primary_le.id),
        action="enrichment_confirm",
        named_rule="EXTERNAL_ENRICHMENT_HITL_CONFIRM",
        actor_user_id=membership.user_id,
        payload={"source": source_label, "uei": company.uei, "cage_code": company.cage_code},
    )
    await db.commit()
    return {"status": "confirmed", "legal_entity_id": str(primary_le.id), "verification_status": primary_le.verification_status}


@router.get("/readiness")
async def get_enterprise_readiness(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await compute_enterprise_readiness(db, workspace_id)


# --- Legal Entities CRUD ---


@router.get("/legal-entities", response_model=list[LegalEntityOut])
async def list_legal_entities(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[CompanyLegalEntity]:
    rows = (
        await db.execute(
            select(CompanyLegalEntity).where(
                CompanyLegalEntity.workspace_id == workspace_id,
                CompanyLegalEntity.archived_at.is_(None),
            )
        )
    ).scalars().all()
    return list(rows)


@router.post("/legal-entities", response_model=LegalEntityOut, status_code=status.HTTP_201_CREATED)
async def create_legal_entity(
    workspace_id: uuid.UUID,
    payload: LegalEntityCreate,
    membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> CompanyLegalEntity:
    company = await _ensure_company(db, workspace_id)
    ent = CompanyLegalEntity(
        workspace_id=workspace_id,
        company_id=company.id,
        entity_role=payload.entity_role,
        legal_name=payload.legal_name,
        dba_names_json=payload.dba_names,
        uei=payload.uei.upper() if payload.uei else None,
        cage_code=payload.cage_code.upper() if payload.cage_code else None,
        ein_encrypted=encrypt_str(payload.ein) if payload.ein else None,
        incorporation_state=payload.incorporation_state,
        incorporation_country=payload.incorporation_country,
        sam_status=payload.sam_status,
        sam_expiry_date=payload.sam_expiry_date,
        parent_entity_id=payload.parent_entity_id,
        verification_status=payload.verification_status,
        source_attribution=payload.source_attribution,
    )
    db.add(ent)
    await db.flush()
    await _audit(
        db,
        workspace_id=workspace_id,
        entity_type="company_legal_entity",
        entity_id=str(ent.id),
        action="create",
        named_rule="LEGAL_ENTITY_CRUD",
        actor_user_id=membership.user_id,
        payload={"after_hash": _hash_payload(payload.model_dump(exclude={"ein"}))},
    )
    await db.commit()
    await db.refresh(ent)
    return ent


@router.patch("/legal-entities/{entity_id}", response_model=LegalEntityOut)
async def update_legal_entity(
    workspace_id: uuid.UUID,
    entity_id: uuid.UUID,
    payload: LegalEntityUpdate,
    membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> CompanyLegalEntity:
    ent = (
        await db.execute(
            select(CompanyLegalEntity).where(
                CompanyLegalEntity.id == entity_id,
                CompanyLegalEntity.workspace_id == workspace_id,
                CompanyLegalEntity.archived_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if ent is None:
        raise HTTPException(status_code=404, detail="Legal entity not found")
    before = {"legal_name": ent.legal_name, "uei": ent.uei, "cage_code": ent.cage_code, "entity_role": ent.entity_role}
    updates = payload.model_dump(exclude_unset=True)
    if "dba_names" in updates:
        ent.dba_names_json = updates.pop("dba_names")
    for k, v in updates.items():
        if k in ("uei", "cage_code") and isinstance(v, str):
            v = v.upper()
        setattr(ent, k, v)
    await db.flush()
    await _audit(
        db,
        workspace_id=workspace_id,
        entity_type="company_legal_entity",
        entity_id=str(ent.id),
        action="update",
        named_rule="LEGAL_ENTITY_CRUD",
        actor_user_id=membership.user_id,
        payload={"before_hash": _hash_payload(before), "after_hash": _hash_payload(updates)},
    )
    await db.commit()
    await db.refresh(ent)
    return ent


@router.delete("/legal-entities/{entity_id}")
async def archive_legal_entity(
    workspace_id: uuid.UUID,
    entity_id: uuid.UUID,
    payload: ArchiveRequest,
    membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ent = (
        await db.execute(
            select(CompanyLegalEntity).where(
                CompanyLegalEntity.id == entity_id,
                CompanyLegalEntity.workspace_id == workspace_id,
                CompanyLegalEntity.archived_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if ent is None:
        raise HTTPException(status_code=404, detail="Legal entity not found")
    ent.archived_at = datetime.now(timezone.utc)
    ent.archive_reason = payload.archive_reason
    await _audit(
        db,
        workspace_id=workspace_id,
        entity_type="company_legal_entity",
        entity_id=str(ent.id),
        action="archive",
        named_rule="SOFT_DELETE_AUDIT",
        actor_user_id=membership.user_id,
        payload={"archive_reason": payload.archive_reason},
    )
    await db.commit()
    return {"status": "archived", "id": str(entity_id)}


# --- Addresses CRUD ---


@router.get("/addresses", response_model=list[AddressOut])
async def list_addresses(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[CompanyAddress]:
    return list((await db.execute(select(CompanyAddress).where(CompanyAddress.workspace_id == workspace_id, CompanyAddress.archived_at.is_(None)))).scalars().all())


@router.post("/addresses", response_model=AddressOut, status_code=status.HTTP_201_CREATED)
async def create_address(
    workspace_id: uuid.UUID,
    payload: AddressCreate,
    membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> CompanyAddress:
    company = await _ensure_company(db, workspace_id)
    row = CompanyAddress(workspace_id=workspace_id, company_id=company.id, **payload.model_dump())
    db.add(row)
    await db.flush()
    await _audit(db, workspace_id=workspace_id, entity_type="company_address", entity_id=str(row.id), action="create", named_rule="ADDRESS_CRUD", actor_user_id=membership.user_id, payload=payload.model_dump())
    await db.commit()
    await db.refresh(row)
    return row


@router.patch("/addresses/{row_id}", response_model=AddressOut)
async def update_address(
    workspace_id: uuid.UUID,
    row_id: uuid.UUID,
    payload: AddressUpdate,
    membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> CompanyAddress:
    row = (await db.execute(select(CompanyAddress).where(CompanyAddress.id == row_id, CompanyAddress.workspace_id == workspace_id, CompanyAddress.archived_at.is_(None)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Address not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(row, k, v)
    await _audit(db, workspace_id=workspace_id, entity_type="company_address", entity_id=str(row.id), action="update", named_rule="ADDRESS_CRUD", actor_user_id=membership.user_id, payload=payload.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(row)
    return row


@router.delete("/addresses/{row_id}")
async def archive_address(
    workspace_id: uuid.UUID,
    row_id: uuid.UUID,
    payload: ArchiveRequest,
    membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    row = (await db.execute(select(CompanyAddress).where(CompanyAddress.id == row_id, CompanyAddress.workspace_id == workspace_id, CompanyAddress.archived_at.is_(None)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Address not found")
    row.archived_at = datetime.now(timezone.utc)
    row.archive_reason = payload.archive_reason
    await _audit(db, workspace_id=workspace_id, entity_type="company_address", entity_id=str(row.id), action="archive", named_rule="SOFT_DELETE_AUDIT", actor_user_id=membership.user_id, payload={"archive_reason": payload.archive_reason})
    await db.commit()
    return {"status": "archived", "id": str(row_id)}


# --- Ownership CRUD ---


@router.get("/ownership", response_model=list[OwnershipOut])
async def list_ownership(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[CompanyOwnershipRecord]:
    return list((await db.execute(select(CompanyOwnershipRecord).where(CompanyOwnershipRecord.workspace_id == workspace_id, CompanyOwnershipRecord.archived_at.is_(None)))).scalars().all())


@router.post("/ownership", response_model=OwnershipOut, status_code=status.HTTP_201_CREATED)
async def create_ownership(
    workspace_id: uuid.UUID,
    payload: OwnershipCreate,
    membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> CompanyOwnershipRecord:
    company = await _ensure_company(db, workspace_id)
    row = CompanyOwnershipRecord(workspace_id=workspace_id, company_id=company.id, **payload.model_dump())
    db.add(row)
    await db.flush()
    await _audit(db, workspace_id=workspace_id, entity_type="company_ownership", entity_id=str(row.id), action="create", named_rule="OWNERSHIP_CRUD", actor_user_id=membership.user_id, payload={"owner_name": row.owner_name, "pct": str(row.ownership_pct)})
    await db.commit()
    await db.refresh(row)
    return row


@router.patch("/ownership/{row_id}", response_model=OwnershipOut)
async def update_ownership(
    workspace_id: uuid.UUID,
    row_id: uuid.UUID,
    payload: OwnershipUpdate,
    membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> CompanyOwnershipRecord:
    row = (await db.execute(select(CompanyOwnershipRecord).where(CompanyOwnershipRecord.id == row_id, CompanyOwnershipRecord.workspace_id == workspace_id, CompanyOwnershipRecord.archived_at.is_(None)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Ownership record not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(row, k, v)
    await _audit(db, workspace_id=workspace_id, entity_type="company_ownership", entity_id=str(row.id), action="update", named_rule="OWNERSHIP_CRUD", actor_user_id=membership.user_id, payload=payload.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(row)
    return row


@router.delete("/ownership/{row_id}")
async def archive_ownership(
    workspace_id: uuid.UUID,
    row_id: uuid.UUID,
    payload: ArchiveRequest,
    membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    row = (await db.execute(select(CompanyOwnershipRecord).where(CompanyOwnershipRecord.id == row_id, CompanyOwnershipRecord.workspace_id == workspace_id, CompanyOwnershipRecord.archived_at.is_(None)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Ownership record not found")
    row.archived_at = datetime.now(timezone.utc)
    row.archive_reason = payload.archive_reason
    await _audit(db, workspace_id=workspace_id, entity_type="company_ownership", entity_id=str(row.id), action="archive", named_rule="SOFT_DELETE_AUDIT", actor_user_id=membership.user_id, payload={"archive_reason": payload.archive_reason})
    await db.commit()
    return {"status": "archived", "id": str(row_id)}


# --- Classifications (NAICS / PSC / Set-Asides) CRUD ---


@router.get("/classifications", response_model=list[ClassificationOut])
async def list_classifications(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[CompanyClassification]:
    return list((await db.execute(select(CompanyClassification).where(CompanyClassification.workspace_id == workspace_id, CompanyClassification.archived_at.is_(None)))).scalars().all())


@router.post("/classifications", response_model=ClassificationOut, status_code=status.HTTP_201_CREATED)
async def create_classification(
    workspace_id: uuid.UUID,
    payload: ClassificationCreate,
    membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> CompanyClassification:
    company = await _ensure_company(db, workspace_id)
    row = CompanyClassification(workspace_id=workspace_id, company_id=company.id, **payload.model_dump())
    db.add(row)
    if payload.classification_type == "NAICS" and payload.code not in company.naics_codes:
        company.naics_codes = [*company.naics_codes, payload.code]
    elif payload.classification_type == "PSC" and payload.code not in company.psc_codes:
        company.psc_codes = [*company.psc_codes, payload.code]
    elif payload.classification_type == "SET_ASIDE" and payload.code not in company.set_aside_eligibilities:
        company.set_aside_eligibilities = [*company.set_aside_eligibilities, payload.code]
    await db.flush()
    await _audit(db, workspace_id=workspace_id, entity_type="company_classification", entity_id=str(row.id), action="create", named_rule="CLASSIFICATION_CRUD", actor_user_id=membership.user_id, payload={"type": row.classification_type, "code": row.code})
    await db.commit()
    await db.refresh(row)
    return row


@router.patch("/classifications/{row_id}", response_model=ClassificationOut)
async def update_classification(
    workspace_id: uuid.UUID,
    row_id: uuid.UUID,
    payload: ClassificationUpdate,
    membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> CompanyClassification:
    row = (await db.execute(select(CompanyClassification).where(CompanyClassification.id == row_id, CompanyClassification.workspace_id == workspace_id, CompanyClassification.archived_at.is_(None)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Classification not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(row, k, v)
    await _audit(db, workspace_id=workspace_id, entity_type="company_classification", entity_id=str(row.id), action="update", named_rule="CLASSIFICATION_CRUD", actor_user_id=membership.user_id, payload=payload.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(row)
    return row


@router.delete("/classifications/{row_id}")
async def archive_classification(
    workspace_id: uuid.UUID,
    row_id: uuid.UUID,
    payload: ArchiveRequest,
    membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    row = (await db.execute(select(CompanyClassification).where(CompanyClassification.id == row_id, CompanyClassification.workspace_id == workspace_id, CompanyClassification.archived_at.is_(None)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Classification not found")
    row.archived_at = datetime.now(timezone.utc)
    row.archive_reason = payload.archive_reason
    await _audit(db, workspace_id=workspace_id, entity_type="company_classification", entity_id=str(row.id), action="archive", named_rule="SOFT_DELETE_AUDIT", actor_user_id=membership.user_id, payload={"archive_reason": payload.archive_reason})
    await db.commit()
    return {"status": "archived", "id": str(row_id)}


# --- Financials CRUD ---


@router.get("/financials", response_model=list[FinancialRecordOut])
async def list_financials(
    workspace_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(get_workspace_membership),
    db: AsyncSession = Depends(get_db),
) -> list[CompanyFinancialRecord]:
    return list((await db.execute(select(CompanyFinancialRecord).where(CompanyFinancialRecord.workspace_id == workspace_id, CompanyFinancialRecord.archived_at.is_(None)))).scalars().all())


@router.post("/financials", response_model=FinancialRecordOut, status_code=status.HTTP_201_CREATED)
async def create_financial_record(
    workspace_id: uuid.UUID,
    payload: FinancialRecordCreate,
    membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> CompanyFinancialRecord:
    company = await _ensure_company(db, workspace_id)
    row = CompanyFinancialRecord(workspace_id=workspace_id, company_id=company.id, **payload.model_dump())
    db.add(row)
    if payload.annual_revenue_usd > Decimal("0"):
        company.annual_turnover_usd = payload.annual_revenue_usd
    if payload.employee_headcount > 0:
        company.employee_headcount = payload.employee_headcount
    await db.flush()
    await _audit(db, workspace_id=workspace_id, entity_type="company_financial_record", entity_id=str(row.id), action="create", named_rule="DECIMAL_FINANCIAL_CRUD", actor_user_id=membership.user_id, payload={"fiscal_year": row.fiscal_year, "annual_revenue_usd": str(row.annual_revenue_usd)})
    await db.commit()
    await db.refresh(row)
    return row


@router.patch("/financials/{row_id}", response_model=FinancialRecordOut)
async def update_financial_record(
    workspace_id: uuid.UUID,
    row_id: uuid.UUID,
    payload: FinancialRecordUpdate,
    membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> CompanyFinancialRecord:
    row = (await db.execute(select(CompanyFinancialRecord).where(CompanyFinancialRecord.id == row_id, CompanyFinancialRecord.workspace_id == workspace_id, CompanyFinancialRecord.archived_at.is_(None)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Financial record not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(row, k, v)
    await _audit(db, workspace_id=workspace_id, entity_type="company_financial_record", entity_id=str(row.id), action="update", named_rule="DECIMAL_FINANCIAL_CRUD", actor_user_id=membership.user_id, payload=payload.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(row)
    return row


@router.delete("/financials/{row_id}")
async def archive_financial_record(
    workspace_id: uuid.UUID,
    row_id: uuid.UUID,
    payload: ArchiveRequest,
    membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    row = (await db.execute(select(CompanyFinancialRecord).where(CompanyFinancialRecord.id == row_id, CompanyFinancialRecord.workspace_id == workspace_id, CompanyFinancialRecord.archived_at.is_(None)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Financial record not found")
    row.archived_at = datetime.now(timezone.utc)
    row.archive_reason = payload.archive_reason
    await _audit(db, workspace_id=workspace_id, entity_type="company_financial_record", entity_id=str(row.id), action="archive", named_rule="SOFT_DELETE_AUDIT", actor_user_id=membership.user_id, payload={"archive_reason": payload.archive_reason})
    await db.commit()
    return {"status": "archived", "id": str(row_id)}


# --- Offerings, Personnel, Past Performance, Subcontractors CRUD ---


@router.get("/offerings", response_model=list[OfferingOut])
async def list_offerings(workspace_id: uuid.UUID, membership: WorkspaceMembership = Depends(get_workspace_membership), db: AsyncSession = Depends(get_db)) -> list[CompanyOffering]:
    return list((await db.execute(select(CompanyOffering).where(CompanyOffering.workspace_id == workspace_id, CompanyOffering.archived_at.is_(None)))).scalars().all())


@router.post("/offerings", response_model=OfferingOut, status_code=status.HTTP_201_CREATED)
async def create_offering(workspace_id: uuid.UUID, payload: OfferingCreate, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> CompanyOffering:
    company = await _ensure_company(db, workspace_id)
    row = CompanyOffering(workspace_id=workspace_id, company_id=company.id, name=payload.name, offering_type=payload.offering_type, description=payload.description, naics_codes_json=payload.naics_codes, psc_codes_json=payload.psc_codes, evidence_document_id=payload.evidence_document_id)
    db.add(row)
    await db.flush()
    await _audit(db, workspace_id=workspace_id, entity_type="company_offering", entity_id=str(row.id), action="create", named_rule="OFFERING_CRUD", actor_user_id=membership.user_id, payload={"name": row.name})
    await db.commit()
    await db.refresh(row)
    return row


@router.patch("/offerings/{row_id}", response_model=OfferingOut)
async def update_offering(workspace_id: uuid.UUID, row_id: uuid.UUID, payload: OfferingUpdate, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> CompanyOffering:
    row = (await db.execute(select(CompanyOffering).where(CompanyOffering.id == row_id, CompanyOffering.workspace_id == workspace_id, CompanyOffering.archived_at.is_(None)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Offering not found")
    updates = payload.model_dump(exclude_unset=True)
    if "naics_codes" in updates:
        row.naics_codes_json = updates.pop("naics_codes")
    if "psc_codes" in updates:
        row.psc_codes_json = updates.pop("psc_codes")
    for k, v in updates.items():
        setattr(row, k, v)
    await _audit(db, workspace_id=workspace_id, entity_type="company_offering", entity_id=str(row.id), action="update", named_rule="OFFERING_CRUD", actor_user_id=membership.user_id, payload=payload.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(row)
    return row


@router.delete("/offerings/{row_id}")
async def archive_offering(workspace_id: uuid.UUID, row_id: uuid.UUID, payload: ArchiveRequest, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    row = (await db.execute(select(CompanyOffering).where(CompanyOffering.id == row_id, CompanyOffering.workspace_id == workspace_id, CompanyOffering.archived_at.is_(None)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Offering not found")
    row.archived_at = datetime.now(timezone.utc)
    row.archive_reason = payload.archive_reason
    await _audit(db, workspace_id=workspace_id, entity_type="company_offering", entity_id=str(row.id), action="archive", named_rule="SOFT_DELETE_AUDIT", actor_user_id=membership.user_id, payload={"archive_reason": payload.archive_reason})
    await db.commit()
    return {"status": "archived", "id": str(row_id)}


@router.get("/personnel", response_model=list[PersonnelOut])
async def list_personnel(workspace_id: uuid.UUID, membership: WorkspaceMembership = Depends(get_workspace_membership), db: AsyncSession = Depends(get_db)) -> list[CompanyPersonnel]:
    return list((await db.execute(select(CompanyPersonnel).where(CompanyPersonnel.workspace_id == workspace_id, CompanyPersonnel.archived_at.is_(None)))).scalars().all())


@router.post("/personnel", response_model=PersonnelOut, status_code=status.HTTP_201_CREATED)
async def create_personnel(workspace_id: uuid.UUID, payload: PersonnelCreate, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> CompanyPersonnel:
    company = await _ensure_company(db, workspace_id)
    row = CompanyPersonnel(workspace_id=workspace_id, company_id=company.id, full_name=payload.full_name, title=payload.title, role_category=payload.role_category, clearance_level=payload.clearance_level, years_experience=payload.years_experience, credentials_json=payload.credentials, email=payload.email)
    db.add(row)
    await db.flush()
    await _audit(db, workspace_id=workspace_id, entity_type="company_personnel", entity_id=str(row.id), action="create", named_rule="PERSONNEL_CRUD", actor_user_id=membership.user_id, payload={"full_name": row.full_name})
    await db.commit()
    await db.refresh(row)
    return row


@router.patch("/personnel/{row_id}", response_model=PersonnelOut)
async def update_personnel(workspace_id: uuid.UUID, row_id: uuid.UUID, payload: PersonnelUpdate, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> CompanyPersonnel:
    row = (await db.execute(select(CompanyPersonnel).where(CompanyPersonnel.id == row_id, CompanyPersonnel.workspace_id == workspace_id, CompanyPersonnel.archived_at.is_(None)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Personnel not found")
    updates = payload.model_dump(exclude_unset=True)
    if "credentials" in updates:
        row.credentials_json = updates.pop("credentials")
    for k, v in updates.items():
        setattr(row, k, v)
    await _audit(db, workspace_id=workspace_id, entity_type="company_personnel", entity_id=str(row.id), action="update", named_rule="PERSONNEL_CRUD", actor_user_id=membership.user_id, payload=payload.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(row)
    return row


@router.delete("/personnel/{row_id}")
async def archive_personnel(workspace_id: uuid.UUID, row_id: uuid.UUID, payload: ArchiveRequest, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    row = (await db.execute(select(CompanyPersonnel).where(CompanyPersonnel.id == row_id, CompanyPersonnel.workspace_id == workspace_id, CompanyPersonnel.archived_at.is_(None)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Personnel not found")
    row.archived_at = datetime.now(timezone.utc)
    row.archive_reason = payload.archive_reason
    await _audit(db, workspace_id=workspace_id, entity_type="company_personnel", entity_id=str(row.id), action="archive", named_rule="SOFT_DELETE_AUDIT", actor_user_id=membership.user_id, payload={"archive_reason": payload.archive_reason})
    await db.commit()
    return {"status": "archived", "id": str(row_id)}


@router.get("/past-performance", response_model=list[PastPerformanceOut])
async def list_past_performance(workspace_id: uuid.UUID, membership: WorkspaceMembership = Depends(get_workspace_membership), db: AsyncSession = Depends(get_db)) -> list[CompanyPastPerformance]:
    return list((await db.execute(select(CompanyPastPerformance).where(CompanyPastPerformance.workspace_id == workspace_id, CompanyPastPerformance.archived_at.is_(None)))).scalars().all())


@router.post("/past-performance", response_model=PastPerformanceOut, status_code=status.HTTP_201_CREATED)
async def create_past_performance(workspace_id: uuid.UUID, payload: PastPerformanceCreate, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> CompanyPastPerformance:
    company = await _ensure_company(db, workspace_id)
    row = CompanyPastPerformance(workspace_id=workspace_id, company_id=company.id, **payload.model_dump())
    db.add(row)
    await db.flush()
    await _audit(db, workspace_id=workspace_id, entity_type="company_past_performance", entity_id=str(row.id), action="create", named_rule="PAST_PERFORMANCE_CRUD", actor_user_id=membership.user_id, payload={"contract_number": row.contract_number, "value_usd": str(row.contract_value_usd)})
    await db.commit()
    await db.refresh(row)
    return row


@router.patch("/past-performance/{row_id}", response_model=PastPerformanceOut)
async def update_past_performance(workspace_id: uuid.UUID, row_id: uuid.UUID, payload: PastPerformanceUpdate, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> CompanyPastPerformance:
    row = (await db.execute(select(CompanyPastPerformance).where(CompanyPastPerformance.id == row_id, CompanyPastPerformance.workspace_id == workspace_id, CompanyPastPerformance.archived_at.is_(None)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Past performance record not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(row, k, v)
    await _audit(db, workspace_id=workspace_id, entity_type="company_past_performance", entity_id=str(row.id), action="update", named_rule="PAST_PERFORMANCE_CRUD", actor_user_id=membership.user_id, payload=payload.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(row)
    return row


@router.delete("/past-performance/{row_id}")
async def archive_past_performance(workspace_id: uuid.UUID, row_id: uuid.UUID, payload: ArchiveRequest, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    row = (await db.execute(select(CompanyPastPerformance).where(CompanyPastPerformance.id == row_id, CompanyPastPerformance.workspace_id == workspace_id, CompanyPastPerformance.archived_at.is_(None)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Past performance record not found")
    row.archived_at = datetime.now(timezone.utc)
    row.archive_reason = payload.archive_reason
    await _audit(db, workspace_id=workspace_id, entity_type="company_past_performance", entity_id=str(row.id), action="archive", named_rule="SOFT_DELETE_AUDIT", actor_user_id=membership.user_id, payload={"archive_reason": payload.archive_reason})
    await db.commit()
    return {"status": "archived", "id": str(row_id)}


@router.get("/subcontractors", response_model=list[SubcontractorOut])
async def list_subcontractors(workspace_id: uuid.UUID, membership: WorkspaceMembership = Depends(get_workspace_membership), db: AsyncSession = Depends(get_db)) -> list[CompanySubcontractor]:
    return list((await db.execute(select(CompanySubcontractor).where(CompanySubcontractor.workspace_id == workspace_id, CompanySubcontractor.archived_at.is_(None)))).scalars().all())


@router.post("/subcontractors", response_model=SubcontractorOut, status_code=status.HTTP_201_CREATED)
async def create_subcontractor(workspace_id: uuid.UUID, payload: SubcontractorCreate, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> CompanySubcontractor:
    company = await _ensure_company(db, workspace_id)
    row = CompanySubcontractor(workspace_id=workspace_id, company_id=company.id, **payload.model_dump())
    db.add(row)
    await db.flush()
    await _audit(db, workspace_id=workspace_id, entity_type="company_subcontractor", entity_id=str(row.id), action="create", named_rule="SUBCONTRACTOR_CRUD", actor_user_id=membership.user_id, payload={"legal_name": row.legal_name})
    await db.commit()
    await db.refresh(row)
    return row


@router.patch("/subcontractors/{row_id}", response_model=SubcontractorOut)
async def update_subcontractor(workspace_id: uuid.UUID, row_id: uuid.UUID, payload: SubcontractorUpdate, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> CompanySubcontractor:
    row = (await db.execute(select(CompanySubcontractor).where(CompanySubcontractor.id == row_id, CompanySubcontractor.workspace_id == workspace_id, CompanySubcontractor.archived_at.is_(None)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Subcontractor not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(row, k, v)
    await _audit(db, workspace_id=workspace_id, entity_type="company_subcontractor", entity_id=str(row.id), action="update", named_rule="SUBCONTRACTOR_CRUD", actor_user_id=membership.user_id, payload=payload.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(row)
    return row


@router.delete("/subcontractors/{row_id}")
async def archive_subcontractor(workspace_id: uuid.UUID, row_id: uuid.UUID, payload: ArchiveRequest, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    row = (await db.execute(select(CompanySubcontractor).where(CompanySubcontractor.id == row_id, CompanySubcontractor.workspace_id == workspace_id, CompanySubcontractor.archived_at.is_(None)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Subcontractor not found")
    row.archived_at = datetime.now(timezone.utc)
    row.archive_reason = payload.archive_reason
    await _audit(db, workspace_id=workspace_id, entity_type="company_subcontractor", entity_id=str(row.id), action="archive", named_rule="SOFT_DELETE_AUDIT", actor_user_id=membership.user_id, payload={"archive_reason": payload.archive_reason})
    await db.commit()
    return {"status": "archived", "id": str(row_id)}


# --- Certifications & Capabilities Edit / Renew / Archive ---


@router.patch("/certifications/{cert_id}", response_model=CertificationOut)
async def update_certification(workspace_id: uuid.UUID, cert_id: uuid.UUID, payload: CertificationUpdate, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> CompanyCertification:
    company = await _ensure_company(db, workspace_id)
    cert = (await db.execute(select(CompanyCertification).where(CompanyCertification.id == cert_id, CompanyCertification.company_id == company.id, CompanyCertification.archived_at.is_(None)))).scalar_one_or_none()
    if cert is None:
        raise HTTPException(status_code=404, detail="Certification not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(cert, k, v)
    await _audit(db, workspace_id=workspace_id, entity_type="company_certification", entity_id=str(cert.id), action="update", named_rule="CERTIFICATION_CRUD", actor_user_id=membership.user_id, payload=payload.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(cert)
    return cert


@router.post("/certifications/{cert_id}/renew", response_model=CertificationOut, status_code=status.HTTP_201_CREATED)
async def renew_certification(workspace_id: uuid.UUID, cert_id: uuid.UUID, payload: CertificationRenewRequest, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> CompanyCertification:
    company = await _ensure_company(db, workspace_id)
    prior = (await db.execute(select(CompanyCertification).where(CompanyCertification.id == cert_id, CompanyCertification.company_id == company.id))).scalar_one_or_none()
    if prior is None:
        raise HTTPException(status_code=404, detail="Certification not found")
    renewed = CompanyCertification(
        company_id=company.id,
        evidence_document_id=payload.evidence_document_id or prior.evidence_document_id,
        cert_name=prior.cert_name,
        cert_code=payload.cert_code or prior.cert_code,
        issuer=prior.issuer,
        issued_date=payload.issued_date or date.today(),
        expiry_date=payload.expiry_date,
        is_active=True,
        scope=prior.scope,
        verification_status="AUTO_VERIFIED" if (payload.evidence_document_id or prior.evidence_document_id) else "UNVERIFIED",
    )
    db.add(renewed)
    await db.flush()
    prior.is_active = False
    prior.superseded_by_id = renewed.id
    await _audit(db, workspace_id=workspace_id, entity_type="company_certification", entity_id=str(renewed.id), action="renew_supersede", named_rule="TEMPORAL_CERT_SUPERSESSION", actor_user_id=membership.user_id, payload={"prior_id": str(prior.id), "new_expiry": payload.expiry_date.isoformat()})
    await db.commit()
    await db.refresh(renewed)
    return renewed


@router.delete("/certifications/{cert_id}")
async def archive_certification(workspace_id: uuid.UUID, cert_id: uuid.UUID, payload: ArchiveRequest, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    company = await _ensure_company(db, workspace_id)
    cert = (await db.execute(select(CompanyCertification).where(CompanyCertification.id == cert_id, CompanyCertification.company_id == company.id, CompanyCertification.archived_at.is_(None)))).scalar_one_or_none()
    if cert is None:
        raise HTTPException(status_code=404, detail="Certification not found")
    cert.archived_at = datetime.now(timezone.utc)
    cert.is_active = False
    cert.archive_reason = payload.archive_reason
    await _audit(db, workspace_id=workspace_id, entity_type="company_certification", entity_id=str(cert.id), action="archive", named_rule="SOFT_DELETE_AUDIT", actor_user_id=membership.user_id, payload={"archive_reason": payload.archive_reason})
    await db.commit()
    return {"status": "archived", "id": str(cert_id)}


@router.patch("/capabilities/{cap_id}", response_model=CapabilityOut)
async def update_capability(workspace_id: uuid.UUID, cap_id: uuid.UUID, payload: CapabilityUpdate, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> CompanyCapability:
    company = await _ensure_company(db, workspace_id)
    cap = (await db.execute(select(CompanyCapability).where(CompanyCapability.id == cap_id, CompanyCapability.company_id == company.id, CompanyCapability.archived_at.is_(None)))).scalar_one_or_none()
    if cap is None:
        raise HTTPException(status_code=404, detail="Capability not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(cap, k, v)
    await _audit(db, workspace_id=workspace_id, entity_type="company_capability", entity_id=str(cap.id), action="update", named_rule="CAPABILITY_CRUD", actor_user_id=membership.user_id, payload=payload.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(cap)
    return cap


@router.delete("/capabilities/{cap_id}")
async def archive_capability(workspace_id: uuid.UUID, cap_id: uuid.UUID, payload: ArchiveRequest, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    company = await _ensure_company(db, workspace_id)
    cap = (await db.execute(select(CompanyCapability).where(CompanyCapability.id == cap_id, CompanyCapability.company_id == company.id, CompanyCapability.archived_at.is_(None)))).scalar_one_or_none()
    if cap is None:
        raise HTTPException(status_code=404, detail="Capability not found")
    cap.archived_at = datetime.now(timezone.utc)
    cap.archive_reason = payload.archive_reason
    await _audit(db, workspace_id=workspace_id, entity_type="company_capability", entity_id=str(cap.id), action="archive", named_rule="SOFT_DELETE_AUDIT", actor_user_id=membership.user_id, payload={"archive_reason": payload.archive_reason})
    await db.commit()
    return {"status": "archived", "id": str(cap_id)}


# --- Intelligent Evidence Vault Upload, Version, Re-extract, Edit, Archive ---


@router.post("/documents/ingest", status_code=status.HTTP_201_CREATED)
async def ingest_vault_document(
    workspace_id: uuid.UUID,
    file: UploadFile = File(...),
    title: str = Form(""),
    doc_type: str = Form(""),
    issued_date: date | None = Form(None),
    expiry_date: date | None = Form(None),
    supersedes_document_id: uuid.UUID | None = Form(None),
    membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER, RoleEnum.PROPOSAL_LEAD)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    company = await _ensure_company(db, workspace_id)
    raw_bytes = await file.read()
    filename = file.filename or "evidence.bin"
    content_type = file.content_type or "application/octet-stream"
    parsed = parse_vault_document(raw_bytes, filename, content_type)

    # Exact SHA-256 and near-duplicate SimHash detection
    existing_docs = (
        await db.execute(
            select(EvidenceDocument).where(
                EvidenceDocument.workspace_id == workspace_id,
                EvidenceDocument.is_current.is_(True),
                EvidenceDocument.archived_at.is_(None),
            )
        )
    ).scalars().all()
    exact_duplicate_id = None
    near_duplicate_ids: list[str] = []
    for d in existing_docs:
        if supersedes_document_id and d.id == supersedes_document_id:
            continue
        if d.sha256_hash == parsed.sha256_hash:
            exact_duplicate_id = str(d.id)
        else:
            prev_sim = (d.metadata_json or {}).get("simhash", "")
            if prev_sim and simhash_similarity(parsed.simhash, prev_sim) >= 0.88:
                near_duplicate_ids.append(str(d.id))

    version_num = 1
    prior_doc: EvidenceDocument | None = None
    if supersedes_document_id:
        prior_doc = (
            await db.execute(
                select(EvidenceDocument).where(
                    EvidenceDocument.id == supersedes_document_id,
                    EvidenceDocument.workspace_id == workspace_id,
                )
            )
        ).scalar_one_or_none()
        if prior_doc is None:
            raise HTTPException(status_code=404, detail="Prior document to supersede not found")
        version_num = prior_doc.version_number + 1

    storage_path, sha256_hash = store_encrypted_evidence_bytes(workspace_id, filename, raw_bytes)
    resolved_title = title.strip() or filename
    resolved_type = doc_type.strip() or parsed.document_class

    doc = EvidenceDocument(
        company_id=company.id,
        workspace_id=workspace_id,
        doc_type=resolved_type,
        title=resolved_title,
        filename=filename,
        content_type=content_type,
        storage_path=storage_path,
        sha256_hash=sha256_hash,
        extracted_text=parsed.full_text,
        issued_date=issued_date,
        expiry_date=expiry_date,
        verification_status="verified",
        metadata_json={
            "simhash": parsed.simhash,
            "exact_duplicate_of": exact_duplicate_id,
            "near_duplicates": near_duplicate_ids,
        },
        version_number=version_num,
        is_current=True,
        is_encrypted=True,
        page_count=parsed.page_count,
        ocr_applied=parsed.ocr_applied,
        docling_artifact_json=parsed.to_artifact_dict(),
        extracted_tables_json=parsed.tables_as_dicts(),
        extraction_status="completed",
    )
    db.add(doc)
    await db.flush()

    if prior_doc is not None:
        prior_doc.is_current = False
        prior_doc.superseded_by_id = doc.id

    bundle = extract_ontology_from_parsed_document(
        document_id=doc.id,
        document_version=doc.version_number,
        document_title=doc.title,
        sha256_hash=sha256_hash,
        parsed=parsed,
    )
    kg_counts = await _persist_extracted_bundle(db, workspace_id, doc, bundle)

    if prior_doc is not None:
        # Record SUPERSEDES edge between EvidenceDocument nodes
        new_node = (await db.execute(select(KnowledgeNode).where(KnowledgeNode.workspace_id == workspace_id, KnowledgeNode.node_type == "EvidenceDocument", KnowledgeNode.external_key == str(doc.id)))).scalar_one_or_none()
        old_node = (await db.execute(select(KnowledgeNode).where(KnowledgeNode.workspace_id == workspace_id, KnowledgeNode.node_type == "EvidenceDocument", KnowledgeNode.external_key == str(prior_doc.id)))).scalar_one_or_none()
        if new_node and old_node:
            old_node.valid_to = datetime.now(timezone.utc)
            old_node.superseded_by_id = new_node.id
            db.add(
                KnowledgeEdge(
                    workspace_id=workspace_id,
                    source_node_id=new_node.id,
                    target_node_id=old_node.id,
                    edge_type="SUPERSEDES",
                    document_id=doc.id,
                    document_version=doc.version_number,
                    page_number=1,
                    text_span=f"{doc.title} v{doc.version_number} supersedes v{prior_doc.version_number}",
                    source_type="vault_document",
                    confidence=Decimal("1.0000"),
                    verification_status="AUTO_VERIFIED",
                )
            )

    await _audit(
        db,
        workspace_id=workspace_id,
        entity_type="evidence_document",
        entity_id=str(doc.id),
        action="supersede_upload" if prior_doc else "ingest_upload",
        named_rule="DOCLING_VAULT_INGEST",
        evidence_ids=[str(doc.id)],
        actor_user_id=membership.user_id,
        payload={"sha256_hash": sha256_hash, "version": version_num, "entities_extracted": len(bundle.entities)},
    )
    await db.commit()
    await db.refresh(doc)

    return {
        "document": EvidenceDocumentOut.model_validate(doc).model_dump(mode="json"),
        "version_number": doc.version_number,
        "page_count": doc.page_count,
        "ocr_applied": doc.ocr_applied,
        "exact_duplicate_of": exact_duplicate_id,
        "near_duplicates": near_duplicate_ids,
        "extracted_entities": [
            {
                "node_type": e.node_type,
                "external_key": e.external_key,
                "label": e.label,
                "page_number": e.page_number,
                "text_span": e.text_span,
                "confidence": str(e.confidence),
            }
            for e in bundle.entities
        ],
        "kg_persisted": kg_counts,
    }


@router.patch("/documents/{doc_id}", response_model=EvidenceDocumentOut)
async def update_vault_document(workspace_id: uuid.UUID, doc_id: uuid.UUID, payload: DocumentUpdateRequest, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> EvidenceDocument:
    doc = (await db.execute(select(EvidenceDocument).where(EvidenceDocument.id == doc_id, EvidenceDocument.workspace_id == workspace_id, EvidenceDocument.archived_at.is_(None)))).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(doc, k, v)
    await _audit(db, workspace_id=workspace_id, entity_type="evidence_document", entity_id=str(doc.id), action="update", named_rule="VAULT_DOCUMENT_CRUD", evidence_ids=[str(doc.id)], actor_user_id=membership.user_id, payload=payload.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(doc)
    return doc


@router.post("/documents/{doc_id}/reextract")
async def reextract_vault_document(workspace_id: uuid.UUID, doc_id: uuid.UUID, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    doc = (await db.execute(select(EvidenceDocument).where(EvidenceDocument.id == doc_id, EvidenceDocument.workspace_id == workspace_id, EvidenceDocument.archived_at.is_(None)))).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    raw_bytes = read_decrypted_evidence_bytes(workspace_id, doc.storage_path)
    parsed = parse_vault_document(raw_bytes, doc.filename, doc.content_type)
    doc.extracted_text = parsed.full_text
    doc.page_count = parsed.page_count
    doc.ocr_applied = parsed.ocr_applied
    doc.docling_artifact_json = parsed.to_artifact_dict()
    doc.extracted_tables_json = parsed.tables_as_dicts()
    bundle = extract_ontology_from_parsed_document(document_id=doc.id, document_version=doc.version_number, document_title=doc.title, sha256_hash=doc.sha256_hash, parsed=parsed)
    kg_counts = await _persist_extracted_bundle(db, workspace_id, doc, bundle)
    await _audit(db, workspace_id=workspace_id, entity_type="evidence_document", entity_id=str(doc.id), action="reextract", named_rule="DOCLING_VAULT_REEXTRACT", evidence_ids=[str(doc.id)], actor_user_id=membership.user_id, payload=kg_counts)
    await db.commit()
    return {"status": "reextracted", "entities_count": len(bundle.entities), "kg_persisted": kg_counts}


@router.get("/documents/{doc_id}/versions", response_model=list[EvidenceDocumentOut])
async def list_document_versions(workspace_id: uuid.UUID, doc_id: uuid.UUID, membership: WorkspaceMembership = Depends(get_workspace_membership), db: AsyncSession = Depends(get_db)) -> list[EvidenceDocument]:
    target = (await db.execute(select(EvidenceDocument).where(EvidenceDocument.id == doc_id, EvidenceDocument.workspace_id == workspace_id))).scalar_one_or_none()
    if target is None:
        raise HTTPException(status_code=404, detail="Document not found")
    all_docs = (await db.execute(select(EvidenceDocument).where(EvidenceDocument.workspace_id == workspace_id, EvidenceDocument.title == target.title))).scalars().all()
    return sorted(all_docs, key=lambda d: d.version_number, reverse=True)


@router.delete("/documents/{doc_id}")
async def archive_vault_document(workspace_id: uuid.UUID, doc_id: uuid.UUID, payload: ArchiveRequest, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN, RoleEnum.CAPTURE_MANAGER)), db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    doc = (await db.execute(select(EvidenceDocument).where(EvidenceDocument.id == doc_id, EvidenceDocument.workspace_id == workspace_id, EvidenceDocument.archived_at.is_(None)))).scalar_one_or_none()
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found")
    doc.archived_at = datetime.now(timezone.utc)
    doc.is_current = False
    doc.archive_reason = payload.archive_reason
    await _audit(db, workspace_id=workspace_id, entity_type="evidence_document", entity_id=str(doc.id), action="archive", named_rule="SOFT_DELETE_AUDIT", evidence_ids=[str(doc.id)], actor_user_id=membership.user_id, payload={"archive_reason": payload.archive_reason})
    await db.commit()
    return {"status": "archived", "id": str(doc_id)}


# --- Compliance Rules & RBAC Team Member Management ---


@router.get("/compliance-rules", response_model=list[ComplianceRuleOut])
async def list_compliance_rules(workspace_id: uuid.UUID, membership: WorkspaceMembership = Depends(get_workspace_membership), db: AsyncSession = Depends(get_db)) -> list[ComplianceRuleConfig]:
    return list((await db.execute(select(ComplianceRuleConfig).where(ComplianceRuleConfig.workspace_id == workspace_id))).scalars().all())


@router.post("/compliance-rules", response_model=ComplianceRuleOut, status_code=status.HTTP_201_CREATED)
async def upsert_compliance_rule(workspace_id: uuid.UUID, payload: ComplianceRuleCreate, membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN)), db: AsyncSession = Depends(get_db)) -> ComplianceRuleConfig:
    row = (await db.execute(select(ComplianceRuleConfig).where(ComplianceRuleConfig.workspace_id == workspace_id, ComplianceRuleConfig.rule_code == payload.rule_code))).scalar_one_or_none()
    if row is None:
        row = ComplianceRuleConfig(workspace_id=workspace_id, **payload.model_dump())
        db.add(row)
    else:
        for k, v in payload.model_dump().items():
            setattr(row, k, v)
    await db.flush()
    await _audit(db, workspace_id=workspace_id, entity_type="compliance_rule_config", entity_id=str(row.id), action="upsert", named_rule="COMPLIANCE_RULE_CONFIG", actor_user_id=membership.user_id, payload=payload.model_dump())
    await db.commit()
    await db.refresh(row)
    return row


@router.patch("/members/{user_id}")
async def update_workspace_member(
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    payload: MemberRoleUpdate,
    membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    target = (await db.execute(select(WorkspaceMembership).where(WorkspaceMembership.workspace_id == workspace_id, WorkspaceMembership.user_id == user_id))).scalar_one_or_none()
    if target is None:
        raise HTTPException(status_code=404, detail="Workspace member not found")
    if payload.role is not None:
        target.role = payload.role
    if payload.is_active is not None:
        target.is_active = payload.is_active
        target.deactivated_at = None if payload.is_active else datetime.now(timezone.utc)
    await _audit(db, workspace_id=workspace_id, entity_type="workspace_membership", entity_id=str(target.id), action="update_member", named_rule="RBAC_MEMBER_MANAGEMENT", actor_user_id=membership.user_id, payload=payload.model_dump(exclude_unset=True))
    await db.commit()
    return {"user_id": str(user_id), "role": target.role, "is_active": target.is_active}


@router.delete("/members/{user_id}")
async def remove_workspace_member(
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    membership: WorkspaceMembership = Depends(require_roles(RoleEnum.ADMIN)),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    if user_id == membership.user_id:
        raise HTTPException(status_code=400, detail="Admin cannot remove themselves")
    target = (await db.execute(select(WorkspaceMembership).where(WorkspaceMembership.workspace_id == workspace_id, WorkspaceMembership.user_id == user_id))).scalar_one_or_none()
    if target is None:
        raise HTTPException(status_code=404, detail="Workspace member not found")
    target.is_active = False
    target.deactivated_at = datetime.now(timezone.utc)
    await _audit(db, workspace_id=workspace_id, entity_type="workspace_membership", entity_id=str(target.id), action="deactivate_member", named_rule="RBAC_MEMBER_MANAGEMENT", actor_user_id=membership.user_id, payload={"target_user_id": str(user_id)})
    await db.commit()
    return {"status": "deactivated", "user_id": str(user_id)}
