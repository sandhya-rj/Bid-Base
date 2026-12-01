"""Unit tests for PRISM fact immutability and SHA-256 audit hash chain."""

import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.prism import AuthorityStatusEnum, FactClassEnum, PrismFact
from app.models.user import User, Workspace
from app.services.audit.trail import record_audit_event, verify_audit_chain
from app.services.prism_state import (
    get_current_facts,
    record_derived_assessment,
    record_fact,
)


async def _seed_workspace(db_session: AsyncSession) -> tuple[uuid.UUID, uuid.UUID]:
    user = User(
        email="prism@acme-gov.com",
        full_name="Prism Tester",
        hashed_password="hashed-password",
    )
    db_session.add(user)
    await db_session.flush()

    workspace = Workspace(
        name="Prism Workspace",
        slug=f"prism-ws-{uuid.uuid4().hex[:6]}",
        owner_id=user.id,
    )
    db_session.add(workspace)
    await db_session.flush()
    return user.id, workspace.id


@pytest.mark.asyncio
async def test_prism_fact_immutability_and_assessment_grounding(
    db_session: AsyncSession,
) -> None:
    _user_id, ws_id = await _seed_workspace(db_session)

    fact_v1 = await record_fact(
        db_session,
        workspace_id=ws_id,
        fact_class=FactClassEnum.COMPANY_PROFILE_FACT,
        entity_type="company",
        entity_id="comp-1",
        fact_key="iso_27001_expiry",
        fact_value={"expiry": "2026-12-31"},
        provenance_uri="vault://doc/iso-v1.pdf",
    )
    assert fact_v1.authority_status == AuthorityStatusEnum.CURRENT.value

    fact_v2 = await record_fact(
        db_session,
        workspace_id=ws_id,
        fact_class=FactClassEnum.COMPANY_PROFILE_FACT,
        entity_type="company",
        entity_id="comp-1",
        fact_key="iso_27001_expiry",
        fact_value={"expiry": "2028-12-31"},
        provenance_uri="vault://doc/iso-v2.pdf",
    )
    await db_session.refresh(fact_v1)

    assert fact_v1.authority_status == AuthorityStatusEnum.SUPERSEDED.value
    assert fact_v1.superseded_by_id == fact_v2.id
    assert fact_v1.fact_value_json == {"expiry": "2026-12-31"}
    assert fact_v2.authority_status == AuthorityStatusEnum.CURRENT.value

    current = await get_current_facts(db_session, ws_id, entity_type="company", entity_id="comp-1")
    assert len(current) == 1
    assert current[0].id == fact_v2.id

    all_rows = (
        await db_session.execute(select(PrismFact).where(PrismFact.workspace_id == ws_id))
    ).scalars().all()
    assert len(all_rows) == 2

    # Rejects ungrounded source_fact_ids
    with pytest.raises(ValueError, match="Unknown or cross-workspace"):
        await record_derived_assessment(
            db_session,
            workspace_id=ws_id,
            assessment_type="eligibility",
            target_entity_type="opportunity",
            target_entity_id="opp-1",
            source_fact_ids=[str(uuid.uuid4())],
            payload={"passed": True},
        )

    # Succeeds with valid fact ID
    assessment = await record_derived_assessment(
        db_session,
        workspace_id=ws_id,
        assessment_type="eligibility",
        target_entity_type="opportunity",
        target_entity_id="opp-1",
        source_fact_ids=[str(fact_v2.id)],
        confidence_score=Decimal("0.9200"),
        convergence_branch="proceed",
        requirement_status="VERIFIED",
        named_rule="RULE_ISO_27001_VALID",
        payload={"passed": True},
    )
    assert assessment.source_fact_ids_json == [str(fact_v2.id)]
    assert len(assessment.assessment_sha256) == 64


@pytest.mark.asyncio
async def test_audit_chain_verification_and_tamper_detection(
    db_session: AsyncSession,
) -> None:
    user_id, ws_id = await _seed_workspace(db_session)

    rec1 = await record_audit_event(
        db_session,
        workspace_id=ws_id,
        entity_type="company",
        entity_id="comp-1",
        action="ONBOARD",
        named_rule="RULE_WORKSPACE_PROVISIONED",
        evidence_ids=["doc-1"],
        provenance={"source": "onboarding_api"},
        payload={"legal_name": "Acme Federal Systems"},
        actor_user_id=user_id,
    )
    rec2 = await record_audit_event(
        db_session,
        workspace_id=ws_id,
        entity_type="pursuit",
        entity_id="opp-1",
        action="GO_DECISION",
        named_rule="RULE_ELIGIBILITY_PASS",
        evidence_ids=["doc-1", "opp-1"],
        provenance={"source": "convergence_guard"},
        payload={"decision": "pursue"},
        actor_user_id=user_id,
    )
    await db_session.commit()

    assert rec1.previous_hash == "GENESIS"
    assert rec2.previous_hash == rec1.record_sha256

    ok_result = await verify_audit_chain(db_session, ws_id)
    assert ok_result["valid"] is True
    assert ok_result["checked_count"] == 2
    assert ok_result["broken_record_id"] is None

    # Simulate tampering with rec1 payload
    rec1.payload_json = {"legal_name": "Tampered Corp"}
    await db_session.flush()

    tampered_result = await verify_audit_chain(db_session, ws_id)
    assert tampered_result["valid"] is False
    assert tampered_result["broken_record_id"] == str(rec1.id)
