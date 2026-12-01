"""Deterministic company readiness, expiry, and missing-document checker."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from app.models.company import (
    CompanyCapability,
    CompanyCertification,
    CompanyProfile,
    EvidenceDocument,
)

REQUIRED_DOC_TYPES = ("registration", "financial", "past_performance")
EXPIRY_WARNING_DAYS = 30


def evaluate_company_readiness(
    company: CompanyProfile,
    documents: list[EvidenceDocument],
    certifications: list[CompanyCertification],
    capabilities: list[CompanyCapability],
    as_of: date | None = None,
) -> dict[str, Any]:
    """Evaluate deterministic supplier federal readiness without LLM inference."""
    today = as_of or date.today()
    warn_cutoff = today + timedelta(days=EXPIRY_WARNING_DAYS)
    flags: list[dict[str, Any]] = []
    penalty = 0

    # 1. SAM registration & expiry
    if not company.sam_registered:
        flags.append(
            {
                "code": "SAM_NOT_REGISTERED",
                "severity": "critical",
                "message": "Active SAM.gov registration is required prior to offer/award (FAR 52.204-7).",
                "entity_type": "company",
                "entity_id": str(company.id),
            }
        )
        penalty += 25
    elif company.sam_expiry_date is not None:
        if company.sam_expiry_date < today:
            flags.append(
                {
                    "code": "SAM_EXPIRED",
                    "severity": "critical",
                    "message": f"SAM.gov registration expired on {company.sam_expiry_date.isoformat()}.",
                    "entity_type": "company",
                    "entity_id": str(company.id),
                }
            )
            penalty += 25
        elif company.sam_expiry_date <= warn_cutoff:
            flags.append(
                {
                    "code": "SAM_EXPIRING_SOON",
                    "severity": "warning",
                    "message": f"SAM.gov registration expires on {company.sam_expiry_date.isoformat()}.",
                    "entity_type": "company",
                    "entity_id": str(company.id),
                }
            )
            penalty += 5

    # 2. UEI & NAICS presence
    if not company.uei:
        flags.append(
            {
                "code": "MISSING_UEI",
                "severity": "critical",
                "message": "Unique Entity Identifier (UEI) is missing from company profile.",
                "entity_type": "company",
                "entity_id": str(company.id),
            }
        )
        penalty += 15

    if not company.naics_codes:
        flags.append(
            {
                "code": "MISSING_NAICS",
                "severity": "critical",
                "message": "At least one target NAICS code is required for opportunity matching.",
                "entity_type": "company",
                "entity_id": str(company.id),
            }
        )
        penalty += 15

    # 3. Required evidence document categories
    present_types = {doc.doc_type for doc in documents}
    for req_type in REQUIRED_DOC_TYPES:
        if req_type not in present_types:
            flags.append(
                {
                    "code": "MISSING_REQUIRED_DOCUMENT",
                    "severity": "warning",
                    "message": f"Required evidence document category '{req_type}' has not been uploaded.",
                    "entity_type": "evidence_document",
                    "entity_id": req_type,
                }
            )
            penalty += 10

    # 4. Document expiry checks
    for doc in documents:
        if doc.expiry_date is not None:
            if doc.expiry_date < today:
                flags.append(
                    {
                        "code": "EXPIRED_DOCUMENT",
                        "severity": "critical",
                        "message": f"Document '{doc.title}' ({doc.doc_type}) expired on {doc.expiry_date.isoformat()}.",
                        "entity_type": "evidence_document",
                        "entity_id": str(doc.id),
                    }
                )
                penalty += 15
            elif doc.expiry_date <= warn_cutoff:
                flags.append(
                    {
                        "code": "EXPIRING_DOCUMENT",
                        "severity": "warning",
                        "message": f"Document '{doc.title}' expires on {doc.expiry_date.isoformat()}.",
                        "entity_type": "evidence_document",
                        "entity_id": str(doc.id),
                    }
                )
                penalty += 5

    # 5. Certification expiry & provenance checks
    for cert in certifications:
        if cert.expiry_date is not None and cert.expiry_date < today:
            flags.append(
                {
                    "code": "EXPIRED_CERTIFICATION",
                    "severity": "critical",
                    "message": f"Certification '{cert.cert_name}' expired on {cert.expiry_date.isoformat()}.",
                    "entity_type": "certification",
                    "entity_id": str(cert.id),
                }
            )
            penalty += 15
        if cert.evidence_document_id is None:
            flags.append(
                {
                    "code": "UNVERIFIED_CERTIFICATION",
                    "severity": "warning",
                    "message": f"Certification '{cert.cert_name}' is not linked to a vault evidence document.",
                    "entity_type": "certification",
                    "entity_id": str(cert.id),
                }
            )
            penalty += 5

    # 6. Capability provenance checks
    for cap in capabilities:
        if cap.evidence_document_id is None:
            flags.append(
                {
                    "code": "UNVERIFIED_CAPABILITY",
                    "severity": "warning",
                    "message": f"Capability '{cap.name}' has no supporting evidence document.",
                    "entity_type": "capability",
                    "entity_id": str(cap.id),
                }
            )
            penalty += 5

    score = max(0, 100 - penalty)
    has_critical = any(f["severity"] == "critical" for f in flags)
    if has_critical:
        status = "incomplete"
    elif flags:
        status = "action_required"
    else:
        status = "ready"

    return {
        "company_id": str(company.id),
        "readiness_score": score,
        "status": status,
        "flags": flags,
        "document_count": len(documents),
        "certification_count": len(certifications),
        "capability_count": len(capabilities),
    }
