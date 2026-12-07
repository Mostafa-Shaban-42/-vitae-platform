"""VITAE persistence layer — SQLAlchemy 2.0 async ORM models (PostgreSQL 16).

Design notes
* Every tenant-owned table has `organization_id` (+ RLS in migration 0002). Hot paths use *composite*
  FKs (organization_id, x_id) so a row can never reference another tenant's branch/doctor/patient.
* Zero double-booking is enforced by the DB itself: an EXCLUDE USING gist constraint on
  (doctor_id, tstzrange(start_at, end_at)) for slot-blocking statuses. Application locking
  (SELECT ... FOR UPDATE + Idempotency-Key) is the first line; this constraint is the last.
* audit_logs / medical_record_access_logs / ai_call_logs / appointment_status_history are append-only
  (UPDATE/DELETE blocked by triggers); audit_logs are hash-chained per tenant (migration 0002).
* AI output never lands in the clinical record directly: it lives in ai_insights until a doctor approves it.
"""
import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, CITEXT, INET, JSONB, ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import (
    Base,
    CreatedAtMixin,
    E,
    SoftDeleteMixin,
    TenantMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    enum_check,
)
from app.db.enums import (
    SLOT_BLOCKING_STATUSES,
    AccessPurpose,
    AccessType,
    ActorType,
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
    NotificationChannel,
    NotificationStatus,
    OcrStatus,
    OutboxStatus,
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

Money = Numeric(12, 2)
Json = dict[str, Any]
_BLOCKING_SQL = "status IN (" + ", ".join(repr(s.value) for s in SLOT_BLOCKING_STATUSES) + ")"


def _uuid_fk(target: str, *, nullable: bool = False, ondelete: str = "RESTRICT", index: bool = False):
    return mapped_column(ForeignKey(target, ondelete=ondelete), nullable=nullable, index=index)


# ═════════════════════════════════ 1. TENANCY ═════════════════════════════════
class Organization(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(200))
    legal_name: Mapped[str | None] = mapped_column(String(250))
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    country_code: Mapped[str] = mapped_column(String(2), default="EG", server_default="EG")
    default_timezone: Mapped[str] = mapped_column(String(64), default="Africa/Cairo", server_default="Africa/Cairo")
    default_locale: Mapped[str] = mapped_column(String(8), default="en", server_default="en")
    currency: Mapped[str] = mapped_column(String(3), default="EGP", server_default="EGP")
    ai_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    settings: Mapped[Json] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))


class Branch(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, SoftDeleteMixin):
    __tablename__ = "branches"

    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(String(200))
    address_line: Mapped[str | None] = mapped_column(String(300))
    city: Mapped[str | None] = mapped_column(String(100))
    phone: Mapped[str | None] = mapped_column(String(32))
    email: Mapped[str | None] = mapped_column(String(254))
    timezone: Mapped[str] = mapped_column(String(64), default="Africa/Cairo", server_default="Africa/Cairo")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))

    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_branches_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_branches_org_id"),
    )


class Specialty(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin):
    __tablename__ = "specialties"

    code: Mapped[str] = mapped_column(String(48))
    name_en: Mapped[str] = mapped_column(String(150))
    name_ar: Mapped[str | None] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))

    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_specialties_org_code"),
        UniqueConstraint("organization_id", "id", name="uq_specialties_org_id"),
    )


class BranchSpecialty(Base, CreatedAtMixin, TenantMixin):
    """Which specialties a branch offers. Doctors must reference a row here (composite FK)."""

    __tablename__ = "branch_specialties"

    branch_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("branches.id", ondelete="CASCADE"), primary_key=True)
    specialty_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("specialties.id", ondelete="CASCADE"), primary_key=True)


# ═════════════════════════════════ 2. IDENTITY & RBAC ═════════════════════════════════
class Permission(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    __tablename__ = "permissions"

    code: Mapped[str] = mapped_column(String(80), unique=True)
    resource: Mapped[str] = mapped_column(String(48))
    action: Mapped[str] = mapped_column(String(48))
    description: Mapped[str | None] = mapped_column(String(250))


class Role(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """organization_id NULL ⇒ system role shared by all tenants; non-NULL ⇒ tenant custom role."""

    __tablename__ = "roles"

    organization_id: Mapped[uuid.UUID | None] = _uuid_fk("organizations.id", nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(64))
    description: Mapped[str | None] = mapped_column(String(250))
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))

    permissions: Mapped[list[Permission]] = relationship(
        secondary="role_permissions", lazy="raise", viewonly=True
    )

    __table_args__ = (
        Index(
            "uq_roles_scope_name",
            func.coalesce(text("organization_id"), text("'00000000-0000-0000-0000-000000000000'::uuid")),
            "name",
            unique=True,
        ),
    )


class RolePermission(Base):
    __tablename__ = "role_permissions"

    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    permission_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True
    )


