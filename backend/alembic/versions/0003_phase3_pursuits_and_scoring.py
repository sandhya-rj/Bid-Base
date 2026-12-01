"""Phase 3 pursuits and scoring schema.

Revision ID: 0003_phase3_pursuits_and_scoring
Revises: 0002_phase2_sam_ingestion
Create Date: 2026-12-01 17:16:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from app.models.base import GUID

revision: str = "0003_phase3_pursuits_and_scoring"
down_revision: Union[str, None] = "0002_phase2_sam_ingestion"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "pursuits",
        sa.Column("workspace_id", GUID(), nullable=False),
        sa.Column("opportunity_id", GUID(), nullable=False),
        sa.Column("company_id", GUID(), nullable=True),
        sa.Column("stage", sa.String(length=32), nullable=False),
        sa.Column("bookmarked", sa.Boolean(), nullable=False),
        sa.Column("go_no_go_decision", sa.String(length=32), nullable=True),
        sa.Column("decision_rationale", sa.Text(), nullable=False),
        sa.Column("decision_by_user_id", GUID(), nullable=True),
        sa.Column("decision_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("semantic_score", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("rrf_score", sa.Numeric(precision=10, scale=6), nullable=True),
        sa.Column("eligible", sa.Boolean(), nullable=True),
        sa.Column("eligibility_json", sa.JSON(), nullable=False),
        sa.Column("convergence_branch", sa.String(length=32), nullable=True),
        sa.Column("confidence_score", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("justification_report_json", sa.JSON(), nullable=False),
        sa.Column("locked_audit_hash", sa.String(length=64), nullable=True),
        sa.Column("id", GUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["company_profiles.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["opportunity_id"], ["opportunities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "opportunity_id", name="uq_workspace_opportunity_pursuit"),
    )
    op.create_index(op.f("ix_pursuits_company_id"), "pursuits", ["company_id"], unique=False)
    op.create_index(op.f("ix_pursuits_opportunity_id"), "pursuits", ["opportunity_id"], unique=False)
    op.create_index(op.f("ix_pursuits_stage"), "pursuits", ["stage"], unique=False)
    op.create_index(op.f("ix_pursuits_workspace_id"), "pursuits", ["workspace_id"], unique=False)


def downgrade() -> None:
    op.drop_table("pursuits")
