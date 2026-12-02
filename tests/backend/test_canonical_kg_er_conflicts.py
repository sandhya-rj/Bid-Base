"""Tests for 3-tier ER, agency canonicalization, conflict detection, quality, and GraphRAG."""

from __future__ import annotations

import io
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from reportlab.pdfgen import canvas

from app.db.session import get_db
from app.main import app
from app.models.graph import KnowledgeEdge, KnowledgeNode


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
async def test_canonical_kg_er_agency_dedup_conflicts_and_graphrag(db_session) -> None:
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        reg = await client.post(
            "/api/v1/auth/register",
            json={
                "email": f"kg_{uuid.uuid4().hex[:6]}@reva.example.com",
                "password": "StrongPassword123!",
                "full_name": "KG Officer",
                "workspace_name": "Reva KG Workspace",
            },
        )
        assert reg.status_code == 201
        tok = reg.json()["access_token"]
        ws_id = uuid.UUID(reg.json()["workspace_id"])
        headers = {"Authorization": f"Bearer {tok}"}

        # Onboard primary company + parent company (must stay separate)
        await client.put(
            f"/api/v1/workspaces/{ws_id}/company/profile",
            headers=headers,
            json={
                "legal_name": "Reva Federal Systems LLC",
                "uei": "R7V4G8K2M9P3",
                "cage_code": "8RFS1",
                "sam_registered": True,
                "annual_turnover_usd": "8500000.00",
                "naics_codes": ["541512"],
                "psc_codes": ["D310"],
                "set_aside_eligibilities": ["SBA"],
                "services": ["Zero Trust Cloud"],
                "capabilities_summary": "Zero Trust FedRAMP High Cloud Migration",
                "geographies": ["VA"],
                "exclusion_flags": [],
            },
        )

        # Ingest clean PDF ($8.5M + DHS CISA + ISO 27001)
        pdf1 = _make_pdf_bytes(
            [
                "Reva Federal Systems LLC - Past Performance",
                "Contract Number: 70RTAC24F00000412 Agency: DHS CISA Value: $1.45 million",
                "ISO/IEC 27001:2022 Certificate Number: ISO-27001-99421 Valid Until: 2027-12-31",
                "FY 2025 Annual Revenue: $8,500,000.00",
            ]
        )
        up1 = await client.post(
            f"/api/v1/workspaces/{ws_id}/onboarding/documents/ingest",
            headers=headers,
            files={"file": ("reva_clean.pdf", pdf1, "application/pdf")},
            data={"title": "Reva Clean Dossier"},
        )
        assert up1.status_code == 201

        # Ingest conflicting financial PDF ($6.2M) + messy alias
        pdf2 = _make_pdf_bytes(
            [
                "Reva Federal Systems, Inc. Financial Statement",
                "FY 2025 Annual Revenue: $6,200,000.00",
            ]
        )
        up2 = await client.post(
            f"/api/v1/workspaces/{ws_id}/onboarding/documents/ingest",
            headers=headers,
            files={"file": ("reva_fin_alt.pdf", pdf2, "application/pdf")},
            data={"title": "Reva Financial Statement Alt"},
        )
        assert up2.status_code == 201

        # Seed fragmented opportunity + agency nodes (as SAM.gov ingestion creates)
        opp_node = KnowledgeNode(
            workspace_id=ws_id,
            graph_scope="opportunity",
            node_type="opportunity",
            external_key="SAM-OPP-1",
            label="DHS Zero Trust ISO 27001 Modernization",
            properties_json={"solicitation_number": "70RTAC24R0001"},
            source_type="sam_opportunity_api",
        )
        ag_dup1 = KnowledgeNode(
            workspace_id=ws_id,
            graph_scope="opportunity",
            node_type="agency",
            external_key="HOMELAND_1",
            label="HOMELAND SECURITY, DEPARTMENT OF",
            source_type="sam_opportunity_api",
        )
        ag_dup2 = KnowledgeNode(
            workspace_id=ws_id,
            graph_scope="opportunity",
            node_type="agency",
            external_key="HOMELAND_2",
            label="Department of Homeland Security",
            source_type="sam_opportunity_api",
        )
        opp_naics = KnowledgeNode(
            workspace_id=ws_id,
            graph_scope="opportunity",
            node_type="naics",
            external_key="541512",
            label="NAICS 541512",
            source_type="sam_opportunity_api",
        )
        db_session.add_all([opp_node, ag_dup1, ag_dup2, opp_naics])
        await db_session.flush()
        db_session.add(
            KnowledgeEdge(
                workspace_id=ws_id,
                source_node_id=opp_node.id,
                target_node_id=ag_dup1.id,
                edge_type="POSTED_BY",
                source_type="sam_opportunity_api",
            )
        )
        await db_session.commit()

        # Rebuild canonical KG
        reb = await client.post(f"/api/v1/workspaces/{ws_id}/kg/rebuild", headers=headers)
        assert reb.status_code == 200
        rj = reb.json()
        assert rj["entity_resolution"]["agencies_collapsed"] >= 1
        assert rj["cross_graph"]["cross_edges_created"] >= 1
        assert rj["conflicts"]["conflicts_created"] >= 1
        assert rj["quality"]["missing_provenance_rate_pct"] == 0.0

        # Verify unified graph has only 1 active DHS agency node and has cross-graph edges
        gr = await client.get(f"/api/v1/workspaces/{ws_id}/kg/graph?scope=all", headers=headers)
        assert gr.status_code == 200
        active_dhs = [n for n in gr.json()["nodes"] if n["node_type"].lower() == "agency" and "homeland" in n["label"].lower()]
        assert len(active_dhs) == 1

        # Verify conflicts API + resolve conflict
        confs = await client.get(f"/api/v1/workspaces/{ws_id}/kg/conflicts", headers=headers)
        assert confs.status_code == 200
        assert len(confs.json()) >= 1
        cid = confs.json()[0]["id"]
        res_conf = await client.post(
            f"/api/v1/workspaces/{ws_id}/kg/conflicts/{cid}/resolve",
            headers=headers,
            json={"choice": "accept_left", "rationale": "Audited FY2025 statement confirmed"},
        )
        assert res_conf.status_code == 200
        assert res_conf.json()["status"] == "resolved"

        # GraphRAG proof-path query
        rag = await client.post(
            f"/api/v1/workspaces/{ws_id}/kg/graphrag/query",
            headers=headers,
            json={"question": "Which active ISO 27001 certification proves compliance?"},
        )
        assert rag.status_code == 200
        assert len(rag.json()["proof_paths"]) >= 1
        assert len(rag.json()["citations"]) >= 1
    app.dependency_overrides.clear()
