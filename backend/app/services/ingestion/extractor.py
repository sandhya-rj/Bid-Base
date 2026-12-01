"""Magic-byte document extractor for PDF, DOCX, XLSX, plain text, and OCR fallback."""

from __future__ import annotations

import hashlib
import shutil
import zipfile
from dataclasses import dataclass, field
from io import BytesIO
from typing import Any

import fitz
import openpyxl
import pdfplumber
from docx import Document
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph

PDF_MAGIC = b"%PDF-"
ZIP_MAGIC = b"PK\x03\x04"
DOCX_MEMBER = "word/document.xml"
XLSX_MEMBER = "xl/workbook.xml"
PAGE_SEPARATOR = "\f"


@dataclass(frozen=True)
class ExtractionOutput:
    """Result of extracting text from a binary document."""

    file_type: str
    text: str
    page_count: int
    used_ocr: bool
    sha256_hash: str
    metadata: dict[str, Any] = field(default_factory=dict)


def sniff_file_type(data: bytes, filename: str = "") -> str:
    """Detect file type from magic bytes (and ZIP member layout) rather than filename."""
    if not data:
        return "unsupported"
    if data.startswith(PDF_MAGIC):
        return "pdf"
    if data.startswith(ZIP_MAGIC):
        try:
            with zipfile.ZipFile(BytesIO(data)) as zf:
                names = set(zf.namelist())
            if DOCX_MEMBER in names:
                return "docx"
            if XLSX_MEMBER in names:
                return "xlsx"
        except zipfile.BadZipFile:
            return "unsupported"
        return "unsupported"

    # Check if valid UTF-8/ASCII text (and not binary with NUL bytes)
    if b"\x00" not in data[:4096]:
        try:
            data[:4096].decode("utf-8")
            return "text"
        except UnicodeDecodeError:
            pass

    lower = filename.lower()
    if lower.endswith((".txt", ".csv", ".json", ".md")):
        return "text"
    return "unsupported"


def _extract_pdf(data: bytes) -> tuple[str, int, bool, dict[str, Any]]:
    pages_text: list[str] = []
    meta: dict[str, Any] = {"engine": "pymupdf"}

    with fitz.open(stream=data, filetype="pdf") as doc:
        page_count = len(doc)
        for page in doc:
            pages_text.append((page.get_text("text") or "").strip())

    if not any(pages_text) and page_count > 0:
        # Fallback to pdfplumber
        plumber_pages: list[str] = []
        with pdfplumber.open(BytesIO(data)) as pdf:
            for p in pdf.pages:
                plumber_pages.append((p.extract_text() or "").strip())
        if any(plumber_pages):
            pages_text = plumber_pages
            meta["engine"] = "pdfplumber"

    used_ocr = False
    if not any(pages_text) and page_count > 0:
        if shutil.which("tesseract"):
            import pytesseract
            from PIL import Image

            ocr_pages: list[str] = []
            with fitz.open(stream=data, filetype="pdf") as doc:
                for page in doc:
                    pix = page.get_pixmap(dpi=200)
                    img = Image.open(BytesIO(pix.tobytes("png")))
                    ocr_pages.append((pytesseract.image_to_string(img) or "").strip())
            pages_text = ocr_pages
            used_ocr = True
            meta["engine"] = "pytesseract"
            meta["ocr_available"] = True
        else:
            meta["ocr_available"] = False

    return PAGE_SEPARATOR.join(pages_text), page_count, used_ocr, meta


def _extract_docx(data: bytes) -> tuple[str, int, dict[str, Any]]:
    doc = Document(BytesIO(data))
    blocks: list[str] = []

    for child in doc.element.body.iterchildren():
        if isinstance(child, CT_P):
            para = Paragraph(child, doc)
            text = para.text.strip()
            if text:
                blocks.append(text)
        elif isinstance(child, CT_Tbl):
            table = Table(child, doc)
            for row in table.rows:
                cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                if any(cells):
                    blocks.append(" | ".join(cells))

    return "\n".join(blocks), 1, {"engine": "python-docx"}


def _extract_xlsx(data: bytes) -> tuple[str, int, dict[str, Any]]:
    wb = openpyxl.load_workbook(BytesIO(data), read_only=True, data_only=True)
    sheet_blocks: list[str] = []
    try:
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            lines: list[str] = [f"[Sheet: {sheet_name}]"]
            for row in ws.iter_rows(values_only=True):
                vals = ["" if v is None else str(v).strip() for v in row]
                if any(vals):
                    lines.append(" | ".join(vals))
            sheet_blocks.append("\n".join(lines))
    finally:
        wb.close()

    return PAGE_SEPARATOR.join(sheet_blocks), len(sheet_blocks), {"engine": "openpyxl"}


def extract_document_text(data: bytes, filename: str = "") -> ExtractionOutput:
    """Extract normalized text and metadata from PDF, DOCX, XLSX, or plain text bytes."""
    sha256_hash = hashlib.sha256(data).hexdigest()
    file_type = sniff_file_type(data, filename=filename)

    if file_type == "pdf":
        text, page_count, used_ocr, meta = _extract_pdf(data)
        return ExtractionOutput(
            file_type=file_type,
            text=text,
            page_count=page_count,
            used_ocr=used_ocr,
            sha256_hash=sha256_hash,
            metadata=meta,
        )
    if file_type == "docx":
        text, page_count, meta = _extract_docx(data)
        return ExtractionOutput(
            file_type=file_type,
            text=text,
            page_count=page_count,
            used_ocr=False,
            sha256_hash=sha256_hash,
            metadata=meta,
        )
    if file_type == "xlsx":
        text, page_count, meta = _extract_xlsx(data)
        return ExtractionOutput(
            file_type=file_type,
            text=text,
            page_count=page_count,
            used_ocr=False,
            sha256_hash=sha256_hash,
            metadata=meta,
        )
    if file_type == "text":
        return ExtractionOutput(
            file_type=file_type,
            text=data.decode("utf-8", errors="replace"),
            page_count=1,
            used_ocr=False,
            sha256_hash=sha256_hash,
            metadata={"engine": "utf-8"},
        )

    return ExtractionOutput(
        file_type="unsupported",
        text="",
        page_count=0,
        used_ocr=False,
        sha256_hash=sha256_hash,
        metadata={"engine": "none"},
    )
