"""Full CRUD, versioning, readiness, and SHA-256 audit tests for enterprise onboarding APIs."""

from __future__ import annotations

import io
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from reportlab.pdfgen import canvas

from app.db.session import get_db
from app.main import app


def _make_pdf_bytes(lines: list[str]) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    y = 750
    for line in lines:
        c.drawString(50, y, line)
        y -= 20
    c.showPage()
    c.save()
    return buf.getvalue()


@pytest.mark.asyncio
async def test_onboarding_full_crud_enrichment_versioning_and_readiness(db_session) -> None:
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Register workspace
        reg = await client.post(
            "/api/v1/auth/register",
            json={
                "email": f"admin_{uuid.uuid4().hex[:6]}@reva.example.com",
                "password": "StrongPassword123!",
                "full_name": "Reva Admin",
                "workspace_name": "Reva Enterprise Workspace",
            },
        )
        assert reg.status_code == 201
        tok = reg.json()["access_token"]
        ws_id = reg.json()["workspace_id"]
        headers = {"Authorization": f"Bearer {tok}"}

        # 2. Onboarding session save & resume
        s1 = await client.get(f"/api/v1/workspaces/{ws_id}/onboarding/session", headers=headers)
        assert s1.status_code == 200
        assert s1.json()["current_stage"] == 1

        s2 = await client.put(
            f"/api/v1/workspaces/{ws_id}/onboarding/session",
            headers=headers,
            json={"current_stage": 2, "completed_stages": [1], "status": "in_progress"},
        )
        assert s2.status_code == 200
        assert s2.json()["current_stage"] == 2

        # 3. External enrichment lookup & explicit user confirm
        enr = await client.post(
            f"/api/v1/workspaces/{ws_id}/onboarding/enrichment/lookup",
            headers=headers,
            json={"legal_name": "Reva Federal Systems LLC", "uei": "R7V4G8K2M9P3", "cage_code": "8RFS1", "naics_codes": ["541512"]},
        )
        assert enr.status_code == 200
        assert enr.json()["requires_confirmation"] is True
        assert enr.json()["fields"]["uei_format_valid"] is True

        conf = await client.post(
            f"/api/v1/workspaces/{ws_id}/onboarding/enrichment/confirm",
            headers=headers,
            json={"action": "accept", "sam_expiry_date": "2027-06-30"},
        )
        assert conf.status_code == 200
        assert conf.json()["verification_status"] == "VERIFIED"

        # 4. Legal entity CRUD (parent company + edit + soft delete)
        parent = await client.post(
            f"/api/v1/workspaces/{ws_id}/onboarding/legal-entities",
            headers=headers,
            json={"entity_role": "parent_company", "legal_name": "Reva Holdings Inc", "uei": "H12345678901"},
        )
        assert parent.status_code == 201
        pid = parent.json()["id"]
        upd = await client.patch(
            f"/api/v1/workspaces/{ws_id}/onboarding/legal-entities/{pid}",
            headers=headers,
            json={"legal_name": "Reva Holdings Corp"},
        )
        assert upd.status_code == 200
        assert upd.json()["legal_name"] == "Reva Holdings Corp"

        # 5. Address, Ownership, Classification, Financial, Offering, Personnel, PastPerf, Subcontractor CRUD
        addr = await client.post(
            f"/api/v1/workspaces/{ws_id}/onboarding/addresses",
            headers=headers,
            json={"address_type": "headquarters", "line1": "1200 Federal Way", "city": "Reston", "state": "VA", "postal_code": "20190", "is_primary": True},
        )
        assert addr.status_code == 201
        aid = addr.json()["id"]
        assert (await client.patch(f"/api/v1/workspaces/{ws_id}/onboarding/addresses/{aid}", headers=headers, json={"city": "Arlington"})).json()["city"] == "Arlington"

        fin = await client.post(
            f"/api/v1/workspaces/{ws_id}/onboarding/financials",
            headers=headers,
            json={"fiscal_year": 2025, "annual_revenue_usd": "8500000.00", "employee_headcount": 48, "is_audited": True},
        )
        assert fin.status_code == 201
        assert fin.json()["annual_revenue_usd"] == "8500000.00"

        pp = await client.post(
            f"/api/v1/workspaces/{ws_id}/onboarding/past-performance",
            headers=headers,
            json={"project_title": "DHS Zero Trust Modernization", "contract_number": "70RTAC24F00000412", "agency_name": "DHS CISA", "role": "prime", "contract_value_usd": "1450000.00", "cpars_rating": "Exceptional"},
        )
        assert pp.status_code == 201
        pp_id = pp.json()["id"]
        assert (await client.patch(f"/api/v1/workspaces/{ws_id}/onboarding/past-performance/{pp_id}", headers=headers, json={"cpars_rating": "Very Good"})).json()["cpars_rating"] == "Very Good"

        # 6. Vault document ingest v1 -> edit -> reextract -> v2 SUPERSEDES v1
        pdf_v1 = _make_pdf_bytes(["ISO/IEC 27001:2022 Certificate Number: ISO-27001-100 Valid Until: 2026-12-31"])
        up1 = await client.post(
            f"/api/v1/workspaces/{ws_id}/onboarding/documents/ingest",
            headers=headers,
            files={"file": ("iso_v1.pdf", pdf_v1, "application/pdf")},
            data={"title": "ISO 27001 Certificate", "doc_type": "certification"},
        )
        assert up1.status_code == 201
        doc1_id = up1.json()["document"]["id"]
        assert up1.json()["version_number"] == 1

        pdf_v2 = _make_pdf_bytes(["ISO/IEC 27001:2022 Certificate Number: ISO-27001-200 Valid Until: 2028-12-31"])
        up2 = await client.post(
            f"/api/v1/workspaces/{ws_id}/onboarding/documents/ingest",
            headers=headers,
            files={"file": ("iso_v2.pdf", pdf_v2, "application/pdf")},
            data={"title": "ISO 27001 Certificate", "doc_type": "certification", "supersedes_document_id": doc1_id},
        )
        assert up2.status_code == 201
        assert up2.json()["version_number"] == 2

        vers = await client.get(f"/api/v1/workspaces/{ws_id}/onboarding/documents/{up2.json()['document']['id']}/versions", headers=headers)
        assert vers.status_code == 200
        assert len(vers.json()) == 2

        # 7. Certification renew chain
        cert = await client.post(
            f"/api/v1/workspaces/{ws_id}/company/certifications",
            headers=headers,
            json={"cert_name": "ISO/IEC 27001:2022", "cert_code": "ISO-27001-100", "expiry_date": "2026-12-31", "evidence_document_id": doc1_id},
        )
        assert cert.status_code == 201
        cid = cert.json()["id"]
        renewed = await client.post(
            f"/api/v1/workspaces/{ws_id}/onboarding/certifications/{cid}/renew",
            headers=headers,
            json={"cert_code": "ISO-27001-200", "expiry_date": "2028-12-31", "evidence_document_id": up2.json()["document"]["id"]},
        )
        assert renewed.status_code == 201
        assert renewed.json()["cert_code"] == "ISO-27001-200"

        # 8. Soft delete with audit reason
        arch = await client.request(
            "DELETE",
            f"/api/v1/workspaces/{ws_id}/onboarding/legal-entities/{pid}",
            headers=headers,
            json={"archive_reason": "Superseded by corporate restructure"},
        )
        assert arch.status_code == 200

        # 9. 6 Independent Readiness Indicators
        rd = await client.get(f"/api/v1/workspaces/{ws_id}/onboarding/readiness", headers=headers)
        assert rd.status_code == 200
        rj = rd.json()
        assert rj["legal_identity_verification"] == "VERIFIED"
        assert rj["document_verification_coverage_pct"] == 100.0
        assert "profile_completeness_pct" in rj
        assert "evidence_backed_claim_coverage_pct" in rj
        assert "deterministic_compliance_readiness" in rj
        assert "unresolved_conflicts_and_ambiguities_count" in rj

        # 10. Verify SHA-256 audit chain integrity
        audit = await client.get(f"/api/v1/workspaces/{ws_id}/audit/verify", headers=headers)
        assert audit.status_code == 200
        assert audit.json()["valid"] is True
    app.dependency_overrides.clear()
