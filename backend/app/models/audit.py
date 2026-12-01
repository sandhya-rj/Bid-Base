"""Immutable SHA-256 hash-chained audit record ORM model."""

import uuid
from typing import Any

from sqlalchemy import JSON, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import GUID, Base, TimestampMixin, UUIDMixin


class ImmutableAuditRecord(Base, UUIDMixin, TimestampMixin):
    """Append-only SHA-256 chained audit record for compliance and bid decisions."""

    __tablename__ = "immutable_audit_records"

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        GUID(),
        ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    entity_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    entity_id: Mapped[str] = mapped_column(String(128), index=True, nullable=False)
    action: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    named_rule: Mapped[str] = mapped_column(String(128), nullable=False)
    evidence_ids_json: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    provenance_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(GUID(), nullable=True)
    payload_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    previous_hash: Mapped[str] = mapped_column(
        String(64),
        default="GENESIS",
        nullable=False,
    )
    record_sha256: Mapped[str] = mapped_column(
        String(64),
        unique=True,
        index=True,
        nullable=False,
    )
