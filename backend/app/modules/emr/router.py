# backend/app/modules/emr/router.py
"""Clinical Encounter & Medical Record endpoints enforcing PHI access logging."""
from datetime import UTC, datetime
import uuid

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import CurrentPrincipal, require_permissions
from app.core.errors import ConflictError, PermissionDeniedError, ResourceNotFoundError
from app.db.enums import AccessPurpose, AccessType, VisitStatus
from app.db.models import Allergy, ChronicCondition, Doctor, PatientMedication, Visit
from app.db.session import get_db_session
from app.modules.audit.writer import log_medical_record_access

router = APIRouter(prefix="/emr", tags=["Electronic Medical Record"])


class SignVisitRequest(BaseModel):
    chief_complaint: str
    history_of_present_illness: str | None = None
    examination: str | None = None
    assessment: str
    plan: str


@router.get("/patients/{patient_id}/summary")
async def get_patient_emr_summary(
    patient_id: uuid.UUID,
    break_glass_justification: str = Header(alias="X-Break-Glass-Reason", min_length=3, max_length=500),
    principal: CurrentPrincipal = Depends(require_permissions("emr:read")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context required.")

    is_break_glass = bool(break_glass_justification)
    if is_break_glass and not principal.has_permission("emr:break_glass"):
        raise PermissionDeniedError("Missing emr:break_glass permission.")

    await log_medical_record_access(
        session,
        principal=principal,
        organization_id=principal.organization_id,
        patient_id=patient_id,
        access_type=AccessType.VIEW,
        purpose=AccessPurpose.EMERGENCY_BREAK_GLASS if is_break_glass else AccessPurpose.TREATMENT,
        resource_type="patient_emr_summary",
        resource_id=patient_id,
        break_glass=is_break_glass,
        justification=break_glass_justification,
    )

    allergies = (
        await session.execute(
            select(Allergy).where(
                Allergy.organization_id == principal.organization_id,
                Allergy.patient_id == patient_id,
                Allergy.is_active.is_(True),
                Allergy.deleted_at.is_(None),
            )
        )
    ).scalars().all()

    conditions = (
        await session.execute(
            select(ChronicCondition).where(
                ChronicCondition.organization_id == principal.organization_id,
                ChronicCondition.patient_id == patient_id,
                ChronicCondition.deleted_at.is_(None),
            )
        )
    ).scalars().all()

    medications = (
        await session.execute(
            select(PatientMedication).where(
                PatientMedication.organization_id == principal.organization_id,
                PatientMedication.patient_id == patient_id,
                PatientMedication.deleted_at.is_(None),
            )
        )
    ).scalars().all()

    return {
        "patient_id": str(patient_id),
        "allergies": [{"id": str(a.id), "substance": a.substance, "severity": a.severity.value} for a in allergies],
        "conditions": [{"id": str(c.id), "name": c.name, "status": c.status.value} for c in conditions],
        "medications": [{"id": str(m.id), "name": m.name, "dose": m.dose, "status": m.status.value} for m in medications],
    }


@router.post("/visits/{visit_id}/sign")
async def sign_visit_note(
    visit_id: uuid.UUID,
    body: SignVisitRequest,
    principal: CurrentPrincipal = Depends(require_permissions("emr:sign")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context required.")

    doctor = (
        await session.execute(
            select(Doctor).where(
                Doctor.organization_id == principal.organization_id,
                Doctor.user_id == principal.user_id,
            )
        )
    ).scalar_one_or_none()
    if doctor is None:
        raise PermissionDeniedError("Only licensed doctors can sign clinical visits.")

    visit = (
        await session.execute(
            select(Visit)
            .where(Visit.organization_id == principal.organization_id, Visit.id == visit_id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if visit is None:
        raise ResourceNotFoundError("Visit not found.")
    if visit.status != VisitStatus.OPEN:
        raise ConflictError("Only OPEN visits can be signed.")

    visit.chief_complaint = body.chief_complaint
    visit.history_of_present_illness = body.history_of_present_illness
    visit.examination = body.examination
    visit.assessment = body.assessment
    visit.plan = body.plan
    visit.status = VisitStatus.SIGNED
    visit.signed_by_doctor_id = doctor.id
    visit.signed_at = datetime.now(UTC)

    return {"id": str(visit.id), "status": visit.status.value, "signed_at": visit.signed_at.isoformat()}