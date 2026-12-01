"""Convergence Guard 3-branch qualification state machine (>0.70 / 0.50-0.70 / <0.50)."""

from __future__ import annotations

import enum
import re
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from pydantic import BaseModel, Field

from app.models.company import (
    CompanyCapability,
    CompanyCertification,
    CompanyProfile,
    EvidenceDocument,
)
from app.models.opportunity import Opportunity
from app.services.retrieval.embeddings import tokenize_procurement
from app.services.rules.eligibility import EligibilityResult

PROCEED_THRESHOLD = Decimal("0.70")
CRITIQUE_FLOOR = Decimal("0.50")
MAX_RETRIES = 2

_MANDATORY_RE = re.compile(r"\b(shall|must|is required to|mandatory|required)\b", re.IGNORECASE)


class RequirementStatusEnum(str, enum.Enum):
    """Exact requirement classification statuses."""

    VERIFIED = "VERIFIED"
    NOT_SATISFIED = "NOT_SATISFIED"
    UNKNOWN = "UNKNOWN"
    HUMAN_DECISION_REQUIRED = "HUMAN_DECISION_REQUIRED"


class ConvergenceBranchEnum(str, enum.Enum):
    """Three deterministic Convergence Guard branches."""

    PROCEED = "proceed"
    CRITIQUE_RERETRIEVE = "critique_reretrieve"
    HUMAN_ESCALATION = "human_escalation"


class RequirementCheck(BaseModel):
    """Single requirement verification item."""

    req_id: str
    text: str
    mandatory: bool
    status: RequirementStatusEnum
    gap_kind: str  # none | missing_document | capability_gap | conflict
    confidence: Decimal
    evidence_fact_ids: list[str] = Field(default_factory=list)
    rationale: str


class ConvergenceReport(BaseModel):
    """Governed qualification report produced by the Convergence Guard."""

    branch: ConvergenceBranchEnum
    initial_branch: ConvergenceBranchEnum
    confidence_score: Decimal
    retries_used: int
    max_retries: int
    conflicts: list[str] = Field(default_factory=list)
    requirements: list[RequirementCheck] = Field(default_factory=list)
    critique_trace: list[dict[str, Any]] = Field(default_factory=list)
    recommended_action: str  # pursue | hold | no_bid | human_review


def _extract_candidate_clauses(
    opportunity: Opportunity,
    attachments_text: str,
) -> list[tuple[str, str, bool]]:
    """Extract requirement clauses deterministically from opportunity & attachments."""
    combined = f"{opportunity.description_text or ''}\n{attachments_text or ''}"
    sentences = [
        s.strip()
        for s in re.split(r"(?<=[.!?\n])\s+", combined)
        if len(s.strip()) >= 15
    ]
    clauses: list[tuple[str, str, bool]] = []
    for idx, sent in enumerate(sentences[:12], start=1):
        mandatory = bool(_MANDATORY_RE.search(sent))
        if mandatory or idx <= 3:
            clauses.append((f"REQ-{idx:02d}", sent[:280], mandatory))

    if not clauses:
        clauses.append(
            (
                "REQ-01",
                f"Deliver scope for {opportunity.title} under NAICS {opportunity.naics_code or 'unspecified'}.",
                True,
            )
        )
    return clauses


