"""Phase 1 core schema: users, workspaces, company vault, PRISM, graph, and audit.

Revision ID: 0001_phase1_core_schema
Revises:
Create Date: 2026-12-01 16:38:00.000000

"""
from typing import Sequence, Union

from alembic import op
import pgvector.sqlalchemy
import sqlalchemy as sa

from app.models.base import GUID

revision: str = "0001_phase1_core_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "users",
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)

    op.create_table(
        "workspaces",
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("slug", sa.String(length=255), nullable=False),
        sa.Column("owner_id", GUID(), nullable=False),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_workspaces_slug"), "workspaces", ["slug"], unique=True)

    op.create_table(
        "workspace_memberships",
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("user_id", GUID(), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "user_id", name="uq_workspace_user"),
    )
    op.create_index(op.f("ix_workspace_memberships_user_id"), "workspace_memberships", ["user_id"], unique=False)
    op.create_index(op.f("ix_workspace_memberships_workspace_id"), "workspace_memberships", ["workspace_id"], unique=False)

    op.create_table(
        "company_profiles",
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("legal_name", sa.String(length=255), nullable=False),
        sa.Column("uei", sa.String(length=32), nullable=True),
        sa.Column("cage_code", sa.String(length=16), nullable=True),
        sa.Column("sam_registered", sa.Boolean(), nullable=False),
        sa.Column("sam_expiry_date", sa.Date(), nullable=True),
        sa.Column("annual_turnover_usd", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("naics_codes", sa.JSON(), nullable=False),
        sa.Column("psc_codes", sa.JSON(), nullable=False),
        sa.Column("set_aside_eligibilities", sa.JSON(), nullable=False),
        sa.Column("services", sa.JSON(), nullable=False),
        sa.Column("capabilities_summary", sa.Text(), nullable=False),
        sa.Column("geographies", sa.JSON(), nullable=False),
        sa.Column("exclusion_flags", sa.JSON(), nullable=False),
        sa.Column("embedding", pgvector.sqlalchemy.Vector(dim=384), nullable=True),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_company_profiles_uei"), "company_profiles", ["uei"], unique=False)
    op.create_index(op.f("ix_company_profiles_workspace_id"), "company_profiles", ["workspace_id"], unique=True)

    op.create_table(
        "evidence_documents",
        sa.Column("company_id", GUID(), nullable=False),
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("doc_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=128), nullable=False),
        sa.Column("storage_path", sa.String(length=512), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("extracted_text", sa.Text(), nullable=False),
        sa.Column("issued_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["company_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_evidence_documents_company_id"), "evidence_documents", ["company_id"], unique=False)
    op.create_index(op.f("ix_evidence_documents_sha256_hash"), "evidence_documents", ["sha256_hash"], unique=False)
    op.create_index(op.f("ix_evidence_documents_workspace_id"), "evidence_documents", ["workspace_id"], unique=False)

    op.create_table(
        "company_certifications",
        sa.Column("company_id", GUID(), nullable=False),
        sa.Column("evidence_document_id", GUID(), nullable=True),
        sa.Column("cert_name", sa.String(length=255), nullable=False),
        sa.Column("cert_code", sa.String(length=64), nullable=True),
        sa.Column("issuer", sa.String(length=255), nullable=True),
        sa.Column("issued_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["company_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["evidence_document_id"], ["evidence_documents.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_company_certifications_company_id"), "company_certifications", ["company_id"], unique=False)

    op.create_table(
        "company_capabilities",
        sa.Column("company_id", GUID(), nullable=False),
        sa.Column("evidence_document_id", GUID(), nullable=True),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("naics_codes", sa.JSON(), nullable=False),
        sa.Column("past_performance_value_usd", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("embedding", pgvector.sqlalchemy.Vector(dim=384), nullable=True),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["company_profiles.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["evidence_document_id"], ["evidence_documents.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_company_capabilities_company_id"), "company_capabilities", ["company_id"], unique=False)

    op.create_table(
        "prism_facts",
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("fact_class", sa.String(length=32), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.String(length=128), nullable=False),
        sa.Column("fact_key", sa.String(length=128), nullable=False),
        sa.Column("fact_value_json", sa.JSON(), nullable=False),
        sa.Column("provenance_uri", sa.String(length=512), nullable=False),
        sa.Column("source_document_id", sa.String(length=128), nullable=True),
        sa.Column("content_sha256", sa.String(length=64), nullable=False),
        sa.Column("authority_status", sa.String(length=32), nullable=False),
        sa.Column("superseded_by_id", GUID(), nullable=True),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_prism_facts_content_sha256"), "prism_facts", ["content_sha256"], unique=False)
    op.create_index(op.f("ix_prism_facts_entity_id"), "prism_facts", ["entity_id"], unique=False)
    op.create_index(op.f("ix_prism_facts_entity_type"), "prism_facts", ["entity_type"], unique=False)
    op.create_index(op.f("ix_prism_facts_fact_class"), "prism_facts", ["fact_class"], unique=False)
    op.create_index(op.f("ix_prism_facts_fact_key"), "prism_facts", ["fact_key"], unique=False)
    op.create_index(op.f("ix_prism_facts_workspace_id"), "prism_facts", ["workspace_id"], unique=False)

    op.create_table(
        "derived_assessments",
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("assessment_type", sa.String(length=64), nullable=False),
        sa.Column("target_entity_type", sa.String(length=64), nullable=False),
        sa.Column("target_entity_id", sa.String(length=128), nullable=False),
        sa.Column("source_fact_ids_json", sa.JSON(), nullable=False),
        sa.Column("confidence_score", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("convergence_branch", sa.String(length=32), nullable=True),
        sa.Column("requirement_status", sa.String(length=32), nullable=True),
        sa.Column("named_rule", sa.String(length=128), nullable=True),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("assessment_sha256", sa.String(length=64), nullable=False),
        sa.Column("created_by_agent", sa.String(length=64), nullable=False),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_derived_assessments_assessment_sha256"), "derived_assessments", ["assessment_sha256"], unique=False)
    op.create_index(op.f("ix_derived_assessments_assessment_type"), "derived_assessments", ["assessment_type"], unique=False)
    op.create_index(op.f("ix_derived_assessments_target_entity_id"), "derived_assessments", ["target_entity_id"], unique=False)
    op.create_index(op.f("ix_derived_assessments_target_entity_type"), "derived_assessments", ["target_entity_type"], unique=False)
    op.create_index(op.f("ix_derived_assessments_workspace_id"), "derived_assessments", ["workspace_id"], unique=False)

    op.create_table(
        "knowledge_nodes",
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("graph_scope", sa.String(length=32), nullable=False),
        sa.Column("node_type", sa.String(length=64), nullable=False),
        sa.Column("external_key", sa.String(length=255), nullable=False),
        sa.Column("label", sa.String(length=255), nullable=False),
        sa.Column("properties_json", sa.JSON(), nullable=False),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "graph_scope", "node_type", "external_key", name="uq_knowledge_node_key"),
    )
    op.create_index(op.f("ix_knowledge_nodes_external_key"), "knowledge_nodes", ["external_key"], unique=False)
    op.create_index(op.f("ix_knowledge_nodes_graph_scope"), "knowledge_nodes", ["graph_scope"], unique=False)
    op.create_index(op.f("ix_knowledge_nodes_node_type"), "knowledge_nodes", ["node_type"], unique=False)
    op.create_index(op.f("ix_knowledge_nodes_workspace_id"), "knowledge_nodes", ["workspace_id"], unique=False)

    op.create_table(
        "knowledge_edges",
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("source_node_id", GUID(), nullable=False),
        sa.Column("target_node_id", GUID(), nullable=False),
        sa.Column("edge_type", sa.String(length=64), nullable=False),
        sa.Column("weight", sa.Numeric(precision=6, scale=4), nullable=False),
        sa.Column("properties_json", sa.JSON(), nullable=False),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["source_node_id"], ["knowledge_nodes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_node_id"], ["knowledge_nodes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_knowledge_edges_edge_type"), "knowledge_edges", ["edge_type"], unique=False)
    op.create_index(op.f("ix_knowledge_edges_source_node_id"), "knowledge_edges", ["source_node_id"], unique=False)
    op.create_index(op.f("ix_knowledge_edges_target_node_id"), "knowledge_edges", ["target_node_id"], unique=False)
    op.create_index(op.f("ix_knowledge_edges_workspace_id"), "knowledge_edges", ["workspace_id"], unique=False)

    op.create_table(
        "immutable_audit_records",
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.String(length=128), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("named_rule", sa.String(length=128), nullable=False),
        sa.Column("evidence_ids_json", sa.JSON(), nullable=False),
        sa.Column("provenance_json", sa.JSON(), nullable=False),
        sa.Column("actor_user_id", GUID(), nullable=True),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("previous_hash", sa.String(length=64), nullable=False),
        sa.Column("record_sha256", sa.String(length=64), nullable=False),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_immutable_audit_records_action"), "immutable_audit_records", ["action"], unique=False)
    op.create_index(op.f("ix_immutable_audit_records_entity_id"), "immutable_audit_records", ["entity_id"], unique=False)
    op.create_index(op.f("ix_immutable_audit_records_entity_type"), "immutable_audit_records", ["entity_type"], unique=False)
    op.create_index(op.f("ix_immutable_audit_records_record_sha256"), "immutable_audit_records", ["record_sha256"], unique=True)
    op.create_index(op.f("ix_immutable_audit_records_workspace_id"), "immutable_audit_records", ["workspace_id"], unique=False)


def downgrade() -> None:
    op.drop_table("immutable_audit_records")
    op.drop_table("knowledge_edges")
    op.drop_table("knowledge_nodes")
    op.drop_table("derived_assessments")
    op.drop_table("prism_facts")
    op.drop_table("company_capabilities")
    op.drop_table("company_certifications")
    op.drop_table("evidence_documents")
    op.drop_table("company_profiles")
    op.drop_table("workspace_memberships")
    op.drop_table("workspaces")
    op.drop_table("users")
