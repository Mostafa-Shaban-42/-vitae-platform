# backend/app/modules/waitlist/offers.py
"""Atomic acceptance/decline of time-boxed waitlist slot offers."""
from datetime import UTC, datetime
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, ResourceNotFoundError
from app.core.security import sha256_hex
from app.db.enums import (
    AppointmentSource,
    AppointmentStatus,
    WaitlistOfferStatus,
    WaitlistStatus,
)
from app.db.models import Appointment, WaitlistEntry, WaitlistOffer
from app.modules.appointments.booking_engine import book_appointment


async def accept_waitlist_offer(
    session: AsyncSession,
    *,
    organization_id: uuid.UUID,
    raw_token: str,
    actor_user_id: uuid.UUID | None = None,
) -> Appointment:
    offer = (
        await session.execute(
            select(WaitlistOffer)
            .where(
                WaitlistOffer.organization_id == organization_id,
                WaitlistOffer.token_hash == sha256_hex(raw_token),
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if offer is None:
        raise ResourceNotFoundError("Waitlist offer not found.")

    now = datetime.now(UTC)
    if offer.status != WaitlistOfferStatus.PENDING or offer.expires_at <= now:
        raise ConflictError("This waitlist slot offer has expired or is no longer active.")

    entry = (
        await session.execute(
            select(WaitlistEntry)
            .where(WaitlistEntry.id == offer.waitlist_entry_id)
            .with_for_update()
        )
    ).scalar_one()

    appt, _ = await book_appointment(
        session,
        organization_id=organization_id,
        doctor_id=offer.doctor_id,
        patient_id=entry.patient_id,
        start_at=offer.slot_start,
        end_at=offer.slot_end,
        source=AppointmentSource.WAITLIST,
        initial_status=AppointmentStatus.CONFIRMED,
        actor_user_id=actor_user_id,
        is_patient_actor=False,
    )

    offer.status = WaitlistOfferStatus.ACCEPTED
    offer.responded_at = now
    offer.resulting_appointment_id = appt.id

    entry.status = WaitlistStatus.FULFILLED
    entry.fulfilled_appointment_id = appt.id

    return appt