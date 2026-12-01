"""DOCX, PDF, and XLSX submission bundle exporters for Bid Base."""

from __future__ import annotations

from io import BytesIO
from typing import Any

import openpyxl
from docx import Document
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models.company import CompanyProfile
from app.models.opportunity import Opportunity
from app.models.proposal import ProposalPackage, SolutionPlan, SolutionRequirement


def export_proposal_docx(
    package: ProposalPackage,
    opportunity: Opportunity,
    company: CompanyProfile,
    solution_plan: SolutionPlan | None,
) -> bytes:
    """Render a submission-ready Word (.docx) proposal bundle."""
    doc = Document()
    doc.add_heading(f"Bid Base Proposal Package — {opportunity.title}", level=0)
    doc.add_paragraph(
        f"Offeror: {company.legal_name} (UEI: {company.uei or 'N/A'}) | "
        f"Solicitation: {opportunity.solicitation_number or opportunity.notice_id} | "
        f"Version: v{package.version_number} | Status: {package.status}"
    )

    for key in (
        "technical_proposal",
        "company_credentials",
        "past_performance",
        "implementation_plan",
    ):
        sec = package.sections_json.get(key) or {}
        doc.add_heading(sec.get("title", key.replace("_", " ").title()), level=1)
        for line in str(sec.get("content") or "").splitlines():
            if line.strip():
                doc.add_paragraph(line.strip())

    doc.add_heading("Compliance Matrix", level=1)
    matrix = package.compliance_matrix_json or []
    if matrix:
        tbl = doc.add_table(rows=1, cols=5)
        hdr = tbl.rows[0].cells
        hdr[0].text = "Req Code"
        hdr[1].text = "Clause"
        hdr[2].text = "Section"
        hdr[3].text = "Status"
        hdr[4].text = "Citation / Evidence"
        for row in matrix:
            cells = tbl.add_row().cells
            cells[0].text = str(row.get("req_code", ""))
            cells[1].text = str(row.get("source_clause_ref", ""))
            cells[2].text = str(row.get("proposal_section", ""))
            cells[3].text = str(row.get("compliance_status", ""))
            cells[4].text = str(row.get("citation_label", ""))

    if solution_plan is not None:
        doc.add_heading("Pricing Summary (Exact Decimal Rollup)", level=1)
        doc.add_paragraph(
            f"Total Cost: ${solution_plan.total_cost_usd} | "
            f"Target Price: ${solution_plan.target_price_usd} | "
            f"Margin: {solution_plan.actual_margin_pct}% | "
            f"FAR 52.219-14 Compliant: {solution_plan.far_52_219_14_compliant}"
        )

    doc.add_heading("Governance & Human-in-the-Loop Attestation", level=1)
    doc.add_paragraph(
        f"Immutable Lock SHA-256: {package.lock_sha256 or 'UNLOCKED DRAFT'}. "
        "Bid Base never auto-submits externally; an authorized human representative must submit on SAM.gov."
    )

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def export_proposal_pdf(
    package: ProposalPackage,
    opportunity: Opportunity,
    company: CompanyProfile,
    solution_plan: SolutionPlan | None,
) -> bytes:
    """Render a submission-ready PDF proposal bundle using ReportLab."""
    buf = BytesIO()
    pdf = SimpleDocTemplate(buf, pagesize=letter)
    styles = getSampleStyleSheet()
    story: list[Any] = [
        Paragraph(f"Bid Base Proposal — {opportunity.title}", styles["Title"]),
        Paragraph(
            f"Offeror: {company.legal_name} | Solicitation: {opportunity.solicitation_number or opportunity.notice_id} | "
            f"Version v{package.version_number} ({package.status})",
            styles["Normal"],
        ),
        Spacer(1, 12),
    ]

    for key in (
        "technical_proposal",
        "company_credentials",
        "past_performance",
        "implementation_plan",
    ):
        sec = package.sections_json.get(key) or {}
        story.append(
            Paragraph(sec.get("title", key.replace("_", " ").title()), styles["Heading1"])
        )
        for line in str(sec.get("content") or "").splitlines():
            clean = line.strip().replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            if clean:
                story.append(Paragraph(clean, styles["Normal"]))
        story.append(Spacer(1, 8))

    if solution_plan is not None:
        story.append(Paragraph("Pricing Summary", styles["Heading1"]))
        story.append(
            Paragraph(
                f"Total Cost: ${solution_plan.total_cost_usd} | Target Price: ${solution_plan.target_price_usd} | "
                f"Margin: {solution_plan.actual_margin_pct}%",
                styles["Normal"],
            )
        )
        story.append(Spacer(1, 8))

    matrix = package.compliance_matrix_json or []
    if matrix:
        story.append(Paragraph("Compliance Matrix", styles["Heading1"]))
        rows = [["Req Code", "Section", "Status", "Citation"]]
        for r in matrix[:25]:
            rows.append(
                [
                    str(r.get("req_code", "")),
                    str(r.get("proposal_section", "")),
                    str(r.get("compliance_status", "")),
                    str(r.get("citation_label", ""))[:45],
                ]
            )
        table = Table(rows, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1C1917")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                ]
            )
        )
        story.append(table)

    story.append(Spacer(1, 12))
    story.append(
        Paragraph(
            f"Lock SHA-256: {package.lock_sha256 or 'UNLOCKED DRAFT'} — Human submission required.",
            styles["Italic"],
        )
    )
    pdf.build(story)
    return buf.getvalue()


def export_compliance_and_costing_xlsx(
    package: ProposalPackage,
    solution_plan: SolutionPlan | None,
    requirements: list[SolutionRequirement],
) -> bytes:
    """Render a 3-sheet Excel workbook (ComplianceMatrix, CostRollup, WBS_Milestones)."""
    wb = openpyxl.Workbook()

    ws_cm = wb.active
    ws_cm.title = "ComplianceMatrix"
    ws_cm.append(
        [
            "Req Code",
            "Mandatory",
            "Category",
            "Clause Ref",
            "Requirement",
            "Proposal Section",
            "Mapping Strategy",
            "Status",
            "Citation",
        ]
    )
    for row in package.compliance_matrix_json or []:
        ws_cm.append(
            [
                row.get("req_code", ""),
                "Yes" if row.get("mandatory") else "No",
                row.get("category", ""),
                row.get("source_clause_ref", ""),
                row.get("requirement_text", ""),
                row.get("proposal_section", ""),
                row.get("mapping_strategy", ""),
                row.get("compliance_status", ""),
                row.get("citation_label", ""),
            ]
        )

    ws_cost = wb.create_sheet("CostRollup")
    ws_cost.append(["Metric", "Amount / Value"])
    if solution_plan is not None:
        for k, v in (solution_plan.cost_breakdown_json or {}).items():
            ws_cost.append([k, str(v)])
    else:
        ws_cost.append(["status", "No SolutionPlan saved"])

    ws_wbs = wb.create_sheet("WBS_Milestones")
    ws_wbs.append(["WBS Code", "Title", "Milestone", "Owner", "Estimated Hours"])
    if solution_plan is not None:
        for item in solution_plan.wbs_items_json or []:
            ws_wbs.append(
                [
                    item.get("wbs_code", ""),
                    item.get("title", ""),
                    item.get("milestone", ""),
                    item.get("owner", ""),
                    str(item.get("estimated_hours", "")),
                ]
            )
    else:
        for req in requirements:
            ws_wbs.append([req.req_code, req.category, "TBD", "Capture Lead", "0"])

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
