from datetime import date, datetime, time
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import AppointmentStatus, WaitlistStatus
from app.db.models import Appointment, Doctor, WaitlistEntry


async def lock_doctor_for_booking(
    session: AsyncSession,
    *,
    organization_id: UUID,
    doctor_id: UUID,
) -> Doctor | None:
    stmt = (
        select(Doctor)
        .where(
            and_(
                Doctor.organization_id == organization_id,
                Doctor.id == doctor_id,
                Doctor.deleted_at.is_(None),
            )
        )
        .with_for_update()
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def find_overlapping_appointments(
    session: AsyncSession,
    *,
    organization_id: UUID,
    doctor_id: UUID,
    start_at: datetime,
    end_at: datetime,
) -> list[Appointment]:
    active_statuses = [
        AppointmentStatus.REQUESTED,
        AppointmentStatus.PENDING_CONFIRMATION,
        AppointmentStatus.CONFIRMED,
        AppointmentStatus.CHECKED_IN,
        AppointmentStatus.IN_CONSULTATION,
    ]
    stmt = select(Appointment).where(
        and_(
            Appointment.organization_id == organization_id,
            Appointment.doctor_id == doctor_id,
            Appointment.status.in_(active_statuses),
            Appointment.start_at < end_at,
            Appointment.end_at > start_at,
        )
    )
    return list((await session.execute(stmt)).scalars().all())


async def get_appointment_by_id(
    session: AsyncSession,
    *,
    organization_id: UUID,
    appointment_id: UUID,
    for_update: bool = False,
) -> Appointment | None:
    stmt = select(Appointment).where(
        and_(
            Appointment.organization_id == organization_id,
            Appointment.id == appointment_id,
        )
    )
    if for_update:
        stmt = stmt.with_for_update()
    return (await session.execute(stmt)).scalar_one_or_none()


async def list_appointments(
    session: AsyncSession,
    *,
    organization_id: UUID,
    doctor_id: UUID | None = None,
    patient_id: UUID | None = None,
    status: AppointmentStatus | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Appointment]:
    conditions = [Appointment.organization_id == organization_id]
    if doctor_id is not None:
        conditions.append(Appointment.doctor_id == doctor_id)
    if patient_id is not None:
        conditions.append(Appointment.patient_id == patient_id)
    if status is not None:
        conditions.append(Appointment.status == status)
    if date_from is not None:
        conditions.append(Appointment.start_at >= date_from)
    if date_to is not None:
        conditions.append(Appointment.start_at <= date_to)

    stmt = (
        select(Appointment)
        .where(and_(*conditions))
        .order_by(Appointment.start_at.asc())
        .limit(limit)
        .offset(offset)
    )
    return list((await session.execute(stmt)).scalars().all())


async def create_waitlist_entry(
    session: AsyncSession,
    *,
    organization_id: UUID,
    branch_id: UUID,
    specialty_id: UUID,
    doctor_id: UUID,
    patient_id: UUID,
    earliest_date: date,
    latest_date: date,
    preferred_start_time: time | None = None,
    preferred_end_time: time | None = None,
) -> WaitlistEntry:
    entry = WaitlistEntry(
        organization_id=organization_id,
        branch_id=branch_id,
        specialty_id=specialty_id,
        doctor_id=doctor_id,
        patient_id=patient_id,
        earliest_date=earliest_date,
        latest_date=latest_date,
        preferred_start_time=preferred_start_time,
        preferred_end_time=preferred_end_time,
        status=WaitlistStatus.ACTIVE,
    )
    session.add(entry)
    await session.flush()
    return entry


async def list_waitlist_entries(
    session: AsyncSession,
    *,
    organization_id: UUID,
    doctor_id: UUID | None = None,
    preferred_date: date | None = None,
    status: WaitlistStatus | None = WaitlistStatus.ACTIVE,
    limit: int = 50,
) -> list[WaitlistEntry]:
    conditions = [WaitlistEntry.organization_id == organization_id]
    if doctor_id is not None:
        conditions.append(WaitlistEntry.doctor_id == doctor_id)
    if preferred_date is not None:
        conditions.extend(
            [
                WaitlistEntry.earliest_date <= preferred_date,
                WaitlistEntry.latest_date >= preferred_date,
            ]
        )
    if status is not None:
        conditions.append(WaitlistEntry.status == status)

    stmt = (
        select(WaitlistEntry)
        .where(and_(*conditions))
        .order_by(WaitlistEntry.created_at.asc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())