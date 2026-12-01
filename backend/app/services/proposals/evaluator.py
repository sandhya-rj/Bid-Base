"""Hybrid Proposal Evaluator: deterministic schema/completeness checks + calibrated rubric judge."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from app.models.proposal import SolutionPlan, SolutionRequirement
from app.services.proposals.drafter import REQUIRED_SECTIONS


def evaluate_proposal_package(
    *,
    sections: dict[str, Any],
    compliance_matrix: list[dict[str, Any]],
    requirements: list[SolutionRequirement],
    solution_plan: SolutionPlan | None,
) -> dict[str, Any]:
    """Run deterministic completeness gates and calibrated rubric scoring."""
    checks: list[dict[str, Any]] = []
    blocking_issues: list[str] = []

    # 1. CHECK_REQUIRED_SECTIONS
    missing_sections = [
        key
        for key in REQUIRED_SECTIONS
        if not sections.get(key) or not str(sections[key].get("content", "")).strip()
    ]
    sec_ok = len(missing_sections) == 0
    checks.append(
        {
            "check_name": "CHECK_REQUIRED_SECTIONS",
            "passed": sec_ok,
            "details": (
                "All 5 required proposal sections present."
                if sec_ok
                else f"Missing or empty sections: {missing_sections}"
            ),
        }
    )
    if not sec_ok:
        blocking_issues.append(f"Missing sections: {', '.join(missing_sections)}")

    # 2. CHECK_MANDATORY_COVERAGE
    mandatory_codes = {r.req_code for r in requirements if r.mandatory}
    matrix_codes = {str(row.get("req_code")) for row in compliance_matrix}
    uncovered = sorted(mandatory_codes - matrix_codes)
    cov_ok = len(uncovered) == 0
    checks.append(
        {
            "check_name": "CHECK_MANDATORY_COVERAGE",
            "passed": cov_ok,
            "details": (
                f"All {len(mandatory_codes)} mandatory requirements covered in Compliance Matrix."
                if cov_ok
                else f"Uncovered mandatory requirements: {uncovered}"
            ),
        }
    )
    if not cov_ok:
        blocking_issues.append(f"Uncovered mandatory requirements: {', '.join(uncovered)}")

    # 3. CHECK_CITATION_TRACEABILITY
    narrative_keys = (
        "technical_proposal",
        "company_credentials",
        "past_performance",
        "implementation_plan",
    )
    ungrounded: list[str] = []
    cit_count = 0
    gap_count = 0
    for key in narrative_keys:
        content = str((sections.get(key) or {}).get("content") or "")
        cits = content.count("[CIT:")
        gaps = content.count("[GAP:")
        cit_count += cits
        gap_count += gaps
        if cits == 0 and gaps == 0:
            ungrounded.append(key)
    trace_ok = len(ungrounded) == 0
    checks.append(
        {
            "check_name": "CHECK_CITATION_TRACEABILITY",
            "passed": trace_ok,
            "details": (
                f"Traceability verified ({cit_count} inline citations, {gap_count} explicit gaps)."
                if trace_ok
                else f"Sections missing [CIT:] or [GAP:] markers: {ungrounded}"
            ),
        }
    )
    if not trace_ok:
        blocking_issues.append(
            f"Sections lacking provenance markers: {', '.join(ungrounded)}"
        )

    # 4. CHECK_COSTING_DECIMAL_VALID
    cost_ok = (
        solution_plan is not None
        and solution_plan.total_cost_usd > Decimal("0.00")
        and solution_plan.far_52_219_14_compliant
    )
    checks.append(
        {
            "check_name": "CHECK_COSTING_DECIMAL_VALID",
            "passed": cost_ok,
            "details": (
                f"Decimal costing valid (${solution_plan.target_price_usd}, margin {solution_plan.actual_margin_pct}%)."
                if cost_ok and solution_plan is not None
                else "Solution plan costing is missing, zero, or violates FAR 52.219-14."
            ),
        }
    )
    if not cost_ok:
        blocking_issues.append("Solution plan costing incomplete or non-compliant.")

    # Calibrated Rubric Subscores (0-100)
    completeness_score = Decimal("100.00") if sec_ok and cov_ok else Decimal("50.00")
    total_markers = cit_count + gap_count
    grounding_ratio = (
        Decimal(cit_count) / Decimal(total_markers)
        if total_markers > 0
        else Decimal("0.00")
    )
    grounding_score = (grounding_ratio * Decimal("100.00")).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    costing_score = Decimal("100.00") if cost_ok else Decimal("40.00")

    overall_score = (
        completeness_score * Decimal("0.40")
        + grounding_score * Decimal("0.35")
        + costing_score * Decimal("0.25")
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return {
        "overall_score_100": str(overall_score),
        "ready_for_approval": len(blocking_issues) == 0,
        "blocking_issues": blocking_issues,
        "deterministic_checks": checks,
        "subscores": {
            "completeness": str(completeness_score),
            "evidence_grounding": str(grounding_score),
            "costing_compliance": str(costing_score),
        },
        "citation_count": cit_count,
        "explicit_gap_count": gap_count,
        "judge_mode": "calibrated_deterministic_rubric",
    }
