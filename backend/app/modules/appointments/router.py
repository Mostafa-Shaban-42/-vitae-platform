from datetime import date, datetime, UTC
import hashlib
import json
import secrets
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from sqlalchemy import select

from app.core.config import get_settings
from app.core.deps import CurrentPrincipal, require_permissions
from app.db.enums import AppointmentStatus, WaitlistStatus
from app.db.session import get_uow
from app.modules.appointments.booking_engine import (
    book_appointment,
    transition_appointment_status,
)
from app.modules.appointments.schemas import (
    AppointmentSummaryResponse,
    BookAppointmentRequest,
    JoinWaitlistRequest,
    TransitionAppointmentRequest,
    WaitlistEntryResponse,
    PublicBookAppointmentRequest,
)
from app.modules.appointments.service import add_to_waitlist, get_appointments, get_waitlist
from app.modules.appointments.slots import compute_doctor_slots_uncached, get_available_slots
from app.cache.redis_client import get_redis
from app.cache.rate_limiter import enforce_rate_limit
from app.core.errors import ConflictError, ResourceNotFoundError, IdempotencyConflictError
from app.db.models import Patient, User
from app.db.enums import AppointmentSource

# === أي حد مسجل دخول يقدر يحجز لنفسه، مش لازم يكون مدير ===
try:
    from app.core.deps import get_current_principal as _get_current_principal
    def _any_logged_in_user():
        return Depends(_get_current_principal)
except Exception:
    def _any_logged_in_user():
        return Depends(require_permissions("appointment.read"))

router = APIRouter(prefix="/appointments", tags=["Appointments"])

@router.get("/slots")
async def list_doctor_slots(
    doctor_id: UUID,
    target_date: date,
    principal: CurrentPrincipal = Depends(require_permissions("appointment.read")),
):
    async with get_uow(org_id=principal.organization_id) as session:
        slots = await get_available_slots(
            session,
            organization_id=principal.organization_id,
            doctor_id=doctor_id,
            target_date=target_date,
        )
    return {"doctor_id": str(doctor_id), "date": target_date.isoformat(), "slots": slots}

@router.get("/public/slots")
async def list_public_doctor_slots(doctor_id: UUID, target_date: date, include_unavailable: bool = False):
    organization_id = get_settings().public_organization_id
    if organization_id is None:
        raise HTTPException(status_code=503, detail="Public appointment availability is not configured.")
    async with get_uow(org_id=organization_id) as session:
        get_slots = compute_doctor_slots_uncached if include_unavailable else get_available_slots
        slot_options = {"include_unavailable": True} if include_unavailable else {}
        slots = await get_slots(
            session,
            organization_id=organization_id,
            doctor_id=doctor_id,
            target_date=target_date,
            **slot_options,
        )
    return {"doctor_id": str(doctor_id), "date": target_date.isoformat(), "slots": slots}

@router.get("", response_model=list[AppointmentSummaryResponse])
async def list_clinic_appointments(
    doctor_id: UUID | None = Query(default=None),
    patient_id: UUID | None = Query(default=None),
    status: AppointmentStatus | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: CurrentPrincipal = Depends(require_permissions("appointment.read")),
):
    async with get_uow(org_id=principal.organization_id) as session:
        return await get_appointments(
            session,
            organization_id=principal.organization_id,
            doctor_id=doctor_id,
            patient_id=patient_id,
            status=status,
            date_from=date_from,
            date_to=date_to,
            limit=limit,
            offset=offset,
        )

@router.post("", status_code=201)
async def create_booking(
    body: BookAppointmentRequest,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=16, max_length=128),
    principal: CurrentPrincipal = Depends(require_permissions("appointment.create")),
):
    async with get_uow(org_id=principal.organization_id) as session:
        appt, _ = await book_appointment(
            session,
            organization_id=principal.organization_id,
            doctor_id=body.doctor_id,
            patient_id=body.patient_id,
            start_at=body.start_at,
            end_at=body.end_at,
            visit_type=body.visit_type,
            source=body.source,
            initial_status=body.initial_status,
            reason_for_visit=body.reason_for_visit,
            idempotency_key=idempotency_key,
            actor_user_id=principal.user_id,
        )
    return {
        "id": str(appt.id),
        "status": appt.status.value,
        "doctor_id": str(appt.doctor_id),
        "branch_id": str(appt.branch_id),
        "start_at": appt.start_at.isoformat(),
        "end_at": appt.end_at.isoformat(),
    }

@router.post("/{appointment_id}/transition")
async def move_appointment_status(
    appointment_id: UUID,
    body: TransitionAppointmentRequest,
    principal: CurrentPrincipal = Depends(require_permissions("appointment.confirm")),
):
    roles = getattr(principal, "roles", []) or []
    if any(str(r).upper() in ("SUPER_ADMIN", "ADMIN", "OWNER") for r in roles):
        actor_type = "ADMIN"
    else:
        actor_type = "STAFF"

    async with get_uow(org_id=principal.organization_id) as session:
        appt = await transition_appointment_status(
            session,
            organization_id=principal.organization_id,
            appointment_id=appointment_id,
            target_status=body.target_status,
            reason=body.reason,
            actor_user_id=principal.user_id,
            actor_type=actor_type,
        )
    return {"id": str(appt.id), "status": appt.status.value}

