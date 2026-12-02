"""Pydantic v2 schemas for 8-stage enterprise onboarding, enrichment, and full CRUD."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ArchiveRequest(BaseModel):
    archive_reason: str = Field(min_length=3, max_length=255)


class OnboardingSessionUpdate(BaseModel):
    current_stage: int = Field(ge=1, le=8)
    completed_stages: list[int] = Field(default_factory=list)
    status: Literal["in_progress", "completed"] = "in_progress"


class OnboardingSessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    current_stage: int
    completed_stages_json: list[int]
    status: str
    enrichment_pending_json: dict[str, Any]
    enrichment_confirmed_at: datetime | None
    launched_at: datetime | None


class EnrichmentLookupRequest(BaseModel):
    legal_name: str = Field(min_length=2, max_length=255)
    uei: str | None = None
    cage_code: str | None = None
    naics_codes: list[str] = Field(default_factory=list)


class EnrichmentConfirmRequest(BaseModel):
    action: Literal["accept", "edit", "dismiss"]
    legal_name: str | None = None
    uei: str | None = None
    cage_code: str | None = None
    sam_status: str | None = None
    sam_expiry_date: date | None = None
    incorporation_state: str | None = None


class LegalEntityCreate(BaseModel):
    entity_role: Literal["company", "parent_company", "subsidiary", "joint_venture", "affiliate"] = "company"
    legal_name: str = Field(min_length=2, max_length=255)
    dba_names: list[str] = Field(default_factory=list)
    uei: str | None = None
    cage_code: str | None = None
    ein: str | None = None
    incorporation_state: str | None = None
    incorporation_country: str = "USA"
    sam_status: str = "active"
    sam_expiry_date: date | None = None
    parent_entity_id: uuid.UUID | None = None
    verification_status: str = "UNVERIFIED"
    source_attribution: str = "user_input"


class LegalEntityUpdate(BaseModel):
    entity_role: Literal["company", "parent_company", "subsidiary", "joint_venture", "affiliate"] | None = None
    legal_name: str | None = None
    dba_names: list[str] | None = None
    uei: str | None = None
    cage_code: str | None = None
    incorporation_state: str | None = None
    incorporation_country: str | None = None
    sam_status: str | None = None
    sam_expiry_date: date | None = None
    parent_entity_id: uuid.UUID | None = None
    verification_status: str | None = None


class LegalEntityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    company_id: uuid.UUID
    entity_role: str
    legal_name: str
    dba_names_json: list[str]
    uei: str | None
    cage_code: str | None
    incorporation_state: str | None
    incorporation_country: str
    sam_status: str
    sam_expiry_date: date | None
    parent_entity_id: uuid.UUID | None
    verification_status: str
    source_attribution: str
    archived_at: datetime | None


class AddressCreate(BaseModel):
    address_type: Literal["headquarters", "mailing", "physical_delivery", "branch"] = "headquarters"
    line1: str = Field(min_length=2, max_length=255)
    line2: str | None = None
    city: str = Field(min_length=1, max_length=128)
    state: str = Field(min_length=1, max_length=64)
    postal_code: str = Field(min_length=2, max_length=32)
    country: str = "USA"
    is_primary: bool = False


class AddressUpdate(BaseModel):
    address_type: Literal["headquarters", "mailing", "physical_delivery", "branch"] | None = None
    line1: str | None = None
    line2: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    country: str | None = None
    is_primary: bool | None = None


class AddressOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    address_type: str
    line1: str
    line2: str | None
    city: str
    state: str
    postal_code: str
    country: str
    is_primary: bool
    archived_at: datetime | None


class OwnershipCreate(BaseModel):
    owner_name: str = Field(min_length=2, max_length=255)
    owner_type: Literal["individual", "corporate", "trust", "pe_fund"] = "individual"
    ownership_pct: Decimal = Field(ge=Decimal("0"), le=Decimal("100"))
    is_controlling: bool = False
    citizenship_or_jurisdiction: str | None = None


class OwnershipUpdate(BaseModel):
    owner_name: str | None = None
    owner_type: Literal["individual", "corporate", "trust", "pe_fund"] | None = None
    ownership_pct: Decimal | None = None
    is_controlling: bool | None = None
    citizenship_or_jurisdiction: str | None = None


class OwnershipOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    owner_name: str
    owner_type: str
    ownership_pct: Decimal
    is_controlling: bool
    citizenship_or_jurisdiction: str | None
    archived_at: datetime | None


class ClassificationCreate(BaseModel):
    classification_type: Literal["NAICS", "PSC", "SET_ASIDE"]
    code: str = Field(min_length=2, max_length=64)
    label: str = Field(min_length=2, max_length=255)
    is_primary: bool = False
    issuing_authority: str | None = None
    effective_date: date | None = None
    expiry_date: date | None = None


class ClassificationUpdate(BaseModel):
    label: str | None = None
    is_primary: bool | None = None
    issuing_authority: str | None = None
    effective_date: date | None = None
    expiry_date: date | None = None


class ClassificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    classification_type: str
    code: str
    label: str
    is_primary: bool
    issuing_authority: str | None
    effective_date: date | None
    expiry_date: date | None
    archived_at: datetime | None


class FinancialRecordCreate(BaseModel):
    fiscal_year: int = Field(ge=1990, le=2100)
    annual_revenue_usd: Decimal = Field(ge=Decimal("0"))
    net_worth_usd: Decimal = Decimal("0.00")
    bonding_limit_usd: Decimal = Decimal("0.00")
    credit_line_usd: Decimal = Decimal("0.00")
    employee_headcount: int = Field(default=0, ge=0)
    is_audited: bool = False
    evidence_document_id: uuid.UUID | None = None
    provenance_page: int | None = None
    provenance_span: str | None = None


class FinancialRecordUpdate(BaseModel):
    fiscal_year: int | None = None
    annual_revenue_usd: Decimal | None = None
    net_worth_usd: Decimal | None = None
    bonding_limit_usd: Decimal | None = None
    credit_line_usd: Decimal | None = None
    employee_headcount: int | None = None
    is_audited: bool | None = None
    evidence_document_id: uuid.UUID | None = None


class FinancialRecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    fiscal_year: int
    annual_revenue_usd: Decimal
    net_worth_usd: Decimal
    bonding_limit_usd: Decimal
    credit_line_usd: Decimal
    employee_headcount: int
    is_audited: bool
    evidence_document_id: uuid.UUID | None
    provenance_page: int | None
    provenance_span: str | None
    archived_at: datetime | None


class OfferingCreate(BaseModel):
    name: str = Field(min_length=2, max_length=255)
    offering_type: Literal["product", "service", "saas", "labor_category"] = "service"
    description: str = ""
    naics_codes: list[str] = Field(default_factory=list)
    psc_codes: list[str] = Field(default_factory=list)
    evidence_document_id: uuid.UUID | None = None


class OfferingUpdate(BaseModel):
    name: str | None = None
    offering_type: Literal["product", "service", "saas", "labor_category"] | None = None
    description: str | None = None
    naics_codes: list[str] | None = None
    psc_codes: list[str] | None = None
    evidence_document_id: uuid.UUID | None = None


class OfferingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    offering_type: str
    description: str
    naics_codes_json: list[str]
    psc_codes_json: list[str]
    evidence_document_id: uuid.UUID | None
    archived_at: datetime | None


class PersonnelCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=255)
    title: str = Field(min_length=2, max_length=255)
    role_category: str = "key_personnel"
    clearance_level: str | None = None
    years_experience: int = Field(default=0, ge=0)
    credentials: list[str] = Field(default_factory=list)
    email: str | None = None


class PersonnelUpdate(BaseModel):
    full_name: str | None = None
    title: str | None = None
    role_category: str | None = None
    clearance_level: str | None = None
    years_experience: int | None = None
    credentials: list[str] | None = None
    email: str | None = None


class PersonnelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    full_name: str
    title: str
    role_category: str
    clearance_level: str | None
    years_experience: int
    credentials_json: list[str]
    email: str | None
    archived_at: datetime | None


class PastPerformanceCreate(BaseModel):
    project_title: str = Field(min_length=2, max_length=255)
    contract_number: str = Field(min_length=2, max_length=128)
    agency_name: str = Field(min_length=2, max_length=255)
    role: Literal["prime", "subcontractor", "mentor_protege", "joint_venture"] = "prime"
    contract_value_usd: Decimal = Field(ge=Decimal("0"))
    period_start: date | None = None
    period_end: date | None = None
    cpars_rating: str | None = None
    naics_code: str | None = None
    scope_summary: str = ""
    poc_name: str | None = None
    poc_email: str | None = None
    evidence_document_id: uuid.UUID | None = None
    provenance_page: int | None = None
    provenance_span: str | None = None


class PastPerformanceUpdate(BaseModel):
    project_title: str | None = None
    contract_number: str | None = None
    agency_name: str | None = None
    role: Literal["prime", "subcontractor", "mentor_protege", "joint_venture"] | None = None
    contract_value_usd: Decimal | None = None
    period_start: date | None = None
    period_end: date | None = None
    cpars_rating: str | None = None
    naics_code: str | None = None
    scope_summary: str | None = None
    poc_name: str | None = None
    poc_email: str | None = None
    evidence_document_id: uuid.UUID | None = None


class PastPerformanceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    project_title: str
    contract_number: str
    agency_name: str
    role: str
    contract_value_usd: Decimal
    period_start: date | None
    period_end: date | None
    cpars_rating: str | None
    naics_code: str | None
    scope_summary: str
    poc_name: str | None
    poc_email: str | None
    evidence_document_id: uuid.UUID | None
    provenance_page: int | None
    provenance_span: str | None
    archived_at: datetime | None


class SubcontractorCreate(BaseModel):
    legal_name: str = Field(min_length=2, max_length=255)
    uei: str | None = None
    cage_code: str | None = None
    capability_role: str = Field(min_length=2, max_length=255)
    nda_signed: bool = False
    ta_signed: bool = False
    status: str = "active"


class SubcontractorUpdate(BaseModel):
    legal_name: str | None = None
    uei: str | None = None
    cage_code: str | None = None
    capability_role: str | None = None
    nda_signed: bool | None = None
    ta_signed: bool | None = None
    status: str | None = None


class SubcontractorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    legal_name: str
    uei: str | None
    cage_code: str | None
    capability_role: str
    nda_signed: bool
    ta_signed: bool
    status: str
    archived_at: datetime | None


class CertificationUpdate(BaseModel):
    cert_name: str | None = None
    cert_code: str | None = None
    issuer: str | None = None
    issued_date: date | None = None
    expiry_date: date | None = None
    is_active: bool | None = None
    scope: str | None = None
    evidence_document_id: uuid.UUID | None = None
    verification_status: str | None = None


class CertificationRenewRequest(BaseModel):
    cert_code: str | None = None
    issued_date: date | None = None
    expiry_date: date
    evidence_document_id: uuid.UUID | None = None


class CapabilityUpdate(BaseModel):
    name: str | None = None
    category: str | None = None
    description: str | None = None
    naics_codes: list[str] | None = None
    past_performance_value_usd: Decimal | None = None
    evidence_document_id: uuid.UUID | None = None


class DocumentUpdateRequest(BaseModel):
    title: str | None = None
    doc_type: str | None = None
    issued_date: date | None = None
    expiry_date: date | None = None
    verification_status: str | None = None


class ComplianceRuleCreate(BaseModel):
    rule_code: str = Field(min_length=2, max_length=64)
    rule_name: str = Field(min_length=2, max_length=255)
    category: str = "readiness"
    is_enabled: bool = True
    severity: Literal["fail", "warn"] = "fail"
    config_json: dict[str, Any] = Field(default_factory=dict)


class ComplianceRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    rule_code: str
    rule_name: str
    category: str
    is_enabled: bool
    severity: str
    config_json: dict[str, Any]


class MemberRoleUpdate(BaseModel):
    role: Literal["admin", "capture_manager", "proposal_lead", "approver"] | None = None
    is_active: bool | None = None
