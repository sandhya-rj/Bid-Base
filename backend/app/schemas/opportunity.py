"""Pydantic schemas for SAM.gov monitoring, Source Health, and Opportunities."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SourceMonitorConfigUpsert(BaseModel):
    """SAM.gov monitoring filter and quota configuration."""

    mode: str = Field(default="auto", pattern="^(auto|api_v2|public_search|bulk_csv)$")
    naics_filters: list[str] = Field(default_factory=list)
    keyword_filters: list[str] = Field(default_factory=list)
    set_aside_filters: list[str] = Field(default_factory=list)
    posted_days_back: int = Field(default=30, ge=1, le=365)
    daily_quota_limit: int = Field(default=1000, ge=1, le=10000)
    max_records_per_sync: int = Field(default=25, ge=1, le=200)
    is_enabled: bool = True


class SourceMonitorConfigOut(BaseModel):
    """Serialized SAM.gov monitor configuration."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    source_name: str
    mode: str
    naics_filters: list[str]
    keyword_filters: list[str]
    set_aside_filters: list[str]
    posted_days_back: int
    daily_quota_limit: int
    max_records_per_sync: int
    is_enabled: bool
    last_sync_at: datetime | None
    last_sync_status: str
    last_error: str | None


class SyncTriggerRequest(BaseModel):
    """On-demand SAM.gov sync trigger payload."""

    mode: str | None = Field(
        default=None, pattern="^(auto|api_v2|public_search|bulk_csv)$"
    )
    max_records: int | None = Field(default=None, ge=1, le=200)
    fetch_attachments: bool = True


class IngestionRunOut(BaseModel):
    """Serialized ingestion run telemetry."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    source_name: str
    mode: str
    status: str
    started_at: datetime
    completed_at: datetime | None
    notices_seen: int
    notices_new: int
    notices_updated: int
    amendments_detected: int
    attachments_fetched: int
    requests_spent: int
    error_message: str | None
    cursor_json: dict[str, Any]


class SourceHealthOut(BaseModel):
    """Source Health Console status payload."""

    source_name: str
    status: str
    last_sync_timestamp: datetime | None
    mode: str
    is_enabled: bool
    daily_quota_limit: int
    requests_spent_today: int
    quota_remaining: int
    total_opportunities: int
    active_opportunities: int
    recent_runs: list[IngestionRunOut]


class OpportunityAttachmentOut(BaseModel):
    """Serialized opportunity attachment."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    resource_id: str | None
    filename: str
    source_url: str
    file_type: str | None
    page_count: int
    fetch_status: str
    extract_status: str
    extracted_text: str
    error_message: str | None
    created_at: datetime


class OpportunityVersionOut(BaseModel):
    """Serialized opportunity version / amendment diff."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    version_number: int
    content_sha256: str
    change_type: str
    diff_summary_json: dict[str, Any]
    created_at: datetime


class OpportunityOut(BaseModel):
    """Serialized opportunity summary."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    notice_id: str
    solicitation_number: str | None
    title: str
    notice_type: str | None
    agency_name: str | None
    naics_code: str | None
    psc_code: str | None
    set_aside_code: str | None
    set_aside_label: str | None
    posted_date: datetime | None
    response_deadline: datetime | None
    place_of_performance: str | None
    estimated_value_usd: Decimal | None
    is_vehicle_ceiling: bool
    active: bool
    status: str
    ui_link: str | None
    version_number: int
    source_id: str
    first_seen_at: datetime
    last_seen_at: datetime


class OpportunityDetailOut(OpportunityOut):
    """Full opportunity detail including description, versions, and attachments."""

    description_text: str
    versions: list[OpportunityVersionOut] = Field(default_factory=list)
    attachments: list[OpportunityAttachmentOut] = Field(default_factory=list)
