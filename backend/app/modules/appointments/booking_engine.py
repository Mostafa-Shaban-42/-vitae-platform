"""Concurrency-safe booking, state transition, and rescheduling engine.

Defense-in-depth concurrency guarantees:
1. Persistent IdempotencyKey row locked with SELECT FOR UPDATE.
2. Doctor row locked with SELECT FOR UPDATE to serialize concurrent slot claims per doctor.
3. Explicit overlap check against SLOT_BLOCKING_STATUSES + ScheduleExceptions.
4. PostgreSQL GiST EXCLUDE constraint (`ex_appointments_doctor_no_overlap`) as final DB invariant.
5. Transactional Outbox event published in the exact same ACID transaction.
"""
from datetime import UTC, datetime, timedelta
import hashlib
import json
import secrets
from typing import Any
import uuid

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.invalidation import invalidate_doctor_date_slots
from app.core.config import get_settings
from app.core.errors import (
    ConflictError,
    IdempotencyConflictError,
    IdempotencyInProgressError,
    PermissionDeniedError,
    ResourceNotFoundError,
    SlotUnavailableError,
    VitaeError,
)
from app.db.enums import (
    SLOT_BLOCKING_STATUSES,
    ActorType,
    AppointmentSource,
    AppointmentStatus,
    ScheduleExceptionKind,
    VisitType,
)
from app.db.models import (
    Appointment,
    AppointmentStatusHistory,
    Doctor,
    IdempotencyKey,
    Patient,
    ScheduleException,
)
from app.modules.appointments.slots import compute_doctor_slots_uncached
from app.modules.appointments.state_machine import (
    HOLDS_SLOT,
    INITIAL_PATIENT,
    INITIAL_STAFF,
    NOT_BEFORE_START,
    REACQUIRES_SLOT_ON_ENTRY,
    REASON_REQUIRED,
    SYSTEM_ONLY_TARGETS,
    InvalidTransition,
    assert_transition,
    releases_slot,
)
from app.outbox.publisher import publish_domain_event


def _generate_reference_code() -> str:
    return f"VT-{secrets.token_hex(4).upper()}"


