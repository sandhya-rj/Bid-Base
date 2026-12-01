"""PRISM Shared State service enforcing strict fact/assessment isolation."""

import hashlib
import json
import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.prism import (
    AuthorityStatusEnum,
    DerivedAssessment,
    FactClassEnum,
    PrismFact,
)


def _sha256_canonical(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode(
        "utf-8"
    )
    return hashlib.sha256(encoded).hexdigest()


async def record_fact(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    fact_class: FactClassEnum,
    entity_type: str,
    entity_id: str,
    fact_key: str,
    fact_value: Any,
    provenance_uri: str,
    source_document_id: str | None = None,
) -> PrismFact:
    """Record an immutable source or company profile fact, superseding prior versions cleanly."""
    content_sha256 = _sha256_canonical(fact_value)

    existing_current = (
        await db.execute(
            select(PrismFact).where(
                PrismFact.workspace_id == workspace_id,
                PrismFact.entity_type == entity_type,
                PrismFact.entity_id == entity_id,
                PrismFact.fact_key == fact_key,
                PrismFact.authority_status == AuthorityStatusEnum.CURRENT.value,
            )
        )
    ).scalars().all()

    if len(existing_current) == 1 and existing_current[0].content_sha256 == content_sha256:
        return existing_current[0]

    new_fact = PrismFact(
        workspace_id=workspace_id,
        fact_class=fact_class.value,
        entity_type=entity_type,
        entity_id=entity_id,
        fact_key=fact_key,
        fact_value_json=fact_value,
        provenance_uri=provenance_uri,
        source_document_id=source_document_id,
        content_sha256=content_sha256,
        authority_status=AuthorityStatusEnum.CURRENT.value,
    )
    db.add(new_fact)
    await db.flush()

    for old_fact in existing_current:
        old_fact.authority_status = AuthorityStatusEnum.SUPERSEDED.value
        old_fact.superseded_by_id = new_fact.id

    await db.flush()
    return new_fact


async def record_derived_assessment(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    assessment_type: str,
    target_entity_type: str,
    target_entity_id: str,
    source_fact_ids: list[str],
    payload: dict[str, Any],
    confidence_score: Decimal | None = None,
    convergence_branch: str | None = None,
    requirement_status: str | None = None,
    named_rule: str | None = None,
    created_by_agent: str = "deterministic_engine",
) -> DerivedAssessment:
    """Persist a derived assessment after verifying every referenced PrismFact exists."""
    if not source_fact_ids:
        raise ValueError("DerivedAssessment must cite at least one PrismFact ID")

    parsed_ids: list[uuid.UUID] = []
    for raw_id in source_fact_ids:
        try:
            parsed_ids.append(uuid.UUID(str(raw_id)))
        except ValueError as exc:
            raise ValueError(f"Invalid PrismFact ID: {raw_id}") from exc

    found_rows = (
        await db.execute(
            select(PrismFact.id).where(
                PrismFact.workspace_id == workspace_id,
                PrismFact.id.in_(parsed_ids),
            )
        )
    ).scalars().all()
    found_set = {str(fid) for fid in found_rows}
    missing = [str(fid) for fid in parsed_ids if str(fid) not in found_set]
    if missing:
        raise ValueError(f"Unknown or cross-workspace PrismFact IDs: {missing}")

    assessment_sha256 = _sha256_canonical(
        {
            "workspace_id": str(workspace_id),
            "assessment_type": assessment_type,
            "target_entity_type": target_entity_type,
            "target_entity_id": target_entity_id,
            "source_fact_ids": [str(fid) for fid in parsed_ids],
            "confidence_score": str(confidence_score) if confidence_score is not None else None,
            "convergence_branch": convergence_branch,
            "requirement_status": requirement_status,
            "named_rule": named_rule,
            "payload": payload,
        }
    )

    assessment = DerivedAssessment(
        workspace_id=workspace_id,
        assessment_type=assessment_type,
        target_entity_type=target_entity_type,
        target_entity_id=target_entity_id,
        source_fact_ids_json=[str(fid) for fid in parsed_ids],
        confidence_score=confidence_score,
        convergence_branch=convergence_branch,
        requirement_status=requirement_status,
        named_rule=named_rule,
        payload_json=dict(payload),
        assessment_sha256=assessment_sha256,
        created_by_agent=created_by_agent,
    )
    db.add(assessment)
    await db.flush()
    return assessment


async def get_current_facts(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    entity_type: str | None = None,
    entity_id: str | None = None,
) -> list[PrismFact]:
    """Return active (current) PRISM facts for a workspace."""
    stmt = select(PrismFact).where(
        PrismFact.workspace_id == workspace_id,
        PrismFact.authority_status == AuthorityStatusEnum.CURRENT.value,
    )
    if entity_type is not None:
        stmt = stmt.where(PrismFact.entity_type == entity_type)
    if entity_id is not None:
        stmt = stmt.where(PrismFact.entity_id == entity_id)
    stmt = stmt.order_by(PrismFact.created_at.asc())
    return list((await db.execute(stmt)).scalars().all())


async def get_assessments(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    target_entity_type: str | None = None,
    target_entity_id: str | None = None,
) -> list[DerivedAssessment]:
    """Return derived assessments for a workspace."""
    stmt = select(DerivedAssessment).where(
        DerivedAssessment.workspace_id == workspace_id
    )
    if target_entity_type is not None:
        stmt = stmt.where(DerivedAssessment.target_entity_type == target_entity_type)
    if target_entity_id is not None:
        stmt = stmt.where(DerivedAssessment.target_entity_id == target_entity_id)
    stmt = stmt.order_by(DerivedAssessment.created_at.desc())
    return list((await db.execute(stmt)).scalars().all())
