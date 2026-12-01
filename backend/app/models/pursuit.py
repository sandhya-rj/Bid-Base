"""Pursuit pipeline state machine, hybrid scoring, and qualification ORM model."""

import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import GUID, Base, TimestampMixin, UUIDMixin


class PursuitStageEnum(str, enum.Enum):
    """Bid Base 9-stage pursuit lifecycle (with mandatory human approval gate)."""

    NEW = "new"
    INTERESTED = "interested"
    EVALUATING = "evaluating"
    DRAFTING = "drafting"
    APPROVED_LOCKED = "approved_locked"
    SUBMITTED = "submitted"
    WON = "won"
    LOST = "lost"
    NO_BID = "no_bid"


class Pursuit(Base, UUIDMixin, TimestampMixin):
    """Tracks a workspace's capture, qualification, and submission lifecycle for an opportunity."""

    __tablename__ = "pursuits"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "opportunity_id",
            name="uq_workspace_opportunity_pursuit",
        ),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    opportunity_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("opportunities.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(),
        ForeignKey("company_profiles.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    stage: Mapped[str] = mapped_column(
        String(32),
        default=PursuitStageEnum.NEW.value,
        index=True,
        nullable=False,
    )
    bookmarked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    go_no_go_decision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    decision_rationale: Mapped[str] = mapped_column(Text, default="", nullable=False)
    decision_by_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    decision_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    semantic_score: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    rrf_score: Mapped[Decimal | None] = mapped_column(Numeric(10, 6), nullable=True)
    eligible: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    eligibility_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    convergence_branch: Mapped[str | None] = mapped_column(String(32), nullable=True)
    confidence_score: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 4), nullable=True
    )
    justification_report_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    locked_audit_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
