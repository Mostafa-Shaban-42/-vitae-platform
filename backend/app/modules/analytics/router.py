from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.core.deps import CurrentPrincipal, require_permissions
from app.db.enums import AppointmentStatus
from app.db.models import Appointment, Branch, Doctor, Invoice, Patient, WaitlistEntry
from app.db.session import get_db_session

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/overview")
async def analytics_overview(
    principal: CurrentPrincipal = Depends(require_permissions("schedule:read")),
    session=Depends(get_db_session),
):
    org = principal.organization_id
    now = datetime.now(UTC)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    appointments_today = await session.scalar(select(func.count()).select_from(Appointment).where(Appointment.organization_id == org, Appointment.start_at >= today_start))
    doctors_total = await session.scalar(select(func.count()).select_from(Doctor).where(Doctor.organization_id == org, Doctor.deleted_at.is_(None)))
    patients_total = await session.scalar(select(func.count()).select_from(Patient).where(Patient.organization_id == org, Patient.deleted_at.is_(None)))
    branches_total = await session.scalar(select(func.count()).select_from(Branch).where(Branch.organization_id == org, Branch.deleted_at.is_(None)))
    revenue_today = await session.scalar(select(func.coalesce(func.sum(Invoice.amount_paid), 0)).where(Invoice.organization_id == org, Invoice.created_at >= today_start)) or 0

    total = await session.scalar(select(func.count()).select_from(Appointment).where(Appointment.organization_id == org, Appointment.start_at >= today_start - timedelta(days=30))) or 0
    no_shows = await session.scalar(select(func.count()).select_from(Appointment).where(Appointment.organization_id == org, Appointment.status == AppointmentStatus.NO_SHOW, Appointment.start_at >= today_start - timedelta(days=30))) or 0
    waitlist_count = await session.scalar(select(func.count()).select_from(WaitlistEntry).where(WaitlistEntry.organization_id == org, WaitlistEntry.status == "ACTIVE")) or 0

    active = await session.scalar(select(func.count()).select_from(Appointment).where(Appointment.organization_id == org, Appointment.status.in_([AppointmentStatus.CONFIRMED, AppointmentStatus.CHECKED_IN, AppointmentStatus.IN_CONSULTATION]), Appointment.start_at >= today_start)) or 0

    return {
        "appointments_today": appointments_today or 0,
        "doctors_total": doctors_total or 0,
        "patients_total": patients_total or 0,
        "branches_total": branches_total or 0,
        "revenue_today": float(revenue_today),
        "no_show_rate": round((no_shows / total) * 100, 2) if total else 0,
        "occupancy_rate": round((active / max(appointments_today or 1, 1)) * 100, 2),
        "waitlist_count": waitlist_count or 0,
    }


@router.get("/doctors")
async def analytics_doctors(principal: CurrentPrincipal = Depends(require_permissions("schedule:read")), session=Depends(get_db_session)):
    org = principal.organization_id
    rows = (await session.execute(
        select(Doctor.id, Doctor.consultation_fee, func.count(Appointment.id).label("appointments"))
        .outerjoin(Appointment, Appointment.doctor_id == Doctor.id)
        .where(Doctor.organization_id == org, Doctor.deleted_at.is_(None))
        .group_by(Doctor.id)
        .order_by(func.count(Appointment.id).desc())
    )).all()
    return {"data": [{"doctor_id": str(r.id), "appointments": r.appointments, "fee": float(r.consultation_fee)} for r in rows], "total": len(rows), "limit": len(rows), "offset": 0}


@router.get("/branches")
async def analytics_branches(principal: CurrentPrincipal = Depends(require_permissions("schedule:read")), session=Depends(get_db_session)):
    org = principal.organization_id
    rows = (await session.execute(
        select(Branch.id, Branch.name, func.count(Appointment.id).label("appointments"))
        .outerjoin(Appointment, Appointment.branch_id == Branch.id)
        .where(Branch.organization_id == org, Branch.deleted_at.is_(None))
        .group_by(Branch.id)
        .order_by(func.count(Appointment.id).desc())
    )).all()
    return {"data": [{"branch_id": str(r.id), "name": r.name, "appointments": r.appointments} for r in rows], "total": len(rows), "limit": len(rows), "offset": 0}


@router.get("/appointments/trend")
async def appointments_trend(days: int = Query(default=30, ge=1, le=365), principal: CurrentPrincipal = Depends(require_permissions("schedule:read")), session=Depends(get_db_session)):
    org = principal.organization_id
    start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=days - 1)
    rows = (await session.execute(
        select(func.date(Appointment.start_at).label("day"), func.count(Appointment.id).label("count"))
        .where(Appointment.organization_id == org, Appointment.start_at >= start)
        .group_by(func.date(Appointment.start_at))
        .order_by(func.date(Appointment.start_at))
    )).all()
    return {"data": [{"date": str(r.day), "count": r.count} for r in rows], "total": len(rows), "limit": len(rows), "offset": 0}
