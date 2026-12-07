from datetime import date, datetime, time
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ResourceNotFoundError
from app.db.enums import ActorType, AppointmentStatus, AuditCategory, WaitlistStatus
from app.db.models import AuditLog, WaitlistEntry
from app.modules.appointments.repository import (
	create_waitlist_entry,
	list_appointments,
	list_waitlist_entries,
	lock_doctor_for_booking,
)
from app.outbox.publisher import publish_domain_event


async def get_appointments(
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
):
	return await list_appointments(
		session,
		organization_id=organization_id,
		doctor_id=doctor_id,
		patient_id=patient_id,
		status=status,
		date_from=date_from,
		date_to=date_to,
		limit=limit,
		offset=offset,
	)


async def add_to_waitlist(
	session: AsyncSession,
	*,
	organization_id: UUID,
	doctor_id: UUID,
	patient_id: UUID,
	preferred_date: date,
	preferred_start_time: time | None = None,
	preferred_end_time: time | None = None,
	actor_user_id: UUID | None = None,
) -> WaitlistEntry:
	doctor = await lock_doctor_for_booking(
		session, organization_id=organization_id, doctor_id=doctor_id
	)
	if doctor is None or not doctor.is_active:
		raise ResourceNotFoundError("Doctor not found or inactive.")

	entry = await create_waitlist_entry(
		session,
		organization_id=organization_id,
		branch_id=doctor.branch_id,
		specialty_id=doctor.specialty_id,
		doctor_id=doctor_id,
		patient_id=patient_id,
		earliest_date=preferred_date,
		latest_date=preferred_date,
		preferred_start_time=preferred_start_time,
		preferred_end_time=preferred_end_time,
	)

	session.add(
		AuditLog(
			organization_id=organization_id,
			branch_id=doctor.branch_id,
			category=AuditCategory.DATA_CHANGE,
			action="waitlist.joined",
			actor_type=ActorType.USER if actor_user_id else ActorType.SYSTEM,
			actor_user_id=actor_user_id,
			resource_type="waitlist_entry",
			resource_id=entry.id,
			patient_id=patient_id,
			meta={
				"doctor_id": str(doctor_id),
				"preferred_date": preferred_date.isoformat(),
			},
		)
	)

	await publish_domain_event(
		session,
		organization_id=organization_id,
		aggregate_type="waitlist",
		aggregate_id=entry.id,
		event_type="waitlist.joined",
		payload={
			"waitlist_id": str(entry.id),
			"doctor_id": str(doctor_id),
			"patient_id": str(patient_id),
			"preferred_date": preferred_date.isoformat(),
		},
		dedupe_key=f"waitlist.joined:{entry.id}",
	)
	return entry


async def get_waitlist(
	session: AsyncSession,
	*,
	organization_id: UUID,
	doctor_id: UUID | None = None,
	preferred_date: date | None = None,
	status: WaitlistStatus | None = WaitlistStatus.ACTIVE,
	limit: int = 50,
) -> list[WaitlistEntry]:
	return await list_waitlist_entries(
		session,
		organization_id=organization_id,
		doctor_id=doctor_id,
		preferred_date=preferred_date,
		status=status,
		limit=limit,
	)
