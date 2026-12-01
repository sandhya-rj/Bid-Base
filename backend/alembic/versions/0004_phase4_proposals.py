"""Phase 4 solution prep, proposal studio, approval lock, and post-submission schema.

Revision ID: 0004_phase4_solution_proposal_postsub
Revises: 0003_phase3_pursuits_and_scoring
Create Date: 2026-12-01 17:26:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.models.base import GUID

revision: str = "0004_phase4_proposals"
down_revision: Union[str, None] = "0003_phase3_pursuits_and_scoring"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "solution_requirements",
        sa.Column("pursuit_id", GUID(), nullable=False),
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("req_code", sa.String(length=32), nullable=False),
        sa.Column("category", sa.String(length=32), nullable=False),
        sa.Column("mandatory", sa.Boolean(), nullable=False),
        sa.Column("requirement_text", sa.Text(), nullable=False),
        sa.Column("source_clause_ref", sa.String(length=128), nullable=False),
        sa.Column("mapping_strategy", sa.String(length=32), nullable=False),
        sa.Column("mapped_capability_id", GUID(), nullable=True),
        sa.Column("mapped_document_id", GUID(), nullable=True),
        sa.Column("compliance_status", sa.String(length=32), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["pursuit_id"], ["pursuits.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_solution_requirements_pursuit_id"), "solution_requirements", ["pursuit_id"], unique=False)
    op.create_index(op.f("ix_solution_requirements_workspace_id"), "solution_requirements", ["workspace_id"], unique=False)

    op.create_table(
        "solution_plans",
        sa.Column("pursuit_id", GUID(), nullable=False),
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("wbs_items_json", sa.JSON(), nullable=False),
        sa.Column("staffing_json", sa.JSON(), nullable=False),
        sa.Column("cost_input_json", sa.JSON(), nullable=False),
        sa.Column("cost_breakdown_json", sa.JSON(), nullable=False),
        sa.Column("total_cost_usd", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("target_price_usd", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("actual_margin_pct", sa.Numeric(precision=6, scale=2), nullable=False),
        sa.Column("far_52_219_14_compliant", sa.Boolean(), nullable=False),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["pursuit_id"], ["pursuits.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_solution_plans_pursuit_id"), "solution_plans", ["pursuit_id"], unique=True)
    op.create_index(op.f("ix_solution_plans_workspace_id"), "solution_plans", ["workspace_id"], unique=False)

    op.create_table(
        "proposal_packages",
        sa.Column("pursuit_id", GUID(), nullable=False),
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("sections_json", sa.JSON(), nullable=False),
        sa.Column("compliance_matrix_json", sa.JSON(), nullable=False),
        sa.Column("evaluator_report_json", sa.JSON(), nullable=False),
        sa.Column("approved_by_user_id", GUID(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approval_checklist_json", sa.JSON(), nullable=False),
        sa.Column("lock_sha256", sa.String(length=64), nullable=True),
        sa.Column("audit_record_id", GUID(), nullable=True),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["pursuit_id"], ["pursuits.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_proposal_packages_pursuit_id"), "proposal_packages", ["pursuit_id"], unique=True)
    op.create_index(op.f("ix_proposal_packages_workspace_id"), "proposal_packages", ["workspace_id"], unique=False)

    op.create_table(
        "submission_receipts",
        sa.Column("pursuit_id", GUID(), nullable=False),
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("portal_name", sa.String(length=64), nullable=False),
        sa.Column("confirmation_number", sa.String(length=128), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_by_user_id", GUID(), nullable=True),
        sa.Column("bundle_sha256", sa.String(length=64), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["pursuit_id"], ["pursuits.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_submission_receipts_pursuit_id"), "submission_receipts", ["pursuit_id"], unique=False)
    op.create_index(op.f("ix_submission_receipts_workspace_id"), "submission_receipts", ["workspace_id"], unique=False)

    op.create_table(
        "post_submission_events",
        sa.Column("pursuit_id", GUID(), nullable=False),
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("details", sa.Text(), nullable=False),
        sa.Column("event_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["pursuit_id"], ["pursuits.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_post_submission_events_pursuit_id"), "post_submission_events", ["pursuit_id"], unique=False)
    op.create_index(op.f("ix_post_submission_events_workspace_id"), "post_submission_events", ["workspace_id"], unique=False)

    op.create_table(
        "contract_deliverables",
        sa.Column("pursuit_id", GUID(), nullable=False),
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("milestone_code", sa.String(length=64), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("deliverable_value_usd", sa.Numeric(precision=18, scale=2), nullable=True),
        sa.Column("fed_back_to_kg", sa.Boolean(), nullable=False),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["pursuit_id"], ["pursuits.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_contract_deliverables_pursuit_id"), "contract_deliverables", ["pursuit_id"], unique=False)
    op.create_index(op.f("ix_contract_deliverables_workspace_id"), "contract_deliverables", ["workspace_id"], unique=False)


def downgrade() -> None:
    op.drop_table("contract_deliverables")
    op.drop_table("post_submission_events")
    op.drop_table("submission_receipts")
    op.drop_table("proposal_packages")
    op.drop_table("solution_plans")
    op.drop_table("solution_requirements")
