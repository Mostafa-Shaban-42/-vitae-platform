"""Pydantic v2 request/response contracts for VITAE.

Rules enforced here (before any DB work): tz-aware datetimes, strict enums, no unknown fields on writes,
strict appointment state transitions with per-target required fields, AI outputs locked to a closed schema
(`extra="forbid"`) so a model cannot smuggle a diagnosis into a patient-facing answer, and forecasts that
must carry explicit uncertainty bounds.
"""
import re
import uuid
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Annotated, Any, Generic, Literal, Self, TypeVar

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    computed_field,
    field_validator,
    model_validator,
)

from app.db.enums import (
    AccessPurpose,
    AICallStatus,
    AIInsightKind,
    AIReviewStatus,
    AllergyCategory,
    AppointmentSource,
    AppointmentStatus,
    AuditCategory,
    ConditionStatus,
    ConsentStatus,
    ConsentType,
    DiagnosisType,
    DocumentType,
    Gender,
    InvoiceStatus,
    LabFlag,
    LabSource,
    MedicationStatus,
    OcrStatus,
    PaymentMethod,
    PaymentStatus,
    PrescriptionStatus,
    RefundStatus,
    ScheduleExceptionKind,
    Severity,
    TimelineEventType,
    VerificationStatus,
    VisitStatus,
    VisitType,
    WaitlistOfferStatus,
    WaitlistStatus,
)
from app.modules.appointments import state_machine as sm

# ───────────────────────── primitives ─────────────────────────


def _require_tz(v: datetime) -> datetime:
    if v.tzinfo is None or v.utcoffset() is None:
        raise ValueError("datetime must be timezone-aware (ISO-8601 with offset)")
    return v.astimezone(timezone.utc)


AwareDatetime = Annotated[datetime, AfterValidator(_require_tz)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=10_000)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", min_length=2, max_length=80)]
Code = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9_\-]+$", min_length=2, max_length=48)]
CurrencyCode = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
Money = Annotated[Decimal, Field(max_digits=12, decimal_places=2, ge=0)]
PositiveMoney = Annotated[Decimal, Field(max_digits=12, decimal_places=2, gt=0)]
Locale = Annotated[str, StringConstraints(pattern=r"^[a-z]{2}(-[A-Z]{2})?$")]
IdempotencyKeyStr = Annotated[str, StringConstraints(min_length=16, max_length=128, pattern=r"^[A-Za-z0-9_\-:.]+$")]
Sha256Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
ICD10 = Annotated[str, StringConstraints(pattern=r"^[A-TV-Z][0-9][0-9AB](\.[0-9A-TV-Z]{1,4})?$", max_length=12)]
DayOfWeek = Annotated[int, Field(ge=0, le=6, description="0=Monday … 6=Sunday")]


def _e164(v: str) -> str:
    v = re.sub(r"[\s\-()]", "", v)
    if not re.fullmatch(r"\+[1-9]\d{7,14}", v):
        raise ValueError("phone must be E.164, e.g. +201001234567")
    return v


PhoneE164 = Annotated[str, AfterValidator(_e164)]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=False, populate_by_name=True)


