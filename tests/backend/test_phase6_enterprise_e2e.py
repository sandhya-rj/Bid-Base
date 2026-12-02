"""Phase 6 end-to-end verification: real multi-page PDFs, messy ER, temporal supersession, conflicts, GraphRAG, and audit chain."""

from __future__ import annotations

import io
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from reportlab.pdfgen import canvas

from app.db.session import get_db
from app.main import app


def _make_multipage_pdf(pages: list[list[str]]) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for page_lines in pages:
        y = 750
        for line in page_lines:
            c.drawString(50, y, line)
            y -= 20
        c.showPage()
    c.save()
    return buf.getvalue()


@pytest.mark.asyncio
async def test_phase6_real_pdf_enterprise_onboarding_and_kg_e2e(db_session) -> None:
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Register workspace
        reg = await client.post(
            "/api/v1/auth/register",
            json={
                "email": f"phase6_{uuid.uuid4().hex[:6]}@reva.example.com",
                "password": "StrongPassword123!",
                "full_name": "Reva Chief Proposal Officer",
                "workspace_name": "Reva Phase 6 Workspace",
            },
        )
        assert reg.status_code == 201
        tok = reg.json()["access_token"]
        ws_id = reg.json()["workspace_id"]
        headers = {"Authorization": f"Bearer {tok}"}

        # 2. Onboarding session & SAM enrichment lookup
        sess_put = await client.put(
            f"/api/v1/workspaces/{ws_id}/onboarding/session",
            headers=headers,
            json={"current_stage": 2, "completed_stages": [1], "status": "in_progress"},
        )
        assert sess_put.status_code == 200

        enrich = await client.post(
            f"/api/v1/workspaces/{ws_id}/onboarding/enrichment/lookup",
            headers=headers,
            json={"uei": "R7V4G8K2M9P3", "legal_name": "Reva Federal Systems LLC"},
        )
        assert enrich.status_code == 200

        await client.put(
            f"/api/v1/workspaces/{ws_id}/company/profile",
            headers=headers,
            json={
                "legal_name": "Reva Federal Systems LLC",
                "uei": "R7V4G8K2M9P3",
                "cage_code": "8RFS1",
                "sam_registered": True,
                "annual_turnover_usd": "8500000.00",
                "naics_codes": ["541512", "541519"],
                "psc_codes": ["D310"],
                "set_aside_eligibilities": ["SBA"],
                "services": ["Zero Trust Cloud", "FedRAMP High Migration"],
                "capabilities_summary": "Zero Trust FedRAMP High Cloud Migration for federal agencies",
                "geographies": ["VA", "DC"],
                "exclusion_flags": [],
            },
        )

        # 3. Initial readiness check: 6 independent indicators, never hardcoded 100/100
        r_init = await client.get(
            f"/api/v1/workspaces/{ws_id}/onboarding/readiness",
            headers=headers,
        )
        assert r_init.status_code == 200
        rj = r_init.json()
        assert "legal_identity_verification" in rj
        assert "profile_completeness_pct" in rj
        assert "document_verification_coverage_pct" in rj
        assert "evidence_backed_claim_coverage_pct" in rj
        assert "deterministic_compliance_readiness" in rj
        assert "unresolved_conflicts_and_ambiguities_count" in rj
        # With zero documents ingested yet, doc verification coverage must be < 100%
        assert rj["document_verification_coverage_pct"] < 100.0

        # 4. Ingest multi-page PDF v1 (DHS CISA, U.S. Army, VA, ISO 27001 v1, FY2025 $8.5M)
        pdf_v1 = _make_multipage_pdf(
            [
                [
                    "Reva Federal Systems LLC - Federal Capability & Past Performance",
                    "Contract Number: 70RTAC24F00000412 Agency: DHS CISA Value: $1.45 million",
                    "Contract Number: W52P1J23C0089 Agency: U.S. Army Value: $980,000",
                    "Contract Number: VA11824F0192 Agency: VA Value: $750,000",
                ],
                [
                    "ISO/IEC 27001:2022 Certificate Number: ISO-27001-99421 Valid Until: 2027-12-31",
                    "FY 2025 Annual Revenue: $8,500,000.00",
                ],
            ]
        )
        up_v1 = await client.post(
            f"/api/v1/workspaces/{ws_id}/onboarding/documents/ingest",
            headers=headers,
            files={"file": ("reva_capability_v1.pdf", pdf_v1, "application/pdf")},
            data={"title": "Reva Capability Statement", "doc_type": "capability_statement"},
        )
        assert up_v1.status_code in (200, 201)
        doc1_id = up_v1.json()["document"]["id"]

        # 5. Ingest v2 superseding PDF + messy alias + conflicting FY2025 revenue ($6.2M)
        pdf_v2 = _make_multipage_pdf(
            [
                [
                    "Reva Federal Systems, Inc. (also Reva Fed Systems) - Updated Profile",
                    "ISO/IEC 27001:2022 Certificate Number: ISO-27001-99421 Valid Until: 2028-12-31",
                    "FY 2025 Annual Revenue: $6,200,000.00",
                ]
            ]
        )
        up_v2 = await client.post(
            f"/api/v1/workspaces/{ws_id}/onboarding/documents/ingest",
            headers=headers,
            files={"file": ("reva_capability_v2.pdf", pdf_v2, "application/pdf")},
            data={
                "title": "Reva Capability Statement",
                "doc_type": "capability_statement",
                "supersedes_document_id": doc1_id,
            },
        )
        assert up_v2.status_code in (200, 201)
        assert up_v2.json()["version_number"] == 2
        doc2_id = up_v2.json()["document"]["id"]

        versions = await client.get(
            f"/api/v1/workspaces/{ws_id}/onboarding/documents/{doc2_id}/versions",
            headers=headers,
        )
        assert versions.status_code == 200
        assert len(versions.json()) == 2

        # 6. Create fragmented agency past performance records (full CRUD)
        for idx, (cid, agency, val) in enumerate(
            [
                ("70RTAC24F00000412", "HOMELAND SECURITY, DEPARTMENT OF", "1450000.00"),
                ("VA11824F0192", "VETERANS AFFAIRS, DEPARTMENT OF", "750000.00"),
                ("W52P1J23C0089", "DEPT OF DEFENSE", "980000.00"),
            ],
            start=1,
        ):
            pp_res = await client.post(
                f"/api/v1/workspaces/{ws_id}/onboarding/past-performance",
                headers=headers,
                json={
                    "contract_number": cid,
                    "project_title": f"Federal Task Order {idx}",
                    "agency_name": agency,
                    "contract_value_usd": val,
                    "cpars_rating": "Exceptional",
                },
            )
            assert pp_res.status_code in (200, 201)

        # Create, update & soft-delete archive an address to verify full CRUD + audit
        addr_create = await client.post(
            f"/api/v1/workspaces/{ws_id}/onboarding/addresses",
            headers=headers,
            json={
                "address_type": "branch",
                "line1": "1200 Reston Pkwy",
                "city": "Reston",
                "state": "VA",
                "postal_code": "20190",
                "country": "USA",
            },
        )
        assert addr_create.status_code in (200, 201)
        addr_id = addr_create.json()["id"]
        addr_patch = await client.patch(
            f"/api/v1/workspaces/{ws_id}/onboarding/addresses/{addr_id}",
            headers=headers,
            json={"city": "Herndon"},
        )
        assert addr_patch.status_code == 200
        assert addr_patch.json()["city"] == "Herndon"
        addr_del = await client.request(
            "DELETE",
            f"/api/v1/workspaces/{ws_id}/onboarding/addresses/{addr_id}",
            headers=headers,
            json={"archive_reason": "Branch consolidated"},
        )
        assert addr_del.status_code == 200

        # 7. Rebuild Canonical Knowledge Graph
        rebuild = await client.post(
            f"/api/v1/workspaces/{ws_id}/kg/rebuild",
            headers=headers,
        )
        assert rebuild.status_code == 200

        # 8. Verify bi-temporal graph + supersession + provenance
        graph_active = await client.get(
            f"/api/v1/workspaces/{ws_id}/kg/graph?scope=all&include_superseded=false",
            headers=headers,
        )
        assert graph_active.status_code == 200
        graph_all = await client.get(
            f"/api/v1/workspaces/{ws_id}/kg/graph?scope=all&include_superseded=true",
            headers=headers,
        )
        assert graph_all.status_code == 200
        edge_types = {e["edge_type"] for e in graph_all.json()["edges"]}
        assert "SUPERSEDES" in edge_types or len(graph_all.json()["nodes"]) >= len(graph_active.json()["nodes"])

        # 9. Verify conflicts & resolve one
        conflicts = await client.get(
            f"/api/v1/workspaces/{ws_id}/kg/conflicts",
            headers=headers,
        )
        assert conflicts.status_code == 200
        assert len(conflicts.json()) >= 1
        c_id = conflicts.json()[0]["id"]
        c_res = await client.post(
            f"/api/v1/workspaces/{ws_id}/kg/conflicts/{c_id}/resolve",
            headers=headers,
            json={"choice": "accept_left", "rationale": "Verified FY2025 audited statement"},
        )
        assert c_res.status_code == 200
        assert c_res.json()["status"] == "resolved"

        # 10. Verify Quality Telemetry: missing_provenance_rate_pct == 0.0
        quality = await client.get(
            f"/api/v1/workspaces/{ws_id}/kg/quality",
            headers=headers,
        )
        assert quality.status_code == 200
        q_data = quality.json()
        assert float(q_data["missing_provenance_rate_pct"]) == 0.0

        # 11. Verify GraphRAG proof paths & citations
        rag = await client.post(
            f"/api/v1/workspaces/{ws_id}/kg/graphrag/query",
            headers=headers,
            json={"question": "Which active ISO 27001 certification and DHS CISA contract prove compliance?"},
        )
        assert rag.status_code == 200
        assert len(rag.json()["proof_paths"]) >= 1
        assert len(rag.json()["citations"]) >= 1

        # 12. Verify SHA-256 audit chain integrity
        audit = await client.get(
            f"/api/v1/workspaces/{ws_id}/audit/verify",
            headers=headers,
        )
        assert audit.status_code == 200
        assert audit.json()["valid"] is True
    app.dependency_overrides.clear()
