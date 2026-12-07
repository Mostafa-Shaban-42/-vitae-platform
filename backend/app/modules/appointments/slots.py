"""Timezone-aware dynamic slot computation with L1/L2 Redis caching."""
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
import uuid
from zoneinfo import ZoneInfo

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.keys import slots_key
from app.cache.manager import cache_manager
from app.core.errors import ResourceNotFoundError
from app.db.enums import SLOT_BLOCKING_STATUSES, ScheduleExceptionKind, WaitlistOfferStatus
from app.db.models import (
    Appointment,
    Branch,
    Doctor,
    DoctorSchedule,
    ScheduleException,
    WaitlistOffer,
)


@dataclass(frozen=True)
class TimeSlot:
    start_at: datetime
    end_at: datetime
    available: bool


def _overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    return a_start < b_end and b_start < a_end


async def compute_doctor_slots_uncached(
    session: AsyncSession,
    *,
    organization_id: uuid.UUID,
    doctor_id: uuid.UUID,
    target_date: date,
    include_unavailable: bool = False,
) -> list[dict[str, str | bool]]:
    doctor = (
        await session.execute(
            select(Doctor).where(
                Doctor.organization_id == organization_id,
                Doctor.id == doctor_id,
                Doctor.is_active.is_(True),
                Doctor.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if doctor is None:
        raise ResourceNotFoundError("Doctor not found or inactive.")

    branch = (
        await session.execute(select(Branch).where(Branch.id == doctor.branch_id))
    ).scalar_one()
    tz = ZoneInfo(branch.timezone or "Africa/Cairo")

    # Local day boundaries converted to UTC
    day_start_local = datetime.combine(target_date, time.min, tzinfo=tz)
    day_end_local = day_start_local + timedelta(days=1)
    day_start_utc = day_start_local.astimezone(UTC)
    day_end_utc = day_end_local.astimezone(UTC)

    dow = target_date.weekday()  # 0=Monday .. 6=Sunday
    schedules = (
        await session.execute(
            select(DoctorSchedule).where(
                DoctorSchedule.organization_id == organization_id,
                DoctorSchedule.doctor_id == doctor_id,
                DoctorSchedule.day_of_week == dow,
                DoctorSchedule.is_active.is_(True),
                DoctorSchedule.valid_from <= target_date,
                or_(DoctorSchedule.valid_to.is_(None), DoctorSchedule.valid_to >= target_date),
            )
        )
    ).scalars().all()

    exceptions = (
        await session.execute(
            select(ScheduleException).where(
                ScheduleException.organization_id == organization_id,
                or_(
                    ScheduleException.doctor_id == doctor_id,
                    and_(
                        ScheduleException.doctor_id.is_(None),
                        ScheduleException.branch_id == doctor.branch_id,
                    ),
                ),
                ScheduleException.starts_at < day_end_utc,
                ScheduleException.ends_at > day_start_utc,
            )
        )
    ).scalars().all()

    blocking_appts = (
        await session.execute(
            select(Appointment.start_at, Appointment.end_at).where(
                Appointment.organization_id == organization_id,
                Appointment.doctor_id == doctor_id,
                Appointment.status.in_(SLOT_BLOCKING_STATUSES),
                Appointment.start_at < day_end_utc,
                Appointment.end_at > day_start_utc,
            )
        )
    ).all()

    live_offers = (
        await session.execute(
            select(WaitlistOffer.slot_start, WaitlistOffer.slot_end).where(
                WaitlistOffer.organization_id == organization_id,
                WaitlistOffer.doctor_id == doctor_id,
                WaitlistOffer.status == WaitlistOfferStatus.PENDING,
                WaitlistOffer.expires_at > datetime.now(UTC),
                WaitlistOffer.slot_start < day_end_utc,
                WaitlistOffer.slot_end > day_start_utc,
            )
        )
    ).all()

    blocked_ranges: list[tuple[datetime, datetime]] = [
        (row.start_at, row.end_at) for row in blocking_appts
    ] + [(row.slot_start, row.slot_end) for row in live_offers]

    for exc in exceptions:
        if exc.kind != ScheduleExceptionKind.EXTRA_AVAILABILITY:
            blocked_ranges.append((exc.starts_at, exc.ends_at))

    # Build candidate windows from recurring schedules + EXTRA_AVAILABILITY overrides
    windows: list[tuple[datetime, datetime, int, int]] = []
    for sched in schedules:
        w_start = datetime.combine(target_date, sched.start_time, tzinfo=tz).astimezone(UTC)
        w_end = datetime.combine(target_date, sched.end_time, tzinfo=tz).astimezone(UTC)
        windows.append((w_start, w_end, sched.slot_minutes, sched.buffer_minutes))

    for exc in exceptions:
        if exc.kind == ScheduleExceptionKind.EXTRA_AVAILABILITY:
            windows.append((exc.starts_at, exc.ends_at, doctor.default_slot_minutes, 0))

    now_utc = datetime.now(UTC)
    slots: list[dict[str, str | bool]] = []
    seen_starts: set[datetime] = set()

    for w_start, w_end, slot_mins, buffer_mins in sorted(windows, key=lambda x: x[0]):
        cursor = w_start
        step = timedelta(minutes=slot_mins + buffer_mins)
        duration = timedelta(minutes=slot_mins)
        while cursor + duration <= w_end:
            slot_end = cursor + duration
            if cursor not in seen_starts and cursor > now_utc:
                seen_starts.add(cursor)
                is_blocked = any(_overlaps(cursor, slot_end, b0, b1) for b0, b1 in blocked_ranges)
                if not is_blocked or include_unavailable:
                    slots.append(
                        {
                            "start_at": cursor.isoformat(),
                            "end_at": slot_end.isoformat(),
                            "available": not is_blocked,
                        }
                    )
            cursor += step

    return slots


async def get_available_slots(
    session: AsyncSession,
    *,
    organization_id: uuid.UUID,
    doctor_id: uuid.UUID,
    target_date: date,
) -> list[dict[str, str | bool]]:
    key = slots_key(organization_id, doctor_id, target_date)
    return await cache_manager.get_or_load(
        key,
        lambda: compute_doctor_slots_uncached(
            session,
            organization_id=organization_id,
            doctor_id=doctor_id,
            target_date=target_date,
        ),
        ttl_seconds=60,
        l1_ttl_seconds=5,
    )