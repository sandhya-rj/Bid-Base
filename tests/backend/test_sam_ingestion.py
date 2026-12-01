"""Unit tests for SAM.gov normalizer, bulk CSV parser, quota tracker, and amendment diffing."""

import uuid
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pymupdf
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.opportunity import Opportunity, OpportunityVersion
from app.models.prism import AuthorityStatusEnum, PrismFact
from app.models.user import User, Workspace
from app.services.ingestion.bulk_csv import parse_bulk_csv_lines
from app.services.ingestion.pipeline import upsert_opportunities_batch
from app.services.ingestion.quota import log_api_request, remaining_quota
from app.services.ingestion.sam_normalizer import (
    is_vehicle_ceiling,
    normalize_api_v2_record,
)


def _sample_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    return doc.tobytes()


async def _seed_ws(db_session: AsyncSession) -> uuid.UUID:
    u = User(email="sam@acme-gov.com", full_name="Sam Tester", hashed_password="hash")
    db_session.add(u)
    await db_session.flush()
    ws = Workspace(name="Sam WS", slug=f"sam-{uuid.uuid4().hex[:6]}", owner_id=u.id)
    db_session.add(ws)
    await db_session.flush()
    return ws.id


def test_bulk_csv_streaming_filters_and_vehicle_ceiling() -> None:
    assert is_vehicle_ceiling("Alliant 3 GWAC Multiple-Award IDIQ") is True
    assert is_vehicle_ceiling("Cloud Security Support Services") is False

    csv_lines = [
        "NoticeId,Title,Sol#,Department/Ind.Agency,CGAC,NaicsCode,SetASideCode,ResponseDeadLine,Active,Description",
        "N-001,Cloud Zero Trust Support,SOL-1,DEPT OF HOMELAND SECURITY,070,541511,SBA,2027-05-01,Yes,Zero trust cloud engineering",
        "N-002,Janitorial Services,SOL-2,DEPT OF DEFENSE,097,561720,SBA,2027-05-01,Yes,Building cleaning",
        "N-003,DevSecOps Pipeline,SOL-3,DEPT OF VETERANS AFFAIRS,036,541512,SDVOSBC,2027-06-01,Yes,CI/CD automation",
    ]
    items, cursor = parse_bulk_csv_lines(
        csv_lines,
        naics_filters=["541511", "541512"],
        keyword_filters=["cloud"],
        max_records=10,
    )
    assert len(items) == 1
    assert items[0].notice_id == "N-001"
    assert items[0].set_aside_label == "Total Small Business Set-Aside (FAR 19.5)"
    assert cursor["next_row"] == 3
    assert cursor["rows_scanned"] == 3


@pytest.mark.asyncio
async def test_daily_quota_tracking(db_session: AsyncSession) -> None:
    ws_id = await _seed_ws(db_session)
    assert await remaining_quota(db_session, ws_id, daily_limit=2) == 2
    await log_api_request(db_session, ws_id, "sam_gov", "https://api.sam.gov/v2", 200)
    await log_api_request(db_session, ws_id, "sam_gov", "https://api.sam.gov/v2", 200)
    assert await remaining_quota(db_session, ws_id, daily_limit=2) == 0


@pytest.mark.asyncio
async def test_dedup_amendment_diff_and_attachment_extraction(
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path))
    get_settings.cache_clear()
    try:
        ws_id = await _seed_ws(db_session)
        pdf_bytes = _sample_pdf("Section L: Offerors shall submit ISO 27001.")

        transport = httpx.MockTransport(
            lambda request: httpx.Response(200, content=pdf_bytes)
        )
        async with httpx.AsyncClient(transport=transport) as mock_http:
            raw_v1 = {
                "noticeId": "SAM-NOTICE-999",
                "solicitationNumber": "SOL-999",
                "title": "Enterprise Cloud Modernization",
                "type": "Solicitation",
                "fullParentPathName": "DEPT OF TREASURY",
                "naicsCode": "541511",
                "typeOfSetAside": "SBA",
                "postedDate": "2026-11-01",
                "responseDeadLine": "2027-01-15T17:00:00Z",
                "active": "Yes",
                "description": "Initial solicitation.",
                "resourceLinks": ["https://mock.sam.gov/files/pws.pdf"],
            }
            norm_v1 = normalize_api_v2_record(raw_v1)

            # 1. Initial insert
            res1 = await upsert_opportunities_batch(
                db_session,
                workspace_id=ws_id,
                normalized_items=[norm_v1],
                fetch_attachments=True,
                http_client=mock_http,
            )
            assert res1["notices_new"] == 1
            assert res1["attachments_fetched"] == 1

            # 2. Idempotent duplicate (no version bump)
            res2 = await upsert_opportunities_batch(
                db_session,
                workspace_id=ws_id,
                normalized_items=[norm_v1],
                fetch_attachments=False,
            )
            assert res2["notices_new"] == 0
            assert res2["notices_updated"] == 0

            # 3. Amendment with deadline extension
            raw_v2 = {
                **raw_v1,
                "type": "Amendment",
                "responseDeadLine": "2027-02-01T17:00:00Z",
                "description": "Amendment 0001: Extended deadline.",
            }
            norm_v2 = normalize_api_v2_record(raw_v2)
            res3 = await upsert_opportunities_batch(
                db_session,
                workspace_id=ws_id,
                normalized_items=[norm_v2],
                fetch_attachments=False,
            )
            assert res3["notices_updated"] == 1
            assert res3["amendments_detected"] == 1

            opp = (
                await db_session.execute(
                    select(Opportunity).where(Opportunity.notice_id == "SAM-NOTICE-999")
                )
            ).scalar_one()
            assert opp.version_number == 2
            assert opp.status == "amended"

            versions = (
                await db_session.execute(
                    select(OpportunityVersion)
                    .where(OpportunityVersion.opportunity_id == opp.id)
                    .order_by(OpportunityVersion.version_number.asc())
                )
            ).scalars().all()
            assert len(versions) == 2
            assert versions[1].change_type == "deadline_extension"

            facts = (
                await db_session.execute(
                    select(PrismFact).where(
                        PrismFact.workspace_id == ws_id,
                        PrismFact.entity_type == "opportunity",
                    )
                )
            ).scalars().all()
            assert len(facts) == 2
            statuses = {f.authority_status for f in facts}
            assert statuses == {
                AuthorityStatusEnum.CURRENT.value,
                AuthorityStatusEnum.SUPERSEDED.value,
            }
    finally:
        get_settings.cache_clear()
