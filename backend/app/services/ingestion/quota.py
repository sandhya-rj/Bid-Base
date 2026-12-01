"""Daily SAM.gov API request quota accounting."""

import uuid
from datetime import UTC, datetime, time

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.opportunity import ApiRequestLog


class QuotaExceededError(RuntimeError):
    """Raised when a workspace reaches its daily SAM.gov API request budget."""


def _utc_day_start() -> datetime:
    today = datetime.now(UTC).date()
    return datetime.combine(today, time.min, tzinfo=UTC)


async def requests_spent_today(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    source_name: str = "sam_gov",
) -> int:
    """Count API requests logged today (UTC) for the workspace and source."""
    day_start = _utc_day_start()
    count = (
        await db.execute(
            select(func.count(ApiRequestLog.id)).where(
                ApiRequestLog.workspace_id == workspace_id,
                ApiRequestLog.source_name == source_name,
                ApiRequestLog.requested_at >= day_start,
            )
        )
    ).scalar_one()
    return int(count or 0)


async def remaining_quota(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    daily_limit: int,
    source_name: str = "sam_gov",
) -> int:
    """Return remaining SAM.gov API requests for today."""
    spent = await requests_spent_today(db, workspace_id, source_name=source_name)
    return max(daily_limit - spent, 0)


async def log_api_request(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    source_name: str,
    endpoint: str,
    status_code: int,
) -> ApiRequestLog:
    """Record an external SAM.gov API call for daily quota accounting."""
    row = ApiRequestLog(
        workspace_id=workspace_id,
        source_name=source_name,
        endpoint=endpoint[:255],
        status_code=status_code,
        requested_at=datetime.now(UTC),
    )
    db.add(row)
    await db.flush()
    return row