class User(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    """Staff and patient-portal identities. organization_id NULL ⇒ platform super admin."""

    __tablename__ = "users"

    organization_id: Mapped[uuid.UUID | None] = _uuid_fk("organizations.id", nullable=True, index=True)
    email: Mapped[str] = mapped_column(CITEXT, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(32))
    locale: Mapped[str] = mapped_column(String(8), default="en", server_default="en")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    email_verified_at: Mapped[datetime | None] = mapped_column()
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    mfa_secret_encrypted: Mapped[str | None] = mapped_column(Text)
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column()
    last_login_at: Mapped[datetime | None] = mapped_column()
    token_version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")

    user_roles: Mapped[list["UserRole"]] = relationship(
        foreign_keys="UserRole.user_id", lazy="raise", viewonly=True
    )


class UserRole(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    """Role grant scoped to an organisation and optionally one branch (NULL branch ⇒ all branches)."""

    __tablename__ = "user_roles"

    user_id: Mapped[uuid.UUID] = _uuid_fk("users.id", ondelete="CASCADE", index=True)
    role_id: Mapped[uuid.UUID] = _uuid_fk("roles.id")
    organization_id: Mapped[uuid.UUID | None] = _uuid_fk("organizations.id", nullable=True)
    branch_id: Mapped[uuid.UUID | None] = _uuid_fk("branches.id", nullable=True)
    granted_by_user_id: Mapped[uuid.UUID | None] = _uuid_fk("users.id", nullable=True, ondelete="SET NULL")
    expires_at: Mapped[datetime | None] = mapped_column()

    __table_args__ = (
        Index(
            "uq_user_roles_grant",
            "user_id",
            "role_id",
            func.coalesce(text("branch_id"), text("'00000000-0000-0000-0000-000000000000'::uuid")),
            unique=True,
        ),
    )


class UserSession(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    """Refresh-token sessions with rotation families (reuse of a rotated token revokes the family)."""

    __tablename__ = "user_sessions"

    user_id: Mapped[uuid.UUID] = _uuid_fk("users.id", ondelete="CASCADE", index=True)
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    refresh_token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    ip_address: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(String(400))
    last_used_at: Mapped[datetime | None] = mapped_column()
    expires_at: Mapped[datetime] = mapped_column()
    revoked_at: Mapped[datetime | None] = mapped_column()
    revoked_reason: Mapped[str | None] = mapped_column(String(64))
    replaced_by_id: Mapped[uuid.UUID | None] = _uuid_fk("user_sessions.id", nullable=True, ondelete="SET NULL")


# ═════════════════════════════════ 3. PATIENTS & CONSENT ═════════════════════════════════
class Patient(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, SoftDeleteMixin):
    __tablename__ = "patients"

    mrn: Mapped[str] = mapped_column(String(32))
    user_id: Mapped[uuid.UUID | None] = _uuid_fk("users.id", nullable=True, ondelete="SET NULL")
    first_name: Mapped[str] = mapped_column(String(100))
    last_name: Mapped[str] = mapped_column(String(100))
    date_of_birth: Mapped[date] = mapped_column(Date)
    gender: Mapped[Gender] = mapped_column(E(Gender), default=Gender.UNSPECIFIED, server_default="UNSPECIFIED")
    phone_e164: Mapped[str | None] = mapped_column(String(20))
    email: Mapped[str | None] = mapped_column(CITEXT)
    national_id_encrypted: Mapped[str | None] = mapped_column(Text)  # AES-GCM envelope, app-level
    national_id_hash: Mapped[str | None] = mapped_column(String(64))  # HMAC-SHA256 for exact-match lookup
    blood_type: Mapped[str | None] = mapped_column(String(4))
    preferred_language: Mapped[str] = mapped_column(String(8), default="en", server_default="en")
    address: Mapped[Json] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    emergency_contact: Mapped[Json] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    primary_branch_id: Mapped[uuid.UUID | None] = _uuid_fk("branches.id", nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    deceased_at: Mapped[datetime | None] = mapped_column()
    merged_into_patient_id: Mapped[uuid.UUID | None] = _uuid_fk("patients.id", nullable=True)

    __table_args__ = (
        UniqueConstraint("organization_id", "mrn", name="uq_patients_org_mrn"),
        UniqueConstraint("organization_id", "id", name="uq_patients_org_id"),
        UniqueConstraint("organization_id", "user_id", name="uq_patients_org_user"),
        Index("ix_patients_org_phone", "organization_id", "phone_e164"),
        Index("ix_patients_org_national_id_hash", "organization_id", "national_id_hash"),
        Index("ix_patients_org_name", "organization_id", "last_name", "first_name"),
    )


class PatientConsent(Base, UUIDPrimaryKeyMixin, CreatedAtMixin, TenantMixin):
    """Append-only consent ledger. Revocation = new status on the row (revoked_at) + new grant row later."""

    __tablename__ = "patient_consents"

    patient_id: Mapped[uuid.UUID] = _uuid_fk("patients.id", index=True)
    consent_type: Mapped[ConsentType] = mapped_column(E(ConsentType))
    status: Mapped[ConsentStatus] = mapped_column(E(ConsentStatus), default=ConsentStatus.GRANTED, server_default="GRANTED")
    policy_version: Mapped[str] = mapped_column(String(32))
    granted_at: Mapped[datetime] = mapped_column(server_default=func.now())
    revoked_at: Mapped[datetime | None] = mapped_column()
    expires_at: Mapped[datetime | None] = mapped_column()
    captured_by_user_id: Mapped[uuid.UUID | None] = _uuid_fk("users.id", nullable=True, ondelete="SET NULL")
    evidence: Mapped[Json] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))

    __table_args__ = (
        Index(
            "uq_patient_consents_active",
            "patient_id",
            "consent_type",
            unique=True,
            postgresql_where=text("status = 'GRANTED'"),
        ),
        CheckConstraint("(status = 'REVOKED') = (revoked_at IS NOT NULL)", name="revoked_consistent"),
    )


# ═════════════════════════════════ 4. DOCTORS & SCHEDULING ═════════════════════════════════
class Doctor(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, SoftDeleteMixin):
    __tablename__ = "doctors"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), unique=True)
    branch_id: Mapped[uuid.UUID] = mapped_column()
    specialty_id: Mapped[uuid.UUID] = mapped_column()
    license_number: Mapped[str] = mapped_column(String(64))
    title: Mapped[str | None] = mapped_column(String(40))
    bio: Mapped[str | None] = mapped_column(Text)
    education: Mapped[list[str]] = mapped_column(
        ARRAY(String(250)), default=list, server_default=text("'{}'::varchar[]")
    )
    experience_years: Mapped[int | None] = mapped_column(SmallInteger)
    gender: Mapped[str | None] = mapped_column(String(10))
    rating: Mapped[Decimal | None] = mapped_column(Numeric(2, 1))
    review_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    insurance_companies: Mapped[list[str]] = mapped_column(
        ARRAY(String(64)), default=list, server_default=text("'{}'::varchar[]")
    )
    languages: Mapped[list[str]] = mapped_column(ARRAY(String(8)), default=list, server_default=text("'{}'::varchar[]"))
    consultation_fee: Mapped[Decimal] = mapped_column(Money, default=0, server_default="0")
    follow_up_fee: Mapped[Decimal] = mapped_column(Money, default=0, server_default="0")
    default_slot_minutes: Mapped[int] = mapped_column(SmallInteger, default=20, server_default="20")
    max_daily_appointments: Mapped[int | None] = mapped_column(SmallInteger)
    accepts_new_patients: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"]),
        ForeignKeyConstraint(["organization_id", "specialty_id"], ["specialties.organization_id", "specialties.id"]),
        ForeignKeyConstraint(
            ["branch_id", "specialty_id"], ["branch_specialties.branch_id", "branch_specialties.specialty_id"]
        ),
        UniqueConstraint("organization_id", "license_number", name="uq_doctors_org_license"),
        UniqueConstraint("organization_id", "id", name="uq_doctors_org_id"),
        CheckConstraint("default_slot_minutes BETWEEN 5 AND 240", name="slot_minutes_range"),
        CheckConstraint("consultation_fee >= 0 AND follow_up_fee >= 0", name="fees_non_negative"),
        CheckConstraint("gender IS NULL OR gender IN ('male', 'female')", name="doctor_gender_valid"),
        CheckConstraint("rating IS NULL OR rating BETWEEN 0 AND 5", name="doctor_rating_range"),
        CheckConstraint("review_count >= 0", name="doctor_review_count_nonnegative"),
        CheckConstraint("experience_years IS NULL OR experience_years BETWEEN 0 AND 80", name="doctor_experience_range"),
        Index("ix_doctors_branch_specialty_active", "branch_id", "specialty_id", "is_active"),
    )


class DoctorSchedule(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin):
    """Recurring weekly availability window. day_of_week: 0=Monday … 6=Sunday (ISO weekday − 1)."""

    __tablename__ = "doctor_schedules"

    doctor_id: Mapped[uuid.UUID] = _uuid_fk("doctors.id", ondelete="CASCADE")
    day_of_week: Mapped[int] = mapped_column(SmallInteger)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    slot_minutes: Mapped[int] = mapped_column(SmallInteger)
    buffer_minutes: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    valid_from: Mapped[date] = mapped_column(Date, server_default=func.current_date())
    valid_to: Mapped[date | None] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))

    __table_args__ = (
        CheckConstraint("day_of_week BETWEEN 0 AND 6", name="dow_range"),
        CheckConstraint("end_time > start_time", name="end_after_start"),
        CheckConstraint("slot_minutes BETWEEN 5 AND 240 AND buffer_minutes BETWEEN 0 AND 120", name="durations_valid"),
        CheckConstraint("valid_to IS NULL OR valid_to >= valid_from", name="validity_range"),
        Index("ix_doctor_schedules_doctor_dow", "doctor_id", "day_of_week", "is_active"),
    )