@router.post("/waitlist", status_code=201, response_model=WaitlistEntryResponse)
async def join_waitlist(
    body: JoinWaitlistRequest,
    principal: CurrentPrincipal = Depends(require_permissions("appointment.create")),
):
    async with get_uow(org_id=principal.organization_id) as session:
        return await add_to_waitlist(
            session,
            organization_id=principal.organization_id,
            doctor_id=body.doctor_id,
            patient_id=body.patient_id,
            preferred_date=body.preferred_date,
            preferred_start_time=body.preferred_time_from,
            preferred_end_time=body.preferred_time_to,
            actor_user_id=principal.user_id,
        )

@router.get("/waitlist", response_model=list[WaitlistEntryResponse])
async def list_clinic_waitlist(
    doctor_id: UUID | None = Query(default=None),
    preferred_date: date | None = Query(default=None),
    status: WaitlistStatus | None = Query(default=WaitlistStatus.ACTIVE),
    limit: int = Query(default=50, ge=1, le=200),
    principal: CurrentPrincipal = Depends(require_permissions("appointment.read")),
):
    async with get_uow(org_id=principal.organization_id) as session:
        return await get_waitlist(
            session,
            organization_id=principal.organization_id,
            doctor_id=doctor_id,
            preferred_date=preferred_date,
            status=status,
            limit=limit,
        )

# === حجز المريض بأكونت - لازم Login، مش لازم مدير ===
@router.post("/my/book", status_code=201)
async def my_book_appointment(
    body: PublicBookAppointmentRequest,
    request: Request,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=16, max_length=128),
    principal: CurrentPrincipal = _any_logged_in_user(),
):
    # المدير مينفعش يحجز كمريض
    roles = [str(r).upper() for r in (getattr(principal, "roles", []) or [])]
    if any(r in ("SUPER_ADMIN", "ADMIN", "OWNER") for r in roles):
        raise HTTPException(status_code=403, detail="حساب الادمن لا يمكنه الحجز كمريض. سجل دخول بحساب مريض.")
    client_ip = request.client.host if request.client else "unknown"
    await enforce_rate_limit(scope="patient_booking", identifier=str(principal.user_id), limit=10, window_seconds=60)

    # === التعديل هنا: VITAE Flagship الأول، عشان الدكتور فيها ===
    organization_id = get_settings().public_organization_id or principal.organization_id
    if organization_id is None:
        raise HTTPException(status_code=503, detail="Public appointment availability is not configured.")

    payload = body.model_dump_json() + str(principal.user_id)
    payload_hash = hashlib.sha256(payload.encode()).hexdigest()
    redis = get_redis()
    idem_key = f"vita:v1:my-book:{idempotency_key}:{principal.user_id}"
    existing = await redis.get(idem_key)
    if existing:
        stored = json.loads(existing)
        if stored["hash"] != payload_hash:
            raise IdempotencyConflictError("Idempotency-Key reused with different booking details.")
        return stored["response"]

    async with get_uow(org_id=organization_id) as session:
        user = (await session.execute(select(User).where(User.id == principal.user_id))).scalar_one_or_none()
        if user is None:
            raise HTTPException(status_code=401, detail="يجب تسجيل الدخول أولاً")
        patient = (
            await session.execute(
                select(Patient).where(
                    Patient.organization_id == organization_id,
                    Patient.phone_e164 == body.phone_e164,
                    Patient.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if patient is None:
            full = (getattr(user, "full_name", "") or "").strip().split()
            patient = Patient(
                organization_id=organization_id,
                mrn=f"MRN-{secrets.token_hex(4).upper()}",
                first_name=body.patient_first_name or (full[0] if full else "Patient"),
                last_name=body.patient_last_name or (" ".join(full[1:]) if len(full) > 1 else ""),
                date_of_birth=date(2000, 1, 1),
                phone_e164=body.phone_e164,
                email=str(body.email) if body.email else getattr(user, "email", None),
                preferred_language="ar",
            )
            session.add(patient)
            await session.flush()

        appt, replayed = await book_appointment(
            session,
            organization_id=organization_id,
            doctor_id=body.doctor_id,
            patient_id=patient.id,
            start_at=body.start_at,
            end_at=body.end_at,
            source=AppointmentSource.WEB,
            reason_for_visit=body.reason_for_visit,
            is_patient_actor=True,
            request_id=getattr(request.state, "request_id", None),
        )

    response = {
        "confirmation_code": appt.reference_code,
        "appointment_id": str(appt.id),
        "status": appt.status.value,
        "start_at": appt.start_at.isoformat(),
        "end_at": appt.end_at.isoformat(),
        "doctor_id": str(appt.doctor_id),
        "branch_id": str(appt.branch_id),
    }
    await redis.setex(idem_key, 86400, json.dumps({"hash": payload_hash, "response": response}))
    return response

# === حجز الضيف اتقفل - لو حد حاول يحجز من غير أكونت، يرجع 401 ===
@router.post("/public/book", status_code=401)
async def public_book_appointment_disabled():
    raise HTTPException(status_code=401, detail="يجب تسجيل الدخول بحساب مريض أولاً لإتمام الحجز")