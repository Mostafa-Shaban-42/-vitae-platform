# backend/app/outbox/handlers/email.py
"""Real email delivery via Resend API with .ics attachment support and Notification ledger tracking."""
import base64
from datetime import UTC, datetime
from typing import Any
import uuid

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import structlog

from app.cache.circuit_breaker import DistributedCircuitBreaker
from app.core.config import get_settings
from app.db.enums import NotificationChannel, NotificationStatus
from app.db.models import Appointment, Branch, Doctor, Notification, Patient, User
from app.modules.appointments.ics import build_appointment_ics

log = structlog.get_logger(__name__)
_email_breaker = DistributedCircuitBreaker("resend_email", failure_threshold=5, recovery_timeout_seconds=60)


def _mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    if len(local) <= 2:
        return f"*@{domain}"
    return f"{local[:2]}***@{domain}"


async def handle_appointment_email(session: AsyncSession, event_id: uuid.UUID, payload: dict[str, Any]) -> None:
    settings = get_settings()
    appointment_id = uuid.UUID(payload["appointment_id"])
    template = payload.get("template", "appointment_confirmed")

    appt = (await session.execute(select(Appointment).where(Appointment.id == appointment_id))).scalar_one_or_none()
    if appt is None:
        return

    patient = (await session.execute(select(Patient).where(Patient.id == appt.patient_id))).scalar_one()
    doctor = (await session.execute(select(Doctor).where(Doctor.id == appt.doctor_id))).scalar_one()
    doc_user = (await session.execute(select(User).where(User.id == doctor.user_id))).scalar_one()
    branch = (await session.execute(select(Branch).where(Branch.id == appt.branch_id))).scalar_one()

    if not patient.email:
        return

    notif = Notification(
        organization_id=appt.organization_id,
        patient_id=patient.id,
        outbox_event_id=event_id,
        channel=NotificationChannel.EMAIL,
        template=template,
        recipient_masked=_mask_email(patient.email),
        subject=f"VITAE Medical Center — Appointment {appt.reference_code} ({appt.status.value})",
        status=NotificationStatus.PENDING,
        payload={"appointment_id": str(appt.id), "reference_code": appt.reference_code},
    )
    session.add(notif)
    await session.flush()

    api_key = settings.resend_api_key.get_secret_value() if settings.resend_api_key else None
    if not api_key:
        notif.status = NotificationStatus.SUPPRESSED
        notif.last_error = "VITAE_RESEND_API_KEY not configured"
        return

    await _email_breaker.before_call()

    ics_bytes = build_appointment_ics(
        appointment_id=appt.id,
        reference_code=appt.reference_code,
        start_at=appt.start_at,
        end_at=appt.end_at,
        doctor_name=doc_user.full_name,
        branch_name=branch.name,
        branch_address=branch.address_line or "",
        patient_email=patient.email,
        cancelled=(appt.status.value in {"CANCELLED", "REJECTED"}),
    )

    body_payload: dict[str, Any] = {
        "from": "VITAE Care <appointments@vitae-health.example>",
        "to": [patient.email],
        "subject": notif.subject,
        "html": (
            f"<div style='font-family:sans-serif;color:#1C2420'>"
            f"<h2>VITAE Medical Center — {branch.name}</h2>"
            f"<p>Dear {patient.first_name},</p>"
            f"<p>Your appointment (<strong>{appt.reference_code}</strong>) with "
            f"<strong>Dr. {doc_user.full_name}</strong> is currently <strong>{appt.status.value}</strong>.</p>"
            f"<p><strong>Date & Time (UTC):</strong> {appt.start_at.strftime('%Y-%m-%d %H:%M')} UTC</p>"
            f"</div>"
        ),
        "attachments": [
            {
                "filename": f"vitae-{appt.reference_code}.ics",
                "content": base64.b64encode(ics_bytes).decode("ascii"),
            }
        ],
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {api_key}"},
                json=body_payload,
            )
            resp.raise_for_status()
            data = resp.json()
            await _email_breaker.record_success()
            notif.status = NotificationStatus.SENT
            notif.provider_message_id = data.get("id")
            notif.sent_at = datetime.now(UTC)
            notif.attempts += 1
    except Exception as exc:
        await _email_breaker.record_failure()
        notif.status = NotificationStatus.FAILED
        notif.attempts += 1
        notif.last_error = str(exc)[:500]
        raise