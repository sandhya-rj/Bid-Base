"""Enterprise 8-stage company onboarding and structured capability ORM models."""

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


class OnboardingSession(Base, UUIDMixin, TimestampMixin):
    """Stateful 8-stage enterprise onboarding progress and enrichment confirmation."""

    __tablename__ = "onboarding_sessions"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    current_stage: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    completed_stages_json: Mapped[list[int]] = mapped_column(
        JSON, default=list, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(32), default="in_progress", nullable=False
    )
    enrichment_pending_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    enrichment_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    launched_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class CompanyLegalEntity(Base, UUIDMixin, TimestampMixin):
    """Legal entity hierarchy: primary company, parent, subsidiary, JV, affiliate."""

    __tablename__ = "company_legal_entities"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("company_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    entity_role: Mapped[str] = mapped_column(
        String(32), default="company", index=True, nullable=False
    )
    legal_name: Mapped[str] = mapped_column(String(255), nullable=False)
    dba_names_json: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    uei: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    cage_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    ein_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    incorporation_state: Mapped[str | None] = mapped_column(String(64), nullable=True)
    incorporation_country: Mapped[str] = mapped_column(
        String(64), default="USA", nullable=False
    )
    sam_status: Mapped[str] = mapped_column(
        String(32), default="active", nullable=False
    )
    sam_expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    parent_entity_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(),
        ForeignKey("company_legal_entities.id", ondelete="SET NULL"),
        nullable=True,
    )
    verification_status: Mapped[str] = mapped_column(
        String(32), default="UNVERIFIED", nullable=False
    )
    source_attribution: Mapped[str] = mapped_column(
        String(128), default="user_input", nullable=False
    )
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    archive_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)


class CompanyAddress(Base, UUIDMixin, TimestampMixin):
    """Business addresses (headquarters, mailing, physical_delivery, branch)."""

    __tablename__ = "company_addresses"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("company_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    address_type: Mapped[str] = mapped_column(
        String(32), default="headquarters", nullable=False
    )
    line1: Mapped[str] = mapped_column(String(255), nullable=False)
    line2: Mapped[str | None] = mapped_column(String(255), nullable=True)
    city: Mapped[str] = mapped_column(String(128), nullable=False)
    state: Mapped[str] = mapped_column(String(64), nullable=False)
    postal_code: Mapped[str] = mapped_column(String(32), nullable=False)
    country: Mapped[str] = mapped_column(String(64), default="USA", nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    archive_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)


class CompanyOwnershipRecord(Base, UUIDMixin, TimestampMixin):
    """Beneficial owners, equity stakes, and corporate control flags."""

    __tablename__ = "company_ownership_records"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("company_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    owner_name: Mapped[str] = mapped_column(String(255), nullable=False)
    owner_type: Mapped[str] = mapped_column(
        String(32), default="individual", nullable=False
    )
    ownership_pct: Mapped[Decimal] = mapped_column(
        Numeric(6, 2), default=Decimal("0.00"), nullable=False
    )
    is_controlling: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    citizenship_or_jurisdiction: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    archive_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)


class CompanyClassification(Base, UUIDMixin, TimestampMixin):
    """NAICS, PSC, and socioeconomic set-aside classifications with validity dates."""

    __tablename__ = "company_classifications"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("company_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    classification_type: Mapped[str] = mapped_column(
        String(32), index=True, nullable=False
    )
    code: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    issuing_authority: Mapped[str | None] = mapped_column(String(128), nullable=True)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    archive_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)


class CompanyFinancialRecord(Base, UUIDMixin, TimestampMixin):
    """Multi-year exact Decimal financial and capacity metrics."""

    __tablename__ = "company_financial_records"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("company_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    fiscal_year: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    annual_revenue_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), default=Decimal("0.00"), nullable=False
    )
    net_worth_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), default=Decimal("0.00"), nullable=False
    )
    bonding_limit_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), default=Decimal("0.00"), nullable=False
    )
    credit_line_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), default=Decimal("0.00"), nullable=False
    )
    employee_headcount: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_audited: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    evidence_document_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(),
        ForeignKey("evidence_documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    provenance_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    provenance_span: Mapped[str | None] = mapped_column(Text, nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    archive_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)


class CompanyOffering(Base, UUIDMixin, TimestampMixin):
    """Commercial products, managed services, SaaS offerings, and labor categories."""

    __tablename__ = "company_offerings"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("company_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    offering_type: Mapped[str] = mapped_column(
        String(32), default="service", nullable=False
    )
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    naics_codes_json: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    psc_codes_json: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    evidence_document_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(),
        ForeignKey("evidence_documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    archive_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)


class CompanyPersonnel(Base, UUIDMixin, TimestampMixin):
    """Key personnel, executives, authorized signatories, and cleared engineers."""

    __tablename__ = "company_personnel"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("company_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    role_category: Mapped[str] = mapped_column(
        String(64), default="key_personnel", nullable=False
    )
    clearance_level: Mapped[str | None] = mapped_column(String(64), nullable=True)
    years_experience: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    credentials_json: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    archive_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)


class CompanyPastPerformance(Base, UUIDMixin, TimestampMixin):
    """Structured past performance projects and executed contracts."""

    __tablename__ = "company_past_performance"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("company_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    project_title: Mapped[str] = mapped_column(String(255), nullable=False)
    contract_number: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    agency_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="prime", nullable=False)
    contract_value_usd: Mapped[Decimal] = mapped_column(
        Numeric(18, 2), default=Decimal("0.00"), nullable=False
    )
    period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    cpars_rating: Mapped[str | None] = mapped_column(String(64), nullable=True)
    naics_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    scope_summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    poc_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    poc_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    evidence_document_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(),
        ForeignKey("evidence_documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    provenance_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    provenance_span: Mapped[str | None] = mapped_column(Text, nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    archive_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)


class CompanySubcontractor(Base, UUIDMixin, TimestampMixin):
    """Teaming partners and subcontractors with NDA/TA status."""

    __tablename__ = "company_subcontractors"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    company_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("company_profiles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    legal_name: Mapped[str] = mapped_column(String(255), nullable=False)
    uei: Mapped[str | None] = mapped_column(String(32), nullable=True)
    cage_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    capability_role: Mapped[str] = mapped_column(String(255), nullable=False)
    nda_signed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    ta_signed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    archive_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)


class ComplianceRuleConfig(Base, UUIDMixin, TimestampMixin):
    """Configurable workspace deterministic readiness and compliance policy rules."""

    __tablename__ = "compliance_rule_configs"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    rule_code: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    rule_name: Mapped[str] = mapped_column(String(255), nullable=False)
    category: Mapped[str] = mapped_column(
        String(64), default="readiness", nullable=False
    )
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(32), default="fail", nullable=False)
    config_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
