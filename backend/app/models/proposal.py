"""Stage 5-8 Solution Prep, Cited Proposal Studio, Approval Lock, and Post-Submission models."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import GUID, Base, TimestampMixin, UUIDMixin


class SolutionRequirement(Base, UUIDMixin, TimestampMixin):
    """Decomposed solicitation requirement mapped to company capability/evidence."""

    __tablename__ = "solution_requirements"

    pursuit_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("pursuits.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    req_code: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    mandatory: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    requirement_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_clause_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    mapping_strategy: Mapped[str] = mapped_column(
        String(32), default="existing_capability", nullable=False
    )
    mapped_capability_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), nullable=True
    )
    mapped_document_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    compliance_status: Mapped[str] = mapped_column(
        String(32), default="NEEDS_REVIEW", nullable=False
    )
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class SolutionPlan(Base, UUIDMixin, TimestampMixin):
    """Stage 5 WBS, staffing, and exact Decimal costing plan."""

    __tablename__ = "solution_plans"

    pursuit_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("pursuits.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    wbs_items_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    staffing_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    cost_input_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    cost_breakdown_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    total_cost_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), default=Decimal("0.00"), nullable=False
    )
    target_price_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), default=Decimal("0.00"), nullable=False
    )
    actual_margin_pct: Mapped[Decimal] = mapped_column(
        Numeric(6, 2), default=Decimal("0.00"), nullable=False
    )
    far_52_219_14_compliant: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )


class ProposalPackage(Base, UUIDMixin, TimestampMixin):
    """Stage 6-7 cited proposal package, compliance matrix, and SHA-256 approval lock."""

    __tablename__ = "proposal_packages"

    pursuit_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("pursuits.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)
    sections_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    compliance_matrix_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    evaluator_report_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    approval_checklist_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    lock_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    audit_record_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)


class SubmissionReceipt(Base, UUIDMixin, TimestampMixin):
    """Human-logged manual portal submission receipt (Bid Base never auto-submits)."""

    __tablename__ = "submission_receipts"

    pursuit_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("pursuits.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    portal_name: Mapped[str] = mapped_column(
        String(64), default="SAM.gov", nullable=False
    )
    confirmation_number: Mapped[str] = mapped_column(String(128), nullable=False)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    submitted_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), nullable=True
    )
    bundle_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class PostSubmissionEvent(Base, UUIDMixin, TimestampMixin):
    """Stage 8 post-submission tracking event (amendments, Q&A, award status)."""

    __tablename__ = "post_submission_events"

    pursuit_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("pursuits.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    details: Mapped[str] = mapped_column(Text, default="", nullable=False)
    event_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )


class ContractDeliverable(Base, UUIDMixin, TimestampMixin):
    """Stage 8 won-contract deliverable feeding back into Company Knowledge Graph."""

    __tablename__ = "contract_deliverables"

    pursuit_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("pursuits.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    milestone_code: Mapped[str] = mapped_column(String(64), nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="planned", nullable=False)
    deliverable_value_usd: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 2), nullable=True
    )
    fed_back_to_kg: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