class WriteModel(BaseModel):
    """Base for all request bodies: unknown fields are rejected, strings are stripped."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, use_enum_values=False)


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    data: list[T]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=200)
    offset: int = Field(ge=0)


class PageParams(WriteModel):
    limit: int = Field(50, ge=1, le=200)
    offset: int = Field(0, ge=0)


class ErrorResponse(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None = None
    request_id: str | None = None


# ───────────────────────── tenancy ─────────────────────────


class OrganizationCreate(WriteModel):
    name: Annotated[str, StringConstraints(min_length=2, max_length=200)]
    legal_name: str | None = Field(None, max_length=250)
    slug: Slug
    country_code: Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")] = "EG"
    default_timezone: str = "Africa/Cairo"
    default_locale: Locale = "en"
    currency: CurrencyCode = "EGP"

    @field_validator("default_timezone")
    @classmethod
    def _tz_known(cls, v: str) -> str:
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        try:
            ZoneInfo(v)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"unknown IANA timezone: {v}") from exc
        return v


class OrganizationRead(ORMModel):
    id: uuid.UUID
    name: str
    slug: str
    country_code: str
    default_timezone: str
    default_locale: str
    currency: str
    ai_enabled: bool
    is_active: bool
    created_at: datetime


class BranchCreate(WriteModel):
    code: Code
    name: Annotated[str, StringConstraints(min_length=2, max_length=200)]
    address_line: str | None = Field(None, max_length=300)
    city: str | None = Field(None, max_length=100)
    phone: PhoneE164 | None = None
    email: EmailStr | None = None
    timezone: str = "Africa/Cairo"


class BranchRead(ORMModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    code: str
    name: str
    city: str | None
    timezone: str
    is_active: bool


class SpecialtyCreate(WriteModel):
    code: Code
    name_en: Annotated[str, StringConstraints(min_length=2, max_length=150)]
    name_ar: str | None = Field(None, max_length=150)
    description: str | None = Field(None, max_length=2000)


class SpecialtyRead(ORMModel):
    id: uuid.UUID
    code: str
    name_en: str
    name_ar: str | None
    is_active: bool


class DoctorCreate(WriteModel):
    user_id: uuid.UUID
    branch_id: uuid.UUID
    specialty_id: uuid.UUID
    license_number: Annotated[str, StringConstraints(min_length=3, max_length=64)]
    title: str | None = Field(None, max_length=40)
    bio: str | None = Field(None, max_length=4000)
    languages: list[Locale] = Field(default_factory=lambda: ["en"], max_length=10)
    consultation_fee: Money = Decimal("0")
    follow_up_fee: Money = Decimal("0")
    default_slot_minutes: int = Field(20, ge=5, le=240)
    max_daily_appointments: int | None = Field(None, ge=1, le=200)
    accepts_new_patients: bool = True


class DoctorRead(ORMModel):
    id: uuid.UUID
    user_id: uuid.UUID
    branch_id: uuid.UUID
    specialty_id: uuid.UUID
    title: str | None
    bio: str | None
    languages: list[str]
    consultation_fee: Decimal
    follow_up_fee: Decimal
    default_slot_minutes: int
    accepts_new_patients: bool
    is_active: bool


# ───────────────────────── identity ─────────────────────────

_PASSWORD_RE = re.compile(r"^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).{12,128}$")


class UserCreate(WriteModel):
    email: EmailStr
    password: str
    full_name: Annotated[str, StringConstraints(min_length=2, max_length=200)]
    phone: PhoneE164 | None = None
    locale: Locale = "en"
    role: str
    branch_id: uuid.UUID | None = None

    @field_validator("password")
    @classmethod
    def _strong(cls, v: str) -> str:
        if not _PASSWORD_RE.match(v):
            raise ValueError("password must be 12–128 chars with upper-case, lower-case and a digit")
        return v


class UserRead(ORMModel):
    id: uuid.UUID
    organization_id: uuid.UUID | None
    email: EmailStr
    full_name: str
    phone: str | None
    locale: str
    is_active: bool
    mfa_enabled: bool
    last_login_at: datetime | None


class LoginRequest(WriteModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    mfa_code: Annotated[str, StringConstraints(pattern=r"^\d{6}$")] | None = None


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class RefreshRequest(WriteModel):
    refresh_token: str = Field(min_length=20, max_length=512)


class RoleRead(ORMModel):
    id: uuid.UUID
    name: str
    description: str | None
    is_system: bool
    permissions: list[str] = Field(default_factory=list)


class RoleGrant(WriteModel):
    user_id: uuid.UUID
    role_id: uuid.UUID
    branch_id: uuid.UUID | None = None
    expires_at: AwareDatetime | None = None


# ───────────────────────── patients & consent ─────────────────────────


class PatientBase(WriteModel):
    first_name: Name
    last_name: Name
    date_of_birth: date
    gender: Gender = Gender.UNSPECIFIED
    phone_e164: PhoneE164 | None = None
    email: EmailStr | None = None
    blood_type: Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"] | None = None
    preferred_language: Locale = "en"
    address: dict[str, str] = Field(default_factory=dict)
    emergency_contact: dict[str, str] = Field(default_factory=dict)
    primary_branch_id: uuid.UUID | None = None

    @field_validator("date_of_birth")
    @classmethod
    def _dob(cls, v: date) -> date:
        if v > date.today():
            raise ValueError("date_of_birth cannot be in the future")
        if v.year < 1900:
            raise ValueError("date_of_birth is implausible")
        return v


class PatientCreate(PatientBase):
    national_id: Annotated[str, StringConstraints(pattern=r"^\d{14}$")] | None = Field(
        None, description="Egyptian 14-digit national ID; encrypted at rest, HMAC-indexed for lookup"
    )
    initial_consents: list[ConsentType] = Field(default_factory=list)

    @model_validator(mode="after")
    def _contactable(self) -> Self:
        if not (self.phone_e164 or self.email):
            raise ValueError("a phone number or email is required")
        return self


class PatientUpdate(WriteModel):
    first_name: Name | None = None
    last_name: Name | None = None
    phone_e164: PhoneE164 | None = None
    email: EmailStr | None = None
    blood_type: Literal["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"] | None = None
    preferred_language: Locale | None = None
    address: dict[str, str] | None = None
    emergency_contact: dict[str, str] | None = None
    primary_branch_id: uuid.UUID | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _non_empty(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("no fields to update")
        return self


class PatientRead(ORMModel):
    id: uuid.UUID
    mrn: str
    first_name: str
    last_name: str
    date_of_birth: date
    gender: Gender
    phone_e164: str | None
    email: str | None
    blood_type: str | None
    preferred_language: str
    primary_branch_id: uuid.UUID | None
    is_active: bool
    created_at: datetime


class ConsentGrant(WriteModel):
    consent_type: ConsentType
    policy_version: Annotated[str, StringConstraints(min_length=1, max_length=32)]
    expires_at: AwareDatetime | None = None
    evidence: dict[str, str] = Field(default_factory=dict)


class ConsentRevoke(WriteModel):
    consent_type: ConsentType
    reason: Reason | None = None


class ConsentRead(ORMModel):
    id: uuid.UUID
    patient_id: uuid.UUID
    consent_type: ConsentType
    status: ConsentStatus
    policy_version: str
    granted_at: datetime
    revoked_at: datetime | None
    expires_at: datetime | None


# ───────────────────────── scheduling ─────────────────────────


class ScheduleRuleCreate(WriteModel):
    doctor_id: uuid.UUID
    day_of_week: DayOfWeek
    start_time: time
    end_time: time
    slot_minutes: int = Field(ge=5, le=240)
    buffer_minutes: int = Field(0, ge=0, le=120)
    valid_from: date | None = None
    valid_to: date | None = None

    @model_validator(mode="after")
    def _coherent(self) -> Self:
        if self.start_time.tzinfo or self.end_time.tzinfo:
            raise ValueError("schedule times are branch-local and must not carry a timezone")
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        window = (self.end_time.hour * 60 + self.end_time.minute) - (self.start_time.hour * 60 + self.start_time.minute)
        if window < self.slot_minutes + self.buffer_minutes:
            raise ValueError("window is shorter than one slot plus buffer")
        if self.valid_from and self.valid_to and self.valid_to < self.valid_from:
            raise ValueError("valid_to must be on or after valid_from")
        return self


class ScheduleRuleRead(ORMModel):
    id: uuid.UUID
    doctor_id: uuid.UUID
    day_of_week: int
    start_time: time
    end_time: time
    slot_minutes: int
    buffer_minutes: int
    valid_from: date
    valid_to: date | None
    is_active: bool


class ScheduleExceptionCreate(WriteModel):
    doctor_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    kind: ScheduleExceptionKind
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    reason: str | None = Field(None, max_length=250)

    @model_validator(mode="after")
    def _valid(self) -> Self:
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        if not (self.doctor_id or self.branch_id):
            raise ValueError("either doctor_id or branch_id is required")
        return self


class SlotQuery(WriteModel):
    branch_id: uuid.UUID
    specialty_id: uuid.UUID | None = None
    doctor_id: uuid.UUID | None = None
    from_date: date
    to_date: date

    @model_validator(mode="after")
    def _range(self) -> Self:
        if self.to_date < self.from_date:
            raise ValueError("to_date must be on or after from_date")
        if (self.to_date - self.from_date).days > 31:
            raise ValueError("slot window cannot exceed 31 days")
        return self


class SlotRead(BaseModel):
    doctor_id: uuid.UUID
    start_at: datetime
    end_at: datetime


# ───────────────────────── appointments ─────────────────────────


class AppointmentCreate(WriteModel):
    """Create a booking. `idempotency_key` is also accepted as the `Idempotency-Key` header by the router."""

    patient_id: uuid.UUID
    doctor_id: uuid.UUID
    branch_id: uuid.UUID
    start_at: AwareDatetime
    duration_minutes: int | None = Field(None, ge=5, le=240, description="defaults to the doctor's slot length")
    visit_type: VisitType = VisitType.IN_PERSON
    source: AppointmentSource = AppointmentSource.WEB
    initial_status: AppointmentStatus = AppointmentStatus.PENDING_CONFIRMATION
    reason_for_visit: LongText | None = Field(None, max_length=2000)
    idempotency_key: IdempotencyKeyStr | None = None
    allow_backdated: bool = False

    @model_validator(mode="after")
    def _valid(self) -> Self:
        if self.initial_status not in sm.INITIAL_STAFF:
            allowed = ", ".join(sorted(s.value for s in sm.INITIAL_STAFF))
            raise ValueError(f"initial_status must be one of: {allowed}")
        if not self.allow_backdated and self.start_at < datetime.now(timezone.utc) - timedelta(minutes=1):
            raise ValueError("start_at is in the past")
        if self.start_at.minute % 5 or self.start_at.second or self.start_at.microsecond:
            raise ValueError("start_at must be aligned to a 5-minute boundary")
        return self


class AppointmentTransition(WriteModel):
    """Strictly validated status change. `expected_status` + `version` make the request safe under concurrency."""

    expected_status: AppointmentStatus
    target_status: AppointmentStatus
    version: int = Field(ge=1, description="optimistic-lock token from the last read")
    reason: Reason | None = None
    new_start_at: AwareDatetime | None = None  # RESCHEDULED
    new_doctor_id: uuid.UUID | None = None  # RESCHEDULED
    idempotency_key: IdempotencyKeyStr | None = None

    @model_validator(mode="after")
    def _enforce_state_machine(self) -> Self:
        if self.target_status in sm.SYSTEM_ONLY_TARGETS:
            raise ValueError(f"{self.target_status.value} can only be set by the system")
        sm.assert_transition(self.expected_status, self.target_status)  # raises InvalidTransition (ValueError)
        if self.target_status in sm.REASON_REQUIRED and not self.reason:
            raise ValueError(f"reason is required when moving to {self.target_status.value}")
        if self.target_status == AppointmentStatus.RESCHEDULED:
            if not self.new_start_at:
                raise ValueError("new_start_at is required when rescheduling")
            if self.new_start_at < datetime.now(timezone.utc):
                raise ValueError("new_start_at is in the past")
        elif self.new_start_at or self.new_doctor_id:
            raise ValueError("new_start_at/new_doctor_id are only valid when rescheduling")
        return self


class AppointmentRead(ORMModel):
    id: uuid.UUID
    reference_code: str
    organization_id: uuid.UUID
    branch_id: uuid.UUID
    doctor_id: uuid.UUID
    patient_id: uuid.UUID
    specialty_id: uuid.UUID
    status: AppointmentStatus
    source: AppointmentSource
    visit_type: VisitType
    start_at: datetime
    end_at: datetime
    reason_for_visit: str | None
    fee_amount: Decimal
    hold_expires_at: datetime | None
    status_reason: str | None
    rescheduled_from_id: uuid.UUID | None
    rescheduled_to_id: uuid.UUID | None
    version: int
    created_at: datetime
    updated_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def allowed_next_statuses(self) -> list[AppointmentStatus]:
        return [s for s in sm.allowed_next(self.status) if s not in sm.SYSTEM_ONLY_TARGETS]


class AppointmentStatusHistoryRead(ORMModel):
    id: uuid.UUID
    from_status: AppointmentStatus | None
    to_status: AppointmentStatus
    actor_user_id: uuid.UUID | None
    reason: str | None
    created_at: datetime


class AppointmentFilter(WriteModel):
    branch_id: uuid.UUID | None = None
    doctor_id: uuid.UUID | None = None
    patient_id: uuid.UUID | None = None
    statuses: list[AppointmentStatus] | None = None
    from_at: AwareDatetime | None = None
    to_at: AwareDatetime | None = None


# ───────────────────────── waitlist ─────────────────────────


class WaitlistJoin(WriteModel):
    patient_id: uuid.UUID
    branch_id: uuid.UUID
    specialty_id: uuid.UUID
    doctor_id: uuid.UUID | None = None
    earliest_date: date
    latest_date: date
    preferred_days: list[DayOfWeek] = Field(default_factory=list, max_length=7)
    preferred_start_time: time | None = None
    preferred_end_time: time | None = None

    @model_validator(mode="after")
    def _valid(self) -> Self:
        if self.latest_date < self.earliest_date:
            raise ValueError("latest_date must be on or after earliest_date")
        if self.latest_date < date.today():
            raise ValueError("waitlist window is entirely in the past")
        if (self.preferred_start_time is None) != (self.preferred_end_time is None):
            raise ValueError("preferred_start_time and preferred_end_time must be provided together")
        if self.preferred_start_time and self.preferred_end_time and self.preferred_end_time <= self.preferred_start_time:
            raise ValueError("preferred_end_time must be after preferred_start_time")
        if len(set(self.preferred_days)) != len(self.preferred_days):
            raise ValueError("preferred_days contains duplicates")
        return self


class WaitlistEntryRead(ORMModel):
    id: uuid.UUID
    patient_id: uuid.UUID
    branch_id: uuid.UUID
    specialty_id: uuid.UUID
    doctor_id: uuid.UUID | None
    status: WaitlistStatus
    earliest_date: date
    latest_date: date
    offer_count: int
    created_at: datetime


class WaitlistOfferRead(ORMModel):
    id: uuid.UUID
    waitlist_entry_id: uuid.UUID
    doctor_id: uuid.UUID
    slot_start: datetime
    slot_end: datetime
    status: WaitlistOfferStatus
    expires_at: datetime


class WaitlistOfferResponse(WriteModel):
    token: Annotated[str, StringConstraints(min_length=32, max_length=128)]
    accept: bool


# ───────────────────────── EMR ─────────────────────────


class AllergyCreate(WriteModel):
    substance: ShortText
    category: AllergyCategory
    reaction: str | None = Field(None, max_length=300)
    severity: Severity
    onset_date: date | None = None
    notes: str | None = Field(None, max_length=2000)


class AllergyRead(ORMModel):
    id: uuid.UUID
    substance: str
    category: AllergyCategory
    reaction: str | None
    severity: Severity
    is_active: bool


class ChronicConditionCreate(WriteModel):
    name: ShortText
    icd10_code: ICD10 | None = None
    status: ConditionStatus = ConditionStatus.ACTIVE
    diagnosed_on: date | None = None
    resolved_on: date | None = None
    notes: str | None = Field(None, max_length=2000)

    @model_validator(mode="after")
    def _dates(self) -> Self:
        if self.diagnosed_on and self.resolved_on and self.resolved_on < self.diagnosed_on:
            raise ValueError("resolved_on cannot precede diagnosed_on")
        if self.status == ConditionStatus.RESOLVED and not self.resolved_on:
            raise ValueError("resolved_on is required for RESOLVED conditions")
        return self


class MedicationCreate(WriteModel):
    name: ShortText
    dose: str | None = Field(None, max_length=100)
    route: str | None = Field(None, max_length=50)
    frequency: str | None = Field(None, max_length=100)
    status: MedicationStatus = MedicationStatus.ACTIVE
    started_on: date | None = None
    stopped_on: date | None = None
    notes: str | None = Field(None, max_length=2000)

    @model_validator(mode="after")
    def _dates(self) -> Self:
        if self.started_on and self.stopped_on and self.stopped_on < self.started_on:
            raise ValueError("stopped_on cannot precede started_on")
        return self


class Vitals(WriteModel):
    systolic_mmhg: int | None = Field(None, ge=40, le=300)
    diastolic_mmhg: int | None = Field(None, ge=20, le=200)
    heart_rate_bpm: int | None = Field(None, ge=20, le=300)
    temperature_c: Decimal | None = Field(None, ge=30, le=45, max_digits=4, decimal_places=1)
    spo2_percent: int | None = Field(None, ge=50, le=100)
    weight_kg: Decimal | None = Field(None, gt=0, le=500, max_digits=5, decimal_places=1)
    height_cm: Decimal | None = Field(None, gt=0, le=260, max_digits=4, decimal_places=1)

    @model_validator(mode="after")
    def _bp(self) -> Self:
        if (self.systolic_mmhg is None) != (self.diastolic_mmhg is None):
            raise ValueError("blood pressure requires both systolic and diastolic")
        if self.systolic_mmhg and self.diastolic_mmhg and self.diastolic_mmhg >= self.systolic_mmhg:
            raise ValueError("diastolic must be lower than systolic")
        return self


class VisitStart(WriteModel):
    appointment_id: uuid.UUID


class VisitNoteUpdate(WriteModel):
    """Doctor-authored content only. AI drafts are adopted via AIInsightReview, never written directly."""

    expected_version: int = Field(ge=1)
    chief_complaint: LongText | None = None
    history_of_present_illness: LongText | None = None
    examination: LongText | None = None
    assessment: LongText | None = None
    plan: LongText | None = None
    vitals: Vitals | None = None


class DiagnosisCreate(WriteModel):
    icd10_code: ICD10 | None = None
    description: ShortText
    diagnosis_type: DiagnosisType = DiagnosisType.PRIMARY


class VisitSign(WriteModel):
    expected_version: int = Field(ge=1)
    confirm_reviewed: Literal[True] = Field(description="doctor attests the whole note, incl. any AI-assisted text, was reviewed")


class VisitRead(ORMModel):
    id: uuid.UUID
    patient_id: uuid.UUID
    doctor_id: uuid.UUID
    appointment_id: uuid.UUID | None
    status: VisitStatus
    started_at: datetime
    ended_at: datetime | None
    chief_complaint: str | None
    history_of_present_illness: str | None
    examination: str | None
    assessment: str | None
    plan: str | None
    vitals: dict[str, Any]
    ai_assisted: bool
    signed_at: datetime | None
    version: int


class LabResultCreate(WriteModel):
    test_code: str | None = Field(None, max_length=32)
    test_name: ShortText
    value_numeric: Decimal | None = Field(None, max_digits=14, decimal_places=4)
    value_text: str | None = Field(None, max_length=200)
    unit: str | None = Field(None, max_length=32)
    reference_low: Decimal | None = Field(None, max_digits=14, decimal_places=4)
    reference_high: Decimal | None = Field(None, max_digits=14, decimal_places=4)
    flag: LabFlag | None = None
    collected_at: AwareDatetime | None = None
    resulted_at: AwareDatetime | None = None
    lab_name: str | None = Field(None, max_length=200)
    visit_id: uuid.UUID | None = None
    document_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _valid(self) -> Self:
        if self.value_numeric is None and not self.value_text:
            raise ValueError("value_numeric or value_text is required")
        if self.reference_low is not None and self.reference_high is not None and self.reference_low > self.reference_high:
            raise ValueError("reference_low cannot exceed reference_high")
        if self.collected_at and self.resulted_at and self.resulted_at < self.collected_at:
            raise ValueError("resulted_at cannot precede collected_at")
        return self


class LabResultRead(ORMModel):
    id: uuid.UUID
    test_code: str | None
    test_name: str
    value_numeric: Decimal | None
    value_text: str | None
    unit: str | None
    reference_low: Decimal | None
    reference_high: Decimal | None
    flag: LabFlag | None
    collected_at: datetime | None
    source: LabSource
    verification_status: VerificationStatus
    verified_at: datetime | None


class PrescriptionItemCreate(WriteModel):
    medication_name: ShortText
    dose: Annotated[str, StringConstraints(min_length=1, max_length=100)]
    route: str | None = Field(None, max_length=50)
    frequency: Annotated[str, StringConstraints(min_length=1, max_length=100)]
    duration_days: int | None = Field(None, ge=1, le=730)
    quantity: int | None = Field(None, ge=1, le=10_000)
    instructions: str | None = Field(None, max_length=500)


class PrescriptionCreate(WriteModel):
    visit_id: uuid.UUID
    items: list[PrescriptionItemCreate] = Field(min_length=1, max_length=30)
    valid_until: date | None = None
    notes: str | None = Field(None, max_length=2000)
    issue_now: bool = False


class PrescriptionRead(ORMModel):
    id: uuid.UUID
    visit_id: uuid.UUID
    status: PrescriptionStatus
    issued_at: datetime | None
    valid_until: date | None
    items: list[PrescriptionItemCreate]


class DocumentUploadInit(WriteModel):
    patient_id: uuid.UUID
    visit_id: uuid.UUID | None = None
    document_type: DocumentType
    title: ShortText
    mime_type: Literal["application/pdf", "image/jpeg", "image/png", "image/webp", "image/heic"]
    size_bytes: int = Field(gt=0, le=25 * 1024 * 1024)
    sha256: Sha256Hex
    request_ocr: bool = False


class DocumentRead(ORMModel):
    id: uuid.UUID
    patient_id: uuid.UUID
    document_type: DocumentType
    title: str
    mime_type: str
    size_bytes: int
    ocr_status: OcrStatus
    verification_status: VerificationStatus
    verified_at: datetime | None
    created_at: datetime


class DocumentVerification(WriteModel):
    decision: Literal["VERIFY", "REJECT"]
    rejection_reason: Reason | None = None

    @model_validator(mode="after")
    def _reason(self) -> Self:
        if self.decision == "REJECT" and not self.rejection_reason:
            raise ValueError("rejection_reason is required when rejecting")
        return self


class TimelineEventRead(ORMModel):
    id: uuid.UUID
    event_type: TimelineEventType
    occurred_at: datetime
    title: str
    summary: str | None
    source_type: str
    source_id: uuid.UUID
    is_clinical: bool


class TimelineQuery(WriteModel):
    event_types: list[TimelineEventType] | None = None
    before: AwareDatetime | None = None
    limit: int = Field(50, ge=1, le=200)


class RecordAccessRequest(WriteModel):
    patient_id: uuid.UUID
    purpose: AccessPurpose = AccessPurpose.TREATMENT
    break_glass: bool = False
    justification: Annotated[str, StringConstraints(min_length=10, max_length=500)] | None = None

    @model_validator(mode="after")
    def _break_glass(self) -> Self:
        if self.break_glass and (not self.justification or self.purpose != AccessPurpose.EMERGENCY_BREAK_GLASS):
            raise ValueError("break-glass requires purpose EMERGENCY_BREAK_GLASS and a justification of ≥10 chars")
        return self


# ───────────────────────── billing ─────────────────────────


class InvoiceItemCreate(WriteModel):
    item_code: str | None = Field(None, max_length=48)
    description: ShortText
    quantity: Decimal = Field(Decimal("1"), gt=0, max_digits=10, decimal_places=2)
    unit_price: Money
    discount_amount: Money = Decimal("0")
    tax_rate: Decimal = Field(Decimal("0"), ge=0, le=1, max_digits=5, decimal_places=4)

    @model_validator(mode="after")
    def _discount(self) -> Self:
        if self.discount_amount > self.quantity * self.unit_price:
            raise ValueError("line discount exceeds line amount")
        return self


class InvoiceCreate(WriteModel):
    patient_id: uuid.UUID
    branch_id: uuid.UUID
    appointment_id: uuid.UUID | None = None
    visit_id: uuid.UUID | None = None
    currency: CurrencyCode = "EGP"
    items: list[InvoiceItemCreate] = Field(min_length=1, max_length=100)
    discount_total: Money = Decimal("0")  # invoice-level discount on top of line discounts
    discount_reason: Reason | None = None
    due_date: date | None = None
    notes: str | None = Field(None, max_length=2000)
    issue_now: bool = False

    @model_validator(mode="after")
    def _discount(self) -> Self:
        subtotal = sum((i.quantity * i.unit_price - i.discount_amount for i in self.items), Decimal("0"))
        if self.discount_total > subtotal:
            raise ValueError("discount_total exceeds invoice subtotal")
        if self.discount_total > 0 and not self.discount_reason:
            raise ValueError("discount_reason is required when a discount is applied")
        return self


class InvoiceRead(ORMModel):
    id: uuid.UUID
    invoice_number: str
    patient_id: uuid.UUID
    branch_id: uuid.UUID
    status: InvoiceStatus
    currency: str
    subtotal: Decimal
    discount_total: Decimal
    tax_total: Decimal
    total: Decimal
    amount_paid: Decimal
    amount_refunded: Decimal
    balance_due: Decimal
    issued_at: datetime | None
    due_date: date | None
    version: int


class PaymentCreate(WriteModel):
    invoice_id: uuid.UUID
    amount: PositiveMoney
    method: PaymentMethod
    external_reference: str | None = Field(None, max_length=120)
    idempotency_key: IdempotencyKeyStr
    notes: str | None = Field(None, max_length=300)


class PaymentRead(ORMModel):
    id: uuid.UUID
    invoice_id: uuid.UUID
    amount: Decimal
    method: PaymentMethod
    status: PaymentStatus
    paid_at: datetime


class RefundCreate(WriteModel):
    payment_id: uuid.UUID
    amount: PositiveMoney
    reason: Reason


class RefundDecision(WriteModel):
    approve: bool
    note: Reason | None = None

    @model_validator(mode="after")
    def _note(self) -> Self:
        if not self.approve and not self.note:
            raise ValueError("note is required when rejecting a refund")
        return self


class RefundRead(ORMModel):
    id: uuid.UUID
    payment_id: uuid.UUID
    invoice_id: uuid.UUID
    amount: Decimal
    status: RefundStatus
    refunded_at: datetime | None


class RevenueReportQuery(WriteModel):
    branch_id: uuid.UUID | None = None
    from_date: date
    to_date: date

    @model_validator(mode="after")
    def _range(self) -> Self:
        if self.to_date < self.from_date or (self.to_date - self.from_date).days > 366:
            raise ValueError("invalid reporting range (max 366 days)")
        return self


# ───────────────────────── AI (human-in-the-loop) ─────────────────────────


class AIOutput(BaseModel):
    """Closed schemas: provider JSON is validated against these; unknown keys are rejected, not ignored."""

    model_config = ConfigDict(extra="forbid")


class AppointmentGuidanceInput(WriteModel):
    message: Annotated[str, StringConstraints(min_length=3, max_length=1500)]
    branch_id: uuid.UUID
    preferred_language: Locale = "en"
    patient_id: uuid.UUID | None = None


class AppointmentGuidanceOutput(AIOutput):
    """Routing help only — deliberately has no diagnosis / treatment / medication fields."""

    recommended_specialty_codes: list[Code] = Field(min_length=1, max_length=3)
    rationale: Annotated[str, StringConstraints(max_length=600)]
    urgency: Literal["ROUTINE", "SOON", "SEEK_URGENT_CARE_NOW"]
    clarifying_question: Annotated[str, StringConstraints(max_length=300)] | None = None
    disclaimer: Annotated[str, StringConstraints(min_length=20, max_length=400)]

    @model_validator(mode="after")
    def _urgent_has_instruction(self) -> Self:
        if self.urgency == "SEEK_URGENT_CARE_NOW" and "emergency" not in self.rationale.lower():
            raise ValueError("urgent guidance must tell the patient to contact emergency services")
        return self


class SourceRef(AIOutput):
    kind: Literal["VISIT", "LAB_RESULT", "ALLERGY", "CONDITION", "MEDICATION", "DOCUMENT"]
    id: uuid.UUID


class ClinicalSummaryOutput(AIOutput):
    summary: Annotated[str, StringConstraints(max_length=3000)]
    key_complaints: list[Annotated[str, StringConstraints(max_length=200)]] = Field(max_length=15)
    relevant_history: list[Annotated[str, StringConstraints(max_length=300)]] = Field(max_length=25)
    active_medications: list[Annotated[str, StringConstraints(max_length=200)]] = Field(max_length=40)
    allergies: list[Annotated[str, StringConstraints(max_length=200)]] = Field(max_length=25)
    open_questions_for_doctor: list[Annotated[str, StringConstraints(max_length=250)]] = Field(max_length=10)
    sources: list[SourceRef] = Field(max_length=100)


class VisitNoteDraftOutput(AIOutput):
    is_draft: Literal[True] = True
    subjective: Annotated[str, StringConstraints(max_length=4000)]
    objective: Annotated[str, StringConstraints(max_length=4000)]
    assessment_for_doctor_review: Annotated[str, StringConstraints(max_length=3000)]
    plan_for_doctor_review: Annotated[str, StringConstraints(max_length=3000)]
    sources: list[SourceRef] = Field(max_length=100)


class ExtractedLabValue(AIOutput):
    test_name: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    value_numeric: Decimal | None = None
    value_text: Annotated[str, StringConstraints(max_length=200)] | None = None
    unit: Annotated[str, StringConstraints(max_length=32)] | None = None
    reference_low: Decimal | None = None
    reference_high: Decimal | None = None
    flag: LabFlag | None = None
    source_snippet: Annotated[str, StringConstraints(max_length=300)]
    confidence: Annotated[Decimal, Field(ge=0, le=1)]

    @model_validator(mode="after")
    def _has_value(self) -> Self:
        if self.value_numeric is None and not self.value_text:
            raise ValueError("an extracted lab value needs a numeric or text value")
        return self


class LabExtractionOutput(AIOutput):
    results: list[ExtractedLabValue] = Field(max_length=200)
    unreadable_regions: int = Field(0, ge=0)


class HistoricalMetric(BaseModel):
    """Observed facts. Rendered separately from forecasts and never carries bounds."""

    kind: Literal["HISTORICAL"] = "HISTORICAL"
    metric: Literal["appointments", "completed", "cancelled", "no_show", "utilization", "revenue"]
    period_start: date
    period_end: date
    value: Decimal
    unit: str


class ForecastOutput(AIOutput):
    """Probabilistic forecast: a point estimate is meaningless without its interval and confidence level."""

    kind: Literal["PROBABILISTIC_FORECAST"] = "PROBABILISTIC_FORECAST"
    insight_kind: Literal[
        AIInsightKind.DEMAND_FORECAST, AIInsightKind.NO_SHOW_RISK, AIInsightKind.PEAK_HOURS, AIInsightKind.DOCTOR_UTILIZATION
    ]
    metric: str = Field(max_length=64)
    horizon_start: AwareDatetime
    horizon_end: AwareDatetime
    point_estimate: Decimal
    lower_bound: Decimal
    upper_bound: Decimal
    confidence_level: Decimal = Field(gt=0, lt=1)
    method_note: Annotated[str, StringConstraints(max_length=500)]
    based_on_days_of_history: int = Field(ge=1)

    @model_validator(mode="after")
    def _interval(self) -> Self:
        if not (self.lower_bound <= self.point_estimate <= self.upper_bound):
            raise ValueError("require lower_bound <= point_estimate <= upper_bound")
        if self.horizon_end <= self.horizon_start:
            raise ValueError("horizon_end must be after horizon_start")
        if self.horizon_start < datetime.now(timezone.utc) - timedelta(days=1):
            raise ValueError("a forecast horizon must lie in the future")
        if self.based_on_days_of_history < 14:
            raise ValueError("at least 14 days of history are required to publish a forecast")
        return self


class ClinicalAssistRequest(WriteModel):
    patient_id: uuid.UUID
    kind: Literal[AIInsightKind.CLINICAL_SUMMARY, AIInsightKind.VISIT_NOTE_DRAFT, AIInsightKind.LAB_EXTRACTION]
    visit_id: uuid.UUID | None = None
    document_id: uuid.UUID | None = None
    free_text_context: Annotated[str, StringConstraints(max_length=6000)] | None = None
    force_refresh: bool = False

    @model_validator(mode="after")
    def _needs_subject(self) -> Self:
        if self.kind == AIInsightKind.LAB_EXTRACTION and not self.document_id:
            raise ValueError("document_id is required for lab extraction")
        if self.kind == AIInsightKind.VISIT_NOTE_DRAFT and not self.visit_id:
            raise ValueError("visit_id is required for a visit-note draft")
        return self


class AIInsightReview(WriteModel):
    """Doctor decision on an AI draft. Nothing reaches the medical record without APPROVE or EDIT_AND_APPROVE."""

    decision: Literal["APPROVE", "EDIT_AND_APPROVE", "REJECT"]
    edited_output: dict[str, Any] | None = None
    review_notes: Annotated[str, StringConstraints(max_length=1000)] | None = None

    @model_validator(mode="after")
    def _valid(self) -> Self:
        if self.decision == "EDIT_AND_APPROVE" and not self.edited_output:
            raise ValueError("edited_output is required for EDIT_AND_APPROVE")
        if self.decision != "EDIT_AND_APPROVE" and self.edited_output is not None:
            raise ValueError("edited_output is only allowed with EDIT_AND_APPROVE")
        if self.decision == "REJECT" and not self.review_notes:
            raise ValueError("review_notes are required when rejecting a draft")
        return self


class AIInsightRead(ORMModel):
    id: uuid.UUID
    kind: AIInsightKind
    patient_id: uuid.UUID | None
    review_status: AIReviewStatus
    requires_human_review: bool
    output: dict[str, Any]
    edited_output: dict[str, Any] | None
    is_forecast: bool
    point_estimate: Decimal | None
    lower_bound: Decimal | None
    upper_bound: Decimal | None
    confidence_level: Decimal | None
    model: str
    prompt_version: str
    reviewed_at: datetime | None
    created_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def banner(self) -> str:
        if self.is_forecast:
            return "Probabilistic forecast — not a fact. See the uncertainty range."
        if self.requires_human_review and self.review_status == AIReviewStatus.PENDING_REVIEW:
            return "AI-generated draft — not part of the medical record until a doctor approves it."
        return ""


class AICallLogRead(ORMModel):
    id: uuid.UUID
    kind: AIInsightKind
    status: AICallStatus
    cache_hit: bool
    consent_verified: bool
    latency_ms: int | None
    created_at: datetime


# ───────────────────────── audit ─────────────────────────


class AuditLogQuery(WriteModel):
    category: AuditCategory | None = None
    actor_user_id: uuid.UUID | None = None
    resource_type: str | None = Field(None, max_length=64)
    resource_id: uuid.UUID | None = None
    patient_id: uuid.UUID | None = None
    from_at: AwareDatetime | None = None
    to_at: AwareDatetime | None = None
    limit: int = Field(100, ge=1, le=500)
    after_seq: int | None = Field(None, ge=0)


class AuditLogRead(ORMModel):
    seq: int
    occurred_at: datetime
    category: AuditCategory
    action: str
    actor_user_id: uuid.UUID | None
    actor_role: str | None
    resource_type: str | None
    resource_id: uuid.UUID | None
    patient_id: uuid.UUID | None
    before_state: dict[str, Any] | None
    after_state: dict[str, Any] | None
    success: bool
    prev_hash: str | None
    row_hash: str | None


class AuditChainVerification(BaseModel):
    organization_id: uuid.UUID | None
    rows_checked: int
    intact: bool
    first_broken_seq: int | None = None
