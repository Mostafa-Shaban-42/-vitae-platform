import uuid
from datetime import UTC, date, datetime, time
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.invalidation import invalidate_doctor_all_slots
from app.core.config import get_settings
from app.core.deps import CurrentPrincipal, require_permissions
from app.core.errors import PermissionDeniedError, ResourceNotFoundError
from app.core.security import generate_opaque_token, hash_password
from app.db.enums import ActorType, AuditCategory, ScheduleExceptionKind
from app.db.models import AuditLog, Branch, BranchSpecialty, Doctor, DoctorSchedule, ScheduleException, Specialty, User
from app.db.session import get_db_session, get_uow
from app.outbox.publisher import publish_domain_event

router = APIRouter(prefix="/doctors", tags=["Doctors & Schedules"])

def _doctor_directory_rows(rows):
    return [
        {
            "id": str(doctor.id),
            "name": full_name,
            "specialty": specialty_name,
            "specialty_ar": specialty_name_ar,
            "professional_title": doctor.title,
            "specialty_id": str(doctor.specialty_id),
            "branch": branch_name,
            "branch_id": str(doctor.branch_id),
            "clinic_city": branch_city,
            "clinic_address": branch_address,
            "clinic_phone": branch_phone,
            "consultation_fee": str(doctor.consultation_fee),
            "education": doctor.education or [],
            "experience_years": doctor.experience_years,
            "gender": doctor.gender,
            "rating": float(doctor.rating) if doctor.rating is not None else None,
            "review_count": doctor.review_count,
            "insurance_companies": doctor.insurance_companies or [],
            "languages": doctor.languages or [],
            "bio": doctor.bio or "",
        }
        for doctor, full_name, branch_name, branch_city, branch_address, branch_phone, specialty_name, specialty_name_ar in rows
    ]

def _doctor_directory_query(organization_id: uuid.UUID):
    return (
        select(Doctor, User.full_name, Branch.name, Branch.city, Branch.address_line, Branch.phone, Specialty.name_en, Specialty.name_ar)
        .join(User, User.id == Doctor.user_id)
        .join(Branch, (Branch.id == Doctor.branch_id) & (Branch.organization_id == Doctor.organization_id))
        .join(Specialty, (Specialty.id == Doctor.specialty_id) & (Specialty.organization_id == Doctor.organization_id))
        .where(
            Doctor.organization_id == organization_id,
            Doctor.is_active.is_(True),
            Doctor.deleted_at.is_(None),
            Branch.is_active.is_(True),
            Branch.deleted_at.is_(None),
            Specialty.is_active.is_(True),
        )
    )

class CreateDoctorRequest(BaseModel):
    user_id: uuid.UUID
    branch_id: uuid.UUID
    specialty_id: uuid.UUID
    license_number: str
    title: str | None = "Dr."
    bio: str | None = None
    languages: list[str] = ["en", "ar"]
    consultation_fee: Decimal = Field(ge=0)
    follow_up_fee: Decimal = Field(ge=0)
    default_slot_minutes: int = Field(default=20, ge=5, le=240)

class CreateScheduleWindowRequest(BaseModel):
    day_of_week: int = Field(ge=0, le=6)
    start_time: time
    end_time: time
    slot_minutes: int = Field(default=20, ge=5, le=240)
    buffer_minutes: int = Field(default=0, ge=0, le=120)
    valid_from: date | None = None
    valid_to: date | None = None

class CreateScheduleExceptionRequest(BaseModel):
    kind: ScheduleExceptionKind
    starts_at: datetime
    ends_at: datetime
    reason: str | None = None

class DoctorScheduleSeed(BaseModel):
    day_of_week: int = Field(ge=0, le=6)
    start_time: time
    end_time: time
    slot_minutes: int = Field(default=20, ge=5, le=240)
    buffer_minutes: int = Field(default=0, ge=0, le=120)

class OnboardDoctorRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    branch_id: uuid.UUID
    specialty_id: uuid.UUID
    license_number: str = Field(min_length=3, max_length=64)
    title: str = "Dr."
    bio: str | None = None
    languages: list[str] = ["en", "ar"]
    consultation_fee: Decimal = Decimal("500.00")
    follow_up_fee: Decimal = Decimal("250.00")
    default_slot_minutes: int = Field(default=20, ge=5, le=240)
    schedules: list[DoctorScheduleSeed] = Field(min_length=1)

class UpdateDoctorRequest(BaseModel):
    model_config = {"extra": "forbid"}

    branch_id: uuid.UUID | None = None
    specialty_id: uuid.UUID | None = None
    title: str | None = None
    bio: str | None = None
    languages: list[str] | None = None
    consultation_fee: Decimal | None = Field(default=None, ge=0)
    follow_up_fee: Decimal | None = Field(default=None, ge=0)
    default_slot_minutes: int | None = Field(default=None, ge=5, le=240)
    accepts_new_patients: bool | None = None

@router.get("")
async def list_doctors(
    branch_id: uuid.UUID | None = None,
    specialty_id: uuid.UUID | None = None,
    principal: CurrentPrincipal = Depends(require_permissions("schedule:read")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context required.")
    stmt = _doctor_directory_query(principal.organization_id)
    if branch_id:
        stmt = stmt.where(Doctor.branch_id == branch_id)
    if specialty_id:
        stmt = stmt.where(Doctor.specialty_id == specialty_id)
    rows = (await session.execute(stmt)).all()
    return _doctor_directory_rows(rows)

@router.get("/public")
async def list_public_doctors(specialty_id: uuid.UUID | None = None):
    organization_id = get_settings().public_organization_id
    if organization_id is None:
        raise HTTPException(status_code=503, detail="Public clinic directory is not configured.")
    async with get_uow(org_id=organization_id) as session:
        stmt = _doctor_directory_query(organization_id)
        if specialty_id:
            stmt = stmt.where(Doctor.specialty_id == specialty_id)
        rows = (await session.execute(stmt)).all()
    return _doctor_directory_rows(rows)

@router.post("", status_code=status.HTTP_201_CREATED)
async def register_doctor(
    body: CreateDoctorRequest,
    principal: CurrentPrincipal = Depends(require_permissions("doctor:manage")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context required.")
    doc = Doctor(
        organization_id=principal.organization_id,
        user_id=body.user_id,
        branch_id=body.branch_id,
        specialty_id=body.specialty_id,
        license_number=body.license_number,
        title=body.title,
        bio=body.bio,
        languages=body.languages,
        consultation_fee=body.consultation_fee,
        follow_up_fee=body.follow_up_fee,
        default_slot_minutes=body.default_slot_minutes,
    )
    session.add(doc)
    await session.flush()
    return {"id": str(doc.id), "license_number": doc.license_number}

@router.post("/onboard", status_code=status.HTTP_201_CREATED)
async def onboard_doctor(
    body: OnboardDoctorRequest,
    principal: CurrentPrincipal = Depends(require_permissions("doctor:manage", "schedule:manage")),
    session: AsyncSession = Depends(get_db_session),
):
    organization_id = principal.organization_id
    if not organization_id:
        raise PermissionDeniedError("Organization context required.")
    branch = await session.scalar(
        select(Branch.id).where(
            Branch.organization_id == organization_id,
            Branch.id == body.branch_id,
            Branch.deleted_at.is_(None),
            Branch.is_active.is_(True),
        )
    )
    specialty = await session.scalar(
        select(Specialty.id).where(
            Specialty.organization_id == organization_id,
            Specialty.id == body.specialty_id,
            Specialty.is_active.is_(True),
        )
    )
    if branch is None or specialty is None:
        raise HTTPException(status_code=404, detail="Clinic location or specialty was not found.")
    if any(schedule.end_time <= schedule.start_time for schedule in body.schedules):
        raise HTTPException(status_code=422, detail="Schedule end time must be after its start time.")
    if len({schedule.day_of_week for schedule in body.schedules}) != len(body.schedules):
        raise HTTPException(status_code=422, detail="Provide at most one schedule window per weekday.")
    existing_user = await session.scalar(select(User.id).where(User.email == str(body.email).lower()))
    if existing_user is not None:
        raise HTTPException(status_code=409, detail="A user with this email already exists.")
    user = User(
        organization_id=organization_id,
        email=str(body.email).lower(),
        password_hash=hash_password(generate_opaque_token(48)),
        full_name=body.full_name,
        is_active=False,
    )
    session.add(user)
    await session.flush()
    await session.execute(
        pg_insert(BranchSpecialty)
        .values(organization_id=organization_id, branch_id=body.branch_id, specialty_id=body.specialty_id)
        .on_conflict_do_nothing()
    )
    doctor = Doctor(
        organization_id=organization_id,
        user_id=user.id,
        branch_id=body.branch_id,
        specialty_id=body.specialty_id,
        license_number=body.license_number,
        title=body.title,
        bio=body.bio,
        languages=body.languages,
        consultation_fee=body.consultation_fee,
        follow_up_fee=body.follow_up_fee,
        default_slot_minutes=body.default_slot_minutes,
    )
    session.add(doctor)
    await session.flush()
    session.add_all(
        [
            DoctorSchedule(
                organization_id=organization_id,
                doctor_id=doctor.id,
                day_of_week=schedule.day_of_week,
                start_time=schedule.start_time,
                end_time=schedule.end_time,
                slot_minutes=schedule.slot_minutes,
                buffer_minutes=schedule.buffer_minutes,
                valid_from=date.today(),
            )
            for schedule in body.schedules
        ]
    )
    session.add(
        AuditLog(
            organization_id=organization_id,
            category=AuditCategory.DATA_CHANGE,
            action="doctor.onboarded",
            actor_type=ActorType.USER,
            actor_user_id=principal.user_id,
            resource_type="doctor",
            resource_id=str(doctor.id),
            metadata_json={"branch_id": str(body.branch_id), "specialty_id": str(body.specialty_id)},
        )
    )
    return {
        "id": str(doctor.id),
        "user_id": str(user.id),
        "schedule_count": len(body.schedules),
        "login_enabled": False,
    }

@router.get("/public/{doctor_id}")
async def get_public_doctor_detail(doctor_id: uuid.UUID):
    organization_id = get_settings().public_organization_id
    if organization_id is None:
        raise HTTPException(status_code=503, detail="Public clinic directory is not configured.")
    async with get_uow(org_id=organization_id) as session:
        row = (await session.execute(_doctor_directory_query(organization_id).where(Doctor.id == doctor_id))).first()
    if row is None:
        raise ResourceNotFoundError("الدكتور ده مش موجود دلوقتي، تحب أرشحلك دكتور تاني في نفس التخصص؟")
    doctor, full_name, branch_name, branch_city, branch_address, branch_phone, specialty_name, specialty_name_ar = row
    return _doctor_directory_rows([row])[0] | {
        "consultation_fee": float(doctor.consultation_fee),
        "follow_up_fee": float(doctor.follow_up_fee),
        "default_slot_minutes": doctor.default_slot_minutes,
        "accepts_new_patients": doctor.accepts_new_patients,
    }

@router.get("/{doctor_id}")
async def get_doctor_detail(
    doctor_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(require_permissions("schedule:read")),
    session: AsyncSession = Depends(get_db_session),
):
    row = (await session.execute(_doctor_directory_query(principal.organization_id).where(Doctor.id == doctor_id))).first()
    if row is None:
        raise ResourceNotFoundError("Doctor not found.")
    return _doctor_directory_rows([row])[0]

@router.patch("/{doctor_id}")
async def update_doctor(
    doctor_id: uuid.UUID,
    body: UpdateDoctorRequest,
    principal: CurrentPrincipal = Depends(require_permissions("doctor:manage")),
    session: AsyncSession = Depends(get_db_session),
):
    doctor = (await session.execute(select(Doctor).where(Doctor.organization_id == principal.organization_id, Doctor.id == doctor_id, Doctor.deleted_at.is_(None)).with_for_update())).scalar_one_or_none()
    if doctor is None:
        raise ResourceNotFoundError("Doctor not found.")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(doctor, field, value)
    await session.flush()
    await invalidate_doctor_all_slots(principal.organization_id, doctor_id)
    return {"id": str(doctor.id), "updated": True}

@router.delete("/{doctor_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_doctor(
    doctor_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(require_permissions("doctor:manage")),
    session: AsyncSession = Depends(get_db_session),
):
    doctor = (await session.execute(select(Doctor).where(Doctor.organization_id == principal.organization_id, Doctor.id == doctor_id, Doctor.deleted_at.is_(None)).with_for_update())).scalar_one_or_none()
    if doctor is None:
        raise ResourceNotFoundError("Doctor not found.")
    doctor.deleted_at = datetime.now(UTC)
    doctor.is_active = False
    await session.flush()

@router.post("/{doctor_id}/schedules", status_code=status.HTTP_201_CREATED)
async def add_doctor_schedule(
    doctor_id: uuid.UUID,
    body: CreateScheduleWindowRequest,
    principal: CurrentPrincipal = Depends(require_permissions("schedule:manage")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context required.")
    sched = DoctorSchedule(
        organization_id=principal.organization_id,
        doctor_id=doctor_id,
        day_of_week=body.day_of_week,
        start_time=body.start_time,
        end_time=body.end_time,
        slot_minutes=body.slot_minutes,
        buffer_minutes=body.buffer_minutes,
        valid_from=body.valid_from or date.today(),
        valid_to=body.valid_to,
    )
    session.add(sched)
    await session.flush()
    await publish_domain_event(
        session,
        organization_id=principal.organization_id,
        aggregate_type="doctor",
        aggregate_id=doctor_id,
        event_type="schedule.updated",
        payload={"doctor_id": str(doctor_id)},
    )
    await invalidate_doctor_all_slots(principal.organization_id, doctor_id)
    return {"id": str(sched.id), "day_of_week": sched.day_of_week}

# ===== الإضافة الجديدة: GET عشان الفرونت يعرف يقرا مواعيد العمل اللي اتحفظت =====
@router.get("/{doctor_id}/schedules")
async def list_doctor_schedules(
    doctor_id: uuid.UUID,
    principal: CurrentPrincipal = Depends(require_permissions("schedule:read")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context required.")
    rows = (await session.execute(
        select(DoctorSchedule).where(
            DoctorSchedule.organization_id == principal.organization_id,
            DoctorSchedule.doctor_id == doctor_id,
            DoctorSchedule.is_active.is_(True),
        ).order_by(DoctorSchedule.day_of_week)
    )).scalars().all()
    return [
        {
            "id": str(r.id),
            "day_of_week": r.day_of_week,
            "start_time": r.start_time.isoformat() if hasattr(r.start_time, "isoformat") else str(r.start_time),
            "end_time": r.end_time.isoformat() if hasattr(r.end_time, "isoformat") else str(r.end_time),
            "slot_minutes": r.slot_minutes,
            "buffer_minutes": r.buffer_minutes,
        }
        for r in rows
    ]

@router.post("/{doctor_id}/exceptions", status_code=status.HTTP_201_CREATED)
async def add_schedule_exception(
    doctor_id: uuid.UUID,
    body: CreateScheduleExceptionRequest,
    principal: CurrentPrincipal = Depends(require_permissions("schedule:manage")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context required.")
    exc = ScheduleException(
        organization_id=principal.organization_id,
        doctor_id=doctor_id,
        kind=body.kind,
        starts_at=body.starts_at,
        ends_at=body.ends_at,
        reason=body.reason,
        created_by_user_id=principal.user_id,
    )
    session.add(exc)
    await session.flush()
    await invalidate_doctor_all_slots(principal.organization_id, doctor_id)
    return {"id": str(exc.id), "kind": exc.kind.value}