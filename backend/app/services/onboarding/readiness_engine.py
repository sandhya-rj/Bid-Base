"""6 independently measurable, deterministic enterprise readiness indicators."""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.company import (
    CompanyCapability,
    CompanyCertification,
    CompanyProfile,
    EvidenceDocument,
)
from app.models.kg_canonical import EntityResolutionCandidate, KnowledgeConflict
from app.models.onboarding import (
    CompanyAddress,
    CompanyClassification,
    CompanyFinancialRecord,
    CompanyLegalEntity,
    CompanyOffering,
    CompanyPastPerformance,
    CompanyPersonnel,
    ComplianceRuleConfig,
)
from app.services.onboarding.enrichment import validate_cage, validate_uei


async def compute_enterprise_readiness(
    db: AsyncSession,
    workspace_id: uuid.UUID,
) -> dict[str, Any]:
    """Compute the 6 independent readiness indicators (never an arbitrary single 0-100 score)."""
    today = date.today()
    warn_cutoff = today + timedelta(days=90)

    profile = (
        await db.execute(
            select(CompanyProfile).where(CompanyProfile.workspace_id == workspace_id)
        )
    ).scalar_one_or_none()

    if profile is None:
        return {
            "workspace_id": str(workspace_id),
            "profile_completeness_pct": 0.0,
            "legal_identity_verification": "UNVERIFIED",
            "legal_identity_checks": {
                "uei_valid": False,
                "cage_valid": False,
                "sam_active": False,
                "external_confirmed": False,
            },
            "document_verification_coverage_pct": 0.0,
            "evidence_backed_claim_coverage_pct": 0.0,
            "deterministic_compliance_readiness": "FAIL",
            "compliance_rule_results": [
                {
                    "rule_code": "COMPANY_PROFILE_PRESENT",
                    "rule_name": "Company Profile Present",
                    "status": "FAIL",
                    "detail": "No company profile has been created yet.",
                }
            ],
            "expiry_warnings": [],
            "unresolved_conflicts_and_ambiguities_count": 0,
            "open_conflicts_count": 0,
            "pending_entity_resolutions_count": 0,
            "counts": {
                "documents": 0,
                "certifications": 0,
                "capabilities": 0,
                "past_performance": 0,
                "financial_records": 0,
                "legal_entities": 0,
                "addresses": 0,
                "classifications": 0,
                "offerings": 0,
                "personnel": 0,
            },
        }

    # Fetch active (non-archived) records
    docs = (
        await db.execute(
            select(EvidenceDocument).where(
                EvidenceDocument.workspace_id == workspace_id,
                EvidenceDocument.is_current.is_(True),
                EvidenceDocument.archived_at.is_(None),
            )
        )
    ).scalars().all()
    certs = (
        await db.execute(
            select(CompanyCertification).where(
                CompanyCertification.company_id == profile.id,
                CompanyCertification.archived_at.is_(None),
            )
        )
    ).scalars().all()
    caps = (
        await db.execute(
            select(CompanyCapability).where(
                CompanyCapability.company_id == profile.id,
                CompanyCapability.archived_at.is_(None),
            )
        )
    ).scalars().all()
    legal_entities = (
        await db.execute(
            select(CompanyLegalEntity).where(
                CompanyLegalEntity.workspace_id == workspace_id,
                CompanyLegalEntity.archived_at.is_(None),
            )
        )
    ).scalars().all()
    addresses = (
        await db.execute(
            select(CompanyAddress).where(
                CompanyAddress.workspace_id == workspace_id,
                CompanyAddress.archived_at.is_(None),
            )
        )
    ).scalars().all()
    classifications = (
        await db.execute(
            select(CompanyClassification).where(
                CompanyClassification.workspace_id == workspace_id,
                CompanyClassification.archived_at.is_(None),
            )
        )
    ).scalars().all()
    financials = (
        await db.execute(
            select(CompanyFinancialRecord).where(
                CompanyFinancialRecord.workspace_id == workspace_id,
                CompanyFinancialRecord.archived_at.is_(None),
            )
        )
    ).scalars().all()
    offerings = (
        await db.execute(
            select(CompanyOffering).where(
                CompanyOffering.workspace_id == workspace_id,
                CompanyOffering.archived_at.is_(None),
            )
        )
    ).scalars().all()
    personnel = (
        await db.execute(
            select(CompanyPersonnel).where(
                CompanyPersonnel.workspace_id == workspace_id,
                CompanyPersonnel.archived_at.is_(None),
            )
        )
    ).scalars().all()
    past_perf = (
        await db.execute(
            select(CompanyPastPerformance).where(
                CompanyPastPerformance.workspace_id == workspace_id,
                CompanyPastPerformance.archived_at.is_(None),
            )
        )
    ).scalars().all()

    open_conflicts = (
        await db.execute(
            select(func.count(KnowledgeConflict.id)).where(
                KnowledgeConflict.workspace_id == workspace_id,
                KnowledgeConflict.status == "open",
            )
        )
    ).scalar_one()
    pending_er = (
        await db.execute(
            select(func.count(EntityResolutionCandidate.id)).where(
                EntityResolutionCandidate.workspace_id == workspace_id,
                EntityResolutionCandidate.status == "pending",
            )
        )
    ).scalar_one()

    # 1. Profile Completeness (%) across 8 enterprise onboarding pillars
    pillars = [
        bool(profile.legal_name.strip()),
        validate_uei(profile.uei) and validate_cage(profile.cage_code),
        len(addresses) > 0 or len(profile.geographies) > 0,
        len(classifications) > 0 or len(profile.naics_codes) > 0,
        len(financials) > 0 or profile.annual_turnover_usd > 0,
        len(caps) > 0 or len(offerings) > 0 or len(past_perf) > 0,
        len(docs) > 0,
        len(certs) > 0 or len(personnel) > 0,
    ]
    profile_completeness_pct = round((sum(1 for p in pillars if p) / len(pillars)) * 100.0, 1)

    # 2. Legal Identity Verification
    uei_ok = validate_uei(profile.uei)
    cage_ok = validate_cage(profile.cage_code)
    sam_ok = bool(profile.sam_registered and (profile.sam_expiry_date is None or profile.sam_expiry_date >= today))
    ext_confirmed = any(le.verification_status == "VERIFIED" for le in legal_entities)
    if uei_ok and cage_ok and sam_ok and ext_confirmed:
        legal_status = "VERIFIED"
    elif uei_ok or cage_ok or sam_ok:
        legal_status = "PARTIAL"
    else:
        legal_status = "UNVERIFIED"

    # 3. Document Verification Coverage (%)
    if docs:
        verified_docs = sum(
            1
            for d in docs
            if d.sha256_hash
            and d.extraction_status == "completed"
            and (d.expiry_date is None or d.expiry_date >= today)
        )
        doc_cov_pct = round((verified_docs / len(docs)) * 100.0, 1)
    else:
        doc_cov_pct = 0.0

    # 4. Evidence-Backed Claim Coverage (%)
    total_claims = len(certs) + len(caps) + len(financials) + len(past_perf)
    if total_claims > 0:
        backed = (
            sum(1 for c in certs if c.evidence_document_id is not None and (c.provenance_page or 0) >= 1)
            + sum(1 for c in caps if c.evidence_document_id is not None)
            + sum(1 for f in financials if f.evidence_document_id is not None)
            + sum(1 for p in past_perf if p.evidence_document_id is not None)
        )
        claim_cov_pct = round((backed / total_claims) * 100.0, 1)
    else:
        claim_cov_pct = 0.0

    # 5. Deterministic Compliance Readiness & 30/60/90-day Expiry Warnings
    expiry_warnings: list[dict[str, Any]] = []
    if profile.sam_expiry_date and profile.sam_expiry_date <= warn_cutoff:
        days_left = (profile.sam_expiry_date - today).days
        expiry_warnings.append(
            {
                "entity_type": "Registration",
                "name": "SAM.gov Entity Registration",
                "expiry_date": profile.sam_expiry_date.isoformat(),
                "days_remaining": days_left,
                "severity": "expired" if days_left < 0 else ("30d" if days_left <= 30 else ("60d" if days_left <= 60 else "90d")),
            }
        )
    for cert in certs:
        if cert.expiry_date and cert.expiry_date <= warn_cutoff:
            days_left = (cert.expiry_date - today).days
            expiry_warnings.append(
                {
                    "entity_type": "Certification",
                    "name": cert.cert_name,
                    "expiry_date": cert.expiry_date.isoformat(),
                    "days_remaining": days_left,
                    "severity": "expired" if days_left < 0 else ("30d" if days_left <= 30 else ("60d" if days_left <= 60 else "90d")),
                }
            )
    for doc in docs:
        if doc.expiry_date and doc.expiry_date <= warn_cutoff:
            days_left = (doc.expiry_date - today).days
            expiry_warnings.append(
                {
                    "entity_type": "EvidenceDocument",
                    "name": doc.title,
                    "expiry_date": doc.expiry_date.isoformat(),
                    "days_remaining": days_left,
                    "severity": "expired" if days_left < 0 else ("30d" if days_left <= 30 else ("60d" if days_left <= 60 else "90d")),
                }
            )

    custom_rules = (
        await db.execute(
            select(ComplianceRuleConfig).where(
                ComplianceRuleConfig.workspace_id == workspace_id,
                ComplianceRuleConfig.is_enabled.is_(True),
            )
        )
    ).scalars().all()

    rule_results: list[dict[str, Any]] = [
        {
            "rule_code": "FAR_52_204_7_SAM_ACTIVE",
            "rule_name": "Active SAM.gov Registration & UEI",
            "status": "PASS" if (uei_ok and sam_ok) else "FAIL",
            "detail": "UEI and active SAM.gov registration verified." if (uei_ok and sam_ok) else "Valid 12-char UEI and non-expired SAM.gov registration required.",
        },
        {
            "rule_code": "NO_ACTIVE_EXCLUSIONS",
            "rule_name": "Zero Active Exclusions / Debarment",
            "status": "FAIL" if profile.exclusion_flags else "PASS",
            "detail": f"Active exclusions: {profile.exclusion_flags}" if profile.exclusion_flags else "No exclusion flags recorded.",
        },
        {
            "rule_code": "VAULT_EVIDENCE_NON_EXPIRED",
            "rule_name": "Non-Expired Certifications & Evidence",
            "status": "FAIL" if any(w["days_remaining"] < 0 for w in expiry_warnings) else ("WARN" if expiry_warnings else "PASS"),
            "detail": f"{len(expiry_warnings)} expiry warning(s) within 90 days." if expiry_warnings else "All tracked registrations and certifications are current.",
        },
        {
            "rule_code": "ZERO_UNRESOLVED_CONFLICTS",
            "rule_name": "No Open Cross-Document Conflicts",
            "status": "WARN" if (open_conflicts + pending_er) > 0 else "PASS",
            "detail": f"{open_conflicts} conflict(s) and {pending_er} ambiguous entity pair(s) pending." if (open_conflicts + pending_er) > 0 else "All facts and entities reconciled.",
        },
    ]

    for cr in custom_rules:
        if cr.rule_code == "MIN_ANNUAL_TURNOVER_USD":
            min_val = float(cr.config_json.get("min_usd", 0))
            ok = float(profile.annual_turnover_usd) >= min_val
            rule_results.append(
                {
                    "rule_code": cr.rule_code,
                    "rule_name": cr.rule_name,
                    "status": "PASS" if ok else ("FAIL" if cr.severity == "fail" else "WARN"),
                    "detail": f"Annual turnover ${profile.annual_turnover_usd} vs threshold ${min_val:,.2f}.",
                }
            )

    if any(r["status"] == "FAIL" for r in rule_results):
        compliance_status = "FAIL"
    elif any(r["status"] == "WARN" for r in rule_results):
        compliance_status = "WARN"
    else:
        compliance_status = "PASS"

    return {
        "workspace_id": str(workspace_id),
        "profile_completeness_pct": profile_completeness_pct,
        "legal_identity_verification": legal_status,
        "legal_identity_checks": {
            "uei_valid": uei_ok,
            "cage_valid": cage_ok,
            "sam_active": sam_ok,
            "external_confirmed": ext_confirmed,
        },
        "document_verification_coverage_pct": doc_cov_pct,
        "evidence_backed_claim_coverage_pct": claim_cov_pct,
        "deterministic_compliance_readiness": compliance_status,
        "compliance_rule_results": rule_results,
        "expiry_warnings": expiry_warnings,
        "unresolved_conflicts_and_ambiguities_count": int(open_conflicts + pending_er),
        "open_conflicts_count": int(open_conflicts),
        "pending_entity_resolutions_count": int(pending_er),
        "counts": {
            "documents": len(docs),
            "certifications": len(certs),
            "capabilities": len(caps),
            "past_performance": len(past_perf),
            "financial_records": len(financials),
            "legal_entities": len(legal_entities),
            "addresses": len(addresses),
            "classifications": len(classifications),
            "offerings": len(offerings),
            "personnel": len(personnel),
        },
    }
