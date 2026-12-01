"""Stage 2 SAM.gov monitoring config, sync pipeline, and Source Health API tests."""

from pathlib import Path

import httpx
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
async def test_stage2_monitoring_sync_health_and_opportunities_api(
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
                "email": "stage2@acme-gov.com",
                "password": "StrongPassword123!",
                "full_name": "Stage Two Admin",
                "workspace_name": "Acme Capture Ops",
            },
        )
        assert reg.status_code == 201
        token = reg.json()["access_token"]
        ws_id = reg.json()["workspace_id"]
        headers = {"Authorization": f"Bearer {token}"}

        # 1. Configure SAM.gov monitoring filters
        cfg_resp = await api_client.put(
            f"/api/v1/workspaces/{ws_id}/sources/sam/config",
            headers=headers,
            json={
                "mode": "public_search",
                "naics_filters": ["541511"],
                "keyword_filters": ["cloud"],
                "set_aside_filters": ["SBA"],
                "posted_days_back": 30,
                "daily_quota_limit": 500,
                "max_records_per_sync": 10,
                "is_enabled": True,
            },
        )
        assert cfg_resp.status_code == 200
        assert cfg_resp.json()["naics_filters"] == ["541511"]

        # 2. Mock SamGovClient.fetch_public_search_opportunities + attachment download
        async def _mock_public_search(self, **kwargs):
            norm = normalize_public_search_record(
                {
                    "_id": "SAM-LIVE-001",
                    "solicitationNumber": "DHS-CLOUD-2027",
                    "title": "DHS Zero Trust Cloud Migration",
                    "type": {"value": "Combined Synopsis/Solicitation"},
                    "organizationHierarchy": [{"name": "DEPT OF HOMELAND SECURITY", "organizationId": "070"}],
                    "naics": [{"code": "541511"}],
                    "psc": [{"code": "D302"}],
                    "setAside": {"code": "SBA", "value": "Total Small Business"},
                    "publishDate": "2026-11-28T12:00:00Z",
                    "responseDate": "2027-02-15T17:00:00Z",
                    "isActive": True,
                    "descriptions": [{"content": "Provide zero-trust cloud migration services."}],
                }
            )
            return [norm], {"source": "sam_public_search", "returned": 1, "requests_spent": 0}

        monkeypatch.setattr(
            SamGovClient, "fetch_public_search_opportunities", _mock_public_search
        )

        # 3. Trigger on-demand sync
        sync_resp = await api_client.post(
            f"/api/v1/workspaces/{ws_id}/sources/sam/sync",
            headers=headers,
            json={"mode": "public_search", "fetch_attachments": False},
        )
        assert sync_resp.status_code == 200, sync_resp.text
        run_data = sync_resp.json()
        assert run_data["status"] == "completed"
        assert run_data["notices_new"] == 1

        # 4. Check Source Health Console
        health_resp = await api_client.get(
            f"/api/v1/workspaces/{ws_id}/sources/sam/health",
            headers=headers,
        )
        assert health_resp.status_code == 200
        health = health_resp.json()
        assert health["status"] == "healthy"
        assert health["last_sync_timestamp"] is not None
        assert health["total_opportunities"] == 1
        assert len(health["recent_runs"]) == 1

        # 5. List & filter opportunities
        list_resp = await api_client.get(
            f"/api/v1/workspaces/{ws_id}/opportunities/?naics=541511&q=Zero+Trust",
            headers=headers,
        )
        assert list_resp.status_code == 200
        opps = list_resp.json()
        assert len(opps) == 1
        opp_id = opps[0]["id"]

        # 6. Opportunity detail & versions
        detail_resp = await api_client.get(
            f"/api/v1/workspaces/{ws_id}/opportunities/{opp_id}",
            headers=headers,
        )
        assert detail_resp.status_code == 200
        detail = detail_resp.json()
        assert detail["notice_id"] == "SAM-LIVE-001"
        assert len(detail["versions"]) == 1

        # 7. Opportunity Knowledge Graph
        kg_resp = await api_client.get(
            f"/api/v1/workspaces/{ws_id}/opportunities/graph/summary",
            headers=headers,
        )
        assert kg_resp.status_code == 200
        kg = kg_resp.json()
        node_types = {n["node_type"] for n in kg["nodes"]}
        assert {"opportunity", "agency", "naics", "set_aside"}.issubset(node_types)
    finally:
        get_settings.cache_clear()