class ScheduleException(Base, UUIDPrimaryKeyMixin, CreatedAtMixin, TenantMixin):
    __tablename__ = "schedule_exceptions"

    doctor_id: Mapped[uuid.UUID | None] = _uuid_fk("doctors.id", nullable=True, ondelete="CASCADE")
    branch_id: Mapped[uuid.UUID | None] = _uuid_fk("branches.id", nullable=True)  # branch-wide closure when doctor NULL
    kind: Mapped[ScheduleExceptionKind] = mapped_column(E(ScheduleExceptionKind))
    starts_at: Mapped[datetime] = mapped_column()
    ends_at: Mapped[datetime] = mapped_column()
    reason: Mapped[str | None] = mapped_column(String(250))
    created_by_user_id: Mapped[uuid.UUID | None] = _uuid_fk("users.id", nullable=True, ondelete="SET NULL")

    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="end_after_start"),
        CheckConstraint("doctor_id IS NOT NULL OR branch_id IS NOT NULL", name="has_scope"),
        Index("ix_schedule_exceptions_doctor_range", "doctor_id", "starts_at", "ends_at"),
        Index("ix_schedule_exceptions_branch_range", "branch_id", "starts_at", "ends_at"),
    )


# ═════════════════════════════════ 5. APPOINTMENTS, WAITLIST, IDEMPOTENCY ═════════════════════════════════
class Appointment(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin):
    __tablename__ = "appointments"

    reference_code: Mapped[str] = mapped_column(String(20), unique=True)
    branch_id: Mapped[uuid.UUID] = mapped_column()
    doctor_id: Mapped[uuid.UUID] = mapped_column()
    patient_id: Mapped[uuid.UUID] = mapped_column()
    specialty_id: Mapped[uuid.UUID] = mapped_column()
    status: Mapped[AppointmentStatus] = mapped_column(E(AppointmentStatus), index=True)
    source: Mapped[AppointmentSource] = mapped_column(E(AppointmentSource))
    visit_type: Mapped[VisitType] = mapped_column(E(VisitType), default=VisitType.IN_PERSON, server_default="IN_PERSON")
    start_at: Mapped[datetime] = mapped_column()
    end_at: Mapped[datetime] = mapped_column()
    reason_for_visit: Mapped[str | None] = mapped_column(Text)
    internal_notes: Mapped[str | None] = mapped_column(Text)
    fee_amount: Mapped[Decimal] = mapped_column(Money, default=0, server_default="0")
    hold_expires_at: Mapped[datetime | None] = mapped_column()  # PENDING_CONFIRMATION auto-expiry
    booked_by_user_id: Mapped[uuid.UUID | None] = _uuid_fk("users.id", nullable=True, ondelete="SET NULL")
    confirmed_at: Mapped[datetime | None] = mapped_column()
    checked_in_at: Mapped[datetime | None] = mapped_column()
    consultation_started_at: Mapped[datetime | None] = mapped_column()
    completed_at: Mapped[datetime | None] = mapped_column()
    cancelled_at: Mapped[datetime | None] = mapped_column()
    cancelled_by_user_id: Mapped[uuid.UUID | None] = _uuid_fk("users.id", nullable=True, ondelete="SET NULL")
    status_reason: Mapped[str | None] = mapped_column(String(500))
    rescheduled_from_id: Mapped[uuid.UUID | None] = _uuid_fk("appointments.id", nullable=True)
    rescheduled_to_id: Mapped[uuid.UUID | None] = _uuid_fk("appointments.id", nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")

    history: Mapped[list["AppointmentStatusHistory"]] = relationship(
        back_populates="appointment", lazy="raise", order_by="AppointmentStatusHistory.created_at"
    )

    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"]),
        ForeignKeyConstraint(["organization_id", "doctor_id"], ["doctors.organization_id", "doctors.id"]),
        ForeignKeyConstraint(["organization_id", "patient_id"], ["patients.organization_id", "patients.id"]),
        ForeignKeyConstraint(["organization_id", "specialty_id"], ["specialties.organization_id", "specialties.id"]),
        CheckConstraint(enum_check("status", AppointmentStatus), name="status_valid"),
        CheckConstraint("end_at > start_at", name="end_after_start"),
        CheckConstraint("status <> 'PENDING_CONFIRMATION' OR hold_expires_at IS NOT NULL", name="hold_has_expiry"),
        CheckConstraint("status NOT IN ('CANCELLED','REJECTED') OR status_reason IS NOT NULL", name="reason_required"),
        # THE double-booking guard: no two slot-blocking appointments of one doctor may overlap.
        ExcludeConstraint(
            ("doctor_id", "="),
            (text("tstzrange(start_at, end_at, '[)')"), "&&"),
            name="ex_appointments_doctor_no_overlap",
            using="gist",
            where=text(_BLOCKING_SQL),
        ),
        Index("ix_appointments_org_doctor_start", "organization_id", "doctor_id", "start_at"),
        Index("ix_appointments_org_patient_start", "organization_id", "patient_id", text("start_at DESC")),
        Index("ix_appointments_branch_start", "branch_id", "start_at"),
        Index(
            "ix_appointments_hold_expiry",
            "hold_expires_at",
            postgresql_where=text("status = 'PENDING_CONFIRMATION'"),
        ),
    )


class AppointmentStatusHistory(Base, UUIDPrimaryKeyMixin, CreatedAtMixin, TenantMixin):
    """Append-only transition ledger (UPDATE/DELETE blocked by trigger)."""

    __tablename__ = "appointment_status_history"

    appointment_id: Mapped[uuid.UUID] = _uuid_fk("appointments.id", index=True)
    from_status: Mapped[AppointmentStatus | None] = mapped_column(E(AppointmentStatus))
    to_status: Mapped[AppointmentStatus] = mapped_column(E(AppointmentStatus))
    actor_type: Mapped[ActorType] = mapped_column(E(ActorType))
    actor_user_id: Mapped[uuid.UUID | None] = _uuid_fk("users.id", nullable=True, ondelete="SET NULL")
    reason: Mapped[str | None] = mapped_column(String(500))
    meta: Mapped[Json] = mapped_column("metadata", JSONB, default=dict, server_default=text("'{}'::jsonb"))

    appointment: Mapped[Appointment] = relationship(back_populates="history", lazy="raise")


