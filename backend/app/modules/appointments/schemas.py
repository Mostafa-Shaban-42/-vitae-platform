from datetime import date, datetime, time
from uuid import UUID
import re

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.db.enums import (
    AppointmentSource,
    AppointmentStatus,
    VisitType,
    WaitlistStatus,
)

class BookAppointmentRequest(BaseModel):
    doctor_id: UUID
    patient_id: UUID
    start_at: datetime
    end_at: datetime
    visit_type: VisitType = VisitType.IN_PERSON
    source: AppointmentSource = AppointmentSource.WEB
    initial_status: AppointmentStatus = AppointmentStatus.PENDING_CONFIRMATION
    reason_for_visit: str | None = None

class TransitionAppointmentRequest(BaseModel):
    target_status: AppointmentStatus
    reason: str | None = None

class AppointmentSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    branch_id: UUID
    doctor_id: UUID
    patient_id: UUID
    start_at: datetime
    end_at: datetime
    status: AppointmentStatus
    visit_type: VisitType
    source: AppointmentSource
    reason_for_visit: str | None = None
    created_at: datetime
    # === Doctolib-style: أسماء مش IDs بس ===
    # كلهم Optional عشان متوافق مع الباك القديم، ومفيش كسر لو service.py رجعت Appointment خام
    doctor_name: str | None = None
    patient_name: str | None = None
    patient_phone: str | None = None
    patient_email: str | None = None
    patient_mrn: str | None = None
    confirmation_code: str | None = None

class JoinWaitlistRequest(BaseModel):
    doctor_id: UUID
    patient_id: UUID
    preferred_date: date
    preferred_time_from: time | None = None
    preferred_time_to: time | None = None

class WaitlistEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    branch_id: UUID
    doctor_id: UUID | None = None
    patient_id: UUID
    specialty_id: UUID
    earliest_date: date
    latest_date: date
    status: WaitlistStatus
    preferred_days: list[int]
    preferred_start_time: time | None = None
    preferred_end_time: time | None = None
    priority: int
    offer_count: int
    expires_at: datetime | None = None
    fulfilled_appointment_id: UUID | None = None
    created_at: datetime

class PublicBookAppointmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    doctor_id: UUID
    start_at: datetime
    end_at: datetime
    patient_first_name: str = Field(min_length=2, max_length=100)
    patient_last_name: str | None = Field(default=None, min_length=2, max_length=100)
    phone_e164: str
    email: EmailStr | None = None
    reason_for_visit: str = Field(min_length=3, max_length=500)

    @field_validator("phone_e164")
    @classmethod
    def validate_e164(cls, value: str) -> str:
        normalized = re.sub(r"[\s\-()]", "", value)
        if not re.fullmatch(r"\+[1-9]\d{7,14}", normalized):
            raise ValueError("الرقم المفروض يكون بصيغة دولية يبدأ بـ +، مثل +201001234567")
        return normalized