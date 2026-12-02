"""Canonical 18-class procurement ontology, entity resolution queue, and conflict models."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import GUID, Base, TimestampMixin, UUIDMixin

CANONICAL_ENTITY_TYPES: tuple[str, ...] = (
    "LegalEntity",
    "Registration",
    "BusinessAddress",
    "OwnershipStructure",
    "Classification",
    "Certification",
    "ProductOrService",
    "Capability",
    "Personnel",
    "PastPerformanceProject",
    "Contract",
    "FinancialRecord",
    "Agency",
    "Customer",
    "Subcontractor",
    "Opportunity",
    "Clause",
    "EvidenceDocument",
)

CANONICAL_RELATIONSHIP_TYPES: tuple[str, ...] = (
    # Corporate & Identity
    "HAS_PARENT",
    "HAS_SUBSIDIARY",
    "AFFILIATED_WITH",
    "OWNED_BY",
    "REGISTERED_AS",
    "LOCATED_AT",
    "CLASSIFIED_UNDER",
    "ELIGIBLE_FOR_SET_ASIDE",
    "EMPLOYS",
    "OFFERS_PRODUCT_OR_SERVICE",
    "PARTNERS_WITH",
    "SUBCONTRACTS_TO",
    # Evidence, Capability & Performance
    "HOLDS_CERTIFICATION",
    "ISSUED_BY",
    "POSSESSES_CAPABILITY",
    "DELIVERED_PROJECT",
    "EXECUTED_CONTRACT",
    "AWARDED_BY",
    "PERFORMED_FOR",
    "REPORTED_FINANCIALS",
    "SUPPORTED_BY_EVIDENCE",
    "EXTRACTED_FROM",
    "MENTIONED_IN",
    # Cross-Graph (Company KG <-> Opportunity KG)
    "ISSUED_SOLICITATION",
    "CONTAINS_CLAUSE",
    "DEFINES_REQUIREMENT",
    "REQUIRES_NAICS",
    "REQUIRES_PSC",
    "REQUIRES_SET_ASIDE",
    "REQUIRES_CERTIFICATION",
    "REQUIRES_CAPABILITY",
    "REQUIRES_MIN_TURNOVER",
    "SATISFIED_BY_CAPABILITY",
    "SATISFIED_BY_CERTIFICATION",
    "PROVEN_BY_PAST_PERFORMANCE",
    "QUALIFIED_BY_FINANCIALS",
    "MISSING_EVIDENCE_FOR",
    # Temporal, Versioning & Governance
    "SUPERSEDES",
    "VERSION_OF",
    "AMENDS_CLAUSE",
    "IMPACTS_REQUIREMENT",
    "CONFLICTS_WITH",
    "RESOLVED_INTO_CANONICAL",
    "ALIAS_OF",
)


class EntityResolutionCandidate(Base, UUIDMixin, TimestampMixin):
    """Human-in-the-loop candidate entity pair queued by the 3-tier Entity Resolver."""

    __tablename__ = "entity_resolution_candidates"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    source_node_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("knowledge_nodes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    target_node_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("knowledge_nodes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    entity_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    match_probability: Mapped[Decimal] = mapped_column(
        Numeric(6, 4), default=Decimal("0.0000"), nullable=False
    )
    feature_weights_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(32), default="pending", index=True, nullable=False
    )
    resolution_action: Mapped[str | None] = mapped_column(String(64), nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class KnowledgeConflict(Base, UUIDMixin, TimestampMixin):
    """Cross-document or profile-vs-document contradiction tracked without overwriting evidence."""

    __tablename__ = "knowledge_conflicts"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    conflict_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    field_name: Mapped[str] = mapped_column(String(128), nullable=False)
    left_node_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(),
        ForeignKey("knowledge_nodes.id", ondelete="SET NULL"),
        nullable=True,
    )
    right_node_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(),
        ForeignKey("knowledge_nodes.id", ondelete="SET NULL"),
        nullable=True,
    )
    left_value: Mapped[str] = mapped_column(Text, nullable=False)
    right_value: Mapped[str] = mapped_column(Text, nullable=False)
    left_provenance_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    right_provenance_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(32), default="open", index=True, nullable=False
    )
    resolution_choice: Mapped[str | None] = mapped_column(String(64), nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), nullable=True
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
