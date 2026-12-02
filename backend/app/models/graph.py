"""Relational Knowledge Graph node and edge ORM models with bi-temporal provenance."""

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import GUID, Base, TimestampMixin, UUIDMixin


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class KnowledgeNode(Base, UUIDMixin, TimestampMixin):
    """Node in the canonical Company or Opportunity Knowledge Graph."""

    __tablename__ = "knowledge_nodes"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "graph_scope",
            "node_type",
            "external_key",
            name="uq_knowledge_node_key",
        ),
    )

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    graph_scope: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    node_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    external_key: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
    properties_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    canonical_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID(), index=True, nullable=True
    )
    aliases_json: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    original_mentions_json: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    document_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text_span: Mapped[str | None] = mapped_column(Text, nullable=True)
    bbox_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    source_type: Mapped[str] = mapped_column(
        String(64), default="user_input", nullable=False
    )
    confidence: Mapped[Decimal] = mapped_column(
        Numeric(5, 4), default=Decimal("1.0000"), nullable=False
    )
    verification_status: Mapped[str] = mapped_column(
        String(32), default="AUTO_VERIFIED", nullable=False
    )
    valid_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    valid_to: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    superseded_by_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)


class KnowledgeEdge(Base, UUIDMixin, TimestampMixin):
    """Directed weighted edge connecting two KnowledgeNodes with bi-temporal provenance."""

    __tablename__ = "knowledge_edges"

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
    edge_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    weight: Mapped[Decimal] = mapped_column(
        Numeric(6, 4),
        default=Decimal("1.0000"),
        nullable=False,
    )
    properties_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    document_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text_span: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_type: Mapped[str] = mapped_column(
        String(64), default="user_input", nullable=False
    )
    confidence: Mapped[Decimal] = mapped_column(
        Numeric(5, 4), default=Decimal("1.0000"), nullable=False
    )
    verification_status: Mapped[str] = mapped_column(
        String(32), default="AUTO_VERIFIED", nullable=False
    )
    valid_from: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    valid_to: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    superseded_by_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