class WaitlistEntry(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin):
    __tablename__ = "waitlist_entries"

    branch_id: Mapped[uuid.UUID] = mapped_column()
    patient_id: Mapped[uuid.UUID] = mapped_column()
    specialty_id: Mapped[uuid.UUID] = mapped_column()
    doctor_id: Mapped[uuid.UUID | None] = mapped_column()
    status: Mapped[WaitlistStatus] = mapped_column(E(WaitlistStatus), default=WaitlistStatus.ACTIVE, server_default="ACTIVE")
    earliest_date: Mapped[date] = mapped_column(Date)
    latest_date: Mapped[date] = mapped_column(Date)
    preferred_days: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger), default=list, server_default=text("'{}'::smallint[]"))
    preferred_start_time: Mapped[time | None] = mapped_column(Time)
    preferred_end_time: Mapped[time | None] = mapped_column(Time)
    priority: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    offer_count: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    expires_at: Mapped[datetime | None] = mapped_column()
    fulfilled_appointment_id: Mapped[uuid.UUID | None] = _uuid_fk("appointments.id", nullable=True)

    __table_args__ = (
        ForeignKeyConstraint(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"]),
        ForeignKeyConstraint(["organization_id", "patient_id"], ["patients.organization_id", "patients.id"]),
        ForeignKeyConstraint(["organization_id", "specialty_id"], ["specialties.organization_id", "specialties.id"]),
        ForeignKeyConstraint(["organization_id", "doctor_id"], ["doctors.organization_id", "doctors.id"]),
        CheckConstraint("latest_date >= earliest_date", name="date_range"),
        CheckConstraint(
            "(preferred_start_time IS NULL) = (preferred_end_time IS NULL)", name="time_window_pair"
        ),
        Index(
            "ix_waitlist_match",
            "organization_id", "branch_id", "specialty_id", "priority", "created_at",
            postgresql_where=text("status = 'ACTIVE'"),
        ),
        Index(
            "uq_waitlist_patient_active",
            "patient_id", "specialty_id", text("coalesce(doctor_id, '00000000-0000-0000-0000-000000000000'::uuid)"),
            unique=True,
            postgresql_where=text("status IN ('ACTIVE','OFFERED')"),
        ),
    )


class WaitlistOffer(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin):
    """Time-boxed offer of a freed slot to one waitlisted patient."""

    __tablename__ = "waitlist_offers"

    waitlist_entry_id: Mapped[uuid.UUID] = _uuid_fk("waitlist_entries.id", ondelete="CASCADE", index=True)
    source_appointment_id: Mapped[uuid.UUID | None] = _uuid_fk("appointments.id", nullable=True)
    doctor_id: Mapped[uuid.UUID] = _uuid_fk("doctors.id")
    slot_start: Mapped[datetime] = mapped_column()
    slot_end: Mapped[datetime] = mapped_column()
    status: Mapped[WaitlistOfferStatus] = mapped_column(E(WaitlistOfferStatus), default=WaitlistOfferStatus.PENDING, server_default="PENDING")
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    offered_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column()
    responded_at: Mapped[datetime | None] = mapped_column()
    resulting_appointment_id: Mapped[uuid.UUID | None] = _uuid_fk("appointments.id", nullable=True)

    __table_args__ = (
        CheckConstraint("slot_end > slot_start AND expires_at > offered_at", name="ranges_valid"),
        # only ONE live offer per freed slot at a time
        Index(
            "uq_waitlist_offers_live_slot",
            "doctor_id", "slot_start",
            unique=True,
            postgresql_where=text("status = 'PENDING'"),
        ),
        Index("ix_waitlist_offers_expiry", "expires_at", postgresql_where=text("status = 'PENDING'")),
    )


class IdempotencyKey(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    """Persistent record of a mutating request; replays return the stored response."""

    __tablename__ = "idempotency_keys"

    user_id: Mapped[uuid.UUID] = _uuid_fk("users.id", ondelete="CASCADE")
    organization_id: Mapped[uuid.UUID | None] = _uuid_fk("organizations.id", nullable=True)
    scope: Mapped[str] = mapped_column(String(120))  # "POST /v1/appointments"
    key: Mapped[str] = mapped_column(String(128))
    request_hash: Mapped[str] = mapped_column(String(64))  # same key + different body ⇒ 422
    response_status: Mapped[int | None] = mapped_column(SmallInteger)
    response_body: Mapped[Json | None] = mapped_column(JSONB)
    resource_type: Mapped[str | None] = mapped_column(String(64))
    resource_id: Mapped[uuid.UUID | None] = mapped_column()
    locked_at: Mapped[datetime] = mapped_column(server_default=func.now())
    completed_at: Mapped[datetime | None] = mapped_column()
    expires_at: Mapped[datetime] = mapped_column()

    __table_args__ = (
        UniqueConstraint("user_id", "scope", "key", name="uq_idempotency_user_scope_key"),
        Index("ix_idempotency_expires", "expires_at"),
    )


# ═════════════════════════════════ 6. TRANSACTIONAL OUTBOX, AUDIT ═════════════════════════════════
class OutboxEvent(Base, UUIDPrimaryKeyMixin, CreatedAtMixin):
    """Written in the SAME transaction as the business change; relayed to workers afterwards."""

    __tablename__ = "outbox_events"

    seq: Mapped[int] = mapped_column(BigInteger, Identity(always=True), unique=True)
    organization_id: Mapped[uuid.UUID | None] = _uuid_fk("organizations.id", nullable=True)
    aggregate_type: Mapped[str] = mapped_column(String(64))
    aggregate_id: Mapped[uuid.UUID] = mapped_column()
    event_type: Mapped[str] = mapped_column(String(96))
    payload: Mapped[Json] = mapped_column(JSONB)
    headers: Mapped[Json] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    dedupe_key: Mapped[str | None] = mapped_column(String(160), unique=True)
    status: Mapped[OutboxStatus] = mapped_column(E(OutboxStatus), default=OutboxStatus.PENDING, server_default="PENDING")
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    max_attempts: Mapped[int] = mapped_column(SmallInteger, default=8, server_default="8")
    available_at: Mapped[datetime] = mapped_column(server_default=func.now())
    locked_by: Mapped[str | None] = mapped_column(String(80))
    locked_at: Mapped[datetime | None] = mapped_column()
    processed_at: Mapped[datetime | None] = mapped_column()
    last_error: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint(enum_check("status", OutboxStatus), name="status_valid"),
        CheckConstraint("attempts <= max_attempts + 1", name="attempts_bounded"),
        Index(
            "ix_outbox_relay_queue",
            "available_at", "seq",
            postgresql_where=text("status IN ('PENDING','FAILED')"),
        ),
        Index("ix_outbox_aggregate", "aggregate_type", "aggregate_id"),
    )


class AuditLog(Base):
    """Tamper-evident, append-only. Intentionally NO foreign keys: audit rows must outlive referenced rows.
    `chain_key`, `prev_hash`, `row_hash` are populated by the BEFORE INSERT trigger from migration 0002."""

    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()"))
    seq: Mapped[int] = mapped_column(BigInteger, Identity(always=True), unique=True)
    occurred_at: Mapped[datetime] = mapped_column(server_default=func.now())
    organization_id: Mapped[uuid.UUID | None] = mapped_column(index=True)
    branch_id: Mapped[uuid.UUID | None] = mapped_column()
    chain_key: Mapped[uuid.UUID] = mapped_column(server_default=text("'00000000-0000-0000-0000-000000000000'::uuid"))
    category: Mapped[AuditCategory] = mapped_column(E(AuditCategory))
    action: Mapped[str] = mapped_column(String(80))
    actor_type: Mapped[ActorType] = mapped_column(E(ActorType))
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column()
    actor_role: Mapped[str | None] = mapped_column(String(64))
    resource_type: Mapped[str | None] = mapped_column(String(64))
    resource_id: Mapped[uuid.UUID | None] = mapped_column()
    patient_id: Mapped[uuid.UUID | None] = mapped_column()
    before_state: Mapped[Json | None] = mapped_column(JSONB)
    after_state: Mapped[Json | None] = mapped_column(JSONB)
    success: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    ip_address: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(String(400))
    session_id: Mapped[uuid.UUID | None] = mapped_column()
    request_id: Mapped[str | None] = mapped_column(String(64))
    meta: Mapped[Json] = mapped_column("metadata", JSONB, default=dict, server_default=text("'{}'::jsonb"))
    prev_hash: Mapped[str | None] = mapped_column(String(64))
    row_hash: Mapped[str | None] = mapped_column(String(64))

    __table_args__ = (
        Index("ix_audit_chain", "chain_key", "seq"),
        Index("ix_audit_resource", "resource_type", "resource_id", "occurred_at"),
        Index("ix_audit_patient", "patient_id", "occurred_at"),
        Index("ix_audit_actor", "actor_user_id", "occurred_at"),
        Index("ix_audit_org_time", "organization_id", "occurred_at"),
    )


class MedicalRecordAccessLog(Base, UUIDPrimaryKeyMixin, TenantMixin):
    """Who looked at which patient's record, why, and whether break-glass was used. Append-only."""

    __tablename__ = "medical_record_access_logs"

    occurred_at: Mapped[datetime] = mapped_column(server_default=func.now())
    patient_id: Mapped[uuid.UUID] = _uuid_fk("patients.id", index=True)
    accessed_by_user_id: Mapped[uuid.UUID] = _uuid_fk("users.id")
    access_type: Mapped[AccessType] = mapped_column(E(AccessType))
    purpose: Mapped[AccessPurpose] = mapped_column(E(AccessPurpose))
    resource_type: Mapped[str] = mapped_column(String(64))
    resource_id: Mapped[uuid.UUID | None] = mapped_column()
    break_glass: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    justification: Mapped[str | None] = mapped_column(String(500))
    ip_address: Mapped[str | None] = mapped_column(INET)
    session_id: Mapped[uuid.UUID | None] = mapped_column()

    __table_args__ = (
        CheckConstraint("NOT break_glass OR (justification IS NOT NULL AND length(justification) >= 10)", name="break_glass_justified"),
        Index("ix_mral_patient_time", "patient_id", "occurred_at"),
        Index("ix_mral_user_time", "accessed_by_user_id", "occurred_at"),
        Index("ix_mral_break_glass", "organization_id", "occurred_at", postgresql_where=text("break_glass")),
    )


# ═════════════════════════════════ 7. EMR & PATIENT JOURNEY ═════════════════════════════════
class Allergy(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, SoftDeleteMixin):
    __tablename__ = "allergies"

    patient_id: Mapped[uuid.UUID] = _uuid_fk("patients.id", index=True)
    substance: Mapped[str] = mapped_column(String(200))
    category: Mapped[AllergyCategory] = mapped_column(E(AllergyCategory))
    reaction: Mapped[str | None] = mapped_column(String(300))
    severity: Mapped[Severity] = mapped_column(E(Severity))
    onset_date: Mapped[date | None] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    notes: Mapped[str | None] = mapped_column(Text)
    recorded_by_user_id: Mapped[uuid.UUID | None] = _uuid_fk("users.id", nullable=True, ondelete="SET NULL")


class ChronicCondition(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, SoftDeleteMixin):
    __tablename__ = "chronic_conditions"

    patient_id: Mapped[uuid.UUID] = _uuid_fk("patients.id", index=True)
    name: Mapped[str] = mapped_column(String(200))
    icd10_code: Mapped[str | None] = mapped_column(String(12))
    status: Mapped[ConditionStatus] = mapped_column(E(ConditionStatus), default=ConditionStatus.ACTIVE, server_default="ACTIVE")
    diagnosed_on: Mapped[date | None] = mapped_column(Date)
    resolved_on: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    recorded_by_user_id: Mapped[uuid.UUID | None] = _uuid_fk("users.id", nullable=True, ondelete="SET NULL")


class PatientMedication(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, SoftDeleteMixin):
    __tablename__ = "patient_medications"

    patient_id: Mapped[uuid.UUID] = _uuid_fk("patients.id", index=True)
    name: Mapped[str] = mapped_column(String(200))
    dose: Mapped[str | None] = mapped_column(String(100))
    route: Mapped[str | None] = mapped_column(String(50))
    frequency: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[MedicationStatus] = mapped_column(E(MedicationStatus), default=MedicationStatus.ACTIVE, server_default="ACTIVE")
    started_on: Mapped[date | None] = mapped_column(Date)
    stopped_on: Mapped[date | None] = mapped_column(Date)
    prescribed_by_doctor_id: Mapped[uuid.UUID | None] = _uuid_fk("doctors.id", nullable=True)
    notes: Mapped[str | None] = mapped_column(Text)


class Visit(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin):
    """Clinical encounter. Narrative fields are written by clinicians only; AI drafts live in ai_insights."""

    __tablename__ = "visits"

    branch_id: Mapped[uuid.UUID] = _uuid_fk("branches.id")
    patient_id: Mapped[uuid.UUID] = _uuid_fk("patients.id", index=True)
    doctor_id: Mapped[uuid.UUID] = _uuid_fk("doctors.id")
    appointment_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("appointments.id", ondelete="SET NULL"), unique=True)
    status: Mapped[VisitStatus] = mapped_column(E(VisitStatus), default=VisitStatus.OPEN, server_default="OPEN")
    started_at: Mapped[datetime] = mapped_column(server_default=func.now())
    ended_at: Mapped[datetime | None] = mapped_column()
    chief_complaint: Mapped[str | None] = mapped_column(Text)
    history_of_present_illness: Mapped[str | None] = mapped_column(Text)
    examination: Mapped[str | None] = mapped_column(Text)
    assessment: Mapped[str | None] = mapped_column(Text)
    plan: Mapped[str | None] = mapped_column(Text)
    vitals: Mapped[Json] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))
    ai_assisted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    source_insight_id: Mapped[uuid.UUID | None] = _uuid_fk("ai_insights.id", nullable=True, ondelete="SET NULL")
    signed_by_doctor_id: Mapped[uuid.UUID | None] = _uuid_fk("doctors.id", nullable=True)
    signed_at: Mapped[datetime | None] = mapped_column()
    amends_visit_id: Mapped[uuid.UUID | None] = _uuid_fk("visits.id", nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")

    diagnoses: Mapped[list["Diagnosis"]] = relationship(back_populates="visit", lazy="raise")

    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (
        CheckConstraint("status = 'OPEN' OR (signed_by_doctor_id IS NOT NULL AND signed_at IS NOT NULL)", name="signed_has_signer"),
        Index("ix_visits_patient_started", "patient_id", text("started_at DESC")),
    )


class Diagnosis(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin):
    __tablename__ = "diagnoses"

    visit_id: Mapped[uuid.UUID] = _uuid_fk("visits.id", ondelete="CASCADE", index=True)
    patient_id: Mapped[uuid.UUID] = _uuid_fk("patients.id", index=True)
    icd10_code: Mapped[str | None] = mapped_column(String(12))
    description: Mapped[str] = mapped_column(String(400))
    diagnosis_type: Mapped[DiagnosisType] = mapped_column(E(DiagnosisType), default=DiagnosisType.PRIMARY, server_default="PRIMARY")
    diagnosed_by_doctor_id: Mapped[uuid.UUID] = _uuid_fk("doctors.id")

    visit: Mapped[Visit] = relationship(back_populates="diagnoses", lazy="raise")


class MedicalDocument(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin, SoftDeleteMixin):
    __tablename__ = "medical_documents"

    patient_id: Mapped[uuid.UUID] = _uuid_fk("patients.id", index=True)
    visit_id: Mapped[uuid.UUID | None] = _uuid_fk("visits.id", nullable=True, ondelete="SET NULL")
    uploaded_by_user_id: Mapped[uuid.UUID] = _uuid_fk("users.id")
    document_type: Mapped[DocumentType] = mapped_column(E(DocumentType))
    title: Mapped[str] = mapped_column(String(250))
    storage_key: Mapped[str] = mapped_column(String(500), unique=True)
    mime_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    ocr_status: Mapped[OcrStatus] = mapped_column(E(OcrStatus), default=OcrStatus.NOT_REQUESTED, server_default="NOT_REQUESTED")
    ocr_text: Mapped[str | None] = mapped_column(Text)
    ocr_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    ocr_completed_at: Mapped[datetime | None] = mapped_column()
    verification_status: Mapped[VerificationStatus] = mapped_column(E(VerificationStatus), default=VerificationStatus.UNVERIFIED, server_default="UNVERIFIED")
    verified_by_doctor_id: Mapped[uuid.UUID | None] = _uuid_fk("doctors.id", nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column()
    rejection_reason: Mapped[str | None] = mapped_column(String(400))

    __table_args__ = (
        CheckConstraint("size_bytes > 0", name="size_positive"),
        CheckConstraint("verification_status = 'UNVERIFIED' OR (verified_by_doctor_id IS NOT NULL AND verified_at IS NOT NULL)", name="verified_has_verifier"),
        Index("ix_medical_documents_patient_created", "patient_id", text("created_at DESC")),
        Index("ix_medical_documents_sha256", "organization_id", "sha256"),
    )


class LabResult(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin):
    __tablename__ = "lab_results"

    patient_id: Mapped[uuid.UUID] = _uuid_fk("patients.id", index=True)
    visit_id: Mapped[uuid.UUID | None] = _uuid_fk("visits.id", nullable=True, ondelete="SET NULL")
    document_id: Mapped[uuid.UUID | None] = _uuid_fk("medical_documents.id", nullable=True, ondelete="SET NULL")
    test_code: Mapped[str | None] = mapped_column(String(32))  # LOINC
    test_name: Mapped[str] = mapped_column(String(200))
    value_numeric: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    value_text: Mapped[str | None] = mapped_column(String(200))
    unit: Mapped[str | None] = mapped_column(String(32))
    reference_low: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    reference_high: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    flag: Mapped[LabFlag | None] = mapped_column(E(LabFlag))
    collected_at: Mapped[datetime | None] = mapped_column()
    resulted_at: Mapped[datetime | None] = mapped_column()
    lab_name: Mapped[str | None] = mapped_column(String(200))
    source: Mapped[LabSource] = mapped_column(E(LabSource), default=LabSource.MANUAL, server_default="MANUAL")
    extraction_insight_id: Mapped[uuid.UUID | None] = _uuid_fk("ai_insights.id", nullable=True, ondelete="SET NULL")
    verification_status: Mapped[VerificationStatus] = mapped_column(E(VerificationStatus), default=VerificationStatus.UNVERIFIED, server_default="UNVERIFIED")
    verified_by_doctor_id: Mapped[uuid.UUID | None] = _uuid_fk("doctors.id", nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column()

    __table_args__ = (
        CheckConstraint("value_numeric IS NOT NULL OR value_text IS NOT NULL", name="has_value"),
        CheckConstraint("verification_status = 'UNVERIFIED' OR (verified_by_doctor_id IS NOT NULL AND verified_at IS NOT NULL)", name="verified_has_verifier"),
        Index("ix_lab_results_patient_test", "patient_id", "test_code", text("collected_at DESC")),
    )


class Prescription(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin):
    __tablename__ = "prescriptions"

    visit_id: Mapped[uuid.UUID] = _uuid_fk("visits.id", index=True)
    patient_id: Mapped[uuid.UUID] = _uuid_fk("patients.id", index=True)
    doctor_id: Mapped[uuid.UUID] = _uuid_fk("doctors.id")
    status: Mapped[PrescriptionStatus] = mapped_column(E(PrescriptionStatus), default=PrescriptionStatus.DRAFT, server_default="DRAFT")
    issued_at: Mapped[datetime | None] = mapped_column()
    valid_until: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)

    items: Mapped[list["PrescriptionItem"]] = relationship(
        back_populates="prescription", lazy="raise", order_by="PrescriptionItem.sort_order", cascade="all, delete-orphan"
    )

    __table_args__ = (CheckConstraint("status <> 'ISSUED' OR issued_at IS NOT NULL", name="issued_has_timestamp"),)


class PrescriptionItem(Base, UUIDPrimaryKeyMixin, TenantMixin):
    __tablename__ = "prescription_items"

    prescription_id: Mapped[uuid.UUID] = _uuid_fk("prescriptions.id", ondelete="CASCADE", index=True)
    medication_name: Mapped[str] = mapped_column(String(200))
    dose: Mapped[str] = mapped_column(String(100))
    route: Mapped[str | None] = mapped_column(String(50))
    frequency: Mapped[str] = mapped_column(String(100))
    duration_days: Mapped[int | None] = mapped_column(SmallInteger)
    quantity: Mapped[int | None] = mapped_column(Integer)
    instructions: Mapped[str | None] = mapped_column(String(500))
    sort_order: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")

    prescription: Mapped[Prescription] = relationship(back_populates="items", lazy="raise")


class TimelineEvent(Base, UUIDPrimaryKeyMixin, CreatedAtMixin, TenantMixin):
    """Denormalised, chronological patient journey projection. Idempotent per (source, event_type)."""

    __tablename__ = "timeline_events"

    patient_id: Mapped[uuid.UUID] = _uuid_fk("patients.id", index=True)
    event_type: Mapped[TimelineEventType] = mapped_column(E(TimelineEventType))
    occurred_at: Mapped[datetime] = mapped_column()
    title: Mapped[str] = mapped_column(String(250))
    summary: Mapped[str | None] = mapped_column(Text)
    source_type: Mapped[str] = mapped_column(String(64))
    source_id: Mapped[uuid.UUID] = mapped_column()
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column()
    is_clinical: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    payload: Mapped[Json] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))

    __table_args__ = (
        UniqueConstraint("source_type", "source_id", "event_type", name="uq_timeline_source_event"),
        Index("ix_timeline_patient_time", "patient_id", text("occurred_at DESC")),
    )