class ConvergenceGuard:
    """Routes qualification through Proceed (>0.70), Critique (0.50-0.70), or Escalate (<0.50)."""

    def __init__(
        self,
        *,
        proceed_threshold: Decimal = PROCEED_THRESHOLD,
        critique_floor: Decimal = CRITIQUE_FLOOR,
        max_retries: int = MAX_RETRIES,
    ) -> None:
        self.proceed_threshold = proceed_threshold
        self.critique_floor = critique_floor
        self.max_retries = max_retries

    def evaluate(
        self,
        *,
        company: CompanyProfile,
        documents: list[EvidenceDocument],
        certifications: list[CompanyCertification],
        capabilities: list[CompanyCapability],
        opportunity: Opportunity,
        eligibility: EligibilityResult,
        attachments_text: str = "",
        fact_ids_by_entity: dict[str, str] | None = None,
    ) -> ConvergenceReport:
        """Evaluate evidence coverage, detect conflicts, and run bounded critique if needed."""
        fact_map = fact_ids_by_entity or {}
        conflicts: list[str] = []

        # Detect profile-vs-vault conflicts (e.g., active cert linked to expired doc)
        doc_by_id = {doc.id: doc for doc in documents}
        for cert in certifications:
            if cert.is_active and cert.evidence_document_id in doc_by_id:
                linked_doc = doc_by_id[cert.evidence_document_id]
                if linked_doc.verification_status == "expired":
                    conflicts.append(
                        f"Conflict: certification '{cert.cert_name}' marked active, "
                        f"but linked vault document '{linked_doc.title}' is expired."
                    )

        # Build primary evidence corpus (capabilities + verified document titles/summaries)
        primary_snippets: list[tuple[str, str]] = []
        if company.capabilities_summary:
            primary_snippets.append(
                (fact_map.get(str(company.id), f"company:{company.id}"), company.capabilities_summary)
            )
        for cap in capabilities:
            if cap.evidence_document_id is not None:
                primary_snippets.append(
                    (
                        fact_map.get(str(cap.id), f"capability:{cap.id}"),
                        f"{cap.name} {cap.description}",
                    )
                )
        for doc in documents:
            if doc.verification_status == "verified":
                primary_snippets.append(
                    (
                        fact_map.get(str(doc.id), f"doc:{doc.id}"),
                        f"{doc.title} {doc.extracted_text[:600]}",
                    )
                )

        # Secondary snippets unlocked during Critique & Re-retrieval (unverified caps + full doc text + services)
        secondary_snippets: list[tuple[str, str]] = list(primary_snippets)
        for cap in capabilities:
            secondary_snippets.append(
                (
                    fact_map.get(str(cap.id), f"capability:{cap.id}"),
                    f"{cap.name} {cap.description} {' '.join(cap.naics_codes or [])}",
                )
            )
        for doc in documents:
            if doc.verification_status == "verified":
                secondary_snippets.append(
                    (
                        fact_map.get(str(doc.id), f"doc:{doc.id}"),
                        f"{doc.title} {doc.extracted_text}",
                    )
                )
        if company.services:
            secondary_snippets.append(
                (fact_map.get(str(company.id), f"company:{company.id}"), " ".join(company.services))
            )

        clauses = _extract_candidate_clauses(opportunity, attachments_text)

        def _score_clauses(
            snippets: list[tuple[str, str]],
        ) -> tuple[list[RequirementCheck], Decimal]:
            checks: list[RequirementCheck] = []
            for req_id, text, mandatory in clauses:
                req_tokens = {t for t in tokenize_procurement(text) if len(t) >= 3}
                best_ratio = 0.0
                matched_refs: list[str] = []
                for ref_id, snip in snippets:
                    snip_tokens = set(tokenize_procurement(snip))
                    if not req_tokens:
                        continue
                    overlap = len(req_tokens & snip_tokens) / len(req_tokens)
                    if overlap > best_ratio:
                        best_ratio = overlap
                    if overlap >= 0.25 and ref_id not in matched_refs:
                        matched_refs.append(ref_id)

                if not eligibility.eligible and any(
                    kw in text.lower() for kw in ("naics", "set-aside", "iso", "sam", "cmmc", "fedramp")
                ):
                    checks.append(
                        RequirementCheck(
                            req_id=req_id,
                            text=text,
                            mandatory=mandatory,
                            status=RequirementStatusEnum.NOT_SATISFIED,
                            gap_kind="capability_gap",
                            confidence=Decimal("0.9000"),
                            evidence_fact_ids=matched_refs,
                            rationale="Deterministic eligibility rule failure on this requirement.",
                        )
                    )
                elif best_ratio >= 0.45 and matched_refs:
                    checks.append(
                        RequirementCheck(
                            req_id=req_id,
                            text=text,
                            mandatory=mandatory,
                            status=RequirementStatusEnum.VERIFIED,
                            gap_kind="none",
                            confidence=Decimal(str(round(min(0.98, 0.55 + best_ratio * 0.45), 4))),
                            evidence_fact_ids=matched_refs,
                            rationale="Grounded in verified company evidence.",
                        )
                    )
                elif not documents:
                    checks.append(
                        RequirementCheck(
                            req_id=req_id,
                            text=text,
                            mandatory=mandatory,
                            status=RequirementStatusEnum.UNKNOWN,
                            gap_kind="missing_document",
                            confidence=Decimal("0.3000"),
                            evidence_fact_ids=[],
                            rationale="Missing supporting evidence document in vault.",
                        )
                    )
                elif best_ratio >= 0.20:
                    checks.append(
                        RequirementCheck(
                            req_id=req_id,
                            text=text,
                            mandatory=mandatory,
                            status=RequirementStatusEnum.HUMAN_DECISION_REQUIRED,
                            gap_kind="missing_document",
                            confidence=Decimal(str(round(0.45 + best_ratio * 0.3, 4))),
                            evidence_fact_ids=matched_refs,
                            rationale="Partial evidence match; human confirmation required.",
                        )
                    )
                else:
                    checks.append(
                        RequirementCheck(
                            req_id=req_id,
                            text=text,
                            mandatory=mandatory,
                            status=RequirementStatusEnum.NOT_SATISFIED,
                            gap_kind="capability_gap",
                            confidence=Decimal("0.2500"),
                            evidence_fact_ids=[],
                            rationale="No matching capability or evidence found in company vault.",
                        )
                    )

            avg_conf = (
                sum((c.confidence for c in checks), Decimal("0")) / Decimal(len(checks))
            ).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            if not eligibility.eligible:
                avg_conf = min(avg_conf, Decimal("0.4500"))
            return checks, avg_conf

        checks, confidence = _score_clauses(primary_snippets)
        initial_branch = self._classify_branch(confidence, conflicts)
        branch = initial_branch
        retries_used = 0
        critique_trace: list[dict[str, Any]] = [
            {
                "pass": 0,
                "confidence": str(confidence),
                "branch": initial_branch.value,
                "conflicts": list(conflicts),
            }
        ]

        if initial_branch == ConvergenceBranchEnum.CRITIQUE_RERETRIEVE:
            while retries_used < self.max_retries:
                retries_used += 1
                checks, confidence = _score_clauses(secondary_snippets)
                next_branch = self._classify_branch(confidence, conflicts)
                critique_trace.append(
                    {
                        "pass": retries_used,
                        "action": "expanded_reretrieve_full_vault",
                        "confidence": str(confidence),
                        "branch": next_branch.value,
                    }
                )
                if next_branch == ConvergenceBranchEnum.PROCEED:
                    branch = ConvergenceBranchEnum.PROCEED
                    break
            else:
                # Retries exhausted without crossing >0.70 & zero conflicts -> escalate
                branch = ConvergenceBranchEnum.HUMAN_ESCALATION

        if not eligibility.eligible:
            recommended_action = "no_bid"
        elif branch == ConvergenceBranchEnum.PROCEED:
            recommended_action = "pursue"
        else:
            recommended_action = "human_review"

        return ConvergenceReport(
            branch=branch,
            initial_branch=initial_branch,
            confidence_score=confidence,
            retries_used=retries_used,
            max_retries=self.max_retries,
            conflicts=conflicts,
            requirements=checks,
            critique_trace=critique_trace,
            recommended_action=recommended_action,
        )

    def _classify_branch(
        self, confidence: Decimal, conflicts: list[str]
    ) -> ConvergenceBranchEnum:
        if confidence > self.proceed_threshold and not conflicts:
            return ConvergenceBranchEnum.PROCEED
        if confidence >= self.critique_floor or (conflicts and confidence >= self.critique_floor):
            return ConvergenceBranchEnum.CRITIQUE_RERETRIEVE
        return ConvergenceBranchEnum.HUMAN_ESCALATION
