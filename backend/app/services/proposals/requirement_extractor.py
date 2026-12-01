"""Mandatory/optional requirement decomposer and capability mapper."""

from __future__ import annotations

import re
from typing import Any

from app.models.company import CompanyCapability, EvidenceDocument
from app.models.opportunity import Opportunity
from app.services.retrieval.embeddings import tokenize_procurement

_MANDATORY_RE = re.compile(
    r"\b(shall|must|is required to|mandatory|required|offerors are to)\b",
    re.IGNORECASE,
)
_OPTIONAL_RE = re.compile(r"\b(should|may|desirable|optional)\b", re.IGNORECASE)


def _classify_category(text: str) -> str:
    lower = text.lower()
    if any(k in lower for k in ("evaluate", "factor", "award", "best value", "lpta")):
        return "evaluation"
    if any(k in lower for k in ("sam", "naics", "set-aside", "iso", "fedramp", "cmmc", "far ")):
        return "compliance"
    if any(k in lower for k in ("sla", "deliverable", "schedule", "transition", "staff", "key personnel")):
        return "operational"
    return "technical"


def _best_match(
    req_tokens: set[str],
    capabilities: list[CompanyCapability],
    documents: list[EvidenceDocument],
) -> tuple[str, Any, Any, str]:
    best_cap = None
    best_cap_score = 0.0
    for cap in capabilities:
        cap_tokens = set(
            tokenize_procurement(f"{cap.name} {cap.description} {' '.join(cap.naics_codes or [])}")
        )
        if req_tokens and cap_tokens:
            score = len(req_tokens & cap_tokens) / len(req_tokens)
            if score > best_cap_score:
                best_cap_score = score
                best_cap = cap

    best_doc = None
    best_doc_score = 0.0
    for doc in documents:
        if doc.verification_status != "verified":
            continue
        doc_tokens = set(
            tokenize_procurement(f"{doc.title} {doc.extracted_text[:1000]}")
        )
        if req_tokens and doc_tokens:
            score = len(req_tokens & doc_tokens) / len(req_tokens)
            if score > best_doc_score:
                best_doc_score = score
                best_doc = doc

    if best_cap is not None and best_cap_score >= 0.25:
        doc_id = best_cap.evidence_document_id or (best_doc.id if best_doc else None)
        return "existing_capability", best_cap.id, doc_id, "COMPLIANT"
    if best_doc is not None and best_doc_score >= 0.25:
        return "existing_capability", None, best_doc.id, "COMPLIANT"
    if best_cap_score >= 0.12 or best_doc_score >= 0.12:
        return (
            "new_build",
            best_cap.id if best_cap else None,
            best_doc.id if best_doc else None,
            "PARTIAL",
        )
    return "partner", None, None, "GAP"


def decompose_opportunity_requirements(
    opportunity: Opportunity,
    attachments_text: str,
    capabilities: list[CompanyCapability],
    documents: list[EvidenceDocument],
) -> list[dict[str, Any]]:
    """Decompose tender description + attachments into traceable SolutionRequirements."""
    combined = f"{opportunity.description_text or ''}\n{attachments_text or ''}"
    raw_sentences = [
        s.strip()
        for s in re.split(r"(?<=[.!?\n])\s+", combined)
        if len(s.strip()) >= 15
    ]

    items: list[dict[str, Any]] = []
    l_idx = 1
    m_idx = 1
    pws_idx = 1

    for sent in raw_sentences[:15]:
        is_mandatory = bool(_MANDATORY_RE.search(sent))
        is_optional = bool(_OPTIONAL_RE.search(sent)) and not is_mandatory
        if not (is_mandatory or is_optional) and len(items) >= 4:
            continue

        category = _classify_category(sent)
        if category == "evaluation":
            req_code = f"M-{m_idx}.1"
            clause_ref = f"Section M / {req_code}"
            m_idx += 1
        elif category == "compliance":
            req_code = f"L-{l_idx}.1"
            clause_ref = f"Section L / {req_code}"
            l_idx += 1
        else:
            req_code = f"PWS-{pws_idx}.1"
            clause_ref = f"PWS / {req_code}"
            pws_idx += 1

        req_tokens = {t for t in tokenize_procurement(sent) if len(t) >= 3}
        strategy, cap_id, doc_id, status = _best_match(
            req_tokens, capabilities, documents
        )
        items.append(
            {
                "req_code": req_code,
                "category": category,
                "mandatory": not is_optional,
                "requirement_text": sent[:1000],
                "source_clause_ref": clause_ref,
                "mapping_strategy": strategy,
                "mapped_capability_id": cap_id,
                "mapped_document_id": doc_id,
                "compliance_status": status,
                "notes": "",
            }
        )

    # Always ensure baseline solicitation compliance rows exist
    if not any(i["category"] == "compliance" for i in items):
        reg_doc = next(
            (
                d
                for d in documents
                if d.doc_type == "registration" and d.verification_status == "verified"
            ),
            None,
        )
        items.append(
            {
                "req_code": f"L-{l_idx}.1",
                "category": "compliance",
                "mandatory": True,
                "requirement_text": (
                    f"Offeror shall maintain active SAM.gov registration (FAR 52.204-7) "
                    f"and NAICS {opportunity.naics_code or 'alignment'}."
                ),
                "source_clause_ref": f"FAR 52.204-7 / L-{l_idx}.1",
                "mapping_strategy": "existing_capability" if reg_doc else "new_build",
                "mapped_capability_id": None,
                "mapped_document_id": reg_doc.id if reg_doc else None,
                "compliance_status": "COMPLIANT" if reg_doc else "GAP",
                "notes": "",
            }
        )

    if len(items) < 2:
        items.append(
            {
                "req_code": f"PWS-{pws_idx}.1",
                "category": "technical",
                "mandatory": True,
                "requirement_text": f"Deliver core scope for {opportunity.title}.",
                "source_clause_ref": f"PWS / PWS-{pws_idx}.1",
                "mapping_strategy": "existing_capability" if capabilities else "new_build",
                "mapped_capability_id": capabilities[0].id if capabilities else None,
                "mapped_document_id": documents[0].id if documents else None,
                "compliance_status": "COMPLIANT" if capabilities else "PARTIAL",
                "notes": "",
            }
        )

    return items
