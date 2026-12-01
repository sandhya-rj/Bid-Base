"""SAM.gov opportunity normalizer, FAR set-aside lookup, and vehicle ceiling detector."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

SET_ASIDE_CODES: dict[str, str] = {
    "SBA": "Total Small Business Set-Aside (FAR 19.5)",
    "SBP": "Partial Small Business Set-Aside (FAR 19.5)",
    "8A": "8(a) Set-Aside (FAR 19.8)",
    "8AN": "8(a) Sole Source (FAR 19.8)",
    "HZC": "Historically Underutilized Business (HUBZone) Set-Aside (FAR 19.13)",
    "HZS": "HUBZone Sole Source (FAR 19.13)",
    "SDVOSBC": "Service-Disabled Veteran-Owned Small Business (SDVOSB) Set-Aside (FAR 19.14)",
    "SDVOSBS": "SDVOSB Sole Source (FAR 19.14)",
    "WOSB": "Women-Owned Small Business (WOSB) Program Set-Aside (FAR 19.15)",
    "WOSBSS": "WOSB Program Sole Source (FAR 19.15)",
    "EDWOSB": "Economically Disadvantaged WOSB (EDWOSB) Program Set-Aside (FAR 19.15)",
    "EDWOSBSS": "EDWOSB Program Sole Source (FAR 19.15)",
    "LAS": "Local Area Set-Aside (FAR 26.2)",
    "IEE": "Indian Economic Enterprise (IEE) Set-Aside (DOI)",
    "ISBEE": "Indian Small Business Economic Enterprise (ISBEE) Set-Aside (DOI)",
    "BICiv": "Buy Indian Set-Aside (HHS, IHS)",
    "VSA": "Veteran-Owned Small Business Set-Aside (VA)",
    "VSS": "Veteran-Owned Small Business Sole Source (VA)",
}

_VEHICLE_PATTERN = re.compile(
    r"\b(gwac|idiq|indefinite[- ]delivery|multiple[- ]award|multi[- ]award|mac|bpa|blanket purchase|mas|federal supply schedule)\b",
    re.IGNORECASE,
)


def is_vehicle_ceiling(title: str | None, notice_type: str | None = None) -> bool:
    """Detect whether an opportunity represents a GWAC/IDIQ/BPA contract vehicle ceiling."""
    return bool(
        _VEHICLE_PATTERN.search(title or "")
        or _VEHICLE_PATTERN.search(notice_type or "")
    )


def parse_sam_datetime(value: Any) -> datetime | None:
    """Parse SAM.gov date/timestamp strings into timezone-aware UTC datetimes."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    text = str(value).strip()
    if not text:
        return None

    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        pass

    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
        "%m/%d/%Y",
        "%m/%d/%Y %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
    ):
        try:
            return datetime.strptime(text[:19], fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def parse_decimal_amount(value: Any) -> Decimal | None:
    """Parse currency strings into exact Decimal (never float)."""
    if value is None:
        return None
    cleaned = re.sub(r"[^0-9.-]", "", str(value).strip())
    if not cleaned or cleaned in {"-", "."}:
        return None
    try:
        return Decimal(cleaned).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


@dataclass(frozen=True)
class NormalizedOpportunity:
    """Canonical Bid Base opportunity representation across all SAM.gov sources."""

    notice_id: str
    solicitation_number: str | None
    title: str
    notice_type: str | None
    agency_name: str | None
    agency_code: str | None
    naics_code: str | None
    psc_code: str | None
    set_aside_code: str | None
    set_aside_label: str | None
    posted_date: datetime | None
    response_deadline: datetime | None
    place_of_performance: str | None
    estimated_value_usd: Decimal | None
    is_vehicle_ceiling: bool
    active: bool
    description_text: str
    ui_link: str | None
    source_id: str
    attachment_urls: list[dict[str, str]] = field(default_factory=list)
    raw_json: dict[str, Any] = field(default_factory=dict)


def compute_opportunity_hash(norm: NormalizedOpportunity) -> str:
    """Compute a deterministic SHA-256 hash over core opportunity content for diff detection."""
    body = {
        "notice_id": norm.notice_id,
        "solicitation_number": norm.solicitation_number,
        "title": norm.title,
        "notice_type": norm.notice_type,
        "agency_name": norm.agency_name,
        "naics_code": norm.naics_code,
        "psc_code": norm.psc_code,
        "set_aside_code": norm.set_aside_code,
        "response_deadline": (
            norm.response_deadline.isoformat() if norm.response_deadline else None
        ),
        "active": norm.active,
        "description_text": norm.description_text,
    }
    encoded = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _format_pop(pop: Any) -> str | None:
    if not pop:
        return None
    if isinstance(pop, str):
        return pop.strip()[:255] or None
    if isinstance(pop, dict):
        city = (pop.get("city") or {}).get("name") if isinstance(pop.get("city"), dict) else pop.get("city")
        state = (pop.get("state") or {}).get("code") if isinstance(pop.get("state"), dict) else pop.get("state")
        country = (pop.get("country") or {}).get("code") if isinstance(pop.get("country"), dict) else pop.get("country")
        parts = [str(p).strip() for p in (city, state, country) if p]
        return ", ".join(parts)[:255] if parts else None
    return None


def normalize_api_v2_record(raw: dict[str, Any]) -> NormalizedOpportunity:
    """Normalize a SAM.gov Opportunities API v2 JSON record."""
    notice_id = str(raw.get("noticeId") or "").strip()
    title = str(raw.get("title") or "Untitled Opportunity").strip()
    notice_type = str(raw.get("type") or raw.get("baseType") or "").strip() or None
    set_aside_code = str(raw.get("typeOfSetAside") or "").strip() or None
    set_aside_label = (
        str(raw.get("typeOfSetAsideDescription") or "").strip()
        or (SET_ASIDE_CODES.get(set_aside_code) if set_aside_code else None)
    )
    award = raw.get("award") if isinstance(raw.get("award"), dict) else {}
    est_value = parse_decimal_amount(award.get("amount") or raw.get("awardAmount"))
    active_raw = raw.get("active", True)
    active = (
        active_raw
        if isinstance(active_raw, bool)
        else str(active_raw).strip().lower() in {"yes", "true", "1", "y"}
    )
    resource_links = raw.get("resourceLinks") or []
    attachments = [
        {"url": str(url), "filename": f"attachment_{idx + 1}"}
        for idx, url in enumerate(resource_links)
        if url
    ]

    return NormalizedOpportunity(
        notice_id=notice_id,
        solicitation_number=str(raw.get("solicitationNumber") or "").strip() or None,
        title=title,
        notice_type=notice_type,
        agency_name=str(raw.get("fullParentPathName") or raw.get("department") or "").strip() or None,
        agency_code=str(raw.get("fullParentPathCode") or "").strip() or None,
        naics_code=str(raw.get("naicsCode") or "").strip() or None,
        psc_code=str(raw.get("classificationCode") or "").strip() or None,
        set_aside_code=set_aside_code,
        set_aside_label=set_aside_label,
        posted_date=parse_sam_datetime(raw.get("postedDate")),
        response_deadline=parse_sam_datetime(raw.get("responseDeadLine")),
        place_of_performance=_format_pop(raw.get("placeOfPerformance")),
        estimated_value_usd=est_value,
        is_vehicle_ceiling=is_vehicle_ceiling(title, notice_type),
        active=active,
        description_text=str(raw.get("description") or "").strip(),
        ui_link=str(raw.get("uiLink") or (f"https://sam.gov/opp/{notice_id}/view" if notice_id else "")).strip() or None,
        source_id="sam_api_v2",
        attachment_urls=attachments,
        raw_json=dict(raw),
    )


def normalize_public_search_record(raw: dict[str, Any]) -> NormalizedOpportunity:
    """Normalize a SAM.gov public search (/api/prod/sgs/v1/search/) JSON record."""
    notice_id = str(raw.get("_id") or raw.get("noticeId") or "").strip()
    title = str(raw.get("title") or "Untitled Opportunity").strip()
    notice_type = (
        (raw.get("type") or {}).get("value")
        if isinstance(raw.get("type"), dict)
        else raw.get("type")
    )
    notice_type_str = str(notice_type).strip() if notice_type else None
    org_hierarchy = raw.get("organizationHierarchy") or []
    agency_name = None
    agency_code = None
    if isinstance(org_hierarchy, list) and org_hierarchy:
        names = [str(o.get("name") or "").strip() for o in org_hierarchy if isinstance(o, dict) and o.get("name")]
        codes = [str(o.get("organizationId") or "").strip() for o in org_hierarchy if isinstance(o, dict) and o.get("organizationId")]
        agency_name = ".".join(names) if names else None
        agency_code = ".".join(codes) if codes else None

    naics_list = raw.get("naics") or []
    naics_code = None
    if isinstance(naics_list, list) and naics_list:
        first = naics_list[0]
        naics_code = str(first.get("code") if isinstance(first, dict) else first).strip() or None
    elif raw.get("naicsCode"):
        naics_code = str(raw.get("naicsCode")).strip() or None

    psc_list = raw.get("psc") or []
    psc_code = None
    if isinstance(psc_list, list) and psc_list:
        first_p = psc_list[0]
        psc_code = str(first_p.get("code") if isinstance(first_p, dict) else first_p).strip() or None

    set_aside = raw.get("setAside")
    set_aside_code = str(set_aside.get("code") if isinstance(set_aside, dict) else (set_aside or "")).strip() or None
    set_aside_label = (
        str(set_aside.get("value") or "").strip() if isinstance(set_aside, dict) else None
    ) or (SET_ASIDE_CODES.get(set_aside_code) if set_aside_code else None)

    descriptions = raw.get("descriptions") or []
    desc_text = ""
    if isinstance(descriptions, list) and descriptions:
        desc_text = "\n".join(
            str(d.get("content") or d.get("body") or "")
            for d in descriptions
            if isinstance(d, dict)
        ).strip()
    elif raw.get("description"):
        desc_text = str(raw.get("description")).strip()

    return NormalizedOpportunity(
        notice_id=notice_id,
        solicitation_number=str(raw.get("solicitationNumber") or "").strip() or None,
        title=title,
        notice_type=notice_type_str,
        agency_name=agency_name,
        agency_code=agency_code,
        naics_code=naics_code,
        psc_code=psc_code,
        set_aside_code=set_aside_code,
        set_aside_label=set_aside_label,
        posted_date=parse_sam_datetime(raw.get("publishDate") or raw.get("postedDate")),
        response_deadline=parse_sam_datetime(raw.get("responseDate") or raw.get("responseDeadLine")),
        place_of_performance=_format_pop(raw.get("placeOfPerformance")),
        estimated_value_usd=parse_decimal_amount(raw.get("awardAmount")),
        is_vehicle_ceiling=is_vehicle_ceiling(title, notice_type_str),
        active=bool(raw.get("isActive", True)),
        description_text=desc_text,
        ui_link=f"https://sam.gov/opp/{notice_id}/view" if notice_id else None,
        source_id="sam_public_search",
        attachment_urls=[],
        raw_json=dict(raw),
    )


def normalize_bulk_csv_row(row: dict[str, Any]) -> NormalizedOpportunity:
    """Normalize a row from SAM.gov Data Services ContractOpportunitiesFullCSV.csv."""
    notice_id = str(row.get("NoticeId") or "").strip()
    title = str(row.get("Title") or "Untitled Opportunity").strip()
    notice_type = str(row.get("Type") or row.get("BaseType") or "").strip() or None
    set_aside_code = str(row.get("SetASideCode") or "").strip() or None
    set_aside_label = (
        str(row.get("SetASide") or "").strip()
        or (SET_ASIDE_CODES.get(set_aside_code) if set_aside_code else None)
    )
    pop_parts = [
        str(row.get(k) or "").strip()
        for k in ("PopCity", "PopState", "PopCountry")
        if str(row.get(k) or "").strip()
    ]
    active_str = str(row.get("Active") or "Yes").strip().lower()
    active = active_str in {"yes", "true", "1", "y"}

    return NormalizedOpportunity(
        notice_id=notice_id,
        solicitation_number=str(row.get("Sol#") or "").strip() or None,
        title=title,
        notice_type=notice_type,
        agency_name=str(row.get("Department/Ind.Agency") or row.get("Sub-Tier") or "").strip() or None,
        agency_code=str(row.get("CGAC") or row.get("FPDS Code") or "").strip() or None,
        naics_code=str(row.get("NaicsCode") or "").strip() or None,
        psc_code=str(row.get("ClassificationCode") or "").strip() or None,
        set_aside_code=set_aside_code,
        set_aside_label=set_aside_label,
        posted_date=parse_sam_datetime(row.get("PostedDate")),
        response_deadline=parse_sam_datetime(row.get("ResponseDeadLine")),
        place_of_performance=", ".join(pop_parts)[:255] if pop_parts else None,
        estimated_value_usd=parse_decimal_amount(row.get("Award$")),
        is_vehicle_ceiling=is_vehicle_ceiling(title, notice_type),
        active=active,
        description_text=str(row.get("Description") or "").strip(),
        ui_link=str(row.get("Link") or (f"https://sam.gov/opp/{notice_id}/view" if notice_id else "")).strip() or None,
        source_id="sam_bulk_csv",
        attachment_urls=[],
        raw_json=dict(row),
    )
