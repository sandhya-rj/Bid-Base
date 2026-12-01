"""Pydantic schemas for Stage 1 company onboarding, Evidence Vault, readiness, and graph."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class CompanyProfileUpsert(BaseModel):
    """Create or update supplier legal entity and procurement profile."""

    legal_name: str = Field(min_length=1, max_length=255)
    uei: str | None = Field(default=None, max_length=32)
    cage_code: str | None = Field(default=None, max_length=16)
    sam_registered: bool = False
    sam_expiry_date: date | None = None
    annual_turnover_usd: Decimal = Field(default=Decimal("0.00"), ge=Decimal("0.00"))
    naics_codes: list[str] = Field(default_factory=list)
    psc_codes: list[str] = Field(default_factory=list)
    set_aside_eligibilities: list[str] = Field(default_factory=list)
    services: list[str] = Field(default_factory=list)
    capabilities_summary: str = ""
    geographies: list[str] = Field(default_factory=list)
    exclusion_flags: list[str] = Field(default_factory=list)


class CompanyProfileOut(BaseModel):
    """Serialized supplier company profile."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    legal_name: str
    uei: str | None
    cage_code: str | None
    sam_registered: bool
    sam_expiry_date: date | None
    annual_turnover_usd: Decimal
    naics_codes: list[str]
    psc_codes: list[str]
    set_aside_eligibilities: list[str]
    services: list[str]
    capabilities_summary: str
    geographies: list[str]
    exclusion_flags: list[str]
    created_at: datetime
    updated_at: datetime


class EvidenceDocumentOut(BaseModel):
    """Serialized Evidence Vault document."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    workspace_id: uuid.UUID
    doc_type: str
    title: str
    filename: str
    content_type: str
    storage_path: str
    sha256_hash: str
    extracted_text: str
    issued_date: date | None
    expiry_date: date | None
    verification_status: str
    metadata_json: dict[str, Any]
    created_at: datetime


class CertificationCreate(BaseModel):
    """Create a supplier certification linked to optional evidence."""

    cert_name: str = Field(min_length=1, max_length=255)
    cert_code: str | None = Field(default=None, max_length=64)
    issuer: str | None = Field(default=None, max_length=255)
    issued_date: date | None = None
    expiry_date: date | None = None
    evidence_document_id: uuid.UUID | None = None


class CertificationOut(BaseModel):
    """Serialized supplier certification."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    evidence_document_id: uuid.UUID | None
    cert_name: str
    cert_code: str | None
    issuer: str | None
    issued_date: date | None
    expiry_date: date | None
    is_active: bool
    created_at: datetime


class CapabilityCreate(BaseModel):
    """Create a supplier capability or past performance entry."""

    name: str = Field(min_length=1, max_length=255)
    category: str = Field(default="capability", max_length=64)
    description: str = ""
    naics_codes: list[str] = Field(default_factory=list)
    past_performance_value_usd: Decimal | None = Field(default=None, ge=Decimal("0.00"))
    evidence_document_id: uuid.UUID | None = None


class CapabilityOut(BaseModel):
    """Serialized supplier capability."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    company_id: uuid.UUID
    evidence_document_id: uuid.UUID | None
    name: str
    category: str
    description: str
    naics_codes: list[str]
    past_performance_value_usd: Decimal | None
    created_at: datetime


class ReadinessFlagOut(BaseModel):
    """Deterministic readiness issue or warning."""

    code: str
    severity: str
    message: str
    entity_type: str
    entity_id: str


class CompanyReadinessOut(BaseModel):
    """Deterministic Stage 1 federal readiness assessment."""

    company_id: str
    readiness_score: int
    status: str
    flags: list[ReadinessFlagOut]
    document_count: int
    certification_count: int
    capability_count: int


class GraphNodeOut(BaseModel):
    """Serialized Knowledge Graph node."""

    id: str
    graph_scope: str
    node_type: str
    external_key: str
    label: str
    properties: dict[str, Any]


class GraphEdgeOut(BaseModel):
    """Serialized Knowledge Graph directed edge."""

    id: str
    source_node_id: str
    target_node_id: str
    edge_type: str
    weight: str
    properties: dict[str, Any]


class KnowledgeGraphOut(BaseModel):
    """Serialized Knowledge Graph response."""

    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeOut]
    node_count: int
    edge_count: int
    connected_components: int