def _hash_payload(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


async def _verify_slot_free_under_lock(
    session: AsyncSession,
    *,
    organization_id: uuid.UUID,
    doctor: Doctor,
    start_at: datetime,
    end_at: datetime,
    exclude_appointment_id: uuid.UUID | None = None,
) -> None:
    if end_at <= start_at:
        raise VitaeError("Appointment end_at must be strictly after start_at.")
    if start_at <= datetime.now(UTC):
        raise SlotUnavailableError("Cannot book an appointment in the past.")

    # Verify the requested slot matches a valid schedule window for that date
    valid_slots = await compute_doctor_slots_uncached(
        session,
        organization_id=organization_id,
        doctor_id=doctor.id,
        target_date=start_at.date(),
    )
    matching = any(
        datetime.fromisoformat(str(s["start_at"])) == start_at
        and datetime.fromisoformat(str(s["end_at"])) == end_at
        for s in valid_slots
    )
    if not matching:
        raise SlotUnavailableError("Requested time window does not match an available doctor slot.")

    # Explicit blocking appointment check under doctor row lock
    overlap_stmt = select(Appointment.id).where(
        Appointment.organization_id == organization_id,
        Appointment.doctor_id == doctor.id,
        Appointment.status.in_(SLOT_BLOCKING_STATUSES),
        Appointment.start_at < end_at,
        Appointment.end_at > start_at,
    )
    if exclude_appointment_id:
        overlap_stmt = overlap_stmt.where(Appointment.id != exclude_appointment_id)

    if (await session.execute(overlap_stmt)).first() is not None:
        raise SlotUnavailableError("This slot was just claimed by another patient.")

    # Check schedule exceptions
    exc_stmt = select(ScheduleException.id).where(
        ScheduleException.organization_id == organization_id,
        or_(
            ScheduleException.doctor_id == doctor.id,
            and_(
                ScheduleException.doctor_id.is_(None),
                ScheduleException.branch_id == doctor.branch_id,
            ),
        ),
        ScheduleException.kind != ScheduleExceptionKind.EXTRA_AVAILABILITY,
        ScheduleException.starts_at < end_at,
        ScheduleException.ends_at > start_at,
    )
    if (await session.execute(exc_stmt)).first() is not None:
        raise SlotUnavailableError("Doctor or branch is unavailable during this time window.")


async def book_appointment(
    session: AsyncSession,
    *,
    organization_id: uuid.UUID,
    doctor_id: uuid.UUID,
    patient_id: uuid.UUID,
    start_at: datetime,
    end_at: datetime,
    visit_type: VisitType = VisitType.IN_PERSON,
    source: AppointmentSource = AppointmentSource.WEB,
    initial_status: AppointmentStatus = AppointmentStatus.PENDING_CONFIRMATION,
    reason_for_visit: str | None = None,
    actor_user_id: uuid.UUID | None = None,
    is_patient_actor: bool = True,
    idempotency_key: str | None = None,
    request_id: str | None = None,
) -> tuple[Appointment, bool]:
    """Books an appointment atomically. Returns (Appointment, is_idempotent_replay)."""
    allowed_initials = INITIAL_PATIENT if is_patient_actor else INITIAL_STAFF
    if initial_status not in allowed_initials:
        raise PermissionDeniedError(f"Actor cannot create appointment with status {initial_status.value}.")

    # 1. Persistent Idempotency handling
    idem_record: IdempotencyKey | None = None
    if idempotency_key and actor_user_id:
        req_hash = _hash_payload(
            {
                "org": str(organization_id),
                "doctor": str(doctor_id),
                "patient": str(patient_id),
                "start_at": start_at.isoformat(),
                "end_at": end_at.isoformat(),
                "visit_type": visit_type.value,
            }
        )
        scope = "POST /v1/appointments"
        existing_idem = (
            await session.execute(
                select(IdempotencyKey)
                .where(
                    IdempotencyKey.user_id == actor_user_id,
                    IdempotencyKey.scope == scope,
                    IdempotencyKey.key == idempotency_key,
                )
                .with_for_update()
            )
        ).scalar_one_or_none()

        if existing_idem is not None:
            if existing_idem.request_hash != req_hash:
                raise IdempotencyConflictError("Idempotency-Key reused with different request parameters.")
            if existing_idem.completed_at is None or existing_idem.resource_id is None:
                raise IdempotencyInProgressError("An identical booking request is currently in progress.")
            replayed = (
                await session.execute(
                    select(Appointment).where(Appointment.id == existing_idem.resource_id)
                )
            ).scalar_one()
            return replayed, True

        idem_record = IdempotencyKey(
            user_id=actor_user_id,
            organization_id=organization_id,
            scope=scope,
            key=idempotency_key,
            request_hash=req_hash,
            expires_at=datetime.now(UTC) + timedelta(hours=24),
        )
        session.add(idem_record)
        await session.flush()

    # 2. Acquire row-level lock on Doctor to serialize concurrent booking attempts for this doctor
    doctor = (
        await session.execute(
            select(Doctor)
            .where(
                Doctor.organization_id == organization_id,
                Doctor.id == doctor_id,
                Doctor.is_active.is_(True),
                Doctor.deleted_at.is_(None),
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if doctor is None:
        raise ResourceNotFoundError("Doctor not found or inactive.")

    patient = (
        await session.execute(
            select(Patient).where(
                Patient.organization_id == organization_id,
                Patient.id == patient_id,
                Patient.is_active.is_(True),
                Patient.deleted_at.is_(None),
            )
        )
    ).scalar_one_or_none()
    if patient is None:
        raise ResourceNotFoundError("Patient not found or inactive.")

    # 3. Validate slot availability under doctor lock
    await _verify_slot_free_under_lock(
        session,
        organization_id=organization_id,
        doctor=doctor,
        start_at=start_at,
        end_at=end_at,
    )

    settings = get_settings()
    now = datetime.now(UTC)
    hold_expires = (
        now + timedelta(minutes=settings.appointment_hold_minutes)
        if initial_status == AppointmentStatus.PENDING_CONFIRMATION
        else None
    )
    fee = doctor.follow_up_fee if visit_type == VisitType.FOLLOW_UP else doctor.consultation_fee

    appt = Appointment(
        organization_id=organization_id,
        reference_code=_generate_reference_code(),
        branch_id=doctor.branch_id,
        doctor_id=doctor.id,
        patient_id=patient.id,
        specialty_id=doctor.specialty_id,
        status=initial_status,
        source=source,
        visit_type=visit_type,
        start_at=start_at,
        end_at=end_at,
        reason_for_visit=reason_for_visit,
        fee_amount=fee,
        hold_expires_at=hold_expires,
        booked_by_user_id=actor_user_id,
        confirmed_at=now if initial_status == AppointmentStatus.CONFIRMED else None,
    )
    session.add(appt)

    try:
        await session.flush()
    except IntegrityError as exc:
        raise SlotUnavailableError("Slot conflict detected at database constraint level.") from exc

    session.add(
        AppointmentStatusHistory(
            organization_id=organization_id,
            appointment_id=appt.id,
            from_status=None,
            to_status=initial_status,
            actor_type=ActorType.PATIENT if is_patient_actor else ActorType.USER,
            actor_user_id=actor_user_id,
            reason="Initial booking",
        )
    )

    await publish_domain_event(
        session,
        organization_id=organization_id,
        aggregate_type="appointment",
        aggregate_id=appt.id,
        event_type="appointment.created",
        payload={
            "appointment_id": str(appt.id),
            "reference_code": appt.reference_code,
            "doctor_id": str(appt.doctor_id),
            "branch_id": str(appt.branch_id),
            "specialty_id": str(appt.specialty_id),
            "patient_id": str(appt.patient_id),
            "start_at": appt.start_at.isoformat(),
            "end_at": appt.end_at.isoformat(),
            "status": appt.status.value,
            "reason_for_visit": appt.reason_for_visit,
            "actor_user_id": str(actor_user_id) if actor_user_id else None,
            "freed_slot": False,
        },
        dedupe_key=f"appt-created-{appt.id}",
        request_id=request_id,
    )

    if idem_record is not None:
        idem_record.response_status = 201
        idem_record.resource_type = "appointment"
        idem_record.resource_id = appt.id
        idem_record.completed_at = now
        idem_record.response_body = {"id": str(appt.id), "reference_code": appt.reference_code}

    # Immediate best-effort cache invalidation (Outbox worker also guarantees eventual invalidation)
    await invalidate_doctor_date_slots(organization_id, doctor.id, start_at.date())
    return appt, False


async def transition_appointment_status(
    session: AsyncSession,
    *,
    organization_id: uuid.UUID,
    appointment_id: uuid.UUID,
    target_status: AppointmentStatus,
    actor_type: ActorType,
    actor_user_id: uuid.UUID | None,
    reason: str | None = None,
    request_id: str | None = None,
) -> Appointment:
    if target_status in SYSTEM_ONLY_TARGETS and actor_type not in {ActorType.SYSTEM, ActorType.WORKER}:
        raise PermissionDeniedError(f"Status {target_status.value} can only be set by system workers.")

    if target_status in REASON_REQUIRED and (not reason or not reason.strip()):
        raise VitaeError(f"A reason is required when transitioning to {target_status.value}.")

    appt = (
        await session.execute(
            select(Appointment)
            .where(
                Appointment.organization_id == organization_id,
                Appointment.id == appointment_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if appt is None:
        raise ResourceNotFoundError("Appointment not found.")

    current = appt.status
    try:
        assert_transition(current, target_status)
    except InvalidTransition as exc:
        raise ConflictError(str(exc)) from exc

    now = datetime.now(UTC)
    if target_status in NOT_BEFORE_START and now < appt.start_at:
        raise ConflictError("Cannot mark NO_SHOW before the scheduled appointment start time.")

    if target_status in REACQUIRES_SLOT_ON_ENTRY and current not in HOLDS_SLOT:
        doctor = (
            await session.execute(
                select(Doctor).where(Doctor.id == appt.doctor_id).with_for_update()
            )
        ).scalar_one()
        await _verify_slot_free_under_lock(
            session,
            organization_id=organization_id,
            doctor=doctor,
            start_at=appt.start_at,
            end_at=appt.end_at,
            exclude_appointment_id=appt.id,
        )

    appt.status = target_status
    appt.status_reason = reason

    if target_status == AppointmentStatus.PENDING_CONFIRMATION:
        appt.hold_expires_at = now + timedelta(minutes=get_settings().appointment_hold_minutes)
    elif target_status == AppointmentStatus.CONFIRMED:
        appt.confirmed_at = now
        appt.hold_expires_at = None
    elif target_status == AppointmentStatus.CHECKED_IN:
        appt.checked_in_at = now
    elif target_status == AppointmentStatus.IN_CONSULTATION:
        appt.consultation_started_at = now
    elif target_status == AppointmentStatus.COMPLETED:
        appt.completed_at = now
    elif target_status == AppointmentStatus.CANCELLED:
        appt.cancelled_at = now
        appt.cancelled_by_user_id = actor_user_id

    try:
        await session.flush()
    except IntegrityError as exc:
        raise SlotUnavailableError("Cannot transition appointment due to overlapping slot.") from exc

    session.add(
        AppointmentStatusHistory(
            organization_id=organization_id,
            appointment_id=appt.id,
            from_status=current,
            to_status=target_status,
            actor_type=actor_type,
            actor_user_id=actor_user_id,
            reason=reason,
        )
    )

    freed = releases_slot(current, target_status)
    await publish_domain_event(
        session,
        organization_id=organization_id,
        aggregate_type="appointment",
        aggregate_id=appt.id,
        event_type=f"appointment.{target_status.value.lower()}",
        payload={
            "appointment_id": str(appt.id),
            "reference_code": appt.reference_code,
            "doctor_id": str(appt.doctor_id),
            "branch_id": str(appt.branch_id),
            "specialty_id": str(appt.specialty_id),
            "patient_id": str(appt.patient_id),
            "start_at": appt.start_at.isoformat(),
            "end_at": appt.end_at.isoformat(),
            "status": target_status.value,
            "reason_for_visit": appt.reason_for_visit,
            "actor_user_id": str(actor_user_id) if actor_user_id else None,
            "freed_slot": freed,
        },
        dedupe_key=f"appt-transition-{appt.id}-v{appt.version}",
        request_id=request_id,
    )

    if freed:
        await invalidate_doctor_date_slots(organization_id, appt.doctor_id, appt.start_at.date())

    return appt