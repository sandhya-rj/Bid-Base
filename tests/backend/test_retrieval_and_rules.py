"""Unit tests for RRF k=60 math, HybridOpportunityMatcher, and DeterministicEligibilityEngine."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from app.models.company import CompanyCapability, CompanyCertification, CompanyProfile
from app.models.opportunity import Opportunity
from app.services.retrieval.hybrid import HybridOpportunityMatcher
from app.services.retrieval.rrf import rrf_fuse
from app.services.rules.eligibility import DeterministicEligibilityEngine


def _make_company(**overrides) -> CompanyProfile:
    defaults = dict(
        id=uuid.uuid4(),
        workspace_id=uuid.uuid4(),
        legal_name="Acme Federal Cloud LLC",
        uei="ACME12345678",
        sam_registered=True,
        sam_expiry_date=date.today() + timedelta(days=180),
        annual_turnover_usd=Decimal("5000000.00"),
        naics_codes=["541511", "541512"],
        psc_codes=["D302"],
        set_aside_eligibilities=["SBA"],
        services=["FedRAMP Cloud Migration", "Zero Trust DevSecOps"],
        capabilities_summary="Enterprise cloud engineering, Kubernetes, Zero Trust security",
        geographies=["VA", "DC"],
        exclusion_flags=[],
    )
    defaults.update(overrides)
    return CompanyProfile(**defaults)


def _make_opp(**overrides) -> Opportunity:
    now = datetime.now(UTC)
    defaults = dict(
        id=uuid.uuid4(),
        workspace_id=uuid.uuid4(),
        notice_id=f"NOTICE-{uuid.uuid4().hex[:6]}",
        solicitation_number="SOL-2027-01",
        title="Cloud Modernization and Zero Trust Support",
        notice_type="Solicitation",
        agency_name="DEPT OF HOMELAND SECURITY",
        naics_code="541511",
        psc_code="D302",
        set_aside_code="SBA",
        posted_date=now,
        response_deadline=now + timedelta(days=20),
        estimated_value_usd=Decimal("1500000.00"),
        is_vehicle_ceiling=False,
        active=True,
        status="active",
        description_text="Provide cloud migration and ISO 27001 compliant DevSecOps.",
        content_sha256="abc",
        version_number=1,
        source_id="sam_gov",
        first_seen_at=now,
        last_seen_at=now,
    )
    defaults.update(overrides)
    return Opportunity(**defaults)


def test_rrf_fuse_exact_k60_math() -> None:
    fused = dict(rrf_fuse([["d1", "d2", "d3"], ["d2", "d1"]], k=60))
    expected_d1 = (1.0 / (60 + 1)) + (1.0 / (60 + 2))
    expected_d2 = (1.0 / (60 + 2)) + (1.0 / (60 + 1))
    expected_d3 = 1.0 / (60 + 3)

    assert fused["d1"] == pytest.approx(expected_d1, abs=1e-10)
    assert fused["d2"] == pytest.approx(expected_d2, abs=1e-10)
    assert fused["d3"] == pytest.approx(expected_d3, abs=1e-10)

    with pytest.raises(ValueError):
        rrf_fuse([["d1"]], k=0)


def test_hybrid_matcher_ranks_relevant_opportunity_higher() -> None:
    company = _make_company()
    caps = [
        CompanyCapability(
            id=uuid.uuid4(),
            company_id=company.id,
            name="Zero Trust Cloud Migration",
            category="past_performance",
            description="FedRAMP High Kubernetes DevSecOps",
            naics_codes=["541511"],
        )
    ]
    cloud_opp = _make_opp(title="FedRAMP Cloud Zero Trust Migration")
    janitor_opp = _make_opp(
        title="Regional Facility Janitorial Cleaning",
        naics_code="561720",
        psc_code="S201",
        description_text="Custodial and floor waxing services for regional office.",
    )

    scores = HybridOpportunityMatcher().rank(company, caps, [janitor_opp, cloud_opp])
    assert scores[str(cloud_opp.id)].semantic_score_100 > scores[str(janitor_opp.id)].semantic_score_100


def test_deterministic_eligibility_catches_all_hard_disqualifications() -> None:
    engine = DeterministicEligibilityEngine()
    company = _make_company()
    valid_iso = CompanyCertification(
        id=uuid.uuid4(),
        company_id=company.id,
        cert_name="ISO 27001",
        cert_code="ISO27001",
        is_active=True,
        expiry_date=date.today() + timedelta(days=90),
    )

    # 1. Baseline eligible
    opp_ok = _make_opp()
    res_ok = engine.evaluate(company, [valid_iso], opp_ok)
    assert res_ok.eligible is True
    assert res_ok.overall_status == "ELIGIBLE"

    # 2. Expired certification -> DISQUALIFIED
    expired_iso = CompanyCertification(
        id=uuid.uuid4(),
        company_id=company.id,
        cert_name="ISO 27001",
        cert_code="ISO27001",
        is_active=True,
        expiry_date=date.today() - timedelta(days=1),
    )
    res_exp = engine.evaluate(company, [expired_iso], opp_ok)
    assert res_exp.eligible is False
    assert res_exp.overall_status == "DISQUALIFIED"
    assert any(f.rule_name == "RULE_CERTIFICATION_VALIDITY" for f in res_exp.hard_failures)

    # 3. NAICS mismatch -> DISQUALIFIED
    res_naics = engine.evaluate(company, [valid_iso], _make_opp(naics_code="541330"))
    assert res_naics.eligible is False
    assert any(f.rule_name == "RULE_NAICS_MATCH" for f in res_naics.hard_failures)

    # 4. Missing FAR set-aside -> DISQUALIFIED
    res_sa = engine.evaluate(company, [valid_iso], _make_opp(set_aside_code="SDVOSBC"))
    assert res_sa.eligible is False
    assert any(f.rule_name == "RULE_SET_ASIDE_ELIGIBILITY" for f in res_sa.hard_failures)

    # 5. Insufficient turnover -> DISQUALIFIED
    res_turn = engine.evaluate(
        company,
        [valid_iso],
        _make_opp(estimated_value_usd=Decimal("10000000.00")),
    )
    assert res_turn.eligible is False
    assert any(f.rule_name == "RULE_TURNOVER_MINIMUM" for f in res_turn.hard_failures)

    # 6. Deadline < 3 lead days -> DISQUALIFIED
    res_dl = engine.evaluate(
        company,
        [valid_iso],
        _make_opp(response_deadline=datetime.now(UTC) + timedelta(days=1)),
    )
    assert res_dl.eligible is False
    assert any(f.rule_name == "RULE_DEADLINE_LEAD_TIME" for f in res_dl.hard_failures)
