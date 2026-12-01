"""Unit tests for Convergence Guard 3-branch routing and exact Decimal costing engine."""

import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from app.models.company import (
    CompanyCapability,
    CompanyCertification,
    CompanyProfile,
    EvidenceDocument,
)
from app.models.opportunity import Opportunity
from app.services.costing.engine import (
    CostModelInput,
    DirectCostInput,
    LaborLineInput,
    calculate_cost_model,
)
from app.services.guard.convergence import (
    ConvergenceBranchEnum,
    ConvergenceGuard,
    RequirementStatusEnum,
)
from app.services.rules.eligibility import EligibilityResult


def _eligible_res() -> EligibilityResult:
    return EligibilityResult(
        eligible=True,
        overall_status="ELIGIBLE",
        policy_version="1.0.0",
    )


def _base_company() -> CompanyProfile:
    return CompanyProfile(
        id=uuid.uuid4(),
        workspace_id=uuid.uuid4(),
        legal_name="Acme Federal",
        sam_registered=True,
        annual_turnover_usd=Decimal("5000000.00"),
        naics_codes=["541511"],
        services=["Cloud", "ZeroTrust", "Kubernetes", "DevSecOps"],
        capabilities_summary="Cloud ZeroTrust Kubernetes DevSecOps migration",
    )


def _base_opp(desc: str) -> Opportunity:
    now = datetime.now(UTC)
    return Opportunity(
        id=uuid.uuid4(),
        workspace_id=uuid.uuid4(),
        notice_id="N-GUARD-1",
        title="Cloud ZeroTrust Migration",
        naics_code="541511",
        active=True,
        status="active",
        description_text=desc,
        content_sha256="hash",
        version_number=1,
        source_id="sam_gov",
        first_seen_at=now,
        last_seen_at=now,
    )


def test_convergence_guard_three_branches() -> None:
    guard = ConvergenceGuard()
    company = _base_company()
    doc_id = uuid.uuid4()
    valid_doc = EvidenceDocument(
        id=doc_id,
        company_id=company.id,
        workspace_id=company.workspace_id,
        doc_type="past_performance",
        title="Cloud ZeroTrust Kubernetes DevSecOps",
        filename="pp.pdf",
        content_type="application/pdf",
        storage_path="/tmp/pp.pdf",
        sha256_hash="a" * 64,
        extracted_text="Delivered Cloud ZeroTrust Kubernetes DevSecOps migration for DHS.",
        verification_status="verified",
    )

    # Branch 1: >0.70 & no conflicts -> proceed immediately (0 retries)
    opp_high = _base_opp(
        "Contractor shall deliver Cloud ZeroTrust Kubernetes DevSecOps migration."
    )
    rep_proceed = guard.evaluate(
        company=company,
        documents=[valid_doc],
        certifications=[],
        capabilities=[],
        opportunity=opp_high,
        eligibility=_eligible_res(),
    )
    assert rep_proceed.initial_branch == ConvergenceBranchEnum.PROCEED
    assert rep_proceed.branch == ConvergenceBranchEnum.PROCEED
    assert rep_proceed.confidence_score > Decimal("0.70")
    assert rep_proceed.retries_used == 0
    assert rep_proceed.recommended_action == "pursue"

    # Branch 2: 0.50-0.70 or conflict -> critique_reretrieve bounded <= max_retries
    expired_doc = EvidenceDocument(
        id=uuid.uuid4(),
        company_id=company.id,
        workspace_id=company.workspace_id,
        doc_type="iso_cert",
        title="ISO 27001",
        filename="iso.pdf",
        content_type="application/pdf",
        storage_path="/tmp/iso.pdf",
        sha256_hash="b" * 64,
        extracted_text="ISO 27001",
        verification_status="expired",
    )
    conflict_cert = CompanyCertification(
        id=uuid.uuid4(),
        company_id=company.id,
        evidence_document_id=expired_doc.id,
        cert_name="ISO 27001",
        is_active=True,
    )
    rep_critique = guard.evaluate(
        company=company,
        documents=[valid_doc, expired_doc],
        certifications=[conflict_cert],
        capabilities=[],
        opportunity=opp_high,
        eligibility=_eligible_res(),
    )
    assert rep_critique.initial_branch == ConvergenceBranchEnum.CRITIQUE_RERETRIEVE
    assert rep_critique.retries_used >= 1
    assert rep_critique.retries_used <= rep_critique.max_retries
    assert rep_critique.branch == ConvergenceBranchEnum.HUMAN_ESCALATION
    assert len(rep_critique.conflicts) == 1

    # Branch 3: <0.50 (missing documents) -> human_escalation with UNKNOWN missing_document
    opp_low = _base_opp(
        "Contractor must supply specialized submarine sonar hardware and maritime logistics."
    )
    rep_escalate = guard.evaluate(
        company=company,
        documents=[],
        certifications=[],
        capabilities=[],
        opportunity=opp_low,
        eligibility=_eligible_res(),
    )
    assert rep_escalate.initial_branch == ConvergenceBranchEnum.HUMAN_ESCALATION
    assert rep_escalate.branch == ConvergenceBranchEnum.HUMAN_ESCALATION
    assert rep_escalate.confidence_score < Decimal("0.50")
    assert rep_escalate.requirements[0].status == RequirementStatusEnum.UNKNOWN
    assert rep_escalate.requirements[0].gap_kind == "missing_document"


