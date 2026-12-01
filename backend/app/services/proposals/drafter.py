"""Inline-cited proposal drafter and Compliance Matrix builder (zero fabrication)."""

from __future__ import annotations

from typing import Any

from app.models.company import (
    CompanyCapability,
    CompanyCertification,
    CompanyProfile,
    EvidenceDocument,
)
from app.models.opportunity import Opportunity
from app.models.proposal import SolutionPlan, SolutionRequirement

REQUIRED_SECTIONS = (
    "technical_proposal",
    "company_credentials",
    "past_performance",
    "implementation_plan",
    "compliance_matrix",
)


def _doc_citation(doc: EvidenceDocument) -> dict[str, str]:
    return {
        "ref": f"[CIT:doc:{doc.id}:{doc.title}]",
        "type": "evidence_document",
        "id": str(doc.id),
        "title": doc.title,
        "sha256_hash": doc.sha256_hash,
    }


def _clause_citation(req: SolutionRequirement) -> dict[str, str]:
    return {
        "ref": f"[CIT:clause:{req.req_code}]",
        "type": "tender_clause",
        "req_code": req.req_code,
        "clause_ref": req.source_clause_ref,
    }


def generate_cited_proposal_package(
    *,
    company: CompanyProfile,
    documents: list[EvidenceDocument],
    certifications: list[CompanyCertification],
    capabilities: list[CompanyCapability],
    opportunity: Opportunity,
    requirements: list[SolutionRequirement],
    solution_plan: SolutionPlan | None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Generate 5 inline-cited proposal sections and a traceable Compliance Matrix."""
    verified_docs = [d for d in documents if d.verification_status == "verified"]
    doc_by_id = {d.id: d for d in documents}
    pp_docs = [d for d in verified_docs if d.doc_type == "past_performance"]
    active_certs = [c for c in certifications if c.is_active]

    # 1. Technical Proposal
    tech_lines = [
        f"## Technical Approach for {opportunity.title} ({opportunity.solicitation_number or opportunity.notice_id})",
        f"{company.legal_name} proposes a governed, standards-aligned delivery approach addressing every mandatory solicitation requirement.",
    ]
    tech_cits: list[dict[str, str]] = []
    for req in requirements:
        cit = _clause_citation(req)
        tech_cits.append(cit)
        linked_doc = doc_by_id.get(req.mapped_document_id) if req.mapped_document_id else None
        if linked_doc is not None:
            doc_cit = _doc_citation(linked_doc)
            tech_cits.append(doc_cit)
            tech_lines.append(
                f"- **{req.req_code}** ({req.category}): Addressed via `{req.mapping_strategy}` "
                f"grounded in {doc_cit['ref']}. {cit['ref']}"
            )
        else:
            tech_lines.append(
                f"- **{req.req_code}** ({req.category}): Strategy `{req.mapping_strategy}`. "
                f"[GAP: upload supporting technical/compliance evidence for {req.req_code}] {cit['ref']}"
            )

    # 2. Company Credentials
    cred_lines = [
        f"## Company Credentials — {company.legal_name}",
        f"- **UEI:** {company.uei or '[GAP: UEI missing]'} | **CAGE:** {company.cage_code or 'N/A'} | "
        f"**SAM.gov Registered:** {'Active' if company.sam_registered else '[GAP: SAM.gov registration required]'}",
        f"- **NAICS Codes:** {', '.join(company.naics_codes or []) or '[GAP: NAICS missing]'}",
        f"- **Annual Turnover:** ${company.annual_turnover_usd}",
    ]
    cred_cits: list[dict[str, str]] = []
    for cert in active_certs:
        linked = doc_by_id.get(cert.evidence_document_id) if cert.evidence_document_id else None
        if linked:
            dc = _doc_citation(linked)
            cred_cits.append(dc)
            cred_lines.append(f"- **Certification:** {cert.cert_name} ({cert.cert_code or 'N/A'}) {dc['ref']}")
        else:
            cred_lines.append(
                f"- **Certification:** {cert.cert_name} [GAP: attach certificate PDF for {cert.cert_name}]"
            )
    if not active_certs:
        cred_lines.append("- [GAP: no active certifications verified in Evidence Vault]")

    # 3. Past Performance
    pp_lines = ["## Relevant Past Performance"]
    pp_cits: list[dict[str, str]] = []
    pp_caps = [c for c in capabilities if c.category == "past_performance"] or capabilities
    for cap in pp_caps:
        linked = doc_by_id.get(cap.evidence_document_id) if cap.evidence_document_id else None
        val_str = f" (${cap.past_performance_value_usd})" if cap.past_performance_value_usd else ""
        if linked:
            dc = _doc_citation(linked)
            pp_cits.append(dc)
            pp_lines.append(f"- **{cap.name}**{val_str}: {cap.description} {dc['ref']}")
        else:
            pp_lines.append(
                f"- **{cap.name}**{val_str}: {cap.description} [GAP: attach past performance CPARS/contract PDF]"
            )
    if not pp_caps and not pp_docs:
        pp_lines.append("- [GAP: no past performance references found in Company Knowledge Graph]")

    # 4. Implementation Plan
    impl_lines = ["## Implementation, WBS & Pricing Governance"]
    impl_cits: list[dict[str, str]] = []
    if solution_plan is not None:
        for wbs in solution_plan.wbs_items_json:
            impl_lines.append(
                f"- **{wbs.get('wbs_code', 'WBS')} — {wbs.get('title', 'Work Package')}**: "
                f"Milestone `{wbs.get('milestone', 'TBD')}`, Owner `{wbs.get('owner', 'Delivery Lead')}`."
            )
        impl_lines.append(
            f"- **Exact Decimal Cost Rollup:** Total Cost `${solution_plan.total_cost_usd}`, "
            f"Target Price `${solution_plan.target_price_usd}`, "
            f"Margin `{solution_plan.actual_margin_pct}%`, "
            f"FAR 52.219-14 Compliant: `{solution_plan.far_52_219_14_compliant}`. "
            f"[CIT:plan:{solution_plan.id}]"
        )
    else:
        impl_lines.append("- [GAP: complete Stage 5 Solution Plan & Decimal Costing]")

    for req in requirements:
        if req.category == "operational":
            cit = _clause_citation(req)
            impl_cits.append(cit)
            impl_lines.append(f"- Operational alignment for {req.req_code}: {cit['ref']}")

    # 5. Compliance Matrix
    matrix: list[dict[str, Any]] = []
    matrix_lines = ["## Solicitation Compliance Matrix"]
    for req in requirements:
        section_target = (
            "company_credentials"
            if req.category == "compliance"
            else ("implementation_plan" if req.category == "operational" else "technical_proposal")
        )
        linked_doc = doc_by_id.get(req.mapped_document_id) if req.mapped_document_id else None
        citation_label = (
            f"[CIT:doc:{linked_doc.id}:{linked_doc.title}]"
            if linked_doc
            else f"[GAP:missing_evidence:{req.req_code}]"
        )
        matrix.append(
            {
                "req_code": req.req_code,
                "mandatory": req.mandatory,
                "category": req.category,
                "source_clause_ref": req.source_clause_ref,
                "requirement_text": req.requirement_text,
                "proposal_section": section_target,
                "mapping_strategy": req.mapping_strategy,
                "evidence_doc_id": str(req.mapped_document_id) if req.mapped_document_id else None,
                "citation_label": citation_label,
                "compliance_status": req.compliance_status,
            }
        )
        matrix_lines.append(
            f"- `{req.req_code}` | {req.source_clause_ref} -> `{section_target}` | "
            f"Status: `{req.compliance_status}` | {citation_label}"
        )

    sections: dict[str, Any] = {
        "technical_proposal": {
            "title": "Technical Proposal",
            "content": "\n".join(tech_lines),
            "citations": tech_cits,
        },
        "company_credentials": {
            "title": "Company Credentials",
            "content": "\n".join(cred_lines),
            "citations": cred_cits,
        },
        "past_performance": {
            "title": "Past Performance",
            "content": "\n".join(pp_lines),
            "citations": pp_cits,
        },
        "implementation_plan": {
            "title": "Implementation Plan",
            "content": "\n".join(impl_lines),
            "citations": impl_cits,
        },
        "compliance_matrix": {
            "title": "Compliance Matrix",
            "content": "\n".join(matrix_lines),
            "citations": [_clause_citation(r) for r in requirements],
        },
    }
    return sections, matrix
