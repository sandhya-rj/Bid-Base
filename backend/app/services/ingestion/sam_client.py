"""SAM.gov Opportunities API v2 and public search client."""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.ingestion.quota import (
    QuotaExceededError,
    log_api_request,
    remaining_quota,
)
from app.services.ingestion.sam_normalizer import (
    NormalizedOpportunity,
    normalize_api_v2_record,
    normalize_public_search_record,
)

SAM_V2_SEARCH_URL = "https://api.sam.gov/opportunities/v2/search"
SAM_PUBLIC_SEARCH_URL = "https://sam.gov/api/prod/sgs/v1/search/"
SAM_PUBLIC_RESOURCES_URL = (
    "https://sam.gov/api/prod/opps/v3/opportunities/{notice_id}/resources"
)
SAM_RESOURCE_DOWNLOAD_URL = (
    "https://sam.gov/api/prod/opps/v3/opportunities/resources/files/{resource_id}/download"
)


class SamGovClient:
    """Resumable, quota-aware SAM.gov client supporting API v2 and public search."""

    def __init__(self, timeout_seconds: float = 30.0) -> None:
        self.timeout_seconds = timeout_seconds

    async def fetch_api_v2_opportunities(
        self,
        db: AsyncSession,
        workspace_id: uuid.UUID,
        *,
        api_key: str,
        naics_codes: list[str],
        keywords: list[str],
        set_asides: list[str],
        posted_from: date,
        posted_to: date,
        max_records: int = 25,
        daily_quota_limit: int = 1000,
        start_page: int = 0,
        http_client: httpx.AsyncClient | None = None,
    ) -> tuple[list[NormalizedOpportunity], dict[str, Any]]:
        """Fetch opportunities from SAM.gov API v2 using zero-based GSA page index."""
        if not api_key:
            raise ValueError("SAM_GOV_API_KEY is required for api_v2 mode")

        results: list[NormalizedOpportunity] = []
        seen_ids: set[str] = set()
        requests_spent = 0
        page = start_page
        page_size = min(max_records, 100)

        owns_client = http_client is None
        client = http_client or httpx.AsyncClient(timeout=self.timeout_seconds)
        try:
            naics_list = naics_codes or [None]  # type: ignore[list-item]
            for naics in naics_list:
                page = start_page
                while len(results) < max_records:
                    rem = await remaining_quota(db, workspace_id, daily_quota_limit)
                    if rem <= 0:
                        raise QuotaExceededError(
                            f"Daily SAM.gov quota ({daily_quota_limit}) exhausted"
                        )

                    params: dict[str, Any] = {
                        "api_key": api_key,
                        "postedFrom": posted_from.strftime("%m/%d/%Y"),
                        "postedTo": posted_to.strftime("%m/%d/%Y"),
                        "limit": page_size,
                        "offset": page,
                    }
                    if naics:
                        params["ncode"] = naics
                    if keywords:
                        params["q"] = " ".join(keywords)
                    if set_asides:
                        params["typeOfSetAside"] = ",".join(set_asides)

                    resp = await client.get(SAM_V2_SEARCH_URL, params=params)
                    await log_api_request(
                        db, workspace_id, "sam_gov", SAM_V2_SEARCH_URL, resp.status_code
                    )
                    requests_spent += 1
                    resp.raise_for_status()
                    payload = resp.json()

                    opps = payload.get("opportunitiesData") or []
                    if not opps:
                        break

                    for raw in opps:
                        norm = normalize_api_v2_record(raw)
                        if norm.notice_id and norm.notice_id not in seen_ids:
                            seen_ids.add(norm.notice_id)
                            results.append(norm)
                            if len(results) >= max_records:
                                break

                    total_records = int(payload.get("totalRecords") or len(opps))
                    if (page + 1) * page_size >= total_records or len(opps) < page_size:
                        break
                    page += 1

            return results, {
                "source": "sam_api_v2",
                "next_page": page + 1,
                "requests_spent": requests_spent,
            }
        finally:
            if owns_client:
                await client.aclose()

    async def fetch_public_search_opportunities(
        self,
        *,
        naics_codes: list[str] | None = None,
        keywords: list[str] | None = None,
        set_asides: list[str] | None = None,
        max_records: int = 25,
        http_client: httpx.AsyncClient | None = None,
    ) -> tuple[list[NormalizedOpportunity], dict[str, Any]]:
        """Query SAM.gov public search endpoint (no API key required)."""
        owns_client = http_client is None
        client = http_client or httpx.AsyncClient(
            timeout=self.timeout_seconds,
            headers={"User-Agent": "BidBase-Procurement-Monitor/1.0"},
        )
        try:
            params: dict[str, Any] = {
                "index": "opp",
                "page": 0,
                "mode": "search",
                "sort": "-modifiedDate",
                "size": min(max_records, 50),
                "is_active": "true",
            }
            if keywords:
                params["q"] = " ".join(keywords)
            if naics_codes:
                params["naics"] = ",".join(naics_codes)
            if set_asides:
                params["set_aside"] = ",".join(set_asides)

            resp = await client.get(SAM_PUBLIC_SEARCH_URL, params=params)
            resp.raise_for_status()
            data = resp.json()
            raw_items = (data.get("_embedded") or {}).get("results") or []

            normalized: list[NormalizedOpportunity] = []
            for raw in raw_items[:max_records]:
                norm = normalize_public_search_record(raw)
                if not norm.notice_id:
                    continue
                attachments = await self._fetch_public_attachments(
                    client, norm.notice_id
                )
                if attachments:
                    norm = NormalizedOpportunity(
                        notice_id=norm.notice_id,
                        solicitation_number=norm.solicitation_number,
                        title=norm.title,
                        notice_type=norm.notice_type,
                        agency_name=norm.agency_name,
                        agency_code=norm.agency_code,
                        naics_code=norm.naics_code,
                        psc_code=norm.psc_code,
                        set_aside_code=norm.set_aside_code,
                        set_aside_label=norm.set_aside_label,
                        posted_date=norm.posted_date,
                        response_deadline=norm.response_deadline,
                        place_of_performance=norm.place_of_performance,
                        estimated_value_usd=norm.estimated_value_usd,
                        is_vehicle_ceiling=norm.is_vehicle_ceiling,
                        active=norm.active,
                        description_text=norm.description_text,
                        ui_link=norm.ui_link,
                        source_id=norm.source_id,
                        attachment_urls=attachments,
                        raw_json=norm.raw_json,
                    )
                normalized.append(norm)

            return normalized, {
                "source": "sam_public_search",
                "returned": len(normalized),
                "requests_spent": 0,
            }
        finally:
            if owns_client:
                await client.aclose()

    async def _fetch_public_attachments(
        self,
        client: httpx.AsyncClient,
        notice_id: str,
    ) -> list[dict[str, str]]:
        """Best-effort fetch of public attachment resource metadata for a notice."""
        url = SAM_PUBLIC_RESOURCES_URL.format(notice_id=notice_id)
        try:
            resp = await client.get(url)
            if resp.status_code != 200:
                return []
            payload = resp.json()
        except Exception:
            return []

        attachments: list[dict[str, str]] = []
        embedded = (payload.get("_embedded") or {}).get(
            "opportunityAttachmentList"
        ) or []
        for group in embedded:
            for item in group.get("attachments") or []:
                res_id = str(item.get("resourceId") or "").strip()
                name = str(item.get("name") or f"{res_id}.bin").strip()
                if res_id and item.get("deletedFlag") != "1":
                    attachments.append(
                        {
                            "resource_id": res_id,
                            "filename": name,
                            "url": SAM_RESOURCE_DOWNLOAD_URL.format(resource_id=res_id),
                        }
                    )
        return attachments
