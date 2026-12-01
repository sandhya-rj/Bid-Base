"""SAM.gov Opportunity, Version, Attachment, Monitoring, and Quota ORM models."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import GUID, Base, EmbeddingVector, TimestampMixin, UUIDMixin


class Opportunity(Base, UUIDMixin, TimestampMixin):
    """Ingested procurement opportunity notice."""

    __tablename__ = "opportunities"
    __table_args__ = (
        UniqueConstraint("workspace_id", "notice_id", name="uq_workspace_notice_id"),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    notice_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    solicitation_number: Mapped[str | None] = mapped_column(
        String(128), index=True, nullable=True
    )
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    notice_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    agency_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    agency_code: Mapped[str | None] = mapped_column(String(128), nullable=True)
    naics_code: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    psc_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    set_aside_code: Mapped[str | None] = mapped_column(
        String(64), index=True, nullable=True
    )
    set_aside_label: Mapped[str | None] = mapped_column(String(255), nullable=True)
    posted_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    response_deadline: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True, nullable=True
    )
    place_of_performance: Mapped[str | None] = mapped_column(String(255), nullable=True)
    estimated_value_usd: Mapped[Decimal | None] = mapped_column(
        Numeric(18, 2), nullable=True
    )
    is_vehicle_ceiling: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    description_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    ui_link: Mapped[str | None] = mapped_column(String(512), nullable=True)
    content_sha256: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    source_id: Mapped[str] = mapped_column(
        String(64), default="sam_gov", nullable=False
    )
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    raw_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(
        EmbeddingVector(384), nullable=True
    )

    versions: Mapped[list["OpportunityVersion"]] = relationship(
        back_populates="opportunity",
        cascade="all, delete-orphan",
    )
    attachments: Mapped[list["OpportunityAttachment"]] = relationship(
        back_populates="opportunity",
        cascade="all, delete-orphan",
    )


class OpportunityVersion(Base, UUIDMixin, TimestampMixin):
    """Immutable version snapshot and diff summary for an opportunity."""

    __tablename__ = "opportunity_versions"

    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("opportunities.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    change_type: Mapped[str] = mapped_column(String(64), nullable=False)
    diff_summary_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    raw_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    opportunity: Mapped["Opportunity"] = relationship(back_populates="versions")


class OpportunityAttachment(Base, UUIDMixin, TimestampMixin):
    """Downloaded and text-extracted solicitation attachment."""

    __tablename__ = "opportunity_attachments"

    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("opportunities.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    resource_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    storage_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    sha256_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    file_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    extracted_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    fetch_status: Mapped[str] = mapped_column(
        String(32), default="pending", nullable=False
    )
    extract_status: Mapped[str] = mapped_column(
        String(32), default="pending", nullable=False
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    opportunity: Mapped["Opportunity"] = relationship(back_populates="attachments")


class SourceMonitorConfig(Base, UUIDMixin, TimestampMixin):
    """Per-workspace SAM.gov monitoring configuration and resume state."""

    __tablename__ = "source_monitor_configs"
    __table_args__ = (
        UniqueConstraint("workspace_id", "source_name", name="uq_workspace_source"),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_name: Mapped[str] = mapped_column(
        String(64), default="sam_gov", nullable=False
    )
    mode: Mapped[str] = mapped_column(String(32), default="auto", nullable=False)
    naics_filters: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    keyword_filters: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    set_aside_filters: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    posted_days_back: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    daily_quota_limit: Mapped[int] = mapped_column(
        Integer, default=1000, nullable=False
    )
    max_records_per_sync: Mapped[int] = mapped_column(
        Integer, default=25, nullable=False
    )
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_sync_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_sync_status: Mapped[str] = mapped_column(
        String(32), default="never_run", nullable=False
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    resume_cursor_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )


class IngestionRun(Base, UUIDMixin, TimestampMixin):
    """Telemetry record for each scheduled or on-demand ingestion run."""

    __tablename__ = "ingestion_runs"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_name: Mapped[str] = mapped_column(String(64), nullable=False)
    mode: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="running", nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notices_seen: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notices_new: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notices_updated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    amendments_detected: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    attachments_fetched: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    requests_spent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    cursor_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )


class ApiRequestLog(Base, UUIDMixin, TimestampMixin):
    """Per-request quota accounting log for external SAM.gov API calls."""

    __tablename__ = "api_request_logs"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_name: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    endpoint: Mapped[str] = mapped_column(String(255), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False
    )
