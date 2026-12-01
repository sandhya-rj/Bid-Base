"""SAM.gov ingestion pipeline: deduplication, amendment diffing, and sync orchestration."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.opportunity import (
    IngestionRun,
    Opportunity,
    OpportunityAttachment,
    OpportunityVersion,
    SourceMonitorConfig,
)
from app.models.prism import FactClassEnum
from app.services.audit.trail import record_audit_event
from app.services.graph.knowledge_graph import sync_opportunity_knowledge_graph
from app.services.ingestion.attachments import fetch_and_extract_attachments
from app.services.ingestion.bulk_csv import fetch_bulk_csv_opportunities
from app.services.ingestion.sam_client import SamGovClient
from app.services.ingestion.sam_normalizer import (
    NormalizedOpportunity,
    compute_opportunity_hash,
)
from app.services.prism_state import record_fact


def detect_opportunity_diff(
    existing: Opportunity,
    incoming: NormalizedOpportunity,
) -> tuple[str, dict[str, Any]]:
    """Classify and summarize deterministic changes between an existing notice and incoming update."""
    changes: dict[str, Any] = {}

    if existing.response_deadline != incoming.response_deadline:
        changes["response_deadline"] = {
            "from": (
                existing.response_deadline.isoformat()
                if existing.response_deadline
                else None
            ),
            "to": (
                incoming.response_deadline.isoformat()
                if incoming.response_deadline
                else None
            ),
        }
    if existing.active != incoming.active:
        changes["active"] = {"from": existing.active, "to": incoming.active}
    if existing.notice_type != incoming.notice_type:
        changes["notice_type"] = {
            "from": existing.notice_type,
            "to": incoming.notice_type,
        }
    if existing.title != incoming.title:
        changes["title"] = {"from": existing.title, "to": incoming.title}
    if existing.naics_code != incoming.naics_code:
        changes["naics_code"] = {
            "from": existing.naics_code,
            "to": incoming.naics_code,
        }
    if existing.set_aside_code != incoming.set_aside_code:
        changes["set_aside_code"] = {
            "from": existing.set_aside_code,
            "to": incoming.set_aside_code,
        }
    if existing.description_text != incoming.description_text:
        changes["description_changed"] = True

    nt_lower = (incoming.notice_type or "").lower()
    if (existing.active and not incoming.active) or "cancel" in nt_lower:
        change_type = "cancellation"
    elif "response_deadline" in changes:
        change_type = "deadline_extension"
    elif "amend" in nt_lower or "mod" in nt_lower or "description_changed" in changes:
        change_type = "amendment"
    else:
        change_type = "metadata_update"

    return change_type, changes


def _prism_notice_payload(norm: NormalizedOpportunity) -> dict[str, Any]:
    return {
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
        "is_vehicle_ceiling": norm.is_vehicle_ceiling,
    }


async def upsert_opportunities_batch(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    normalized_items: list[NormalizedOpportunity],
    fetch_attachments: bool = True,
    http_client: httpx.AsyncClient | None = None,
) -> dict[str, int]:
    """Deduplicate, upsert, detect amendments, and update PRISM + Knowledge Graph."""
    now = datetime.now(UTC)
    seen = 0
    new_count = 0
    updated_count = 0
    amendments_detected = 0
    attachments_fetched = 0

    deduped: dict[str, NormalizedOpportunity] = {}
    for item in normalized_items:
        if item.notice_id:
            deduped[item.notice_id] = item

    for notice_id, norm in deduped.items():
        seen += 1
        incoming_hash = compute_opportunity_hash(norm)
        existing = (
            await db.execute(
                select(Opportunity).where(
                    Opportunity.workspace_id == workspace_id,
                    Opportunity.notice_id == notice_id,
                )
            )
        ).scalar_one_or_none()

        if existing is None:
            opp = Opportunity(
                workspace_id=workspace_id,
                notice_id=norm.notice_id,
                solicitation_number=norm.solicitation_number,
                title=norm.title[:512],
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
                status="active" if norm.active else "cancelled",
                description_text=norm.description_text,
                ui_link=norm.ui_link,
                content_sha256=incoming_hash,
                version_number=1,
                source_id=norm.source_id,
                first_seen_at=now,
                last_seen_at=now,
                raw_json=norm.raw_json,
            )
            db.add(opp)
            await db.flush()

            ver = OpportunityVersion(
                opportunity_id=opp.id,
                workspace_id=workspace_id,
                version_number=1,
                content_sha256=incoming_hash,
                change_type="initial",
                diff_summary_json={},
                raw_json=norm.raw_json,
            )
            db.add(ver)
            await db.flush()

            await record_fact(
                db,
                workspace_id=workspace_id,
                fact_class=FactClassEnum.SOURCE_FACT,
                entity_type="opportunity",
                entity_id=str(opp.id),
                fact_key=f"notice:{opp.notice_id}",
                fact_value=_prism_notice_payload(norm),
                provenance_uri=norm.ui_link or f"sam://notice/{opp.notice_id}",
                source_document_id=opp.notice_id,
            )

            atts: list[OpportunityAttachment] = []
            if fetch_attachments and norm.attachment_urls:
                atts = await fetch_and_extract_attachments(
                    db,
                    workspace_id=workspace_id,
                    opportunity=opp,
                    attachment_urls=norm.attachment_urls,
                    http_client=http_client,
                )
                attachments_fetched += sum(
                    1 for a in atts if a.fetch_status == "fetched"
                )

            await sync_opportunity_knowledge_graph(
                db, opp, latest_version=ver, attachments=atts
            )
            new_count += 1
        elif existing.content_sha256 == incoming_hash:
            existing.last_seen_at = now
            await db.flush()
        else:
            change_type, diff_summary = detect_opportunity_diff(existing, norm)
            existing.solicitation_number = norm.solicitation_number
            existing.title = norm.title[:512]
            existing.notice_type = norm.notice_type
            existing.agency_name = norm.agency_name
            existing.agency_code = norm.agency_code
            existing.naics_code = norm.naics_code
            existing.psc_code = norm.psc_code
            existing.set_aside_code = norm.set_aside_code
            existing.set_aside_label = norm.set_aside_label
            existing.posted_date = norm.posted_date
            existing.response_deadline = norm.response_deadline
            existing.place_of_performance = norm.place_of_performance
            existing.estimated_value_usd = norm.estimated_value_usd
            existing.is_vehicle_ceiling = norm.is_vehicle_ceiling
            existing.active = norm.active
            existing.status = (
                "cancelled"
                if change_type == "cancellation"
                else ("amended" if change_type in {"amendment", "deadline_extension"} else existing.status)
            )
            existing.description_text = norm.description_text
            existing.ui_link = norm.ui_link
            existing.content_sha256 = incoming_hash
            existing.version_number += 1
            existing.last_seen_at = now
            existing.raw_json = norm.raw_json
            await db.flush()

            ver = OpportunityVersion(
                opportunity_id=existing.id,
                workspace_id=workspace_id,
                version_number=existing.version_number,
                content_sha256=incoming_hash,
                change_type=change_type,
                diff_summary_json=diff_summary,
                raw_json=norm.raw_json,
            )
            db.add(ver)
            await db.flush()

            fact = await record_fact(
                db,
                workspace_id=workspace_id,
                fact_class=FactClassEnum.SOURCE_FACT,
                entity_type="opportunity",
                entity_id=str(existing.id),
                fact_key=f"notice:{existing.notice_id}",
                fact_value=_prism_notice_payload(norm),
                provenance_uri=norm.ui_link or f"sam://notice/{existing.notice_id}",
                source_document_id=existing.notice_id,
            )

            atts = []
            if fetch_attachments and norm.attachment_urls:
                atts = await fetch_and_extract_attachments(
                    db,
                    workspace_id=workspace_id,
                    opportunity=existing,
                    attachment_urls=norm.attachment_urls,
                    http_client=http_client,
                )
                attachments_fetched += sum(
                    1 for a in atts if a.fetch_status == "fetched"
                )

            await sync_opportunity_knowledge_graph(
                db, existing, latest_version=ver, attachments=atts
            )
            await record_audit_event(
                db,
                workspace_id=workspace_id,
                entity_type="opportunity",
                entity_id=str(existing.id),
                action="AMENDMENT_DETECTED",
                named_rule="RULE_AMENDMENT_DETECTED",
                evidence_ids=[str(ver.id), str(fact.id)],
                provenance={"notice_id": existing.notice_id, "version": existing.version_number},
                payload={"change_type": change_type, "diff": diff_summary},
            )
            updated_count += 1
            if change_type in {"amendment", "deadline_extension", "cancellation"}:
                amendments_detected += 1

    return {
        "notices_seen": seen,
        "notices_new": new_count,
        "notices_updated": updated_count,
        "amendments_detected": amendments_detected,
        "attachments_fetched": attachments_fetched,
    }


async def get_or_create_sam_config(
    db: AsyncSession,
    workspace_id: uuid.UUID,
) -> SourceMonitorConfig:
    """Return existing SAM.gov monitor config or initialize defaults."""
    cfg = (
        await db.execute(
            select(SourceMonitorConfig).where(
                SourceMonitorConfig.workspace_id == workspace_id,
                SourceMonitorConfig.source_name == "sam_gov",
            )
        )
    ).scalar_one_or_none()
    if cfg is None:
        cfg = SourceMonitorConfig(
            workspace_id=workspace_id,
            source_name="sam_gov",
            mode="auto",
        )
        db.add(cfg)
        await db.flush()
    return cfg


async def run_workspace_sync(
    db: AsyncSession,
    *,
    workspace_id: uuid.UUID,
    mode_override: str | None = None,
    max_records_override: int | None = None,
    fetch_attachments: bool = True,
    actor_user_id: uuid.UUID | None = None,
    http_client: httpx.AsyncClient | None = None,
    sam_client: SamGovClient | None = None,
) -> IngestionRun:
    """Execute a resumable SAM.gov sync for the workspace and update Source Health."""
    cfg = await get_or_create_sam_config(db, workspace_id)
    settings = get_settings()
    selected_mode = mode_override or cfg.mode or "auto"
    max_records = max_records_override or cfg.max_records_per_sync or 25

    if selected_mode == "auto":
        selected_mode = "api_v2" if settings.SAM_GOV_API_KEY else "public_search"

    run = IngestionRun(
        workspace_id=workspace_id,
        source_name="sam_gov",
        mode=selected_mode,
        status="running",
        started_at=datetime.now(UTC),
    )
    db.add(run)
    await db.flush()

    client = sam_client or SamGovClient()
    cursor: dict[str, Any] = {}
    items: list[NormalizedOpportunity] = []

    try:
        if selected_mode == "api_v2":
            today = date.today()
            posted_from = today - timedelta(days=cfg.posted_days_back)
            items, cursor = await client.fetch_api_v2_opportunities(
                db,
                workspace_id,
                api_key=settings.SAM_GOV_API_KEY,
                naics_codes=cfg.naics_filters,
                keywords=cfg.keyword_filters,
                set_asides=cfg.set_aside_filters,
                posted_from=posted_from,
                posted_to=today,
                max_records=max_records,
                daily_quota_limit=cfg.daily_quota_limit,
                start_page=int(cfg.resume_cursor_json.get("next_page", 0)),
                http_client=http_client,
            )
        elif selected_mode == "bulk_csv":
            items, cursor = await fetch_bulk_csv_opportunities(
                naics_filters=cfg.naics_filters,
                keyword_filters=cfg.keyword_filters,
                set_aside_filters=cfg.set_aside_filters,
                max_records=max_records,
                start_row=int(cfg.resume_cursor_json.get("next_row", 0)),
                http_client=http_client,
            )
        else:
            try:
                items, cursor = await client.fetch_public_search_opportunities(
                    naics_codes=cfg.naics_filters,
                    keywords=cfg.keyword_filters,
                    set_asides=cfg.set_aside_filters,
                    max_records=max_records,
                    http_client=http_client,
                )
            except Exception:
                if mode_override == "public_search":
                    raise
                items, cursor = await fetch_bulk_csv_opportunities(
                    naics_filters=cfg.naics_filters,
                    keyword_filters=cfg.keyword_filters,
                    set_aside_filters=cfg.set_aside_filters,
                    max_records=max_records,
                    start_row=int(cfg.resume_cursor_json.get("next_row", 0)),
                    http_client=http_client,
                )
                run.mode = "bulk_csv_fallback"

        counts = await upsert_opportunities_batch(
            db,
            workspace_id=workspace_id,
            normalized_items=items,
            fetch_attachments=fetch_attachments,
            http_client=http_client,
        )

        completed_at = datetime.now(UTC)
        run.status = "completed"
        run.completed_at = completed_at
        run.notices_seen = counts["notices_seen"]
        run.notices_new = counts["notices_new"]
        run.notices_updated = counts["notices_updated"]
        run.amendments_detected = counts["amendments_detected"]
        run.attachments_fetched = counts["attachments_fetched"]
        run.requests_spent = int(cursor.get("requests_spent", 0))
        run.cursor_json = cursor

        cfg.last_sync_at = completed_at
        cfg.last_sync_status = "healthy"
        cfg.last_error = None
        cfg.resume_cursor_json = cursor

        await record_audit_event(
            db,
            workspace_id=workspace_id,
            entity_type="source_monitor",
            entity_id=str(cfg.id),
            action="SAM_SYNC_COMPLETE",
            named_rule="RULE_SAM_SYNC_COMPLETE",
            evidence_ids=[str(run.id)],
            provenance={"source": run.mode},
            payload=counts,
            actor_user_id=actor_user_id,
        )
        await db.commit()
        await db.refresh(run)
        return run
    except Exception as exc:
        run.status = "failed"
        run.completed_at = datetime.now(UTC)
        run.error_message = str(exc)[:500]
        cfg.last_sync_status = "degraded"
        cfg.last_error = str(exc)[:500]
        await db.commit()
        await db.refresh(run)
        return run