# ═════════════════════════════════ 8. BILLING ═════════════════════════════════
class Invoice(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin):
    __tablename__ = "invoices"

    invoice_number: Mapped[str] = mapped_column(String(32))
    branch_id: Mapped[uuid.UUID] = _uuid_fk("branches.id")
    patient_id: Mapped[uuid.UUID] = _uuid_fk("patients.id", index=True)
    appointment_id: Mapped[uuid.UUID | None] = _uuid_fk("appointments.id", nullable=True)
    visit_id: Mapped[uuid.UUID | None] = _uuid_fk("visits.id", nullable=True)
    status: Mapped[InvoiceStatus] = mapped_column(E(InvoiceStatus), default=InvoiceStatus.DRAFT, server_default="DRAFT")
    currency: Mapped[str] = mapped_column(String(3), default="EGP", server_default="EGP")
    subtotal: Mapped[Decimal] = mapped_column(Money, default=0, server_default="0")
    discount_total: Mapped[Decimal] = mapped_column(Money, default=0, server_default="0")
    tax_total: Mapped[Decimal] = mapped_column(Money, default=0, server_default="0")
    total: Mapped[Decimal] = mapped_column(Money, default=0, server_default="0")
    amount_paid: Mapped[Decimal] = mapped_column(Money, default=0, server_default="0")
    amount_refunded: Mapped[Decimal] = mapped_column(Money, default=0, server_default="0")
    balance_due: Mapped[Decimal] = mapped_column(Money, Computed("total - amount_paid + amount_refunded", persisted=True))
    discount_reason: Mapped[str | None] = mapped_column(String(300))
    discount_approved_by_user_id: Mapped[uuid.UUID | None] = _uuid_fk("users.id", nullable=True, ondelete="SET NULL")
    issued_at: Mapped[datetime | None] = mapped_column()
    due_date: Mapped[date | None] = mapped_column(Date)
    paid_at: Mapped[datetime | None] = mapped_column()
    voided_at: Mapped[datetime | None] = mapped_column()
    void_reason: Mapped[str | None] = mapped_column(String(300))
    notes: Mapped[str | None] = mapped_column(Text)
    created_by_user_id: Mapped[uuid.UUID | None] = _uuid_fk("users.id", nullable=True, ondelete="SET NULL")
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")

    items: Mapped[list["InvoiceItem"]] = relationship(back_populates="invoice", lazy="raise", cascade="all, delete-orphan")
    payments: Mapped[list["Payment"]] = relationship(back_populates="invoice", lazy="raise")

    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (
        UniqueConstraint("organization_id", "invoice_number", name="uq_invoices_org_number"),
        CheckConstraint(enum_check("status", InvoiceStatus), name="status_valid"),
        CheckConstraint("subtotal >= 0 AND discount_total >= 0 AND tax_total >= 0 AND total >= 0", name="amounts_non_negative"),
        CheckConstraint("amount_paid >= 0 AND amount_refunded >= 0 AND amount_refunded <= amount_paid", name="paid_refunded_valid"),
        CheckConstraint("discount_total <= subtotal", name="discount_within_subtotal"),
        CheckConstraint("total = subtotal - discount_total + tax_total", name="total_consistent"),
        CheckConstraint("discount_total = 0 OR discount_reason IS NOT NULL", name="discount_needs_reason"),
        Index("ix_invoices_branch_issued", "branch_id", "issued_at"),
        Index("ix_invoices_status", "organization_id", "status"),
    )


