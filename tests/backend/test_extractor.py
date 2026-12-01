"""Unit tests for magic-byte PDF, DOCX, XLSX, and text extraction."""

from io import BytesIO

import openpyxl
import pymupdf
from docx import Document

from app.services.ingestion.extractor import (
    PAGE_SEPARATOR,
    extract_document_text,
    sniff_file_type,
)


def _make_sample_pdf() -> bytes:
    doc = pymupdf.open()
    page1 = doc.new_page()
    page1.insert_text((72, 72), "Page One: SAM Registration Active")
    page2 = doc.new_page()
    page2.insert_text((72, 72), "Page Two: ISO 27001 Certified")
    return doc.tobytes()


def _make_sample_docx() -> bytes:
    doc = Document()
    doc.add_paragraph("Section L Compliance Statement")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Clause"
    table.cell(0, 1).text = "Requirement"
    table.cell(1, 0).text = "L-1.1"
    table.cell(1, 1).text = "Submit UEI and NAICS 541511"
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_sample_xlsx() -> bytes:
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "LaborRates"
    ws1.append(["Role", "Rate"])
    ws1.append(["Cloud Architect", "185.00"])
    ws2 = wb.create_sheet("Summary")
    ws2.append(["Total", "185.00"])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_pdf_magic_sniff_and_multipage_extraction() -> None:
    pdf_bytes = _make_sample_pdf()
    assert sniff_file_type(pdf_bytes, "misleading.bin") == "pdf"
    out = extract_document_text(pdf_bytes, "misleading.bin")
    assert out.file_type == "pdf"
    assert out.page_count == 2
    assert PAGE_SEPARATOR in out.text
    assert "SAM Registration Active" in out.text
    assert "ISO 27001 Certified" in out.text
    assert len(out.sha256_hash) == 64


def test_docx_paragraph_and_table_extraction() -> None:
    docx_bytes = _make_sample_docx()
    assert sniff_file_type(docx_bytes, "unknown.dat") == "docx"
    out = extract_document_text(docx_bytes, "unknown.dat")
    assert out.file_type == "docx"
    assert "Section L Compliance Statement" in out.text
    assert "L-1.1 | Submit UEI and NAICS 541511" in out.text


def test_xlsx_multisheet_extraction() -> None:
    xlsx_bytes = _make_sample_xlsx()
    assert sniff_file_type(xlsx_bytes, "pricing.bin") == "xlsx"
    out = extract_document_text(xlsx_bytes, "pricing.bin")
    assert out.file_type == "xlsx"
    assert out.page_count == 2
    assert "[Sheet: LaborRates]" in out.text
    assert "Cloud Architect | 185.00" in out.text
    assert "[Sheet: Summary]" in out.text


def test_plain_text_and_unsupported_binary() -> None:
    txt_out = extract_document_text(b"Hello Bid Base", "notes.txt")
    assert txt_out.file_type == "text"
    assert txt_out.text == "Hello Bid Base"

    bin_out = extract_document_text(b"\x00\xff\xfe\x01\x02\x03", "blob.bin")
    assert bin_out.file_type == "unsupported"
    assert bin_out.text == ""
