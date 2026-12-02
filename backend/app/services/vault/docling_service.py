"""Multi-format Evidence Vault parser with OCR, tables, AES-GCM encryption, and versioning."""

from __future__ import annotations

import hashlib
import io
import re
import uuid
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.core.encryption import decrypt_bytes, encrypt_bytes

_PDF_MAGIC = b"%PDF-"
_ZIP_MAGIC = b"PK\x03\x04"
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_JPG_MAGIC = b"\xff\xd8\xff"


@dataclass
class ExtractedPage:
    page_number: int
    text: str
    char_start: int
    char_end: int


@dataclass
class ExtractedTable:
    page_number: int
    headers: list[str]
    rows: list[list[str]]


@dataclass
class TextBlock:
    page_number: int
    text: str
    char_start: int
    char_end: int
    bbox: dict[str, float] | None = None


@dataclass
class ParsedVaultDocument:
    filename: str
    content_type: str
    sha256_hash: str
    page_count: int
    ocr_applied: bool
    document_class: str
    full_text: str
    pages: list[ExtractedPage] = field(default_factory=list)
    tables: list[ExtractedTable] = field(default_factory=list)
    text_blocks: list[TextBlock] = field(default_factory=list)
    simhash: str = ""

    def to_artifact_dict(self) -> dict[str, Any]:
        return {
            "filename": self.filename,
            "content_type": self.content_type,
            "sha256_hash": self.sha256_hash,
            "page_count": self.page_count,
            "ocr_applied": self.ocr_applied,
            "document_class": self.document_class,
            "simhash": self.simhash,
            "pages": [
                {
                    "page_number": p.page_number,
                    "char_start": p.char_start,
                    "char_end": p.char_end,
                    "preview": p.text[:400],
                }
                for p in self.pages
            ],
            "block_count": len(self.text_blocks),
            "table_count": len(self.tables),
        }

    def tables_as_dicts(self) -> list[dict[str, Any]]:
        return [
            {
                "page_number": t.page_number,
                "headers": t.headers,
                "rows": t.rows,
            }
            for t in self.tables
        ]


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def compute_text_simhash(text: str) -> str:
    """Compute a 64-bit token SimHash hex string for near-duplicate document detection."""
    tokens = re.findall(r"[a-z0-9]{3,}", text.lower())
    if not tokens:
        return "0" * 16
    bits = [0] * 64
    for tok in tokens:
        digest = int(hashlib.md5(tok.encode("utf-8")).hexdigest()[:16], 16)
        for i in range(64):
            bits[i] += 1 if (digest >> i) & 1 else -1
    val = 0
    for i, b in enumerate(bits):
        if b > 0:
            val |= 1 << i
    return f"{val:016x}"


def simhash_similarity(hex_a: str, hex_b: str) -> float:
    """Return normalized Hamming similarity (0.0..1.0) between two 64-bit hex SimHashes."""
    if not hex_a or not hex_b:
        return 0.0
    xor = int(hex_a, 16) ^ int(hex_b, 16)
    dist = xor.bit_count()
    return round(1.0 - (dist / 64.0), 4)


def classify_document(filename: str, text: str) -> str:
    """Deterministic document classifer for GovCon evidence vault uploads."""
    hay = f"{filename} {text[:3000]}".lower()
    if any(k in hay for k in ("iso/iec 27001", "iso 27001", "fedramp", "cmmc", "soc 2", "certificate number", "certifies that")):
        return "certification"
    if any(k in hay for k in ("past performance", "cpars", "task order", "contract number", "period of performance", "contracting officer")):
        return "past_performance"
    if any(k in hay for k in ("sam.gov", "unique entity id", "uei", "cage code", "entity registration")):
        return "registration"
    if any(k in hay for k in ("annual revenue", "annual turnover", "balance sheet", "income statement", "audited financial", "fiscal year")):
        return "financial_statement"
    if any(k in hay for k in ("capability statement", "core competencies", "differentiators")):
        return "capability_statement"
    if any(k in hay for k in ("statement of work", "solicitation", "far 52.", "award amount")):
        return "contract"
    return "other"