class InvoiceItem(Base, UUIDPrimaryKeyMixin, TenantMixin):
    __tablename__ = "invoice_items"

    invoice_id: Mapped[uuid.UUID] = _uuid_fk("invoices.id", ondelete="CASCADE", index=True)
    item_code: Mapped[str | None] = mapped_column(String(48))
    description: Mapped[str] = mapped_column(String(300))
    quantity: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=1, server_default="1")
    unit_price: Mapped[Decimal] = mapped_column(Money)
    discount_amount: Mapped[Decimal] = mapped_column(Money, default=0, server_default="0")
    tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 4), default=0, server_default="0")
    line_total: Mapped[Decimal] = mapped_column(Money)

    invoice: Mapped[Invoice] = relationship(back_populates="items", lazy="raise")

    __table_args__ = (
        CheckConstraint("quantity > 0 AND unit_price >= 0 AND discount_amount >= 0 AND tax_rate BETWEEN 0 AND 1", name="values_valid"),
    )


class Payment(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin):
    __tablename__ = "payments"

    invoice_id: Mapped[uuid.UUID] = _uuid_fk("invoices.id", index=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3), default="EGP", server_default="EGP")
    method: Mapped[PaymentMethod] = mapped_column(E(PaymentMethod))
    status: Mapped[PaymentStatus] = mapped_column(E(PaymentStatus), default=PaymentStatus.COMPLETED, server_default="COMPLETED")
    external_reference: Mapped[str | None] = mapped_column(String(120))
    idempotency_key: Mapped[str | None] = mapped_column(String(128))
    paid_at: Mapped[datetime] = mapped_column(server_default=func.now())
    received_by_user_id: Mapped[uuid.UUID | None] = _uuid_fk("users.id", nullable=True, ondelete="SET NULL")
    notes: Mapped[str | None] = mapped_column(String(300))

    invoice: Mapped[Invoice] = relationship(back_populates="payments", lazy="raise")

    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        UniqueConstraint("organization_id", "idempotency_key", name="uq_payments_org_idem"),
    )


