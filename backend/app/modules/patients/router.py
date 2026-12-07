from datetime import UTC, date, datetime
import secrets
import uuid

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, EmailStr
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import CurrentPrincipal, require_permissions
from app.core.errors import PermissionDeniedError
from app.core.security import encrypt_field, hmac_lookup_hash
from app.db.enums import ConsentStatus, ConsentType, Gender
from app.db.models import Patient, PatientConsent
from app.db.session import get_db_session

router = APIRouter(prefix="/patients", tags=["Patients & Consent"])


class CreatePatientRequest(BaseModel):
    first_name: str
    last_name: str
    date_of_birth: date
    gender: Gender = Gender.UNSPECIFIED
    phone_e164: str | None = None
    email: EmailStr | None = None
    national_id: str | None = None
    blood_type: str | None = None
    preferred_language: str = "ar"
    primary_branch_id: uuid.UUID | None = None


class GrantConsentRequest(BaseModel):
    consent_type: ConsentType
    policy_version: str = "2026.1"
    expires_at: datetime | None = None


@router.get("")
async def list_patients(
    principal: CurrentPrincipal = Depends(require_permissions("patient:read")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context required.")
    rows = (
        await session.execute(
            select(Patient)
            .where(Patient.organization_id == principal.organization_id, Patient.deleted_at.is_(None))
            .limit(100)
        )
    ).scalars().all()
    return [
        {
            "id": str(p.id),
            "mrn": p.mrn,
            "first_name": p.first_name,
            "last_name": p.last_name,
            "date_of_birth": p.date_of_birth.isoformat(),
            "gender": p.gender.value,
            "phone_e164": p.phone_e164,
        }
        for p in rows
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
async def register_patient(
    body: CreatePatientRequest,
    principal: CurrentPrincipal = Depends(require_permissions("patient:create")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context required.")

    mrn = f"MRN-{secrets.token_hex(4).upper()}"
    nat_enc = encrypt_field(body.national_id) if body.national_id else None
    nat_hash = hmac_lookup_hash(body.national_id) if body.national_id else None

    patient = Patient(
        organization_id=principal.organization_id,
        mrn=mrn,
        first_name=body.first_name,
        last_name=body.last_name,
        date_of_birth=body.date_of_birth,
        gender=body.gender,
        phone_e164=body.phone_e164,
        email=str(body.email) if body.email else None,
        national_id_encrypted=nat_enc,
        national_id_hash=nat_hash,
        blood_type=body.blood_type,
        preferred_language=body.preferred_language,
        primary_branch_id=body.primary_branch_id,
    )
    session.add(patient)
    await session.flush()
    return {"id": str(patient.id), "mrn": patient.mrn}


@router.post("/{patient_id}/consents", status_code=status.HTTP_201_CREATED)
async def record_patient_consent(
    patient_id: uuid.UUID,
    body: GrantConsentRequest,
    principal: CurrentPrincipal = Depends(require_permissions("consent:manage")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context required.")

    now = datetime.now(UTC)
    # Revoke any previously active grant for this consent_type before inserting new ledger row
    await session.execute(
        update(PatientConsent)
        .where(
            PatientConsent.organization_id == principal.organization_id,
            PatientConsent.patient_id == patient_id,
            PatientConsent.consent_type == body.consent_type,
            PatientConsent.status == ConsentStatus.GRANTED,
        )
        .values(status=ConsentStatus.REVOKED, revoked_at=now)
    )

    consent = PatientConsent(
        organization_id=principal.organization_id,
        patient_id=patient_id,
        consent_type=body.consent_type,
        status=ConsentStatus.GRANTED,
        policy_version=body.policy_version,
        granted_at=now,
        expires_at=body.expires_at,
        captured_by_user_id=principal.user_id,
        evidence={"ip": principal.ip_address, "user_agent": principal.user_agent},
    )
    session.add(consent)
    await session.flush()
    return {"id": str(consent.id), "consent_type": consent.consent_type.value, "status": consent.status.value}