"""Stage 3-4 API tests: ranked opportunity feed, qualification report, and Go/No-Go gate."""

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
async def test_stage3_4_ranked_feed_qualification_and_go_no_go(
    api_client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path))
    get_settings.cache_clear()

    try:
        reg = await api_client.post(
            "/api/v1/auth/register",
            json={
                "email": "stage34@acme-gov.com",
                "password": "StrongPassword123!",
                "full_name": "Capture Lead",
                "workspace_name": "Acme Capture Lab",
            },
        )
        assert reg.status_code == 201
        token = reg.json()["access_token"]
        ws_id = reg.json()["workspace_id"]
        headers = {"Authorization": f"Bearer {token}"}

        # 1. Onboard company + valid ISO 27001 + evidence doc
        await api_client.put(
            f"/api/v1/workspaces/{ws_id}/company/profile",
            headers=headers,
            json={
                "legal_name": "Acme Capture Lab LLC",
                "uei": "ACME99998888",
                "sam_registered": True,
                "sam_expiry_date": "2028-06-30",
                "annual_turnover_usd": "3000000.00",
                "naics_codes": ["541511"],
                "psc_codes": ["D302"],
                "set_aside_eligibilities": ["SBA"],
                "services": ["Cloud Zero Trust Migration", "DevSecOps"],
                "capabilities_summary": "Cloud Zero Trust Migration DevSecOps ISO 27001",
            },
        )
        doc_resp = await api_client.post(
            f"/api/v1/workspaces/{ws_id}/company/documents",
            headers=headers,
            data={"doc_type": "past_performance", "title": "Cloud Zero Trust Past Performance"},
            files={
                "file": (
                    "pp.pdf",
                    _pdf_bytes("Delivered Cloud Zero Trust Migration and DevSecOps with ISO 27001."),
                    "application/pdf",
                )
            },
        )
        assert doc_resp.status_code == 201
        doc_id = doc_resp.json()["id"]

        await api_client.post(
            f"/api/v1/workspaces/{ws_id}/company/certifications",
            headers=headers,
            json={
                "cert_name": "ISO 27001",
                "cert_code": "ISO27001",
                "expiry_date": "2028-12-31",
                "evidence_document_id": doc_id,
            },
        )

        # 2. Ingest 2 opportunities: 1 eligible match + 1 disqualified (SDVOSBC)
        future_dl = (datetime.now(UTC) + timedelta(days=30)).isoformat()

        async def _mock_search(self, **kwargs):
            opp_ok = normalize_public_search_record(
                {
                    "_id": "OPP-ELIG-1",
                    "solicitationNumber": "SOL-ELIG-1",
                    "title": "Cloud Zero Trust Migration Services",
                    "organizationHierarchy": [{"name": "DEPT OF HOMELAND SECURITY"}],
                    "naics": [{"code": "541511"}],
                    "setAside": {"code": "SBA", "value": "Total Small Business"},
                    "responseDate": future_dl,
                    "isActive": True,
                    "descriptions": [
                        {
                            "content": "Contractor shall deliver Cloud Zero Trust Migration and DevSecOps."
                        }
                    ],
                }
            )
            opp_bad = normalize_public_search_record(
                {
                    "_id": "OPP-DISQ-2",
                    "solicitationNumber": "SOL-DISQ-2",
                    "title": "Cloud Zero Trust SDVOSB Modernization",
                    "organizationHierarchy": [{"name": "DEPT OF VETERANS AFFAIRS"}],
                    "naics": [{"code": "541511"}],
                    "setAside": {"code": "SDVOSBC", "value": "SDVOSB"},
                    "responseDate": future_dl,
                    "isActive": True,
                    "descriptions": [
                        {"content": "Contractor must hold SDVOSB set-aside eligibility."}
                    ],
                }
            )
            return [opp_ok, opp_bad], {"source": "sam_public_search", "requests_spent": 0}

        monkeypatch.setattr(SamGovClient, "fetch_public_search_opportunities", _mock_search)
        sync_resp = await api_client.post(
            f"/api/v1/workspaces/{ws_id}/sources/sam/sync",
            headers=headers,
            json={"mode": "public_search", "fetch_attachments": False},
        )
        assert sync_resp.status_code == 200
        assert sync_resp.json()["notices_new"] == 2

        # 3. Ranked feed surfaces both, never masking disqualification
        ranked_resp = await api_client.get(
            f"/api/v1/workspaces/{ws_id}/matches/ranked",
            headers=headers,
        )
        assert ranked_resp.status_code == 200
        ranked = ranked_resp.json()
        assert len(ranked) == 2
        by_notice = {r["notice_id"]: r for r in ranked}
        assert by_notice["OPP-ELIG-1"]["eligible"] is True
        assert by_notice["OPP-DISQ-2"]["eligible"] is False
        assert by_notice["OPP-DISQ-2"]["overall_status"] == "DISQUALIFIED"

        elig_opp_id = by_notice["OPP-ELIG-1"]["opportunity_id"]

        # 4. Bookmark + Qualify via Convergence Guard
        bm_resp = await api_client.post(
            f"/api/v1/workspaces/{ws_id}/pursuits/{elig_opp_id}/bookmark",
            headers=headers,
            json={"bookmarked": True},
        )
        assert bm_resp.status_code == 200
        assert bm_resp.json()["bookmarked"] is True

        qual_resp = await api_client.post(
            f"/api/v1/workspaces/{ws_id}/pursuits/{elig_opp_id}/qualify",
            headers=headers,
        )
        assert qual_resp.status_code == 200, qual_resp.text
        qual = qual_resp.json()
        assert qual["convergence_branch"] == "proceed"
        assert qual["eligible"] is True
        assert qual["justification_report_json"]["recommended_action"] == "pursue"

        # 5. Record Go/No-Go Pursue decision -> advances to drafting
        dec_resp = await api_client.post(
            f"/api/v1/workspaces/{ws_id}/pursuits/{elig_opp_id}/decision",
            headers=headers,
            json={"decision": "pursue", "rationale": "Strong technical fit and valid ISO 27001."},
        )
        assert dec_resp.status_code == 200
        assert dec_resp.json()["stage"] == "drafting"
        assert dec_resp.json()["go_no_go_decision"] == "pursue"

        # 6. Verify SHA-256 audit chain & PRISM DerivedAssessment
        audit_verify = await api_client.get(
            f"/api/v1/workspaces/{ws_id}/audit/verify",
            headers=headers,
        )
        assert audit_verify.status_code == 200
        assert audit_verify.json()["valid"] is True

        assessments = await api_client.get(
            f"/api/v1/workspaces/{ws_id}/audit/prism/assessments",
            headers=headers,
        )
        assert assessments.status_code == 200
        assert len(assessments.json()) >= 1
    finally:
        get_settings.cache_clear()
