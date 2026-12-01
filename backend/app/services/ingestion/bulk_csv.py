"""Streaming SAM.gov public Data Services bulk CSV ingestion worker."""

from __future__ import annotations

import csv
from collections.abc import Iterable
from typing import Any

import httpx

from app.core.config import get_settings
from app.services.ingestion.sam_normalizer import (
    NormalizedOpportunity,
    normalize_bulk_csv_row,
)

SAM_BULK_CSV_URLS = (
    "https://sam.gov/api/prod/fileextractservices/v1/api/download/Contract%20Opportunities/datagov/ContractOpportunitiesFullCSV.csv?privacy=Public",
    get_settings().SAM_GOV_BULK_CSV_URL,
)


def _matches_filters(
    norm: NormalizedOpportunity,
    *,
    naics_filters: list[str],
    keyword_filters: list[str],
    set_aside_filters: list[str],
    active_only: bool,
) -> bool:
    if active_only and not norm.active:
        return False
    if naics_filters:
        if not norm.naics_code or not any(
            norm.naics_code.startswith(code.strip()) for code in naics_filters if code.strip()
        ):
            return False
    if set_aside_filters:
        if not norm.set_aside_code or norm.set_aside_code not in set_aside_filters:
            return False
    if keyword_filters:
        haystack = f"{norm.title}\n{norm.description_text}".lower()
        if not any(kw.strip().lower() in haystack for kw in keyword_filters if kw.strip()):
            return False
    return True


def parse_bulk_csv_lines(
    lines: Iterable[str],
    *,
    naics_filters: list[str] | None = None,
    keyword_filters: list[str] | None = None,
    set_aside_filters: list[str] | None = None,
    max_records: int = 50,
    start_row: int = 0,
    active_only: bool = True,
) -> tuple[list[NormalizedOpportunity], dict[str, Any]]:
    """Stream-parse SAM.gov bulk CSV lines with NAICS/keyword/set-aside filters and resume cursor."""
    naics_list = naics_filters or []
    kw_list = keyword_filters or []
    sa_list = set_aside_filters or []

    reader = csv.DictReader(lines)
    matched: list[NormalizedOpportunity] = []
    rows_scanned = 0
    last_row_index = start_row

    for idx, row in enumerate(reader):
        if idx < start_row:
            continue
        rows_scanned += 1
        last_row_index = idx + 1
        norm = normalize_bulk_csv_row(row)
        if not norm.notice_id:
            continue
        if _matches_filters(
            norm,
            naics_filters=naics_list,
            keyword_filters=kw_list,
            set_aside_filters=sa_list,
            active_only=active_only,
        ):
            matched.append(norm)
            if len(matched) >= max_records:
                break

    return matched, {
        "source": "sam_bulk_csv",
        "next_row": last_row_index,
        "rows_scanned": rows_scanned,
        "requests_spent": 0,
    }


async def fetch_bulk_csv_opportunities(
    *,
    naics_filters: list[str] | None = None,
    keyword_filters: list[str] | None = None,
    set_aside_filters: list[str] | None = None,
    max_records: int = 50,
    start_row: int = 0,
    url: str | None = None,
    http_client: httpx.AsyncClient | None = None,
) -> tuple[list[NormalizedOpportunity], dict[str, Any]]:
    """Stream SAM.gov public bulk CSV without buffering the entire file in memory."""
    urls_to_try = [url] if url else list(dict.fromkeys(SAM_BULK_CSV_URLS))
    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(timeout=60.0, follow_redirects=True)
    last_exc: Exception | None = None

    try:
        for target_url in urls_to_try:
            try:
                async with client.stream("GET", target_url) as resp:
                    resp.raise_for_status()
                    naics_list = naics_filters or []
                    kw_list = keyword_filters or []
                    sa_list = set_aside_filters or []

                    matched: list[NormalizedOpportunity] = []
                    header: list[str] | None = None
                    rows_scanned = 0
                    last_row_index = start_row
                    row_idx = -1

                    async for raw_line in resp.aiter_lines():
                        if not raw_line:
                            continue
                        if header is None:
                            header = next(csv.reader([raw_line]))
                            continue
                        row_idx += 1
                        if row_idx < start_row:
                            continue
                        rows_scanned += 1
                        last_row_index = row_idx + 1
                        try:
                            values = next(csv.reader([raw_line]))
                        except csv.Error:
                            continue
                        if len(values) < len(header):
                            values.extend([""] * (len(header) - len(values)))
                        row_dict = dict(zip(header, values))
                        norm = normalize_bulk_csv_row(row_dict)
                        if not norm.notice_id:
                            continue
                        if _matches_filters(
                            norm,
                            naics_filters=naics_list,
                            keyword_filters=kw_list,
                            set_aside_filters=sa_list,
                            active_only=True,
                        ):
                            matched.append(norm)
                            if len(matched) >= max_records:
                                break

                    return matched, {
                        "source": "sam_bulk_csv",
                        "url": target_url,
                        "next_row": last_row_index,
                        "rows_scanned": rows_scanned,
                        "requests_spent": 0,
                    }
            except Exception as exc:
                last_exc = exc
                continue
        if last_exc is not None:
            raise last_exc
        return [], {"source": "sam_bulk_csv", "next_row": start_row, "rows_scanned": 0}
    finally:
        if owns_client:
            await client.aclose()