def test_decimal_costing_engine_invariants() -> None:
    # 1. Float rejection
    with pytest.raises(TypeError, match="float is forbidden"):
        LaborLineInput(role="Architect", hours=100.0, hourly_rate_usd=Decimal("150.00"))  # type: ignore[arg-type]

    # 2. Exact penny rollups and FAR 52.219-14 compliant
    model = CostModelInput(
        labor_lines=[
            LaborLineInput(
                role="Principal Cloud Architect",
                hours=Decimal("1000"),
                hourly_rate_usd=Decimal("165.00"),
                is_subcontractor=False,
            ),
            LaborLineInput(
                role="Subcontractor QA",
                hours=Decimal("200"),
                hourly_rate_usd=Decimal("100.00"),
                is_subcontractor=True,
            ),
        ],
        direct_costs=[
            DirectCostInput(
                category="licensing",
                description="Security scanner licenses",
                amount_usd=Decimal("15000.00"),
            ),
            DirectCostInput(
                category="infrastructure",
                description="GovCloud sandbox",
                amount_usd=Decimal("10000.00"),
            ),
        ],
        fringe_rate_pct=Decimal("28.00"),
        overhead_rate_pct=Decimal("15.00"),
        ga_rate_pct=Decimal("10.00"),
        contingency_pct=Decimal("5.00"),
        target_margin_pct=Decimal("12.00"),
        min_margin_floor_pct=Decimal("8.00"),
        is_set_aside_services=True,
    )
    res = calculate_cost_model(model)
    assert res.prime_labor_base_usd == Decimal("165000.00")
    assert res.subcontractor_labor_usd == Decimal("20000.00")
    assert res.fringe_usd == Decimal("46200.00")
    assert res.overhead_usd == Decimal("31680.00")
    assert res.burdened_labor_usd == Decimal("262880.00")
    assert res.direct_subtotal_usd == Decimal("287880.00")
    assert res.ga_usd == Decimal("28788.00")
    assert res.contingency_usd == Decimal("15833.40")
    assert res.total_cost_usd == Decimal("332501.40")
    assert res.target_price_usd == Decimal("377842.50")
    assert res.margin_floor_passed is True
    assert res.far_52_219_14_compliant is True
    assert res.subcontract_workshare_pct < Decimal("50.00")

    # 3. FAR 52.219-14 violation when subcontractor > 50%
    heavy_sub = CostModelInput(
        labor_lines=[
            LaborLineInput(role="Prime PM", hours=Decimal("100"), hourly_rate_usd=Decimal("100.00"), is_subcontractor=False),
            LaborLineInput(role="Sub Team", hours=Decimal("1000"), hourly_rate_usd=Decimal("150.00"), is_subcontractor=True),
        ],
        is_set_aside_services=True,
    )
    heavy_res = calculate_cost_model(heavy_sub)
    assert heavy_res.far_52_219_14_compliant is False