class Refund(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin):
    __tablename__ = "refunds"

    payment_id: Mapped[uuid.UUID] = _uuid_fk("payments.id", index=True)
    invoice_id: Mapped[uuid.UUID] = _uuid_fk("invoices.id", index=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    reason: Mapped[str] = mapped_column(String(400))
    status: Mapped[RefundStatus] = mapped_column(E(RefundStatus), default=RefundStatus.PENDING, server_default="PENDING")
    requested_by_user_id: Mapped[uuid.UUID] = _uuid_fk("users.id")
    approved_by_user_id: Mapped[uuid.UUID | None] = _uuid_fk("users.id", nullable=True)
    refunded_at: Mapped[datetime | None] = mapped_column()

    __table_args__ = (
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint("status <> 'COMPLETED' OR (approved_by_user_id IS NOT NULL AND refunded_at IS NOT NULL AND approved_by_user_id <> requested_by_user_id)", name="four_eyes_approval"),
    )


class DailyBranchMetric(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin):
    """HISTORICAL facts only (computed by a nightly worker). Forecasts live in ai_insights, never here."""

    __tablename__ = "daily_branch_metrics"

    branch_id: Mapped[uuid.UUID] = _uuid_fk("branches.id")
    doctor_id: Mapped[uuid.UUID | None] = _uuid_fk("doctors.id", nullable=True)
    metric_date: Mapped[date] = mapped_column(Date)
    appointments_booked: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    appointments_completed: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    appointments_cancelled: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    appointments_no_show: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    booked_minutes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    available_minutes: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    revenue_collected: Mapped[Decimal] = mapped_column(Money, default=0, server_default="0")
    hourly_distribution: Mapped[Json] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))

    __table_args__ = (
        Index(
            "uq_daily_metrics_scope",
            "branch_id", "metric_date",
            text("coalesce(doctor_id, '00000000-0000-0000-0000-000000000000'::uuid)"),
            unique=True,
        ),
    )


