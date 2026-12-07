# backend/app/ai/consent.py
"""Enforces active patient consent before AI processing or OCR."""
from datetime import UTC, datetime
import uuid

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConsentRequiredError
from app.db.enums import ConsentStatus, ConsentType
from app.db.models import PatientConsent


async def verify_patient_consent(
    session: AsyncSession,
    *,
    organization_id: uuid.UUID,
    patient_id: uuid.UUID,
    consent_type: ConsentType = ConsentType.AI_PROCESSING,
) -> PatientConsent:
    now = datetime.now(UTC)
    stmt = (
        select(PatientConsent)
        .where(
            PatientConsent.organization_id == organization_id,
            PatientConsent.patient_id == patient_id,
            PatientConsent.consent_type == consent_type,
            PatientConsent.status == ConsentStatus.GRANTED,
            PatientConsent.revoked_at.is_(None),
            or_(PatientConsent.expires_at.is_(None), PatientConsent.expires_at > now),
        )
        .order_by(PatientConsent.granted_at.desc())
        .limit(1)
    )
    consent = (await session.execute(stmt)).scalar_one_or_none()
    if consent is None:
        raise ConsentRequiredError(
            f"Active patient consent ({consent_type.value}) is required before AI processing."
        )
    return consent