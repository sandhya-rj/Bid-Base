"""End-to-end Stage 1 onboarding, Evidence Vault, readiness, and Knowledge Graph tests."""

from io import BytesIO
from pathlib import Path

import pymupdf
import pytest
from docx import Document
from httpx import AsyncClient

from app.core.config import get_settings


def _pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    return doc.tobytes()


def _docx_bytes(text: str) -> bytes:
    doc = Document()
    doc.add_paragraph(text)
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


@pytest.mark.asyncio
async def test_stage1_onboarding_vault_readiness_and_graph(
    api_client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path))
    get_settings.cache_clear()

    try:
        # 1. Register workspace + admin
        reg = await api_client.post(
            "/api/v1/auth/register",
            json={
                "email": "stage1@acme-gov.com",
                "password": "StrongPassword123!",
                "full_name": "Stage One Admin",
                "workspace_name": "Acme Cloud Defense",
            },
        )
        assert reg.status_code == 201
        token = reg.json()["access_token"]
        ws_id = reg.json()["workspace_id"]
        headers = {"Authorization": f"Bearer {token}"}

        # 2. Onboard company profile
        prof_resp = await api_client.put(
            f"/api/v1/workspaces/{ws_id}/company/profile",
            headers=headers,
            json={
                "legal_name": "Acme Cloud Defense LLC",
                "uei": "ACME12345678",
                "cage_code": "1A2B3",
                "sam_registered": True,
                "sam_expiry_date": "2028-06-30",
                "annual_turnover_usd": "2500000.50",
                "naics_codes": ["541511", "541512"],
                "psc_codes": ["D302"],
                "set_aside_eligibilities": ["SBA"],
                "services": ["Cloud Migration", "Zero Trust"],
                "capabilities_summary": "Federal cloud engineering and DevSecOps",
                "geographies": ["VA", "MD", "DC"],
                "exclusion_flags": [],
            },
        )
        assert prof_resp.status_code == 200, prof_resp.text
        assert prof_resp.json()["annual_turnover_usd"] == "2500000.50"

        # 3. Upload valid registration PDF
        reg_doc = await api_client.post(
            f"/api/v1/workspaces/{ws_id}/company/documents",
            headers=headers,
            data={"doc_type": "registration", "title": "SAM Active Registration"},
            files={
                "file": (
                    "sam_reg.pdf",
                    _pdf_bytes("SAM Registration Active UEI ACME12345678"),
                    "application/pdf",
                )
            },
        )
        assert reg_doc.status_code == 201, reg_doc.text
        assert "SAM Registration Active" in reg_doc.json()["extracted_text"]

        # 4. Upload past performance DOCX
        pp_doc = await api_client.post(
            f"/api/v1/workspaces/{ws_id}/company/documents",
            headers=headers,
            data={"doc_type": "past_performance", "title": "DHS Cloud Modernization"},
            files={
                "file": (
                    "past_perf.docx",
                    _docx_bytes("Delivered FedRAMP High landing zone for DHS"),
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
        )
        assert pp_doc.status_code == 201
        pp_doc_id = pp_doc.json()["id"]

        # 5. Upload expired ISO 27001 PDF
        iso_doc = await api_client.post(
            f"/api/v1/workspaces/{ws_id}/company/documents",
            headers=headers,
            data={
                "doc_type": "iso_cert",
                "title": "ISO 27001 Certificate",
                "expiry_date": "2024-01-15",
            },
            files={
                "file": (
                    "iso27001.pdf",
                    _pdf_bytes("ISO/IEC 27001:2022 Certificate"),
                    "application/pdf",
                )
            },
        )
        assert iso_doc.status_code == 201
        assert iso_doc.json()["verification_status"] == "expired"
        iso_doc_id = iso_doc.json()["id"]

        # 6. Register certification & capability linked to vault docs
        cert_resp = await api_client.post(
            f"/api/v1/workspaces/{ws_id}/company/certifications",
            headers=headers,
            json={
                "cert_name": "ISO 27001",
                "cert_code": "ISO27001",
                "issuer": "BSI",
                "expiry_date": "2024-01-15",
                "evidence_document_id": iso_doc_id,
            },
        )
        assert cert_resp.status_code == 201
        assert cert_resp.json()["is_active"] is False

        cap_resp = await api_client.post(
            f"/api/v1/workspaces/{ws_id}/company/capabilities",
            headers=headers,
            json={
                "name": "FedRAMP High Cloud Landing Zone",
                "category": "past_performance",
                "description": "Zero-trust AWS GovCloud migration",
                "naics_codes": ["541511"],
                "past_performance_value_usd": "750000.00",
                "evidence_document_id": pp_doc_id,
            },
        )
        assert cap_resp.status_code == 201
        assert cap_resp.json()["past_performance_value_usd"] == "750000.00"

        # 7. Verify deterministic readiness flags
        readiness_resp = await api_client.get(
            f"/api/v1/workspaces/{ws_id}/company/readiness",
            headers=headers,
        )
        assert readiness_resp.status_code == 200
        readiness = readiness_resp.json()
        codes = {f["code"] for f in readiness["flags"]}
        assert "EXPIRED_DOCUMENT" in codes
        assert "EXPIRED_CERTIFICATION" in codes
        assert "MISSING_REQUIRED_DOCUMENT" in codes  # missing financial doc
        assert readiness["status"] == "incomplete"

        # 8. Verify Company Knowledge Graph
        graph_resp = await api_client.get(
            f"/api/v1/workspaces/{ws_id}/company/graph",
            headers=headers,
        )
        assert graph_resp.status_code == 200
        graph = graph_resp.json()
        node_types = {n["node_type"] for n in graph["nodes"]}
        edge_types = {e["edge_type"] for e in graph["edges"]}
        assert {"company", "naics", "psc", "evidence_document", "certification", "capability"}.issubset(
            node_types
        )
        assert "EVIDENCED_BY" in edge_types
        assert graph["connected_components"] == 1

        # 9. Verify SHA-256 audit chain & PRISM facts
        audit_verify = await api_client.get(
            f"/api/v1/workspaces/{ws_id}/audit/verify",
            headers=headers,
        )
        assert audit_verify.status_code == 200
        assert audit_verify.json()["valid"] is True
        assert audit_verify.json()["checked_count"] >= 6

        facts_resp = await api_client.get(
            f"/api/v1/workspaces/{ws_id}/audit/prism/facts",
            headers=headers,
        )
        assert facts_resp.status_code == 200
        facts = facts_resp.json()
        assert len(facts) >= 10
        assert all(f["fact_class"] == "company_profile_fact" for f in facts)
    finally:
        get_settings.cache_clear()
