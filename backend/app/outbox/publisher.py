# backend/app/outbox/publisher.py
"""High-level domain event publisher called inside business transactions."""
from typing import Any
import uuid
from sqlalchemy.ext.asyncio import AsyncSession

from app.outbox.repository import insert_outbox_event


async def publish_domain_event(
    session: AsyncSession,
    *,
    organization_id: uuid.UUID | None,
    aggregate_type: str,
    aggregate_id: uuid.UUID,
    event_type: str,
    payload: dict[str, Any],
    dedupe_key: str | None = None,
    request_id: str | None = None,
) -> None:
    headers = {"request_id": request_id} if request_id else {}
    await insert_outbox_event(
        session,
        organization_id=organization_id,
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        event_type=event_type,
        payload=payload,
        headers=headers,
        dedupe_key=dedupe_key,
    )