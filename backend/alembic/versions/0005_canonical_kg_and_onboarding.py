"""Canonical 18-class KG, bi-temporal provenance, and 8-stage enterprise onboarding schema.

Revision ID: 0005_canonical_kg_and_onboarding
Revises: 0004_phase4_proposals
Create Date: 2026-12-02 11:45:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.models.base import GUID

revision: str = "0005_canonical_kg_and_onboarding"
down_revision: Union[str, None] = "0004_phase4_proposals"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    ]


def upgrade() -> None:
    # 1. Extend existing tables
    op.add_column("workspace_memberships", sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False))
    op.add_column("workspace_memberships", sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column("company_profiles", sa.Column("dba_names_json", sa.JSON(), server_default="[]", nullable=False))
    op.add_column("company_profiles", sa.Column("clearance_level", sa.String(length=64), nullable=True))
    op.add_column("company_profiles", sa.Column("delivery_capacity", sa.Integer(), server_default="1", nullable=False))
    op.add_column("company_profiles", sa.Column("employee_headcount", sa.Integer(), server_default="0", nullable=False))

    op.add_column("evidence_documents", sa.Column("version_number", sa.Integer(), server_default="1", nullable=False))
    op.add_column("evidence_documents", sa.Column("superseded_by_id", GUID(), nullable=True))
    op.add_column("evidence_documents", sa.Column("is_current", sa.Boolean(), server_default=sa.true(), nullable=False))
    op.add_column("evidence_documents", sa.Column("is_encrypted", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("evidence_documents", sa.Column("page_count", sa.Integer(), server_default="1", nullable=False))
    op.add_column("evidence_documents", sa.Column("ocr_applied", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("evidence_documents", sa.Column("docling_artifact_json", sa.JSON(), server_default="{}", nullable=False))
    op.add_column("evidence_documents", sa.Column("extracted_tables_json", sa.JSON(), server_default="[]", nullable=False))
    op.add_column("evidence_documents", sa.Column("extraction_status", sa.String(length=32), server_default="completed", nullable=False))
    op.add_column("evidence_documents", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("evidence_documents", sa.Column("archive_reason", sa.String(length=255), nullable=True))

    op.add_column("company_certifications", sa.Column("scope", sa.Text(), server_default="", nullable=False))
    op.add_column("company_certifications", sa.Column("verification_status", sa.String(length=32), server_default="UNVERIFIED", nullable=False))
    op.add_column("company_certifications", sa.Column("provenance_page", sa.Integer(), nullable=True))
    op.add_column("company_certifications", sa.Column("provenance_span", sa.Text(), nullable=True))
    op.add_column("company_certifications", sa.Column("superseded_by_id", GUID(), nullable=True))
    op.add_column("company_certifications", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("company_certifications", sa.Column("archive_reason", sa.String(length=255), nullable=True))

    op.add_column("company_capabilities", sa.Column("provenance_page", sa.Integer(), nullable=True))
    op.add_column("company_capabilities", sa.Column("provenance_span", sa.Text(), nullable=True))
    op.add_column("company_capabilities", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("company_capabilities", sa.Column("archive_reason", sa.String(length=255), nullable=True))

    op.add_column("knowledge_nodes", sa.Column("canonical_id", GUID(), nullable=True))
    op.add_column("knowledge_nodes", sa.Column("aliases_json", sa.JSON(), server_default="[]", nullable=False))
    op.add_column("knowledge_nodes", sa.Column("original_mentions_json", sa.JSON(), server_default="[]", nullable=False))
    op.add_column("knowledge_nodes", sa.Column("document_id", GUID(), nullable=True))
    op.add_column("knowledge_nodes", sa.Column("document_version", sa.Integer(), server_default="1", nullable=False))
    op.add_column("knowledge_nodes", sa.Column("page_number", sa.Integer(), nullable=True))
    op.add_column("knowledge_nodes", sa.Column("text_span", sa.Text(), nullable=True))
    op.add_column("knowledge_nodes", sa.Column("bbox_json", sa.JSON(), nullable=True))
    op.add_column("knowledge_nodes", sa.Column("source_type", sa.String(length=64), server_default="user_input", nullable=False))
    op.add_column("knowledge_nodes", sa.Column("confidence", sa.Numeric(precision=5, scale=4), server_default="1.0000", nullable=False))
    op.add_column("knowledge_nodes", sa.Column("verification_status", sa.String(length=32), server_default="AUTO_VERIFIED", nullable=False))
    op.add_column("knowledge_nodes", sa.Column("valid_from", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.add_column("knowledge_nodes", sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True))
    op.add_column("knowledge_nodes", sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.add_column("knowledge_nodes", sa.Column("superseded_by_id", GUID(), nullable=True))
    op.create_index("ix_knowledge_nodes_canonical_id", "knowledge_nodes", ["canonical_id"])

    op.add_column("knowledge_edges", sa.Column("document_id", GUID(), nullable=True))
    op.add_column("knowledge_edges", sa.Column("document_version", sa.Integer(), server_default="1", nullable=False))
    op.add_column("knowledge_edges", sa.Column("page_number", sa.Integer(), nullable=True))
    op.add_column("knowledge_edges", sa.Column("text_span", sa.Text(), nullable=True))
    op.add_column("knowledge_edges", sa.Column("source_type", sa.String(length=64), server_default="user_input", nullable=False))
    op.add_column("knowledge_edges", sa.Column("confidence", sa.Numeric(precision=5, scale=4), server_default="1.0000", nullable=False))
    op.add_column("knowledge_edges", sa.Column("verification_status", sa.String(length=32), server_default="AUTO_VERIFIED", nullable=False))
    op.add_column("knowledge_edges", sa.Column("valid_from", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.add_column("knowledge_edges", sa.Column("valid_to", sa.DateTime(timezone=True), nullable=True))
    op.add_column("knowledge_edges", sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.add_column("knowledge_edges", sa.Column("superseded_by_id", GUID(), nullable=True))

    # 2. Onboarding & Enterprise Company Intelligence Tables
    op.create_table(
        "onboarding_sessions",
        sa.Column("id", GUID(), primary_key=True),
        sa.Column("workspace_id", GUID(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("current_stage", sa.Integer(), server_default="1", nullable=False),
        sa.Column("completed_stages_json", sa.JSON(), server_default="[]", nullable=False),
        sa.Column("status", sa.String(length=32), server_default="in_progress", nullable=False),
        sa.Column("enrichment_pending_json", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("enrichment_confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("launched_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_onboarding_sessions_workspace_id", "onboarding_sessions", ["workspace_id"])

    op.create_table(
        "company_legal_entities",
        sa.Column("id", GUID(), primary_key=True),
        sa.Column("workspace_id", GUID(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", GUID(), sa.ForeignKey("company_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("entity_role", sa.String(length=32), server_default="company", nullable=False),
        sa.Column("legal_name", sa.String(length=255), nullable=False),
        sa.Column("dba_names_json", sa.JSON(), server_default="[]", nullable=False),
        sa.Column("uei", sa.String(length=32), nullable=True),
        sa.Column("cage_code", sa.String(length=16), nullable=True),
        sa.Column("ein_encrypted", sa.Text(), nullable=True),
        sa.Column("incorporation_state", sa.String(length=64), nullable=True),
        sa.Column("incorporation_country", sa.String(length=64), server_default="USA", nullable=False),
        sa.Column("sam_status", sa.String(length=32), server_default="active", nullable=False),
        sa.Column("sam_expiry_date", sa.Date(), nullable=True),
        sa.Column("parent_entity_id", GUID(), sa.ForeignKey("company_legal_entities.id", ondelete="SET NULL"), nullable=True),
        sa.Column("verification_status", sa.String(length=32), server_default="UNVERIFIED", nullable=False),
        sa.Column("source_attribution", sa.String(length=128), server_default="user_input", nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archive_reason", sa.String(length=255), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_company_legal_entities_workspace_id", "company_legal_entities", ["workspace_id"])
    op.create_index("ix_company_legal_entities_company_id", "company_legal_entities", ["company_id"])

    op.create_table(
        "company_addresses",
        sa.Column("id", GUID(), primary_key=True),
        sa.Column("workspace_id", GUID(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", GUID(), sa.ForeignKey("company_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("address_type", sa.String(length=32), server_default="headquarters", nullable=False),
        sa.Column("line1", sa.String(length=255), nullable=False),
        sa.Column("line2", sa.String(length=255), nullable=True),
        sa.Column("city", sa.String(length=128), nullable=False),
        sa.Column("state", sa.String(length=64), nullable=False),
        sa.Column("postal_code", sa.String(length=32), nullable=False),
        sa.Column("country", sa.String(length=64), server_default="USA", nullable=False),
        sa.Column("is_primary", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archive_reason", sa.String(length=255), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_company_addresses_workspace_id", "company_addresses", ["workspace_id"])

    op.create_table(
        "company_ownership_records",
        sa.Column("id", GUID(), primary_key=True),
        sa.Column("workspace_id", GUID(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", GUID(), sa.ForeignKey("company_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_name", sa.String(length=255), nullable=False),
        sa.Column("owner_type", sa.String(length=32), server_default="individual", nullable=False),
        sa.Column("ownership_pct", sa.Numeric(precision=6, scale=2), server_default="0.00", nullable=False),
        sa.Column("is_controlling", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("citizenship_or_jurisdiction", sa.String(length=64), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archive_reason", sa.String(length=255), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_company_ownership_records_workspace_id", "company_ownership_records", ["workspace_id"])

    op.create_table(
        "company_classifications",
        sa.Column("id", GUID(), primary_key=True),
        sa.Column("workspace_id", GUID(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", GUID(), sa.ForeignKey("company_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("classification_type", sa.String(length=32), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("label", sa.String(length=255), nullable=False),
        sa.Column("is_primary", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("issuing_authority", sa.String(length=128), nullable=True),
        sa.Column("effective_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archive_reason", sa.String(length=255), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_company_classifications_workspace_id", "company_classifications", ["workspace_id"])

    op.create_table(
        "company_financial_records",
        sa.Column("id", GUID(), primary_key=True),
        sa.Column("workspace_id", GUID(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", GUID(), sa.ForeignKey("company_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("fiscal_year", sa.Integer(), nullable=False),
        sa.Column("annual_revenue_usd", sa.Numeric(precision=18, scale=2), server_default="0.00", nullable=False),
        sa.Column("net_worth_usd", sa.Numeric(precision=18, scale=2), server_default="0.00", nullable=False),
        sa.Column("bonding_limit_usd", sa.Numeric(precision=18, scale=2), server_default="0.00", nullable=False),
        sa.Column("credit_line_usd", sa.Numeric(precision=18, scale=2), server_default="0.00", nullable=False),
        sa.Column("employee_headcount", sa.Integer(), server_default="0", nullable=False),
        sa.Column("is_audited", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("evidence_document_id", GUID(), sa.ForeignKey("evidence_documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provenance_page", sa.Integer(), nullable=True),
        sa.Column("provenance_span", sa.Text(), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archive_reason", sa.String(length=255), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_company_financial_records_workspace_id", "company_financial_records", ["workspace_id"])

    op.create_table(
        "company_offerings",
        sa.Column("id", GUID(), primary_key=True),
        sa.Column("workspace_id", GUID(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", GUID(), sa.ForeignKey("company_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("offering_type", sa.String(length=32), server_default="service", nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("naics_codes_json", sa.JSON(), server_default="[]", nullable=False),
        sa.Column("psc_codes_json", sa.JSON(), server_default="[]", nullable=False),
        sa.Column("evidence_document_id", GUID(), sa.ForeignKey("evidence_documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archive_reason", sa.String(length=255), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_company_offerings_workspace_id", "company_offerings", ["workspace_id"])

    op.create_table(
        "company_personnel",
        sa.Column("id", GUID(), primary_key=True),
        sa.Column("workspace_id", GUID(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", GUID(), sa.ForeignKey("company_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("role_category", sa.String(length=64), server_default="key_personnel", nullable=False),
        sa.Column("clearance_level", sa.String(length=64), nullable=True),
        sa.Column("years_experience", sa.Integer(), server_default="0", nullable=False),
        sa.Column("credentials_json", sa.JSON(), server_default="[]", nullable=False),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archive_reason", sa.String(length=255), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_company_personnel_workspace_id", "company_personnel", ["workspace_id"])

    op.create_table(
        "company_past_performance",
        sa.Column("id", GUID(), primary_key=True),
        sa.Column("workspace_id", GUID(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", GUID(), sa.ForeignKey("company_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_title", sa.String(length=255), nullable=False),
        sa.Column("contract_number", sa.String(length=128), nullable=False),
        sa.Column("agency_name", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=32), server_default="prime", nullable=False),
        sa.Column("contract_value_usd", sa.Numeric(precision=18, scale=2), server_default="0.00", nullable=False),
        sa.Column("period_start", sa.Date(), nullable=True),
        sa.Column("period_end", sa.Date(), nullable=True),
        sa.Column("cpars_rating", sa.String(length=64), nullable=True),
        sa.Column("naics_code", sa.String(length=16), nullable=True),
        sa.Column("scope_summary", sa.Text(), server_default="", nullable=False),
        sa.Column("poc_name", sa.String(length=255), nullable=True),
        sa.Column("poc_email", sa.String(length=255), nullable=True),
        sa.Column("evidence_document_id", GUID(), sa.ForeignKey("evidence_documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provenance_page", sa.Integer(), nullable=True),
        sa.Column("provenance_span", sa.Text(), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archive_reason", sa.String(length=255), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_company_past_performance_workspace_id", "company_past_performance", ["workspace_id"])
    op.create_index("ix_company_past_performance_contract_number", "company_past_performance", ["contract_number"])

    op.create_table(
        "company_subcontractors",
        sa.Column("id", GUID(), primary_key=True),
        sa.Column("workspace_id", GUID(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_id", GUID(), sa.ForeignKey("company_profiles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("legal_name", sa.String(length=255), nullable=False),
        sa.Column("uei", sa.String(length=32), nullable=True),
        sa.Column("cage_code", sa.String(length=16), nullable=True),
        sa.Column("capability_role", sa.String(length=255), nullable=False),
        sa.Column("nda_signed", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("ta_signed", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("status", sa.String(length=32), server_default="active", nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archive_reason", sa.String(length=255), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_company_subcontractors_workspace_id", "company_subcontractors", ["workspace_id"])

    op.create_table(
        "compliance_rule_configs",
        sa.Column("id", GUID(), primary_key=True),
        sa.Column("workspace_id", GUID(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rule_code", sa.String(length=64), nullable=False),
        sa.Column("rule_name", sa.String(length=255), nullable=False),
        sa.Column("category", sa.String(length=64), server_default="readiness", nullable=False),
        sa.Column("is_enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("severity", sa.String(length=32), server_default="fail", nullable=False),
        sa.Column("config_json", sa.JSON(), server_default="{}", nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_compliance_rule_configs_workspace_id", "compliance_rule_configs", ["workspace_id"])

    op.create_table(
        "entity_resolution_candidates",
        sa.Column("id", GUID(), primary_key=True),
        sa.Column("workspace_id", GUID(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_node_id", GUID(), sa.ForeignKey("knowledge_nodes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_node_id", GUID(), sa.ForeignKey("knowledge_nodes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("match_probability", sa.Numeric(precision=6, scale=4), server_default="0.0000", nullable=False),
        sa.Column("feature_weights_json", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("status", sa.String(length=32), server_default="pending", nullable=False),
        sa.Column("resolution_action", sa.String(length=64), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("resolved_by_user_id", GUID(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_entity_resolution_candidates_workspace_id", "entity_resolution_candidates", ["workspace_id"])

    op.create_table(
        "knowledge_conflicts",
        sa.Column("id", GUID(), primary_key=True),
        sa.Column("workspace_id", GUID(), sa.ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False),
        sa.Column("conflict_type", sa.String(length=64), nullable=False),
        sa.Column("field_name", sa.String(length=128), nullable=False),
        sa.Column("left_node_id", GUID(), sa.ForeignKey("knowledge_nodes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("right_node_id", GUID(), sa.ForeignKey("knowledge_nodes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("left_value", sa.Text(), nullable=False),
        sa.Column("right_value", sa.Text(), nullable=False),
        sa.Column("left_provenance_json", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("right_provenance_json", sa.JSON(), server_default="{}", nullable=False),
        sa.Column("status", sa.String(length=32), server_default="open", nullable=False),
        sa.Column("resolution_choice", sa.String(length=64), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("resolved_by_user_id", GUID(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
    )
    op.create_index("ix_knowledge_conflicts_workspace_id", "knowledge_conflicts", ["workspace_id"])


def downgrade() -> None:
    for tbl in [
        "knowledge_conflicts",
        "entity_resolution_candidates",
        "compliance_rule_configs",
        "company_subcontractors",
        "company_past_performance",
        "company_personnel",
        "company_offerings",
        "company_financial_records",
        "company_classifications",
        "company_ownership_records",
        "company_addresses",
        "company_legal_entities",
        "onboarding_sessions",
    ]:
        op.drop_table(tbl)
