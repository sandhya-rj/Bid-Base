"""Unit tests for requirement decomposition, cited drafting, hybrid evaluator, and exports."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO

import openpyxl
import pymupdf
from docx import Document

from app.models.company import (
    CompanyCapability,
    CompanyCertification,
    CompanyProfile,
    EvidenceDocument,
)
from app.models.opportunity import Opportunity
from app.models.proposal import ProposalPackage, SolutionPlan, SolutionRequirement
from app.services.proposals.drafter import (
    REQUIRED_SECTIONS,
    generate_cited_proposal_package,
)
from app.services.proposals.evaluator import evaluate_proposal_package
from app.services.proposals.exporters import (
    export_compliance_and_costing_xlsx,
    export_proposal_docx,
    export_proposal_pdf,
)
from app.services.proposals.requirement_extractor import (
    decompose_opportunity_requirements,
)


def test_requirement_decomposer_cited_drafter_evaluator_and_exports() -> None:
    ws_id = uuid.uuid4()
    now = datetime.now(UTC)
    company = CompanyProfile(
        id=uuid.uuid4(),
        workspace_id=ws_id,
        legal_name="Acme Federal Cloud LLC",
        uei="ACME12345678",
        sam_registered=True,
        annual_turnover_usd=Decimal("4000000.00"),
        naics_codes=["541511"],
        services=["Cloud Migration", "DevSecOps"],
        capabilities_summary="FedRAMP cloud migration and DevSecOps",
    )
    doc = EvidenceDocument(
        id=uuid.uuid4(),
        company_id=company.id,
        workspace_id=ws_id,
        doc_type="past_performance",
        title="DHS Zero Trust Migration",
        filename="dhs.pdf",
        content_type="application/pdf",
        storage_path="/tmp/dhs.pdf",
        sha256_hash="a" * 64,
        extracted_text="Delivered Zero Trust Cloud Migration and DevSecOps pipeline.",
        verification_status="verified",
    )
    cap = CompanyCapability(
        id=uuid.uuid4(),
        company_id=company.id,
        evidence_document_id=doc.id,
        name="Zero Trust Cloud Migration",
        category="past_performance",
        description="Delivered Zero Trust Cloud Migration and DevSecOps pipeline.",
        naics_codes=["541511"],
        past_performance_value_usd=Decimal("900000.00"),
    )
    cert = CompanyCertification(
        id=uuid.uuid4(),
        company_id=company.id,
        evidence_document_id=doc.id,
        cert_name="ISO 27001",
        cert_code="ISO27001",
        is_active=True,
    )
    opp = Opportunity(
        id=uuid.uuid4(),
        workspace_id=ws_id,
        notice_id="N-PROP-1",
        solicitation_number="SOL-PROP-1",
        title="Zero Trust Cloud Migration",
        naics_code="541511",
        active=True,
        status="active",
        description_text=(
            "The contractor shall deliver Zero Trust Cloud Migration and DevSecOps pipeline. "
            "Offerors must maintain active SAM.gov registration and ISO 27001 certification. "
            "The contractor should provide quarterly SLA status briefings."
        ),
        content_sha256="b" * 64,
        version_number=1,
        source_id="sam_gov",
        first_seen_at=now,
        last_seen_at=now,
    )

    decomposed = decompose_opportunity_requirements(opp, "", [cap], [doc])
    assert len(decomposed) >= 3
    assert any(item["mandatory"] is True for item in decomposed)
    assert any(item["mandatory"] is False for item in decomposed)

    req_models = [
        SolutionRequirement(
            id=uuid.uuid4(),
            pursuit_id=uuid.uuid4(),
            workspace_id=ws_id,
            **item,
        )
        for item in decomposed
    ]
    plan = SolutionPlan(
        id=uuid.uuid4(),
        pursuit_id=req_models[0].pursuit_id,
        workspace_id=ws_id,
        wbs_items_json=[
            {
                "wbs_code": "1.1",
                "title": "Architecture",
                "milestone": "M1",
                "owner": "Lead",
                "estimated_hours": "120",
            }
        ],
        staffing_json=[],
        cost_input_json={},
        cost_breakdown_json={"total_cost_usd": "100000.00", "target_price_usd": "113636.36"},
        total_cost_usd=Decimal("100000.00"),
        target_price_usd=Decimal("113636.36"),
        actual_margin_pct=Decimal("12.00"),
        far_52_219_14_compliant=True,
    )

    sections, matrix = generate_cited_proposal_package(
        company=company,
        documents=[doc],
        certifications=[cert],
        capabilities=[cap],
        opportunity=opp,
        requirements=req_models,
        solution_plan=plan,
    )
    assert set(REQUIRED_SECTIONS).issubset(sections.keys())
    assert "[CIT:" in sections["technical_proposal"]["content"]
    assert len(matrix) == len(req_models)

    eval_report = evaluate_proposal_package(
        sections=sections,
        compliance_matrix=matrix,
        requirements=req_models,
        solution_plan=plan,
    )
    assert eval_report["ready_for_approval"] is True
    assert Decimal(eval_report["overall_score_100"]) >= Decimal("70.00")

    pkg = ProposalPackage(
        id=uuid.uuid4(),
        pursuit_id=plan.pursuit_id,
        workspace_id=ws_id,
        version_number=1,
        status="approved_locked",
        sections_json=sections,
        compliance_matrix_json=matrix,
        evaluator_report_json=eval_report,
        lock_sha256="c" * 64,
    )

    # Export DOCX
    docx_bytes = export_proposal_docx(pkg, opp, company, plan)
    assert docx_bytes[:2] == b"PK"
    parsed_docx = Document(BytesIO(docx_bytes))
    assert any("Bid Base Proposal Package" in p.text for p in parsed_docx.paragraphs)

    # Export PDF
    pdf_bytes = export_proposal_pdf(pkg, opp, company, plan)
    assert pdf_bytes.startswith(b"%PDF-")
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as pdf_doc:
        assert len(pdf_doc) >= 1
        assert "Bid Base Proposal" in pdf_doc[0].get_text("text")

    # Export XLSX
    xlsx_bytes = export_compliance_and_costing_xlsx(pkg, plan, req_models)
    assert xlsx_bytes[:2] == b"PK"
    wb = openpyxl.load_workbook(BytesIO(xlsx_bytes))
    assert wb.sheetnames == ["ComplianceMatrix", "CostRollup", "WBS_Milestones"]
    wb.close()
