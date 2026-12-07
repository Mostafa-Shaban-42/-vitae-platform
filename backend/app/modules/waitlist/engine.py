# backend/app/modules/waitlist/engine.py
"""Automated Waitlist matching engine offering freed slots to top-priority patients."""
from datetime import UTC, datetime, timedelta
import uuid

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import generate_opaque_token, sha256_hex
from app.db.enums import WaitlistOfferStatus, WaitlistStatus
from app.db.models import WaitlistEntry, WaitlistOffer
from app.outbox.publisher import publish_domain_event


async def offer_freed_slot_to_waitlist(
    session: AsyncSession,
    *,
    organization_id: uuid.UUID,
    branch_id: uuid.UUID,
    specialty_id: uuid.UUID,
    doctor_id: uuid.UUID,
    slot_start: datetime,
    slot_end: datetime,
    source_appointment_id: uuid.UUID | None = None,
) -> WaitlistOffer | None:
    if slot_start <= datetime.now(UTC):
        return None

    # Ensure no live offer already exists for this doctor + slot_start
    existing_live = (
        await session.execute(
            select(WaitlistOffer.id).where(
                WaitlistOffer.organization_id == organization_id,
                WaitlistOffer.doctor_id == doctor_id,
                WaitlistOffer.slot_start == slot_start,
                WaitlistOffer.status == WaitlistOfferStatus.PENDING,
            )
        )
    ).first()
    if existing_live is not None:
        return None

    slot_date = slot_start.date()
    slot_dow = slot_start.weekday()
    slot_time = slot_start.time()

    stmt = (
        select(WaitlistEntry)
        .where(
            WaitlistEntry.organization_id == organization_id,
            WaitlistEntry.branch_id == branch_id,
            WaitlistEntry.specialty_id == specialty_id,
            WaitlistEntry.status == WaitlistStatus.ACTIVE,
            or_(WaitlistEntry.doctor_id.is_(None), WaitlistEntry.doctor_id == doctor_id),
            WaitlistEntry.earliest_date <= slot_date,
            WaitlistEntry.latest_date >= slot_date,
            or_(
                WaitlistEntry.preferred_start_time.is_(None),
                and_(
                    WaitlistEntry.preferred_start_time <= slot_time,
                    WaitlistEntry.preferred_end_time >= slot_time,
                ),
            ),
        )
        .order_by(WaitlistEntry.priority.desc(), WaitlistEntry.created_at.asc())
        .limit(10)
        .with_for_update(skip_locked=True)
    )
    candidates = list((await session.execute(stmt)).scalars().all())
    chosen: WaitlistEntry | None = None
    for entry in candidates:
        if not entry.preferred_days or slot_dow in entry.preferred_days:
            chosen = entry
            break

    if chosen is None:
        return None

    raw_token = generate_opaque_token(24)
    now = datetime.now(UTC)
    expires_at = min(
        slot_start - timedelta(minutes=15),
        now + timedelta(minutes=get_settings().waitlist_offer_minutes),
    )
    if expires_at <= now:
        return None

    offer = WaitlistOffer(
        organization_id=organization_id,
        waitlist_entry_id=chosen.id,
        source_appointment_id=source_appointment_id,
        doctor_id=doctor_id,
        slot_start=slot_start,
        slot_end=slot_end,
        status=WaitlistOfferStatus.PENDING,
        token_hash=sha256_hex(raw_token),
        offered_at=now,
        expires_at=expires_at,
    )
    chosen.status = WaitlistStatus.OFFERED
    chosen.offer_count += 1
    session.add(offer)
    await session.flush()

    await publish_domain_event(
        session,
        organization_id=organization_id,
        aggregate_type="waitlist_offer",
        aggregate_id=offer.id,
        event_type="waitlist.offer_created",
        payload={
            "offer_id": str(offer.id),
            "waitlist_entry_id": str(chosen.id),
            "patient_id": str(chosen.patient_id),
            "doctor_id": str(doctor_id),
            "slot_start": slot_start.isoformat(),
            "slot_end": slot_end.isoformat(),
            "expires_at": expires_at.isoformat(),
            "claim_token": raw_token,
        },
        dedupe_key=f"waitlist-offer-{offer.id}",
    )
    return offer