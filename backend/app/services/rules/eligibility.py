"""Policy-as-Code deterministic eligibility rule engine (Strictest Policy Wins)."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import jsonschema
from pydantic import BaseModel, Field

from app.models.company import CompanyCertification, CompanyProfile
from app.models.opportunity import Opportunity

POLICY_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "policy_version": {"type": "string"},
        "min_turnover_ratio": {"type": "number", "minimum": 0.0},
        "min_lead_days": {"type": "integer", "minimum": 0},
        "require_active_sam": {"type": "boolean"},
        "require_exact_naics": {"type": "boolean"},
        "strict_set_aside": {"type": "boolean"},
        "strict_certifications": {"type": "boolean"},
    },
    "required": [
        "policy_version",
        "min_turnover_ratio",
        "min_lead_days",
        "require_active_sam",
        "require_exact_naics",
        "strict_set_aside",
        "strict_certifications",
    ],
    "additionalProperties": False,
}

DEFAULT_POLICY: dict[str, Any] = {
    "policy_version": "1.0.0",
    "min_turnover_ratio": 1.0,
    "min_lead_days": 3,
    "require_active_sam": True,
    "require_exact_naics": True,
    "strict_set_aside": True,
    "strict_certifications": True,
}

_CERT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ISO 27001", re.compile(r"\biso[\s/-]*27001\b", re.IGNORECASE)),
    ("ISO 9001", re.compile(r"\biso[\s/-]*9001\b", re.IGNORECASE)),
    ("FEDRAMP", re.compile(r"\bfedramp\b", re.IGNORECASE)),
    ("CMMC", re.compile(r"\bcmmc\b", re.IGNORECASE)),
    ("SOC 2", re.compile(r"\bsoc[\s/-]*2\b", re.IGNORECASE)),
]


class RuleEvaluation(BaseModel):
    """Single deterministic rule evaluation result."""

    rule_name: str
    passed: bool
    severity: str  # hard_fail | warning | pass
    reason: str
    evidence_refs: list[str] = Field(default_factory=list)


class EligibilityResult(BaseModel):
    """Strictest-policy-wins eligibility outcome."""

    eligible: bool
    overall_status: str  # ELIGIBLE | ELIGIBLE_WITH_WARNINGS | DISQUALIFIED
    hard_failures: list[RuleEvaluation] = Field(default_factory=list)
    warnings: list[RuleEvaluation] = Field(default_factory=list)
    passed_rules: list[RuleEvaluation] = Field(default_factory=list)
    policy_version: str


class DeterministicEligibilityEngine:
    """Evaluates hard pass/fail eligibility rules without LLM inference."""

    def __init__(self, policy: dict[str, Any] | None = None) -> None:
        merged = {**DEFAULT_POLICY, **(policy or {})}
        jsonschema.validate(instance=merged, schema=POLICY_SCHEMA)
        self.policy = merged

    def evaluate(
        self,
        company: CompanyProfile,
        certifications: list[CompanyCertification],
        opportunity: Opportunity,
        attachments_text: str = "",
        as_of: date | None = None,
    ) -> EligibilityResult:
        """Evaluate all deterministic rules; any hard_fail produces DISQUALIFIED."""
        today = as_of or date.today()
        now_dt = datetime.combine(today, datetime.min.time(), tzinfo=UTC)
        hard_failures: list[RuleEvaluation] = []
        warnings: list[RuleEvaluation] = []
        passed_rules: list[RuleEvaluation] = []

        def _record(ev: RuleEvaluation) -> None:
            if ev.severity == "hard_fail":
                hard_failures.append(ev)
            elif ev.severity == "warning":
                warnings.append(ev)
            else:
                passed_rules.append(ev)

        # 1. RULE_SAM_ACTIVE
        if self.policy["require_active_sam"]:
            if not company.sam_registered:
                _record(
                    RuleEvaluation(
                        rule_name="RULE_SAM_ACTIVE",
                        passed=False,
                        severity="hard_fail",
                        reason="Company lacks active SAM.gov registration (FAR 52.204-7).",
                        evidence_refs=[f"company:{company.id}"],
                    )
                )
            elif company.sam_expiry_date is not None and company.sam_expiry_date < today:
                _record(
                    RuleEvaluation(
                        rule_name="RULE_SAM_ACTIVE",
                        passed=False,
                        severity="hard_fail",
                        reason=f"SAM.gov registration expired on {company.sam_expiry_date.isoformat()}.",
                        evidence_refs=[f"company:{company.id}"],
                    )
                )
            else:
                _record(
                    RuleEvaluation(
                        rule_name="RULE_SAM_ACTIVE",
                        passed=True,
                        severity="pass",
                        reason="SAM.gov registration is active.",
                        evidence_refs=[f"company:{company.id}"],
                    )
                )

        # 2. RULE_EXCLUSION_CLEAR
        if company.exclusion_flags:
            _record(
                RuleEvaluation(
                    rule_name="RULE_EXCLUSION_CLEAR",
                    passed=False,
                    severity="hard_fail",
                    reason=f"Active exclusion flags present: {', '.join(company.exclusion_flags)}.",
                    evidence_refs=[f"company:{company.id}"],
                )
            )
        else:
            _record(
                RuleEvaluation(
                    rule_name="RULE_EXCLUSION_CLEAR",
                    passed=True,
                    severity="pass",
                    reason="No SAM exclusion flags on profile.",
                )
            )

        # 3. RULE_NAICS_MATCH
        opp_naics = (opportunity.naics_code or "").strip()
        comp_naics = [str(n).strip() for n in (company.naics_codes or []) if str(n).strip()]
        if opp_naics:
            if opp_naics in comp_naics:
                _record(
                    RuleEvaluation(
                        rule_name="RULE_NAICS_MATCH",
                        passed=True,
                        severity="pass",
                        reason=f"Exact NAICS match ({opp_naics}).",
                        evidence_refs=[f"naics:{opp_naics}"],
                    )
                )
            elif any(c[:4] == opp_naics[:4] for c in comp_naics) and not self.policy["require_exact_naics"]:
                _record(
                    RuleEvaluation(
                        rule_name="RULE_NAICS_MATCH",
                        passed=True,
                        severity="warning",
                        reason=f"4-digit NAICS prefix match only ({opp_naics}).",
                        evidence_refs=[f"naics:{opp_naics}"],
                    )
                )
            else:
                _record(
                    RuleEvaluation(
                        rule_name="RULE_NAICS_MATCH",
                        passed=False,
                        severity="hard_fail",
                        reason=f"Opportunity requires NAICS {opp_naics}; company holds {comp_naics or 'none'}.",
                        evidence_refs=[f"naics:{opp_naics}"],
                    )
                )

        # 4. RULE_SET_ASIDE_ELIGIBILITY
        sa_code = (opportunity.set_aside_code or "").strip()
        comp_sa = {str(s).strip().upper() for s in (company.set_aside_eligibilities or [])}
        if sa_code and sa_code.upper() not in {"NONE", "N/A", "UNRESTRICTED"}:
            if sa_code.upper() in comp_sa:
                _record(
                    RuleEvaluation(
                        rule_name="RULE_SET_ASIDE_ELIGIBILITY",
                        passed=True,
                        severity="pass",
                        reason=f"Company holds required set-aside eligibility ({sa_code}).",
                        evidence_refs=[f"set_aside:{sa_code}"],
                    )
                )
            else:
                sev = "hard_fail" if self.policy["strict_set_aside"] else "warning"
                _record(
                    RuleEvaluation(
                        rule_name="RULE_SET_ASIDE_ELIGIBILITY",
                        passed=(sev != "hard_fail"),
                        severity=sev,
                        reason=f"Opportunity requires set-aside '{sa_code}' which company lacks.",
                        evidence_refs=[f"set_aside:{sa_code}"],
                    )
                )

        # 5. RULE_CERTIFICATION_VALIDITY
        corpus = f"{opportunity.title}\n{opportunity.description_text}\n{attachments_text}"
        required_certs = [
            label for label, pat in _CERT_PATTERNS if pat.search(corpus)
        ]
        if required_certs:
            for req_cert in required_certs:
                norm_req = req_cert.replace(" ", "").lower()
                matching = [
                    c
                    for c in certifications
                    if norm_req in (c.cert_name or "").replace(" ", "").lower()
                    or norm_req in (c.cert_code or "").replace(" ", "").lower()
                ]
                if not matching:
                    sev = "hard_fail" if self.policy["strict_certifications"] else "warning"
                    _record(
                        RuleEvaluation(
                            rule_name="RULE_CERTIFICATION_VALIDITY",
                            passed=(sev != "hard_fail"),
                            severity=sev,
                            reason=f"Solicitation references mandatory certification '{req_cert}' not found in vault.",
                            evidence_refs=[f"opportunity:{opportunity.notice_id}"],
                        )
                    )
                else:
                    valid_cert = next(
                        (
                            c
                            for c in matching
                            if c.is_active
                            and (c.expiry_date is None or c.expiry_date >= today)
                        ),
                        None,
                    )
                    if valid_cert is None:
                        _record(
                            RuleEvaluation(
                                rule_name="RULE_CERTIFICATION_VALIDITY",
                                passed=False,
                                severity="hard_fail",
                                reason=f"Required certification '{req_cert}' is expired or inactive.",
                                evidence_refs=[f"cert:{matching[0].id}"],
                            )
                        )
                    else:
                        _record(
                            RuleEvaluation(
                                rule_name="RULE_CERTIFICATION_VALIDITY",
                                passed=True,
                                severity="pass",
                                reason=f"Required certification '{req_cert}' is active and valid.",
                                evidence_refs=[f"cert:{valid_cert.id}"],
                            )
                        )

        # 6. RULE_TURNOVER_MINIMUM
        if (
            opportunity.estimated_value_usd is not None
            and not opportunity.is_vehicle_ceiling
        ):
            ratio = Decimal(str(self.policy["min_turnover_ratio"]))
            required_turnover = (opportunity.estimated_value_usd * ratio).quantize(
                Decimal("0.01")
            )
            if company.annual_turnover_usd < required_turnover:
                _record(
                    RuleEvaluation(
                        rule_name="RULE_TURNOVER_MINIMUM",
                        passed=False,
                        severity="hard_fail",
                        reason=(
                            f"Annual turnover ${company.annual_turnover_usd} is below "
                            f"required ${required_turnover}."
                        ),
                        evidence_refs=[f"company:{company.id}"],
                    )
                )
            else:
                _record(
                    RuleEvaluation(
                        rule_name="RULE_TURNOVER_MINIMUM",
                        passed=True,
                        severity="pass",
                        reason=f"Annual turnover ${company.annual_turnover_usd} meets threshold.",
                        evidence_refs=[f"company:{company.id}"],
                    )
                )

        # 7. RULE_DEADLINE_LEAD_TIME
        if not opportunity.active:
            _record(
                RuleEvaluation(
                    rule_name="RULE_DEADLINE_LEAD_TIME",
                    passed=False,
                    severity="hard_fail",
                    reason="Opportunity is no longer active.",
                    evidence_refs=[f"opportunity:{opportunity.notice_id}"],
                )
            )
        elif opportunity.response_deadline is not None:
            dl = opportunity.response_deadline
            if dl.tzinfo is None:
                dl = dl.replace(tzinfo=UTC)
            cutoff = now_dt + timedelta(days=int(self.policy["min_lead_days"]))
            if dl <= cutoff:
                _record(
                    RuleEvaluation(
                        rule_name="RULE_DEADLINE_LEAD_TIME",
                        passed=False,
                        severity="hard_fail",
                        reason=(
                            f"Response deadline {dl.date().isoformat()} provides fewer than "
                            f"{self.policy['min_lead_days']} lead days."
                        ),
                        evidence_refs=[f"opportunity:{opportunity.notice_id}"],
                    )
                )
            else:
                _record(
                    RuleEvaluation(
                        rule_name="RULE_DEADLINE_LEAD_TIME",
                        passed=True,
                        severity="pass",
                        reason=f"Response deadline {dl.date().isoformat()} meets lead-time rule.",
                        evidence_refs=[f"opportunity:{opportunity.notice_id}"],
                    )
                )

        eligible = len(hard_failures) == 0
        if not eligible:
            overall = "DISQUALIFIED"
        elif warnings:
            overall = "ELIGIBLE_WITH_WARNINGS"
        else:
            overall = "ELIGIBLE"

        return EligibilityResult(
            eligible=eligible,
            overall_status=overall,
            hard_failures=hard_failures,
            warnings=warnings,
            passed_rules=passed_rules,
            policy_version=self.policy["policy_version"],
        )
