"""Stage 5-8 end-to-end API workflow tests: Solution Prep, Proposal Studio, Lock, Export, Post-Submission."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pymupdf
import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.services.ingestion.sam_client import SamGovClient
from app.services.ingestion.sam_normalizer import normalize_public_search_record


def _pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    return doc.tobytes()


@pytest.mark.asyncio
async def test_stage5_to_8_full_lifecycle(
    api_client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path))
    get_settings.cache_clear()

    try:
        # 1. Register + Onboard + Evidence + Sync + Qualify + Pursue
        reg = await api_client.post(
            "/api/v1/auth/register",
            json={
                "email": "stage58@acme-gov.com",
                "password": "StrongPassword123!",
                "full_name": "Full Lifecycle Admin",
                "workspace_name": "Acme Full Lifecycle",
            },
        )
        assert reg.status_code == 201
        token = reg.json()["access_token"]
        ws_id = reg.json()["workspace_id"]
        headers = {"Authorization": f"Bearer {token}"}

        await api_client.put(
            f"/api/v1/workspaces/{ws_id}/company/profile",
            headers=headers,
            json={
                "legal_name": "Acme Full Lifecycle LLC",
                "uei": "ACME55556666",
                "sam_registered": True,
                "sam_expiry_date": "2028-12-31",
                "annual_turnover_usd": "5000000.00",
                "naics_codes": ["541511"],
                "set_aside_eligibilities": ["SBA"],
                "services": ["Cloud Zero Trust", "DevSecOps"],
                "capabilities_summary": "Cloud Zero Trust DevSecOps migration",
            },
        )
        doc_resp = await api_client.post(
            f"/api/v1/workspaces/{ws_id}/company/documents",
            headers=headers,
            data={"doc_type": "past_performance", "title": "DHS Cloud Migration"},
            files={
                "file": (
                    "dhs.pdf",
                    _pdf_bytes("Delivered Cloud Zero Trust and DevSecOps migration for DHS."),
                    "application/pdf",
                )
            },
        )
        assert doc_resp.status_code == 201
        doc_id = doc_resp.json()["id"]

        await api_client.post(
            f"/api/v1/workspaces/{ws_id}/company/capabilities",
            headers=headers,
            json={
                "name": "Cloud Zero Trust Migration",
                "category": "past_performance",
                "description": "Cloud Zero Trust DevSecOps migration",
                "naics_codes": ["541511"],
                "past_performance_value_usd": "1200000.00",
                "evidence_document_id": doc_id,
            },
        )

        future_dl = (datetime.now(UTC) + timedelta(days=30)).isoformat()

        async def _mock_search(self, **kwargs):
            opp = normalize_public_search_record(
                {
                    "_id": "OPP-58-1",
                    "solicitationNumber": "SOL-58-1",
                    "title": "Enterprise Cloud Zero Trust Migration",
                    "organizationHierarchy": [{"name": "DEPT OF HOMELAND SECURITY"}],
                    "naics": [{"code": "541511"}],
                    "setAside": {"code": "SBA", "value": "Total Small Business"},
                    "responseDate": future_dl,
                    "isActive": True,
                    "descriptions": [
                        {
                            "content": (
                                "The contractor shall deliver Cloud Zero Trust and DevSecOps migration. "
                                "Offerors must maintain active SAM.gov registration."
                            )
                        }
                    ],
                }
            )
            return [opp], {"source": "sam_public_search", "requests_spent": 0}

        monkeypatch.setattr(SamGovClient, "fetch_public_search_opportunities", _mock_search)
        await api_client.post(
            f"/api/v1/workspaces/{ws_id}/sources/sam/sync",
            headers=headers,
            json={"mode": "public_search", "fetch_attachments": False},
        )
        opps = (
            await api_client.get(
                f"/api/v1/workspaces/{ws_id}/opportunities/", headers=headers
            )
        ).json()
        opp_id = opps[0]["id"]

        qual = (
            await api_client.post(
                f"/api/v1/workspaces/{ws_id}/pursuits/{opp_id}/qualify", headers=headers
            )
        ).json()
        pursuit_id = qual["id"]

        dec = await api_client.post(
            f"/api/v1/workspaces/{ws_id}/pursuits/{opp_id}/decision",
            headers=headers,
            json={"decision": "pursue", "rationale": "Proceeding to Stage 5."},
        )
        assert dec.status_code == 200
        assert dec.json()["stage"] == "drafting"

        # 2. Stage 5: Decompose & Save Solution Plan (exact Decimal)
        reqs_resp = await api_client.post(
            f"/api/v1/workspaces/{ws_id}/pursuits/{pursuit_id}/solution/decompose",
            headers=headers,
        )
        assert reqs_resp.status_code == 200
        assert len(reqs_resp.json()) >= 2

        plan_resp = await api_client.put(
            f"/api/v1/workspaces/{ws_id}/pursuits/{pursuit_id}/solution/plan",
            headers=headers,
            json={
                "wbs_items": [
                    {
                        "wbs_code": "1.1",
                        "title": "Zero Trust Architecture",
                        "milestone": "Month 1",
                        "owner": "Cloud Architect",
                        "estimated_hours": "500",
                    }
                ],
                "staffing": [{"role": "Cloud Architect", "fte": "1.0"}],
                "cost_model": {
                    "labor_lines": [
                        {
                            "role": "Cloud Architect",
                            "hours": "500",
                            "hourly_rate_usd": "160.00",
                            "is_subcontractor": False,
                        }
                    ],
                    "direct_costs": [
                        {
                            "category": "licensing",
                            "description": "Zero Trust Scanner",
                            "amount_usd": "10000.00",
                        }
                    ],
                    "fringe_rate_pct": "28.00",
                    "overhead_rate_pct": "15.00",
                    "ga_rate_pct": "10.00",
                    "contingency_pct": "5.00",
                    "target_margin_pct": "12.00",
                    "min_margin_floor_pct": "8.00",
                    "is_set_aside_services": True,
                },
            },
        )
        assert plan_resp.status_code == 200, plan_resp.text
        assert plan_resp.json()["far_52_219_14_compliant"] is True
        assert plan_resp.json()["target_price_usd"] != "0.00"

        # 3. Stage 6: Generate cited proposal + edit section + Hybrid Eval
        gen_resp = await api_client.post(
            f"/api/v1/workspaces/{ws_id}/pursuits/{pursuit_id}/proposal/generate",
            headers=headers,
        )
        assert gen_resp.status_code == 200, gen_resp.text
        pkg = gen_resp.json()
        assert pkg["evaluator_report_json"]["ready_for_approval"] is True
        assert "[CIT:" in pkg["sections_json"]["technical_proposal"]["content"]

        edit_resp = await api_client.patch(
            f"/api/v1/workspaces/{ws_id}/pursuits/{pursuit_id}/proposal/sections/technical_proposal",
            headers=headers,
            json={
                "content": pkg["sections_json"]["technical_proposal"]["content"]
                + "\n- Verified Zero Trust architecture addendum."
            },
        )
        assert edit_resp.status_code == 200

        # 4. Stage 7: Human Approval Lock (SHA-256) + 409 on post-lock edit + DOCX/PDF/XLSX exports
        lock_resp = await api_client.post(
            f"/api/v1/workspaces/{ws_id}/pursuits/{pursuit_id}/proposal/approve-lock",
            headers=headers,
            json={
                "checklist": {"compliance_verified": True, "pricing_verified": True},
                "approval_notes": "Approved for manual SAM.gov upload.",
            },
        )
        assert lock_resp.status_code == 200
        locked = lock_resp.json()
        assert locked["status"] == "approved_locked"
        assert len(locked["lock_sha256"]) == 64

        post_lock_edit = await api_client.patch(
            f"/api/v1/workspaces/{ws_id}/pursuits/{pursuit_id}/proposal/sections/technical_proposal",
            headers=headers,
            json={"content": "Attempted post-lock mutation"},
        )
        assert post_lock_edit.status_code == 409

        for fmt, magic in (("docx", b"PK"), ("pdf", b"%PDF-"), ("xlsx", b"PK")):
            exp = await api_client.get(
                f"/api/v1/workspaces/{ws_id}/pursuits/{pursuit_id}/proposal/export/{fmt}",
                headers=headers,
            )
            assert exp.status_code == 200
            assert exp.content.startswith(magic)

        # 5. Stage 8: Manual submission receipt + Award Won + Deliverable -> KG feedback
        rec_resp = await api_client.post(
            f"/api/v1/workspaces/{ws_id}/pursuits/{pursuit_id}/post-submission/receipt",
            headers=headers,
            json={
                "portal_name": "SAM.gov",
                "confirmation_number": "SAM-CONF-2027-8841",
                "notes": "Submitted manually by Capture Lead.",
            },
        )
        assert rec_resp.status_code == 201
        assert rec_resp.json()["bundle_sha256"] == locked["lock_sha256"]

        ev_resp = await api_client.post(
            f"/api/v1/workspaces/{ws_id}/pursuits/{pursuit_id}/post-submission/events",
            headers=headers,
            json={
                "event_type": "award_won",
                "title": "Contract Awarded to Acme Full Lifecycle LLC",
                "details": "Awarded base period.",
            },
        )
        assert ev_resp.status_code == 201

        deliv_resp = await api_client.post(
            f"/api/v1/workspaces/{ws_id}/pursuits/{pursuit_id}/post-submission/deliverables",
            headers=headers,
            json={
                "title": "FedRAMP Zero Trust Landing Zone Delivery",
                "milestone_code": "MS-01",
                "deliverable_value_usd": "250000.00",
            },
        )
        assert deliv_resp.status_code == 201
        deliv_id = deliv_resp.json()["id"]

        acc_resp = await api_client.patch(
            f"/api/v1/workspaces/{ws_id}/pursuits/{pursuit_id}/post-submission/deliverables/{deliv_id}",
            headers=headers,
            json={"status": "accepted"},
        )
        assert acc_resp.status_code == 200
        assert acc_resp.json()["fed_back_to_kg"] is True

        caps_after = (
            await api_client.get(
                f"/api/v1/workspaces/{ws_id}/company/capabilities", headers=headers
            )
        ).json()
        assert any("Delivered: FedRAMP Zero Trust" in c["name"] for c in caps_after)

        audit_verify = (
            await api_client.get(
                f"/api/v1/workspaces/{ws_id}/audit/verify", headers=headers
            )
        ).json()
        assert audit_verify["valid"] is True
        assert audit_verify["checked_count"] >= 10
    finally:
        get_settings.cache_clear()
