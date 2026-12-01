"""Relational Knowledge Graph node and edge ORM models."""

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import GUID, Base, TimestampMixin, UUIDMixin


class KnowledgeNode(Base, UUIDMixin, TimestampMixin):
    """Node in either the Company Knowledge Graph or Opportunity Knowledge Graph."""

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


class KnowledgeEdge(Base, UUIDMixin, TimestampMixin):
    """Directed weighted edge connecting two KnowledgeNodes."""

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
