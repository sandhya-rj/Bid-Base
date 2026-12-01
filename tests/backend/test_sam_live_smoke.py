"""Live SAM.gov ingestion smoke test (gated by RUN_LIVE_SAM_TESTS=1)."""

import os

import pytest

from app.services.ingestion.bulk_csv import fetch_bulk_csv_opportunities
from app.services.ingestion.sam_client import SamGovClient


@pytest.mark.asyncio
async def test_live_sam_gov_fetch_active_opportunities() -> None:
    if os.getenv("RUN_LIVE_SAM_TESTS") != "1":
        pytest.skip("Set RUN_LIVE_SAM_TESTS=1 to run live SAM.gov network smoke test")

    client = SamGovClient(timeout_seconds=25.0)
    items = []
    meta = {}
    try:
        items, meta = await client.fetch_public_search_opportunities(
            naics_codes=["541511"],
            max_records=3,
        )
    except Exception:
        items = []

    if not items:
        items, meta = await fetch_bulk_csv_opportunities(
            naics_filters=["541511"],
            max_records=3,
        )

    assert len(items) >= 1, f"No live SAM.gov opportunities returned (meta={meta})"
    first = items[0]
    assert first.notice_id
    assert first.title
    assert first.ui_link and first.ui_link.startswith("https://sam.gov/")
    print(f"\nLIVE SAM.GOV SAMPLE: [{first.notice_id}] {first.title} ({first.ui_link})")
