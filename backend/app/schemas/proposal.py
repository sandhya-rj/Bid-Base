"""Pydantic schemas for Stages 5-8: Solution Prep, Proposal Studio, Approval, and Post-Submission."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.services.costing.engine import CostModelInput


class SolutionRequirementUpdate(BaseModel):
    """Update mapping strategy or compliance status for a requirement."""

    mapping_strategy: str | None = Field(
        default=None, pattern="^(existing_capability|new_build|partner)$"
    )
    mapped_capability_id: uuid.UUID | None = None
    mapped_document_id: uuid.UUID | None = None
    compliance_status: str | None = Field(
        default=None, pattern="^(COMPLIANT|PARTIAL|GAP|NEEDS_REVIEW)$"
    )
    notes: str | None = None


class SolutionRequirementOut(BaseModel):
    """Serialized SolutionRequirement."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pursuit_id: uuid.UUID
    req_code: str
    category: str
    mandatory: bool
    requirement_text: str
    source_clause_ref: str
    mapping_strategy: str
    mapped_capability_id: uuid.UUID | None
    mapped_document_id: uuid.UUID | None
    compliance_status: str
    notes: str


class WbsItemIn(BaseModel):
    """WBS work package / milestone item."""

    wbs_code: str
    title: str
    milestone: str = ""
    owner: str = "Delivery Lead"
    estimated_hours: Decimal = Decimal("0.00")


class SolutionPlanUpsert(BaseModel):
    """Create or update Stage 5 WBS, staffing, and exact Decimal costing."""

    wbs_items: list[WbsItemIn] = Field(default_factory=list)
    staffing: list[dict[str, Any]] = Field(default_factory=list)
    cost_model: CostModelInput


class SolutionPlanOut(BaseModel):
    """Serialized Stage 5 SolutionPlan."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pursuit_id: uuid.UUID
    wbs_items_json: list[dict[str, Any]]
    staffing_json: list[dict[str, Any]]
    cost_input_json: dict[str, Any]
    cost_breakdown_json: dict[str, Any]
    total_cost_usd: Decimal
    target_price_usd: Decimal
    actual_margin_pct: Decimal
    far_52_219_14_compliant: bool
    updated_at: datetime


class ProposalSectionEdit(BaseModel):
    """Edit narrative content of a single proposal section."""

    content: str = Field(min_length=1)


class ApproveLockRequest(BaseModel):
    """Stage 7 Human Approval & Immutable Audit Lock payload."""

    checklist: dict[str, bool] = Field(default_factory=dict)
    approval_notes: str = Field(default="", max_length=2000)


class ProposalPackageOut(BaseModel):
    """Serialized ProposalPackage."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pursuit_id: uuid.UUID
    version_number: int
    status: str
    sections_json: dict[str, Any]
    compliance_matrix_json: list[dict[str, Any]]
    evaluator_report_json: dict[str, Any]
    approved_by_user_id: uuid.UUID | None
    approved_at: datetime | None
    approval_checklist_json: dict[str, Any]
    lock_sha256: str | None
    audit_record_id: uuid.UUID | None
    updated_at: datetime


class SubmissionReceiptCreate(BaseModel):
    """Manual portal submission receipt logged by human user."""

    portal_name: str = Field(default="SAM.gov", max_length=64)
    confirmation_number: str = Field(min_length=1, max_length=128)
    submitted_at: datetime | None = None
    notes: str = ""


class SubmissionReceiptOut(BaseModel):
    """Serialized manual submission receipt."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pursuit_id: uuid.UUID
    portal_name: str
    confirmation_number: str
    submitted_at: datetime
    bundle_sha256: str
    notes: str


class PostSubmissionEventCreate(BaseModel):
    """Log post-submission amendment, clarification, or award outcome."""

    event_type: str = Field(
        pattern="^(amendment_alert|clarification_qa|evaluation_update|award_won|award_lost|milestone_completed)$"
    )
    title: str = Field(min_length=1, max_length=255)
    details: str = ""
    event_date: datetime | None = None
    metadata_json: dict[str, Any] = Field(default_factory=dict)


class PostSubmissionEventOut(BaseModel):
    """Serialized post-submission event."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pursuit_id: uuid.UUID
    event_type: str
    title: str
    details: str
    event_date: datetime
    metadata_json: dict[str, Any]


class ContractDeliverableCreate(BaseModel):
    """Create a won-contract deliverable milestone."""

    title: str = Field(min_length=1, max_length=255)
    milestone_code: str = Field(min_length=1, max_length=64)
    due_date: date | None = None
    deliverable_value_usd: Decimal | None = Field(default=None, ge=Decimal("0.00"))


class ContractDeliverableUpdate(BaseModel):
    """Update deliverable milestone status."""

    status: str = Field(pattern="^(planned|in_progress|delivered|accepted)$")


class ContractDeliverableOut(BaseModel):
    """Serialized contract deliverable."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pursuit_id: uuid.UUID
    title: str
    milestone_code: str
    due_date: date | None
    status: str
    deliverable_value_usd: Decimal | None
    fed_back_to_kg: bool