def _detect_kind(raw_bytes: bytes, filename: str, content_type: str) -> str:
    if raw_bytes.startswith(_PDF_MAGIC):
        return "pdf"
    if raw_bytes.startswith(_PNG_MAGIC) or raw_bytes.startswith(_JPG_MAGIC):
        return "image"
    if raw_bytes.startswith(_ZIP_MAGIC):
        try:
            with zipfile.ZipFile(io.BytesIO(raw_bytes)) as zf:
                names = set(zf.namelist())
                if "word/document.xml" in names:
                    return "docx"
                if "xl/workbook.xml" in names:
                    return "xlsx"
        except zipfile.BadZipFile:
            pass
    ext = Path(filename).suffix.lower()
    if ext == ".pdf" or "pdf" in content_type.lower():
        return "pdf"
    if ext == ".docx":
        return "docx"
    if ext == ".xlsx":
        return "xlsx"
    if ext in {".png", ".jpg", ".jpeg", ".tiff", ".bmp"}:
        return "image"
    return "text"


def _parse_pdf(raw_bytes: bytes) -> tuple[list[ExtractedPage], list[ExtractedTable], list[TextBlock], bool]:
    import fitz  # PyMuPDF
    import pdfplumber

    pages: list[ExtractedPage] = []
    tables: list[ExtractedTable] = []
    blocks: list[TextBlock] = []
    ocr_applied = False
    cursor = 0

    doc = fitz.open(stream=raw_bytes, filetype="pdf")
    try:
        for idx, page in enumerate(doc, start=1):
            page_text = (page.get_text("text") or "").strip()
            if len(page_text) < 20:
                try:
                    import pytesseract
                    from PIL import Image

                    pix = page.get_pixmap(dpi=200)
                    img = Image.open(io.BytesIO(pix.tobytes("png")))
                    ocr_text = (pytesseract.image_to_string(img) or "").strip()
                    if ocr_text:
                        page_text = ocr_text
                        ocr_applied = True
                except Exception:
                    pass

            p_start = cursor
            for blk in page.get_text("blocks") or []:
                b_text = (blk[4] or "").strip() if len(blk) >= 5 else ""
                if not b_text:
                    continue
                b_start = p_start + max(page_text.find(b_text), 0)
                blocks.append(
                    TextBlock(
                        page_number=idx,
                        text=b_text,
                        char_start=b_start,
                        char_end=b_start + len(b_text),
                        bbox={
                            "l": round(float(blk[0]), 2),
                            "t": round(float(blk[1]), 2),
                            "r": round(float(blk[2]), 2),
                            "b": round(float(blk[3]), 2),
                        },
                    )
                )
            if not blocks or all(b.page_number != idx for b in blocks):
                if page_text:
                    blocks.append(
                        TextBlock(
                            page_number=idx,
                            text=page_text,
                            char_start=p_start,
                            char_end=p_start + len(page_text),
                        )
                    )

            p_end = p_start + len(page_text)
            pages.append(
                ExtractedPage(
                    page_number=idx,
                    text=page_text,
                    char_start=p_start,
                    char_end=p_end,
                )
            )
            cursor = p_end + 1
    finally:
        doc.close()

    try:
        with pdfplumber.open(io.BytesIO(raw_bytes)) as pdf:
            for idx, p in enumerate(pdf.pages, start=1):
                for tbl in p.extract_tables() or []:
                    cleaned = [
                        [str(cell or "").strip() for cell in row]
                        for row in tbl
                        if any(str(cell or "").strip() for cell in row)
                    ]
                    if len(cleaned) >= 2:
                        tables.append(
                            ExtractedTable(
                                page_number=idx,
                                headers=cleaned[0],
                                rows=cleaned[1:],
                            )
                        )
    except Exception:
        pass

    return pages, tables, blocks, ocr_applied


def _parse_docx(raw_bytes: bytes) -> tuple[list[ExtractedPage], list[ExtractedTable], list[TextBlock]]:
    from docx import Document

    doc = Document(io.BytesIO(raw_bytes))
    lines: list[str] = []
    blocks: list[TextBlock] = []
    tables: list[ExtractedTable] = []
    cursor = 0
    for p in doc.paragraphs:
        txt = p.text.strip()
        if not txt:
            continue
        lines.append(txt)
        blocks.append(TextBlock(page_number=1, text=txt, char_start=cursor, char_end=cursor + len(txt)))
        cursor += len(txt) + 1
    for tbl in doc.tables:
        rows = [[c.text.strip() for c in r.cells] for r in tbl.rows]
        if rows:
            tables.append(ExtractedTable(page_number=1, headers=rows[0], rows=rows[1:]))
            for row in rows:
                joined = " | ".join(row)
                lines.append(joined)
                blocks.append(TextBlock(page_number=1, text=joined, char_start=cursor, char_end=cursor + len(joined)))
                cursor += len(joined) + 1
    full = "\n".join(lines)
    return [ExtractedPage(page_number=1, text=full, char_start=0, char_end=len(full))], tables, blocks


