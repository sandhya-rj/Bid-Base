"""Tests for multi-format Evidence Vault parsing, AES-GCM encryption, and ontology extraction."""

from __future__ import annotations

import io
import uuid
from decimal import Decimal

from reportlab.pdfgen import canvas

from app.services.vault.docling_graph_extractor import extract_ontology_from_parsed_document
from app.services.vault.docling_service import (
    compute_text_simhash,
    parse_vault_document,
    read_decrypted_evidence_bytes,
    simhash_similarity,
    store_encrypted_evidence_bytes,
)


def _make_pdf(pages_lines: list[list[str]]) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for lines in pages_lines:
        y = 750
        for line in lines:
            c.drawString(50, y, line)
            y -= 20
        c.showPage()
    c.save()
    return buf.getvalue()


def test_real_pdf_extraction_provenance_and_encryption() -> None:
    pdf_bytes = _make_pdf(
        [
            [
                "Reva Federal Systems LLC - Past Performance Dossier",
                "UEI: R7V4G8K2M9P3   CAGE: 8RFS1   NAICS: 541512, 541519",
                "Contract Number: 70RTAC24F00000412   Agency: DHS CISA   Value: $1.45 million",
            ],
            [
                "ISO/IEC 27001:2022 Certificate Number: ISO-27001-99421 Valid Until: 2027-12-31",
                "FY 2025 Annual Revenue: $8,500,000.00 (Audited)",
            ],
        ]
    )

    ws_id = uuid.uuid4()
    rel_path, sha256 = store_encrypted_evidence_bytes(ws_id, "reva_dossier.pdf", pdf_bytes)
    decrypted = read_decrypted_evidence_bytes(ws_id, rel_path)
    assert decrypted == pdf_bytes

    parsed = parse_vault_document(decrypted, "reva_dossier.pdf", "application/pdf")
    assert parsed.page_count == 2
    assert parsed.sha256_hash == sha256

    bundle = extract_ontology_from_parsed_document(
        document_id=uuid.uuid4(),
        document_version=1,
        document_title="Reva Past Performance & Certs",
        sha256_hash=sha256,
        parsed=parsed,
    )

    assert bundle.uei == "R7V4G8K2M9P3"
    assert bundle.cage_code == "8RFS1"
    assert bundle.financial_turnover_usd == Decimal("8500000.00")
    assert len(bundle.contracts) == 1
    assert bundle.contracts[0]["contract_number"] == "70RTAC24F00000412"
    assert len(bundle.certifications) >= 1
    assert any(c["cert_code"] == "ISO-27001-99421" for c in bundle.certifications)

    # Strict provenance guarantee: every entity & edge has page_number >= 1 and non-empty text_span
    for ent in bundle.entities:
        assert ent.page_number >= 1
        assert ent.text_span.strip()
    for edge in bundle.edges:
        assert edge.page_number >= 1
        assert edge.text_span.strip()


def test_simhash_near_duplicate_detection() -> None:
    h1 = compute_text_simhash("Reva Federal Systems LLC ISO 27001 Certificate 2026")
    h2 = compute_text_simhash("Reva Federal Systems LLC ISO 27001 Certificate 2026 copy")
    h3 = compute_text_simhash("Department of Agriculture Forestry Timber Management Plan")
    assert simhash_similarity(h1, h2) > 0.80
    assert simhash_similarity(h1, h3) < 0.75
