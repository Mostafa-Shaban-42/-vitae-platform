from datetime import date, datetime, time
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ResourceNotFoundError
from app.db.enums import ActorType, AppointmentStatus, AuditCategory, WaitlistStatus
from app.db.models import AuditLog, Doctor, Patient, User, WaitlistEntry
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
        # 1. جيب الحجوزات زي ما هي
        appts = await list_appointments(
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
        if not appts:
                return []

        # 2. جيب المرضى والدكاترة مرة واحدة - عشان نرجع أسماء مش IDs
        # ده هو اللي Doctolib بيعمله: الحجز بيتربط بـ Patient حقيقي، مش باسم مكتوب
        patient_ids = list({a.patient_id for a in appts if a.patient_id})
        doctor_ids = list({a.doctor_id for a in appts if a.doctor_id})

        patients_map = {}
        if patient_ids:
                result = await session.execute(
                        select(Patient).where(Patient.id.in_(patient_ids))
                )
                for p in result.scalars().all():
                        full_name = f"{p.first_name or ''} {p.last_name or ''}".strip() or "Patient"
                        patients_map[p.id] = {
                                "name": full_name,
                                "phone": p.phone_e164 or "",
                                "email": p.email or "",
                                "mrn": p.mrn or "",
                        }

        doctors_map = {}
        if doctor_ids:
                # Doctor مفيهوش اسم، الاسم في users.full_name عن طريق user_id
                # + title من Doctor نفسه (Dr. / Prof.)
                result = await session.execute(
                        select(Doctor).where(Doctor.id.in_(doctor_ids))
                )
                doctors = result.scalars().all()
                user_ids = [d.user_id for d in doctors if getattr(d, "user_id", None)]
                users_map = {}
                if user_ids:
                        ures = await session.execute(
                                select(User).where(User.id.in_(user_ids))
                        )
                        for u in ures.scalars().all():
                                users_map[u.id] = getattr(u, "full_name", None) or getattr(u, "email", "") or "Doctor"
                for d in doctors:
                        base_name = users_map.get(getattr(d, "user_id", None), "Doctor")
                        title = getattr(d, "title", None) or ""
                        # لو الاسم أصلاً فيه Dr. متكرروش
                        if title and base_name and not base_name.lower().startswith(title.lower().strip()):
                                name = f"{title.strip()} {base_name}".strip()
                        else:
                                name = base_name
                        doctors_map[d.id] = name or "Doctor"

        # 3. رجع الحجوزات enriched - فيها أسماء، مش IDs بس
        enriched = []
        for a in appts:
                p = patients_map.get(a.patient_id, {})
                enriched.append({
                        "id": str(a.id),
                        "organization_id": str(a.organization_id),
                        "branch_id": str(a.branch_id) if a.branch_id else None,
                        "doctor_id": str(a.doctor_id) if a.doctor_id else None,
                        "doctor_name": doctors_map.get(a.doctor_id, "Doctor"),
                        "patient_id": str(a.patient_id) if a.patient_id else None,
                        "patient_name": p.get("name", "Patient"),
                        "patient_phone": p.get("phone", ""),
                        "patient_email": p.get("email", ""),
                        "patient_mrn": p.get("mrn", ""),
                        "start_at": a.start_at,
                        "end_at": a.end_at,
                        "status": a.status,
                        "visit_type": a.visit_type,
                        "source": a.source,
                        "reason_for_visit": a.reason_for_visit,
                        "confirmation_code": getattr(a, "reference_code", None) or getattr(a, "confirmation_code", None),
                        "created_at": a.created_at,
                })
        return enriched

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