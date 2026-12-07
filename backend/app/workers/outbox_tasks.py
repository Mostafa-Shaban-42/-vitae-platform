# backend/app/workers/outbox_tasks.py
"""Dramatiq actor processing relayed OutboxEvents."""
import asyncio
from datetime import datetime
import uuid

import dramatiq
from sqlalchemy import select
import structlog

from app.cache.invalidation import invalidate_doctor_all_slots, invalidate_doctor_date_slots
from app.db.enums import TimelineEventType
from app.db.models import OutboxEvent
from app.db.session import get_uow
from app.modules.waitlist.engine import offer_freed_slot_to_waitlist
from app.outbox.handlers.email import handle_appointment_email
from app.outbox.handlers.timeline import project_timeline_event
from app.outbox.repository import mark_event_failed, mark_event_processed
from app.workers import broker  # noqa: F401

log = structlog.get_logger(__name__)


async def _dispatch_outbox_event(event_id: uuid.UUID) -> None:
    async with get_uow(bypass_rls=True) as session:
        event = (
            await session.execute(
                select(OutboxEvent).where(OutboxEvent.id == event_id).with_for_update()
            )
        ).scalar_one_or_none()
        if event is None:
            return

        payload = event.payload
        org_id = event.organization_id

        try:
            if event.event_type in {
                "appointment.created",
                "appointment.confirmed",
                "appointment.cancelled",
                "appointment.rescheduled",
                "appointment.completed",
            }:
                # 1. Cache invalidation
                if org_id and "doctor_id" in payload and "start_at" in payload:
                    start_dt = datetime.fromisoformat(payload["start_at"])
                    await invalidate_doctor_date_slots(
                        org_id,
                        uuid.UUID(payload["doctor_id"]),
                        start_dt.date(),
                    )

                # 2. Timeline projection
                if org_id and "patient_id" in payload:
                    await project_timeline_event(
                        session,
                        organization_id=org_id,
                        patient_id=uuid.UUID(payload["patient_id"]),
                        event_type=TimelineEventType.APPOINTMENT,
                        occurred_at=datetime.fromisoformat(payload["start_at"]),
                        title=f"Appointment {payload.get('reference_code', '')} — {payload.get('status', '')}",
                        summary=payload.get("reason_for_visit"),
                        source_type="appointment",
                        source_id=uuid.UUID(payload["appointment_id"]),
                        actor_user_id=uuid.UUID(payload["actor_user_id"]) if payload.get("actor_user_id") else None,
                        is_clinical=False,
                        payload=payload,
                    )

                # 3. Email + .ics calendar attachment
                await handle_appointment_email(session, event.id, payload)

                # 4. Trigger Waitlist Engine when a slot is freed
                if payload.get("freed_slot") and org_id:
                    await offer_freed_slot_to_waitlist(
                        session,
                        organization_id=org_id,
                        branch_id=uuid.UUID(payload["branch_id"]),
                        specialty_id=uuid.UUID(payload["specialty_id"]),
                        doctor_id=uuid.UUID(payload["doctor_id"]),
                        slot_start=datetime.fromisoformat(payload["start_at"]),
                        slot_end=datetime.fromisoformat(payload["end_at"]),
                        source_appointment_id=uuid.UUID(payload["appointment_id"]),
                    )

            elif event.event_type == "schedule.updated" and org_id and "doctor_id" in payload:
                await invalidate_doctor_all_slots(org_id, uuid.UUID(payload["doctor_id"]))

            await mark_event_processed(session, event.id)
        except Exception as exc:
            log.exception("outbox_event_processing_failed", event_id=str(event_id), event_type=event.event_type)
            await mark_event_failed(session, event, str(exc))
            raise


@dramatiq.actor(queue_name="vitae_outbox", max_retries=5)
def process_outbox_event_task(event_id_str: str) -> None:
    asyncio.run(_dispatch_outbox_event(uuid.UUID(event_id_str)))