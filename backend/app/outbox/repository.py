# backend/app/outbox/repository.py
"""Transactional Outbox persistence & SKIP LOCKED relay polling."""
from datetime import UTC, datetime, timedelta
from typing import Any
import uuid

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import OutboxStatus
from app.db.models import OutboxEvent


async def insert_outbox_event(
    session: AsyncSession,
    *,
    organization_id: uuid.UUID | None,
    aggregate_type: str,
    aggregate_id: uuid.UUID,
    event_type: str,
    payload: dict[str, Any],
    headers: dict[str, Any] | None = None,
    dedupe_key: str | None = None,
    available_at: datetime | None = None,
) -> None:
    """Enqueues an event inside the caller's active business transaction."""
    stmt = pg_insert(OutboxEvent).values(
        organization_id=organization_id,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        event_type=event_type,
        payload=payload,
        headers=headers or {},
        dedupe_key=dedupe_key,
        status=OutboxStatus.PENDING,
        available_at=available_at or datetime.now(UTC),
    )
    if dedupe_key:
        stmt = stmt.on_conflict_do_nothing(index_elements=["dedupe_key"])
    await session.execute(stmt)


async def claim_pending_events(
    session: AsyncSession,
    *,
    worker_id: str,
    batch_size: int = 50,
) -> list[OutboxEvent]:
    """Atomically claims due outbox rows using FOR UPDATE SKIP LOCKED."""
    now = datetime.now(UTC)
    stmt = (
        select(OutboxEvent)
        .where(
            OutboxEvent.status.in_([OutboxStatus.PENDING, OutboxStatus.FAILED]),
            OutboxEvent.available_at <= now,
            OutboxEvent.attempts < OutboxEvent.max_attempts,
        )
        .order_by(OutboxEvent.available_at.asc(), OutboxEvent.seq.asc())
        .limit(batch_size)
        .with_for_update(skip_locked=True)
    )
    events = list((await session.execute(stmt)).scalars().all())
    for ev in events:
        ev.status = OutboxStatus.PROCESSING
        ev.locked_by = worker_id
        ev.locked_at = now
        ev.attempts += 1
    await session.flush()
    return events


async def mark_event_processed(session: AsyncSession, event_id: uuid.UUID) -> None:
    await session.execute(
        update(OutboxEvent)
        .where(OutboxEvent.id == event_id)
        .values(
            status=OutboxStatus.PROCESSED,
            processed_at=datetime.now(UTC),
            locked_by=None,
            locked_at=None,
        )
    )


async def mark_event_failed(
    session: AsyncSession,
    event: OutboxEvent,
    error_message: str,
) -> None:
    is_dead = event.attempts >= event.max_attempts
    backoff_seconds = min(3600, (2 ** event.attempts) * 5)
    await session.execute(
        update(OutboxEvent)
        .where(OutboxEvent.id == event.id)
        .values(
            status=OutboxStatus.DEAD if is_dead else OutboxStatus.FAILED,
            last_error=error_message[:2000],
            available_at=datetime.now(UTC) + timedelta(seconds=backoff_seconds),
            locked_by=None,
            locked_at=None,
        )
    )