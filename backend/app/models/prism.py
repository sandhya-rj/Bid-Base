"""PRISM Shared State ORM models separating immutable source facts from derived assessments."""

import enum
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import GUID, Base, TimestampMixin, UUIDMixin


class FactClassEnum(str, enum.Enum):
    """Strict classification of PRISM facts."""

    SOURCE_FACT = "source_fact"
    COMPANY_PROFILE_FACT = "company_profile_fact"


class AuthorityStatusEnum(str, enum.Enum):
    """Authority lifecycle for versioned / amended facts."""

    CURRENT = "current"
    SUPERSEDED = "superseded"


class PrismFact(Base, UUIDMixin, TimestampMixin):
    """Immutable source or company profile fact with provenance and authority status."""

    __tablename__ = "prism_facts"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    fact_class: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    entity_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    entity_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    fact_key: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    fact_value_json: Mapped[Any] = mapped_column(JSON, nullable=False)
    provenance_uri: Mapped[str] = mapped_column(String(512), nullable=False)
    source_document_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    content_sha256: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    authority_status: Mapped[str] = mapped_column(
        String(32),
        default=AuthorityStatusEnum.CURRENT.value,
        nullable=False,
    )
    superseded_by_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)


class DerivedAssessment(Base, UUIDMixin, TimestampMixin):
    """Derived evaluation or rule assessment grounded strictly in PrismFact IDs."""

    __tablename__ = "derived_assessments"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    assessment_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    target_entity_type: Mapped[str] = mapped_column(
        String(64), index=True, nullable=False
    )
    target_entity_id: Mapped[str] = mapped_column(
        String(128), index=True, nullable=False
    )
    source_fact_ids_json: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    confidence_score: Mapped[Decimal | None] = mapped_column(
        Numeric(5, 4), nullable=True
    )
    convergence_branch: Mapped[str | None] = mapped_column(String(32), nullable=True)
    requirement_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    named_rule: Mapped[str | None] = mapped_column(String(128), nullable=True)
    payload_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    assessment_sha256: Mapped[str] = mapped_column(
        String(64), index=True, nullable=False
    )
    created_by_agent: Mapped[str] = mapped_column(
        String(64),
        default="deterministic_engine",
        nullable=False,
    )
