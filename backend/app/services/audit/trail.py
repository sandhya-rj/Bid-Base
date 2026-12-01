"""Deterministic SHA-256 hash-chained immutable audit trail service."""

import hashlib
import json
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit import ImmutableAuditRecord


def _canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), default=str)


def compute_audit_hash(
    *,
    workspace_id: uuid.UUID | str,
    entity_type: str,
    entity_id: str,
    action: str,
    named_rule: str,
    evidence_ids: list[str],
    provenance: dict[str, Any],
    payload: dict[str, Any],
    previous_hash: str,
) -> str:
    """Compute a deterministic SHA-256 digest for an audit record."""
    body = {
        "workspace_id": str(workspace_id),
        "entity_type": entity_type,
        "entity_id": entity_id,
        "action": action,
        "named_rule": named_rule,
        "evidence_ids": evidence_ids,
        "provenance": provenance,
        "payload": payload,
        "previous_hash": previous_hash,
    }
    return hashlib.sha256(_canonical_json(body).encode("utf-8")).hexdigest()


async def record_audit_event(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    entity_type: str,
    entity_id: str,
    action: str,
    named_rule: str,
    evidence_ids: list[str],
    provenance: dict[str, Any],
    payload: dict[str, Any],
    actor_user_id: uuid.UUID | None = None,
) -> ImmutableAuditRecord:
    """Append an immutable SHA-256 chained audit record for a workspace."""
    latest = (
        await db.execute(
            select(ImmutableAuditRecord)
            .where(ImmutableAuditRecord.workspace_id == workspace_id)
            .order_by(ImmutableAuditRecord.created_at.desc(), ImmutableAuditRecord.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    previous_hash = latest.record_sha256 if latest is not None else "GENESIS"
    record_sha256 = compute_audit_hash(
        workspace_id=workspace_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        named_rule=named_rule,
        evidence_ids=evidence_ids,
        provenance=provenance,
        payload=payload,
        previous_hash=previous_hash,
    )

    record = ImmutableAuditRecord(
        workspace_id=workspace_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        named_rule=named_rule,
        evidence_ids_json=list(evidence_ids),
        provenance_json=dict(provenance),
        actor_user_id=actor_user_id,
        payload_json=dict(payload),
        previous_hash=previous_hash,
        record_sha256=record_sha256,
    )
    db.add(record)
    await db.flush()
    return record


async def verify_audit_chain(
    db: AsyncSession,
    workspace_id: uuid.UUID,
) -> dict[str, Any]:
    """Verify the entire SHA-256 audit hash chain for a workspace."""
    records = list(
        (
            await db.execute(
                select(ImmutableAuditRecord).where(
                    ImmutableAuditRecord.workspace_id == workspace_id
                )
            )
        )
        .scalars()
        .all()
    )
    if not records:
        return {"valid": True, "checked_count": 0, "broken_record_id": None}

    by_prev: dict[str, ImmutableAuditRecord] = {}
    for rec in records:
        if rec.previous_hash in by_prev:
            return {
                "valid": False,
                "checked_count": len(records),
                "broken_record_id": str(rec.id),
                "reason": "forked_previous_hash",
            }
        by_prev[rec.previous_hash] = rec

    ordered: list[ImmutableAuditRecord] = []
    cursor = "GENESIS"
    while cursor in by_prev:
        node = by_prev[cursor]
        ordered.append(node)
        cursor = node.record_sha256

    if len(ordered) != len(records):
        orphan = next(r for r in records if r not in ordered)
        return {
            "valid": False,
            "checked_count": len(records),
            "broken_record_id": str(orphan.id),
            "reason": "previous_hash_mismatch",
        }

    for rec in ordered:
        recomputed = compute_audit_hash(
            workspace_id=rec.workspace_id,
            entity_type=rec.entity_type,
            entity_id=rec.entity_id,
            action=rec.action,
            named_rule=rec.named_rule,
            evidence_ids=rec.evidence_ids_json,
            provenance=rec.provenance_json,
            payload=rec.payload_json,
            previous_hash=rec.previous_hash,
        )
        if recomputed != rec.record_sha256:
            return {
                "valid": False,
                "checked_count": len(records),
                "broken_record_id": str(rec.id),
                "reason": "record_sha256_mismatch",
            }

    return {
        "valid": True,
        "checked_count": len(records),
        "broken_record_id": None,
    }