def _parse_xlsx(raw_bytes: bytes) -> tuple[list[ExtractedPage], list[ExtractedTable], list[TextBlock]]:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)
    pages: list[ExtractedPage] = []
    tables: list[ExtractedTable] = []
    blocks: list[TextBlock] = []
    cursor = 0
    for idx, sheet in enumerate(wb.worksheets, start=1):
        rows: list[list[str]] = []
        lines: list[str] = [f"Sheet: {sheet.title}"]
        for row in sheet.iter_rows(values_only=True):
            vals = [str(v).strip() if v is not None else "" for v in row]
            if any(vals):
                rows.append(vals)
                lines.append(" | ".join(vals))
        if rows:
            tables.append(ExtractedTable(page_number=idx, headers=rows[0], rows=rows[1:]))
        txt = "\n".join(lines)
        blocks.append(TextBlock(page_number=idx, text=txt, char_start=cursor, char_end=cursor + len(txt)))
        pages.append(ExtractedPage(page_number=idx, text=txt, char_start=cursor, char_end=cursor + len(txt)))
        cursor += len(txt) + 1
    return pages, tables, blocks


def _parse_image(raw_bytes: bytes) -> tuple[list[ExtractedPage], list[TextBlock], bool]:
    try:
        import pytesseract
        from PIL import Image

        img = Image.open(io.BytesIO(raw_bytes))
        text = (pytesseract.image_to_string(img) or "").strip()
        pages = [ExtractedPage(page_number=1, text=text, char_start=0, char_end=len(text))]
        blocks = [TextBlock(page_number=1, text=text, char_start=0, char_end=len(text))] if text else []
        return pages, blocks, True
    except Exception:
        return [ExtractedPage(page_number=1, text="", char_start=0, char_end=0)], [], False


def parse_vault_document(
    raw_bytes: bytes,
    filename: str,
    content_type: str = "application/octet-stream",
) -> ParsedVaultDocument:
    """Parse PDF, DOCX, XLSX, scanned image, or text into structured page/table/block provenance."""
    sha256 = compute_sha256(raw_bytes)
    kind = _detect_kind(raw_bytes, filename, content_type)
    ocr_applied = False
    tables: list[ExtractedTable] = []
    blocks: list[TextBlock] = []

    if kind == "pdf":
        pages, tables, blocks, ocr_applied = _parse_pdf(raw_bytes)
    elif kind == "docx":
        pages, tables, blocks = _parse_docx(raw_bytes)
    elif kind == "xlsx":
        pages, tables, blocks = _parse_xlsx(raw_bytes)
    elif kind == "image":
        pages, blocks, ocr_applied = _parse_image(raw_bytes)
    else:
        text = raw_bytes.decode("utf-8", errors="ignore").strip()
        pages = [ExtractedPage(page_number=1, text=text, char_start=0, char_end=len(text))]
        if text:
            blocks = [TextBlock(page_number=1, text=text, char_start=0, char_end=len(text))]

    full_text = "\f".join(p.text for p in pages)
    doc_class = classify_document(filename, full_text)
    simhash = compute_text_simhash(full_text)
    return ParsedVaultDocument(
        filename=filename,
        content_type=content_type,
        sha256_hash=sha256,
        page_count=max(len(pages), 1),
        ocr_applied=ocr_applied,
        document_class=doc_class,
        full_text=full_text,
        pages=pages,
        tables=tables,
        text_blocks=blocks,
        simhash=simhash,
    )


def store_encrypted_evidence_bytes(
    workspace_id: uuid.UUID,
    filename: str,
    raw_bytes: bytes,
) -> tuple[str, str]:
    """Encrypt and persist evidence file to workspace storage; returns (relative_path, sha256)."""
    settings = get_settings()
    root = Path(settings.STORAGE_ROOT).resolve()
    sha256 = compute_sha256(raw_bytes)
    safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", Path(filename).name) or "document.bin"
    rel_path = f"evidence/{workspace_id}/{sha256[:12]}_{uuid.uuid4().hex[:8]}_{safe_name}.enc"
    target = root / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    encrypted = encrypt_bytes(raw_bytes, associated_data=str(workspace_id).encode("utf-8"))
    target.write_bytes(encrypted)
    return rel_path, sha256


def read_decrypted_evidence_bytes(workspace_id: uuid.UUID, storage_path: str) -> bytes:
    """Read and decrypt an evidence file from storage."""
    settings = get_settings()
    root = Path(settings.STORAGE_ROOT).resolve()
    target = (root / storage_path).resolve()
    blob = target.read_bytes()
    return decrypt_bytes(blob, associated_data=str(workspace_id).encode("utf-8"))
