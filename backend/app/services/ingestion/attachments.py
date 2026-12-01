"""Opportunity attachment downloader and text extraction pipeline."""

from __future__ import annotations

import uuid

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.opportunity import Opportunity, OpportunityAttachment
from app.models.prism import FactClassEnum
from app.services.ingestion.extractor import extract_document_text
from app.services.prism_state import record_fact
from app.services.storage import save_workspace_file


async def fetch_and_extract_attachments(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    opportunity: Opportunity,
    attachment_urls: list[dict[str, str]],
    max_files: int = 5,
    max_bytes: int = 10_000_000,
    http_client: httpx.AsyncClient | None = None,
) -> list[OpportunityAttachment]:
    """Download and extract text for opportunity attachments, recording PRISM source_facts."""
    if not attachment_urls:
        return []

    existing_urls = set(
        (
            await db.execute(
                select(OpportunityAttachment.source_url).where(
                    OpportunityAttachment.opportunity_id == opportunity.id
                )
            )
        )
        .scalars()
        .all()
    )

    owns_client = http_client is None
    client = http_client or httpx.AsyncClient(
        timeout=30.0,
        follow_redirects=True,
        headers={"User-Agent": "BidBase-Procurement-Monitor/1.0"},
    )
    created: list[OpportunityAttachment] = []

    try:
        for item in attachment_urls[:max_files]:
            source_url = str(item.get("url") or "").strip()
            if not source_url or source_url in existing_urls:
                continue
            filename = str(item.get("filename") or "attachment.bin").strip()
            resource_id = item.get("resource_id")

            att = OpportunityAttachment(
                opportunity_id=opportunity.id,
                workspace_id=workspace_id,
                resource_id=resource_id,
                filename=filename[:255],
                source_url=source_url[:1024],
                fetch_status="pending",
                extract_status="pending",
            )
            db.add(att)

            try:
                resp = await client.get(source_url)
                resp.raise_for_status()
                raw_bytes = resp.content
                if len(raw_bytes) > max_bytes:
                    att.fetch_status = "failed"
                    att.extract_status = "skipped"
                    att.error_message = (
                        f"Attachment exceeds max_bytes limit ({len(raw_bytes)} > {max_bytes})"
                    )
                    await db.flush()
                    created.append(att)
                    continue

                storage_path, sha256_hash, _size = save_workspace_file(
                    workspace_id, "attachments", filename, raw_bytes
                )
                extracted = extract_document_text(raw_bytes, filename=filename)

                att.storage_path = storage_path
                att.sha256_hash = sha256_hash
                att.file_type = extracted.file_type
                att.extracted_text = extracted.text
                att.page_count = extracted.page_count
                att.fetch_status = "fetched"
                att.extract_status = (
                    "unsupported" if extracted.file_type == "unsupported" else "done"
                )
                await db.flush()

                await record_fact(
                    db,
                    workspace_id=workspace_id,
                    fact_class=FactClassEnum.SOURCE_FACT,
                    entity_type="opportunity_attachment",
                    entity_id=str(att.id),
                    fact_key=f"attachment:{att.filename}",
                    fact_value={
                        "opportunity_notice_id": opportunity.notice_id,
                        "filename": att.filename,
                        "file_type": att.file_type,
                        "page_count": att.page_count,
                        "sha256_hash": sha256_hash,
                    },
                    provenance_uri=source_url,
                    source_document_id=str(att.id),
                )
                existing_urls.add(source_url)
                created.append(att)
            except Exception as exc:
                att.fetch_status = "failed"
                att.extract_status = "failed"
                att.error_message = str(exc)[:500]
                await db.flush()
                created.append(att)

        return created
    finally:
        if owns_client:
            await client.aclose()
