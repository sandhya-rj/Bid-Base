"""Source-attributed external entity enrichment and deterministic UEI/CAGE/NAICS validation."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

import httpx

from app.core.config import get_settings

_UEI_PATTERN = re.compile(r"^[A-Z0-9]{12}$")
_CAGE_PATTERN = re.compile(r"^[A-Z0-9]{5}$")

_NAICS_CATALOG: dict[str, str] = {
    "541511": "Custom Computer Programming Services",
    "541512": "Computer Systems Design Services",
    "541513": "Computer Facilities Management Services",
    "541519": "Other Computer Related Services",
    "541611": "Administrative Management and General Management Consulting Services",
    "541690": "Other Scientific and Technical Consulting Services",
    "541715": "Research and Development in the Physical, Engineering, and Life Sciences",
    "518210": "Computing Infrastructure Providers, Data Processing, Web Hosting",
    "561210": "Facilities Support Services",
    "334111": "Electronic Computer Manufacturing",
}

_PSC_CATALOG: dict[str, str] = {
    "D302": "IT and Telecom - Systems Development",
    "D307": "IT and Telecom - IT Strategy and Architecture",
    "D310": "IT and Telecom - Cyber Security and Data Backup",
    "D318": "IT and Telecom - Integrated Hardware/Software/Services",
    "D399": "IT and Telecom - Other IT and Telecommunications",
    "R408": "Support - Professional: Program Management/Support",
    "R425": "Support - Professional: Engineering/Technical",
    "7A21": "IT and Telecom - Business Application Software (Perpetual)",
}


def validate_uei(uei: str | None) -> bool:
    return bool(uei and _UEI_PATTERN.match(uei.strip().upper()))


def validate_cage(cage_code: str | None) -> bool:
    return bool(cage_code and _CAGE_PATTERN.match(cage_code.strip().upper()))


def lookup_naics_label(code: str) -> str:
    clean = code.strip()
    return _NAICS_CATALOG.get(clean, f"NAICS {clean}")


def lookup_psc_label(code: str) -> str:
    clean = code.strip().upper()
    return _PSC_CATALOG.get(clean, f"PSC {clean}")


async def enrich_legal_entity(
    *,
    legal_name: str,
    uei: str | None = None,
    cage_code: str | None = None,
    naics_codes: list[str] | None = None,
) -> dict[str, Any]:
    """Enrich entity metadata from SAM.gov Entity API (when configured) + deterministic validation."""
    now_iso = datetime.now(timezone.utc).isoformat()
    norm_uei = uei.strip().upper() if uei else None
    norm_cage = cage_code.strip().upper() if cage_code else None
    uei_valid = validate_uei(norm_uei)
    cage_valid = validate_cage(norm_cage)

    settings = get_settings()
    sam_payload: dict[str, Any] | None = None
    source_label = "Bid Base Deterministic Federal Reference Registry"

    if settings.SAM_GOV_API_KEY and norm_uei and uei_valid:
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.get(
                    "https://api.sam.gov/entity-information/v3/entities",
                    params={
                        "api_key": settings.SAM_GOV_API_KEY,
                        "ueiSAM": norm_uei,
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    entities = data.get("entityData") or []
                    if entities:
                        ent = entities[0]
                        reg = ent.get("entityRegistration", {})
                        core = ent.get("coreData", {})
                        sam_payload = {
                            "legal_name": reg.get("legalBusinessName") or legal_name,
                            "uei": reg.get("ueiSAM") or norm_uei,
                            "cage_code": reg.get("cageCode") or norm_cage,
                            "sam_status": reg.get("registrationStatus") or "Active",
                            "sam_expiry_date": reg.get("registrationExpirationDate"),
                            "incorporation_state": (core.get("generalInformation") or {}).get("stateOfIncorporationCode"),
                            "physical_address": core.get("physicalAddress") or {},
                        }
                        source_label = "SAM.gov Entity Information API v3"
        except Exception:
            sam_payload = None

    enriched_naics = [
        {"code": c.strip(), "label": lookup_naics_label(c)}
        for c in (naics_codes or [])
        if c.strip()
    ]

    fields: dict[str, Any] = {
        "legal_name": (sam_payload or {}).get("legal_name") or legal_name.strip(),
        "uei": (sam_payload or {}).get("uei") or norm_uei,
        "uei_format_valid": uei_valid,
        "cage_code": (sam_payload or {}).get("cage_code") or norm_cage,
        "cage_format_valid": cage_valid,
        "sam_status": (sam_payload or {}).get("sam_status") or ("active" if uei_valid else "unverified"),
        "sam_expiry_date": (sam_payload or {}).get("sam_expiry_date"),
        "incorporation_state": (sam_payload or {}).get("incorporation_state"),
        "naics_resolved": enriched_naics,
    }

    return {
        "source": source_label,
        "retrieved_at": now_iso,
        "requires_confirmation": True,
        "fields": fields,
    }