# ═════════════════════════════════ 9. AI, NOTIFICATIONS ═════════════════════════════════
class AIInsight(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin):
    """Structured AI output awaiting (or past) human review; also the semantic-hash cache for AI results.

    * Clinical kinds ⇒ requires_human_review = true and can never be NOT_REQUIRED.
    * Nothing may be `applied_*` to the medical record unless APPROVED by a human.
    * Forecasts carry point + lower/upper bounds + confidence level (explicit uncertainty).
    """

    __tablename__ = "ai_insights"

    branch_id: Mapped[uuid.UUID | None] = _uuid_fk("branches.id", nullable=True)
    patient_id: Mapped[uuid.UUID | None] = _uuid_fk("patients.id", nullable=True, index=True)
    kind: Mapped[AIInsightKind] = mapped_column(E(AIInsightKind))
    subject_type: Mapped[str | None] = mapped_column(String(48))
    subject_id: Mapped[uuid.UUID | None] = mapped_column()
    input_hash: Mapped[str] = mapped_column(String(64))  # SHA-256 over canonicalised, PII-stripped input
    prompt_version: Mapped[str] = mapped_column(String(32))
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(64))
    output: Mapped[Json] = mapped_column(JSONB)
    output_schema_version: Mapped[str] = mapped_column(String(16), default="1", server_default="1")
    review_status: Mapped[AIReviewStatus] = mapped_column(E(AIReviewStatus), default=AIReviewStatus.PENDING_REVIEW, server_default="PENDING_REVIEW")
    requires_human_review: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    reviewed_by_user_id: Mapped[uuid.UUID | None] = _uuid_fk("users.id", nullable=True, ondelete="SET NULL")
    reviewed_at: Mapped[datetime | None] = mapped_column()
    review_notes: Mapped[str | None] = mapped_column(String(1000))
    edited_output: Mapped[Json | None] = mapped_column(JSONB)
    applied_resource_type: Mapped[str | None] = mapped_column(String(64))
    applied_resource_id: Mapped[uuid.UUID | None] = mapped_column()
    generated_by_user_id: Mapped[uuid.UUID | None] = _uuid_fk("users.id", nullable=True, ondelete="SET NULL")
    is_forecast: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    horizon_start: Mapped[datetime | None] = mapped_column()
    horizon_end: Mapped[datetime | None] = mapped_column()
    point_estimate: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    lower_bound: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    upper_bound: Mapped[Decimal | None] = mapped_column(Numeric(14, 4))
    confidence_level: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    expires_at: Mapped[datetime | None] = mapped_column()

    __table_args__ = (
        CheckConstraint(enum_check("review_status", AIReviewStatus), name="review_status_valid"),
        CheckConstraint(
            "kind NOT IN ('CLINICAL_SUMMARY','VISIT_NOTE_DRAFT','LAB_EXTRACTION') "
            "OR (requires_human_review AND review_status <> 'NOT_REQUIRED')",
            name="clinical_requires_review",
        ),
        CheckConstraint("NOT requires_human_review OR review_status <> 'NOT_REQUIRED'", name="review_flag_consistent"),
        CheckConstraint(
            "review_status NOT IN ('APPROVED','REJECTED') OR NOT requires_human_review "
            "OR (reviewed_by_user_id IS NOT NULL AND reviewed_at IS NOT NULL)",
            name="decision_has_reviewer",
        ),
        CheckConstraint(
            "applied_resource_id IS NULL OR review_status = 'APPROVED' OR NOT requires_human_review",
            name="applied_only_if_approved",
        ),
        CheckConstraint(
            "NOT is_forecast OR (point_estimate IS NOT NULL AND lower_bound IS NOT NULL AND upper_bound IS NOT NULL "
            "AND confidence_level IS NOT NULL AND lower_bound <= point_estimate AND point_estimate <= upper_bound "
            "AND confidence_level > 0 AND confidence_level < 1 AND horizon_start IS NOT NULL AND horizon_end IS NOT NULL)",
            name="forecast_has_uncertainty",
        ),
        CheckConstraint(
            "is_forecast OR kind NOT IN ('DEMAND_FORECAST','NO_SHOW_RISK','PEAK_HOURS','DOCTOR_UTILIZATION')",
            name="forecast_kinds_flagged",
        ),
        # semantic-hash cache: one servable result per (tenant, kind, input_hash, prompt_version)
        Index(
            "uq_ai_insights_cache",
            "organization_id", "kind", "input_hash", "prompt_version",
            unique=True,
            postgresql_where=text("review_status IN ('PENDING_REVIEW','APPROVED','NOT_REQUIRED')"),
        ),
        Index("ix_ai_insights_review_queue", "organization_id", "created_at", postgresql_where=text("review_status = 'PENDING_REVIEW'")),
        Index("ix_ai_insights_subject", "subject_type", "subject_id"),
    )


class AICallLog(Base, UUIDPrimaryKeyMixin, CreatedAtMixin, TenantMixin):
    """Every provider call attempt (including blocked/short-circuited ones). Append-only. Never stores raw prompts/PII."""

    __tablename__ = "ai_call_logs"

    user_id: Mapped[uuid.UUID | None] = _uuid_fk("users.id", nullable=True, ondelete="SET NULL")
    patient_id: Mapped[uuid.UUID | None] = _uuid_fk("patients.id", nullable=True)
    insight_id: Mapped[uuid.UUID | None] = _uuid_fk("ai_insights.id", nullable=True, ondelete="SET NULL")
    consent_id: Mapped[uuid.UUID | None] = _uuid_fk("patient_consents.id", nullable=True)
    kind: Mapped[AIInsightKind] = mapped_column(E(AIInsightKind))
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(64))
    prompt_version: Mapped[str] = mapped_column(String(32))
    input_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[AICallStatus] = mapped_column(E(AICallStatus))
    cache_hit: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    consent_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    pii_redaction_report: Mapped[Json] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))  # counts per entity type only
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(String(500))
    request_id: Mapped[str | None] = mapped_column(String(64))

    __table_args__ = (
        CheckConstraint(
            "status NOT IN ('SUCCESS','CACHE_HIT') OR patient_id IS NULL OR consent_verified",
            name="patient_data_requires_consent",
        ),
        Index("ix_ai_call_logs_org_time", "organization_id", "created_at"),
        Index("ix_ai_call_logs_patient", "patient_id", "created_at"),
    )


class Notification(Base, UUIDPrimaryKeyMixin, TimestampMixin, TenantMixin):
    __tablename__ = "notifications"

    user_id: Mapped[uuid.UUID | None] = _uuid_fk("users.id", nullable=True, ondelete="SET NULL")
    patient_id: Mapped[uuid.UUID | None] = _uuid_fk("patients.id", nullable=True)
    outbox_event_id: Mapped[uuid.UUID | None] = _uuid_fk("outbox_events.id", nullable=True, ondelete="SET NULL")
    channel: Mapped[NotificationChannel] = mapped_column(E(NotificationChannel))
    template: Mapped[str] = mapped_column(String(80))
    recipient_masked: Mapped[str] = mapped_column(String(120))
    subject: Mapped[str | None] = mapped_column(String(250))
    status: Mapped[NotificationStatus] = mapped_column(E(NotificationStatus), default=NotificationStatus.PENDING, server_default="PENDING")
    provider_message_id: Mapped[str | None] = mapped_column(String(120))
    attempts: Mapped[int] = mapped_column(SmallInteger, default=0, server_default="0")
    last_error: Mapped[str | None] = mapped_column(String(500))
    sent_at: Mapped[datetime | None] = mapped_column()
    payload: Mapped[Json] = mapped_column(JSONB, default=dict, server_default=text("'{}'::jsonb"))

    __table_args__ = (Index("ix_notifications_status", "status", "created_at"),)


__all__ = [n for n, v in list(globals().items()) if isinstance(v, type) and issubclass(v, Base) and v is not Base]
