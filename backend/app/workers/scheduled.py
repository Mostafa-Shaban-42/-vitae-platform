# backend/app/workers/scheduled.py
"""Periodic maintenance jobs: hold expiry, waitlist offer expiry, and idempotency key GC."""
from datetime import UTC, datetime
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.invalidation import invalidate_doctor_date_slots
from app.db.enums import (
    ActorType,
    AppointmentStatus,
    WaitlistOfferStatus,
    WaitlistStatus,
)
from app.db.models import (
    Appointment,
    AppointmentStatusHistory,
    IdempotencyKey,
    WaitlistEntry,
    WaitlistOffer,
)
from app.outbox.publisher import publish_domain_event


async def expire_stale_appointment_holds(session: AsyncSession) -> int:
    """Releases PENDING_CONFIRMATION holds whose hold_expires_at has elapsed."""
    now = datetime.now(UTC)
    stmt = (
        select(Appointment)
        .where(
            Appointment.status == AppointmentStatus.PENDING_CONFIRMATION,
            Appointment.hold_expires_at <= now,
        )
        .limit(100)
        .with_for_update(skip_locked=True)
    )
    expired = list((await session.execute(stmt)).scalars().all())
    for appt in expired:
        appt.status = AppointmentStatus.EXPIRED
        appt.status_reason = "Confirmation hold window expired automatically."
        session.add(
            AppointmentStatusHistory(
                organization_id=appt.organization_id,
                appointment_id=appt.id,
                from_status=AppointmentStatus.PENDING_CONFIRMATION,
                to_status=AppointmentStatus.EXPIRED,
                actor_type=ActorType.WORKER,
                reason=appt.status_reason,
            )
        )
        await publish_domain_event(
            session,
            organization_id=appt.organization_id,
            aggregate_type="appointment",
            aggregate_id=appt.id,
            event_type="appointment.cancelled",
            payload={
                "appointment_id": str(appt.id),
                "doctor_id": str(appt.doctor_id),
                "branch_id": str(appt.branch_id),
                "specialty_id": str(appt.specialty_id),
                "patient_id": str(appt.patient_id),
                "start_at": appt.start_at.isoformat(),
                "end_at": appt.end_at.isoformat(),
                "status": AppointmentStatus.EXPIRED.value,
                "freed_slot": True,
            },
            dedupe_key=f"appt-expired-{appt.id}",
        )
        await invalidate_doctor_date_slots(appt.organization_id, appt.doctor_id, appt.start_at.date())
    return len(expired)


async def expire_stale_waitlist_offers(session: AsyncSession) -> int:
    now = datetime.now(UTC)
    stmt = (
        select(WaitlistOffer)
        .where(
            WaitlistOffer.status == WaitlistOfferStatus.PENDING,
            WaitlistOffer.expires_at <= now,
        )
        .limit(100)
        .with_for_update(skip_locked=True)
    )
    offers = list((await session.execute(stmt)).scalars().all())
    for offer in offers:
        offer.status = WaitlistOfferStatus.EXPIRED
        offer.responded_at = now
        await session.execute(
            update(WaitlistEntry)
            .where(
                WaitlistEntry.id == offer.waitlist_entry_id,
                WaitlistEntry.status == WaitlistStatus.OFFERED,
            )
            .values(status=WaitlistStatus.ACTIVE)
        )
    return len(offers)


async def cleanup_expired_idempotency_keys(session: AsyncSession) -> int:
    res = await session.execute(
        delete(IdempotencyKey).where(IdempotencyKey.expires_at <= datetime.now(UTC))
    )
    return res.rowcount or 0