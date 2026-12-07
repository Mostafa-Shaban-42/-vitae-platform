# backend/app/outbox/handlers/timeline.py
"""Projects appointment and clinical domain events idempotently into timeline_events."""
from datetime import UTC, datetime
from typing import Any
import uuid

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import TimelineEventType
from app.db.models import TimelineEvent


async def project_timeline_event(
    session: AsyncSession,
    *,
    organization_id: uuid.UUID,
    patient_id: uuid.UUID,
    event_type: TimelineEventType,
    occurred_at: datetime,
    title: str,
    summary: str | None,
    source_type: str,
    source_id: uuid.UUID,
    actor_user_id: uuid.UUID | None = None,
    is_clinical: bool = True,
    payload: dict[str, Any] | None = None,
) -> None:
    stmt = (
        pg_insert(TimelineEvent)
        .values(
            organization_id=organization_id,
            patient_id=patient_id,
            event_type=event_type,
            occurred_at=occurred_at,
            title=title,
            summary=summary,
            source_type=source_type,
            source_id=source_id,
            actor_user_id=actor_user_id,
            is_clinical=is_clinical,
            payload=payload or {},
        )
        .on_conflict_do_update(
            constraint="uq_timeline_source_event",
            set_={
                "title": title,
                "summary": summary,
                "occurred_at": occurred_at,
                "payload": payload or {},
            },
        )
    )
    await session.execute(stmt)