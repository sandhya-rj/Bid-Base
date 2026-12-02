"""Ontology-guided document-to-KG extractor with strict page-level and text-span provenance."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from app.services.vault.docling_service import ParsedVaultDocument

_UEI_RE = re.compile(r"(?:UEI|Unique Entity ID)[:\s#]*([A-Z0-9]{12})\b", re.IGNORECASE)
_CAGE_RE = re.compile(r"(?:CAGE|NCAGE)[:\s#]*([A-Z0-9]{5})\b", re.IGNORECASE)
_NAICS_RE = re.compile(r"(?:NAICS(?:\s+Code)?s?[:\s#]*)((?:54|51|56|33|23|42|61|62|81|92)\d{4}(?:[,\s/]+(?:54|51|56|33|23|42|61|62|81|92)\d{4})*)", re.IGNORECASE)
_CERT_RE = re.compile(
    r"\b(ISO(?:/IEC)?\s*27001(?::20\d{2})?|FedRAMP\s+(?:High|Moderate|Low)|CMMC\s+Level\s+[123]|SOC\s*2\s+Type\s+[II12]+|ISO\s*9001(?::20\d{2})?)\b",
    re.IGNORECASE,
)
_CERT_NUM_RE = re.compile(r"(?:Certificate\s*(?:No\.?|Number|#)|Cert\s*#)[:\s]*([A-Z0-9-]{4,32})", re.IGNORECASE)
_EXPIRY_RE = re.compile(r"(?:Valid\s*(?:Until|Through|To)|Expir(?:y|ation|es)(?:\s+Date)?)[:\s]*(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})", re.IGNORECASE)
_CONTRACT_RE = re.compile(r"(?:Contract(?:\s*(?:No\.?|Number|#))?|Task\s*Order)[:\s#]*([A-Z0-9]{6,22}(?:-[A-Z0-9]+)?)", re.IGNORECASE)
_MONEY_RE = re.compile(r"\$\s*([\d,]+(?:\.\d{1,2})?)\s*(million|M|thousand|K)?\b", re.IGNORECASE)
_TURNOVER_RE = re.compile(
    r"(?:Annual\s+(?:Revenue|Turnover)|FY\s*20\d{2}\s+(?:Revenue|Turnover)|Gross\s+Receipts)[^$\n]{0,40}\$\s*([\d,]+(?:\.\d{1,2})?)\s*(million|M|thousand|K)?",
    re.IGNORECASE,
)
_FY_RE = re.compile(r"\bFY\s*(20\d{2})\b", re.IGNORECASE)
_COMPANY_RE = re.compile(
    r"\b([A-Z][A-Za-z0-9&.,' -]{2,60}?\s+(?:LLC|Inc\.?|Corp\.?|Corporation|Ltd\.?|LLP))\b"
)
_AGENCY_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b(?:DHS\s*CISA|CISA|Cybersecurity and Infrastructure Security Agency)\b", re.I), "DHS CISA"),
    (re.compile(r"\b(?:DHS\s*FEMA|FEMA|Federal Emergency Management Agency)\b", re.I), "DHS FEMA"),
    (re.compile(r"\b(?:Department of Homeland Security|HOMELAND SECURITY,?\s*DEPARTMENT OF|DHS)\b", re.I), "Department of Homeland Security"),
    (re.compile(r"\b(?:Department of Veterans Affairs|VETERANS AFFAIRS,?\s*DEPARTMENT OF|VA\s+TAC)\b", re.I), "Department of Veterans Affairs"),
    (re.compile(r"\b(?:U\.S\.\s*Army|United States Army|Army\s+Contracting)\b", re.I), "U.S. Army"),
    (re.compile(r"\b(?:DISA|Defense Information Systems Agency)\b", re.I), "DISA"),
    (re.compile(r"\b(?:Department of Defense|DEPT OF DEFENSE|DoD)\b", re.I), "Department of Defense"),
]


@dataclass
class ExtractedEntityFact:
    node_type: str
    external_key: str
    label: str
    properties: dict[str, Any]
    page_number: int
    text_span: str
    confidence: Decimal = Decimal("0.9200")
    bbox: dict[str, float] | None = None


@dataclass
class ExtractedEdgeFact:
    source_type_name: str
    source_key: str
    target_type_name: str
    target_key: str
    edge_type: str
    page_number: int
    text_span: str
    confidence: Decimal = Decimal("0.9000")


@dataclass
class DocumentExtractionBundle:
    document_id: uuid.UUID
    document_version: int
    document_class: str
    entities: list[ExtractedEntityFact] = field(default_factory=list)
    edges: list[ExtractedEdgeFact] = field(default_factory=list)
    financial_turnover_usd: Decimal | None = None
    fiscal_year: int | None = None
    uei: str | None = None
    cage_code: str | None = None
    certifications: list[dict[str, Any]] = field(default_factory=list)
    contracts: list[dict[str, Any]] = field(default_factory=list)


def _parse_money(raw_num: str, suffix: str | None) -> Decimal | None:
    try:
        val = Decimal(raw_num.replace(",", ""))
    except InvalidOperation:
        return None
    if suffix:
        s = suffix.lower()
        if s in ("m", "million"):
            val *= Decimal("1000000")
        elif s in ("k", "thousand"):
            val *= Decimal("1000")
    return val.quantize(Decimal("0.01"))


def _parse_date_str(raw: str) -> date | None:
    raw = raw.strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", raw):
        try:
            return date.fromisoformat(raw)
        except ValueError:
            return None
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", raw)
    if m:
        try:
            return date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
        except ValueError:
            return None
    return None


def _snippet(page_text: str, start: int, end: int, pad: int = 45) -> str:
    lo = max(0, start - pad)
    hi = min(len(page_text), end + pad)
    return " ".join(page_text[lo:hi].split())


def extract_ontology_from_parsed_document(
    *,
    document_id: uuid.UUID,
    document_version: int,
    document_title: str,
    sha256_hash: str,
    parsed: ParsedVaultDocument,
) -> DocumentExtractionBundle:
    """Extract canonical 18-class entities & relationships with mandatory page/span provenance."""
    bundle = DocumentExtractionBundle(
        document_id=document_id,
        document_version=document_version,
        document_class=parsed.document_class,
    )

    doc_key = str(document_id)
    first_span = (parsed.pages[0].text[:160].strip() if parsed.pages else document_title) or document_title
    bundle.entities.append(
        ExtractedEntityFact(
            node_type="EvidenceDocument",
            external_key=doc_key,
            label=document_title,
            properties={
                "doc_type": parsed.document_class,
                "sha256_hash": sha256_hash,
                "page_count": parsed.page_count,
                "ocr_applied": parsed.ocr_applied,
                "version_number": document_version,
            },
            page_number=1,
            text_span=first_span,
            confidence=Decimal("1.0000"),
        )
    )

    seen_entities: set[tuple[str, str]] = {("EvidenceDocument", doc_key)}

    def add_entity(fact: ExtractedEntityFact) -> None:
        sig = (fact.node_type, fact.external_key)
        if sig not in seen_entities:
            seen_entities.add(sig)
            bundle.entities.append(fact)

    primary_company_key: str | None = None

    for page in parsed.pages:
        txt = page.text
        if not txt.strip():
            continue
        pno = page.page_number

        # 1. LegalEntity mentions
        for m in _COMPANY_RE.finditer(txt):
            cname = " ".join(m.group(1).split())
            ckey = cname.lower()
            span = _snippet(txt, m.start(), m.end())
            if primary_company_key is None:
                primary_company_key = ckey
            add_entity(
                ExtractedEntityFact(
                    node_type="LegalEntity",
                    external_key=ckey,
                    label=cname,
                    properties={"entity_role": "company"},
                    page_number=pno,
                    text_span=span,
                    confidence=Decimal("0.8800"),
                )
            )
            bundle.edges.append(
                ExtractedEdgeFact(
                    source_type_name="LegalEntity",
                    source_key=ckey,
                    target_type_name="EvidenceDocument",
                    target_key=doc_key,
                    edge_type="MENTIONED_IN",
                    page_number=pno,
                    text_span=span,
                )
            )

        # 2. UEI / CAGE Registration
        uei_m = _UEI_RE.search(txt)
        cage_m = _CAGE_RE.search(txt)
        if uei_m or cage_m:
            uei_val = uei_m.group(1).upper() if uei_m else None
            cage_val = cage_m.group(1).upper() if cage_m else None
            if uei_val:
                bundle.uei = uei_val
            if cage_val:
                bundle.cage_code = cage_val
            m_ref = uei_m or cage_m
            assert m_ref is not None
            span = _snippet(txt, m_ref.start(), m_ref.end())
            reg_key = uei_val or f"cage:{cage_val}"
            add_entity(
                ExtractedEntityFact(
                    node_type="Registration",
                    external_key=reg_key,
                    label=f"SAM Registration {reg_key}",
                    properties={"uei": uei_val, "cage_code": cage_val},
                    page_number=pno,
                    text_span=span,
                    confidence=Decimal("0.9700"),
                )
            )
            bundle.edges.append(
                ExtractedEdgeFact(
                    source_type_name="Registration",
                    source_key=reg_key,
                    target_type_name="EvidenceDocument",
                    target_key=doc_key,
                    edge_type="EXTRACTED_FROM",
                    page_number=pno,
                    text_span=span,
                )
            )

        # 3. NAICS Classifications
        for m in _NAICS_RE.finditer(txt):
            codes = re.findall(r"\b\d{6}\b", m.group(1))
            span = _snippet(txt, m.start(), m.end())
            for code in codes:
                add_entity(
                    ExtractedEntityFact(
                        node_type="Classification",
                        external_key=f"NAICS:{code}",
                        label=f"NAICS {code}",
                        properties={"classification_type": "NAICS", "code": code},
                        page_number=pno,
                        text_span=span,
                        confidence=Decimal("0.9500"),
                    )
                )
                bundle.edges.append(
                    ExtractedEdgeFact(
                        source_type_name="Classification",
                        source_key=f"NAICS:{code}",
                        target_type_name="EvidenceDocument",
                        target_key=doc_key,
                        edge_type="EXTRACTED_FROM",
                        page_number=pno,
                        text_span=span,
                    )
                )

        # 4. Certifications
        for m in _CERT_RE.finditer(txt):
            cert_name = " ".join(m.group(1).split())
            span = _snippet(txt, m.start(), m.end(), pad=70)
            cert_num_m = _CERT_NUM_RE.search(txt)
            exp_m = _EXPIRY_RE.search(txt)
            cert_num = cert_num_m.group(1) if cert_num_m else None
            exp_date = _parse_date_str(exp_m.group(1)) if exp_m else None
            cert_key = (cert_num or cert_name).lower().replace(" ", "-")
            add_entity(
                ExtractedEntityFact(
                    node_type="Certification",
                    external_key=cert_key,
                    label=cert_name,
                    properties={
                        "cert_name": cert_name,
                        "cert_code": cert_num,
                        "expiry_date": exp_date.isoformat() if exp_date else None,
                    },
                    page_number=pno,
                    text_span=span,
                    confidence=Decimal("0.9500"),
                )
            )
            bundle.certifications.append(
                {
                    "cert_name": cert_name,
                    "cert_code": cert_num,
                    "expiry_date": exp_date.isoformat() if exp_date else None,
                    "page_number": pno,
                    "text_span": span,
                }
            )
            bundle.edges.append(
                ExtractedEdgeFact(
                    source_type_name="Certification",
                    source_key=cert_key,
                    target_type_name="EvidenceDocument",
                    target_key=doc_key,
                    edge_type="SUPPORTED_BY_EVIDENCE",
                    page_number=pno,
                    text_span=span,
                )
            )

        # 5. Agencies
        page_agencies: list[str] = []
        for pat, canonical_agency in _AGENCY_PATTERNS:
            m = pat.search(txt)
            if m:
                span = _snippet(txt, m.start(), m.end())
                ag_key = canonical_agency.lower().replace(" ", "_")
                page_agencies.append(ag_key)
                add_entity(
                    ExtractedEntityFact(
                        node_type="Agency",
                        external_key=ag_key,
                        label=canonical_agency,
                        properties={"canonical_agency": canonical_agency},
                        page_number=pno,
                        text_span=span,
                        confidence=Decimal("0.9400"),
                    )
                )
                bundle.edges.append(
                    ExtractedEdgeFact(
                        source_type_name="Agency",
                        source_key=ag_key,
                        target_type_name="EvidenceDocument",
                        target_key=doc_key,
                        edge_type="MENTIONED_IN",
                        page_number=pno,
                        text_span=span,
                    )
                )

        # 6. Contracts / Past Performance Projects
        for m in _CONTRACT_RE.finditer(txt):
            cnum = m.group(1).upper()
            span = _snippet(txt, m.start(), m.end(), pad=80)
            local_window = txt[max(0, m.start() - 60) : min(len(txt), m.end() + 180)]
            money_m = _MONEY_RE.search(local_window)
            val_usd = _parse_money(money_m.group(1), money_m.group(2)) if money_m else None
            add_entity(
                ExtractedEntityFact(
                    node_type="Contract",
                    external_key=cnum,
                    label=f"Contract {cnum}",
                    properties={
                        "contract_number": cnum,
                        "value_usd": str(val_usd) if val_usd is not None else None,
                    },
                    page_number=pno,
                    text_span=span,
                    confidence=Decimal("0.9300"),
                )
            )
            bundle.contracts.append(
                {
                    "contract_number": cnum,
                    "value_usd": str(val_usd) if val_usd is not None else None,
                    "agencies": list(page_agencies),
                    "page_number": pno,
                    "text_span": span,
                }
            )
            bundle.edges.append(
                ExtractedEdgeFact(
                    source_type_name="Contract",
                    source_key=cnum,
                    target_type_name="EvidenceDocument",
                    target_key=doc_key,
                    edge_type="SUPPORTED_BY_EVIDENCE",
                    page_number=pno,
                    text_span=span,
                )
            )
            for ag_key in page_agencies:
                bundle.edges.append(
                    ExtractedEdgeFact(
                        source_type_name="Contract",
                        source_key=cnum,
                        target_type_name="Agency",
                        target_key=ag_key,
                        edge_type="AWARDED_BY",
                        page_number=pno,
                        text_span=span,
                    )
                )

        # 7. Financial Records (Annual Revenue / Turnover)
        turn_m = _TURNOVER_RE.search(txt)
        if turn_m:
            val_usd = _parse_money(turn_m.group(1), turn_m.group(2))
            if val_usd is not None:
                fy_m = _FY_RE.search(txt)
                fy = int(fy_m.group(1)) if fy_m else 2025
                bundle.financial_turnover_usd = val_usd
                bundle.fiscal_year = fy
                span = _snippet(txt, turn_m.start(), turn_m.end())
                fin_key = f"FY{fy}:{doc_key[:8]}"
                add_entity(
                    ExtractedEntityFact(
                        node_type="FinancialRecord",
                        external_key=fin_key,
                        label=f"FY{fy} Turnover ${val_usd:,.2f}",
                        properties={
                            "fiscal_year": fy,
                            "annual_revenue_usd": str(val_usd),
                        },
                        page_number=pno,
                        text_span=span,
                        confidence=Decimal("0.9600"),
                    )
                )
                bundle.edges.append(
                    ExtractedEdgeFact(
                        source_type_name="FinancialRecord",
                        source_key=fin_key,
                        target_type_name="EvidenceDocument",
                        target_key=doc_key,
                        edge_type="EXTRACTED_FROM",
                        page_number=pno,
                        text_span=span,
                    )
                )

    return bundle
