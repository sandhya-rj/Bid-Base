"""Phase 2 SAM.gov ingestion: opportunities, versions, attachments, monitoring, quota.

Revision ID: 0002_phase2_sam_ingestion
Revises: 0001_phase1_core_schema
Create Date: 2026-12-01 17:05:00.000000

"""
from typing import Sequence, Union

from alembic import op
import pgvector.sqlalchemy
import sqlalchemy as sa

from app.models.base import GUID

revision: str = "0002_phase2_sam_ingestion"
down_revision: Union[str, None] = "0001_phase1_core_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "opportunities",
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("notice_id", sa.String(length=128), nullable=False),
        sa.Column("solicitation_number", sa.String(length=128), nullable=True),
        sa.Column("title", sa.String(length=512), nullable=False),
        sa.Column("notice_type", sa.String(length=128), nullable=True),
        sa.Column("agency_name", sa.String(length=512), nullable=True),
        sa.Column("agency_code", sa.String(length=128), nullable=True),
        sa.Column("naics_code", sa.String(length=32), nullable=True),
        sa.Column("psc_code", sa.String(length=32), nullable=True),
        sa.Column("set_aside_code", sa.String(length=64), nullable=True),
        sa.Column("set_aside_label", sa.String(length=255), nullable=True),
        sa.Column("posted_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("response_deadline", sa.DateTime(timezone=True), nullable=True),
        sa.Column("place_of_performance", sa.String(length=255), nullable=True),
        sa.Column("estimated_value_usd", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("is_vehicle_ceiling", sa.Boolean(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("description_text", sa.Text(), nullable=False),
        sa.Column("ui_link", sa.String(length=512), nullable=True),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("source_id", sa.String(length=64), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("raw_json", sa.JSON(), nullable=False),
        sa.Column("embedding", pgvector.sqlalchemy.Vector(dim=384), nullable=True),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "notice_id", name="uq_workspace_notice_id"),
    )
    op.create_index(op.f("ix_opportunities_content_sha256"), "opportunities", ["content_sha256"], unique=False)
    op.create_index(op.f("ix_opportunities_naics_code"), "opportunities", ["naics_code"], unique=False)
    op.create_index(op.f("ix_opportunities_notice_id"), "opportunities", ["notice_id"], unique=False)
    op.create_index(op.f("ix_opportunities_response_deadline"), "opportunities", ["response_deadline"], unique=False)
    op.create_index(op.f("ix_opportunities_set_aside_code"), "opportunities", ["set_aside_code"], unique=False)
    op.create_index(op.f("ix_opportunities_solicitation_number"), "opportunities", ["solicitation_number"], unique=False)
    op.create_index(op.f("ix_opportunities_workspace_id"), "opportunities", ["workspace_id"], unique=False)

    op.create_table(
        "opportunity_versions",
        sa.Column("opportunity_id", GUID(), nullable=False),
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("change_type", sa.String(length=64), nullable=False),
        sa.Column("diff_summary_json", sa.JSON(), nullable=False),
        sa.Column("raw_json", sa.JSON(), nullable=False),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_opportunity_versions_opportunity_id"), "opportunity_versions", ["opportunity_id"], unique=False)
    op.create_index(op.f("ix_opportunity_versions_workspace_id"), "opportunity_versions", ["workspace_id"], unique=False)

    op.create_table(
        "opportunity_attachments",
        sa.Column("opportunity_id", GUID(), nullable=False),
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("resource_id", sa.String(length=128), nullable=True),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("source_url", sa.String(length=1024), nullable=False),
        sa.Column("storage_path", sa.String(length=512), nullable=True),
        sa.Column("sha256_hash", sa.String(length=64), nullable=True),
        sa.Column("file_type", sa.String(length=32), nullable=True),
        sa.Column("extracted_text", sa.Text(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("fetch_status", sa.String(length=32), nullable=False),
        sa.Column("extract_status", sa.String(length=32), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_opportunity_attachments_opportunity_id"), "opportunity_attachments", ["opportunity_id"], unique=False)
    op.create_index(op.f("ix_opportunity_attachments_workspace_id"), "opportunity_attachments", ["workspace_id"], unique=False)

    op.create_table(
        "source_monitor_configs",
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("source_name", sa.String(length=64), nullable=False),
        sa.Column("mode", sa.String(length=32), nullable=False),
        sa.Column("naics_filters", sa.JSON(), nullable=False),
        sa.Column("keyword_filters", sa.JSON(), nullable=False),
        sa.Column("set_aside_filters", sa.JSON(), nullable=False),
        sa.Column("posted_days_back", sa.Integer(), nullable=False),
        sa.Column("daily_quota_limit", sa.Integer(), nullable=False),
        sa.Column("max_records_per_sync", sa.Integer(), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), nullable=False),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_sync_status", sa.String(length=32), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("resume_cursor_json", sa.JSON(), nullable=False),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "source_name", name="uq_workspace_source"),
    )
    op.create_index(op.f("ix_source_monitor_configs_workspace_id"), "source_monitor_configs", ["workspace_id"], unique=False)

    op.create_table(
        "ingestion_runs",
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("source_name", sa.String(length=64), nullable=False),
        sa.Column("mode", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notices_seen", sa.Integer(), nullable=False),
        sa.Column("notices_new", sa.Integer(), nullable=False),
        sa.Column("notices_updated", sa.Integer(), nullable=False),
        sa.Column("amendments_detected", sa.Integer(), nullable=False),
        sa.Column("attachments_fetched", sa.Integer(), nullable=False),
        sa.Column("requests_spent", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("cursor_json", sa.JSON(), nullable=False),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_ingestion_runs_workspace_id"), "ingestion_runs", ["workspace_id"], unique=False)

    op.create_table(
        "api_request_logs",
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("source_name", sa.String(length=64), nullable=False),
        sa.Column("endpoint", sa.String(length=255), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_api_request_logs_requested_at"), "api_request_logs", ["requested_at"], unique=False)
    op.create_index(op.f("ix_api_request_logs_source_name"), "api_request_logs", ["source_name"], unique=False)
    op.create_index(op.f("ix_api_request_logs_workspace_id"), "api_request_logs", ["workspace_id"], unique=False)


def downgrade() -> None:
    op.drop_table("api_request_logs")
    op.drop_table("ingestion_runs")
    op.drop_table("source_monitor_configs")
    op.drop_table("opportunity_attachments")
    op.drop_table("opportunity_versions")
    op.drop_table("opportunities")
