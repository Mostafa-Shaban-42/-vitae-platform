"""initial schema: tenancy, RBAC, scheduling, appointments, waitlist, outbox, audit, EMR, billing, AI

Revision ID: 0001
Revises:
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
TZ = sa.DateTime(timezone=True)
JB = postgresql.JSONB(astext_type=sa.Text())
MONEY = sa.Numeric(12, 2)
NOW = sa.func.now()
EMPTY_JSON = sa.text("'{}'::jsonb")
ZERO_UUID = "'00000000-0000-0000-0000-000000000000'::uuid"


def S(n):
    return sa.String(n)


def c(name, type_, *, null=False, default=None):
    return sa.Column(name, type_, nullable=null, server_default=default)


def pk():
    return sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()"))


def fk(name, target, *, null=False, ondelete="RESTRICT"):
    return sa.Column(name, UUID, sa.ForeignKey(target, ondelete=ondelete), nullable=null)


def cr():
    return c("created_at", TZ, default=NOW)


def ts():
    return [cr(), c("updated_at", TZ, default=NOW)]


def deleted():
    return c("deleted_at", TZ, null=True)


def flag(name, default="true"):
    return c(name, sa.Boolean, default=sa.text(default))


def jb(name, null=False):
    return c(name, JB, null=null, default=None if null else EMPTY_JSON)


def table(name, *args, tenant=True):
    if tenant:
        args = (fk("organization_id", "organizations.id"), *args)
    op.create_table(name, *args)
    if tenant:
        op.create_index(f"ix_{name}_organization_id", name, ["organization_id"])


def ix(table_name, name, cols, *, unique=False, where=None):
    op.create_index(name, table_name, cols, unique=unique, postgresql_where=sa.text(where) if where else None)


def cfk(cols, refs):
    return sa.ForeignKeyConstraint(cols, refs)


def ck(expr, name):
    return sa.CheckConstraint(expr, name=name)


def uq(name, *cols):
    return sa.UniqueConstraint(*cols, name=name)


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    # ───────── tenancy ─────────
    op.create_table(
        "organizations", pk(), *ts(),
        c("name", S(200)), c("legal_name", S(250), null=True), c("slug", S(80)),
        c("country_code", S(2), default="EG"), c("default_timezone", S(64), default="Africa/Cairo"),
        c("default_locale", S(8), default="en"), c("currency", S(3), default="EGP"),
        flag("ai_enabled"), jb("settings"), flag("is_active"),
        sa.UniqueConstraint("slug"),
    )
    table(
        "branches", pk(), *ts(), deleted(),
        c("code", S(32)), c("name", S(200)), c("address_line", S(300), null=True), c("city", S(100), null=True),
        c("phone", S(32), null=True), c("email", S(254), null=True),
        c("timezone", S(64), default="Africa/Cairo"), flag("is_active"),
        uq("uq_branches_org_code", "organization_id", "code"), uq("uq_branches_org_id", "organization_id", "id"),
    )
    table(
        "specialties", pk(), *ts(),
        c("code", S(48)), c("name_en", S(150)), c("name_ar", S(150), null=True), c("description", sa.Text, null=True),
        flag("is_active"),
        uq("uq_specialties_org_code", "organization_id", "code"), uq("uq_specialties_org_id", "organization_id", "id"),
    )
    table(
        "branch_specialties", cr(),
        sa.Column("branch_id", UUID, sa.ForeignKey("branches.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("specialty_id", UUID, sa.ForeignKey("specialties.id", ondelete="CASCADE"), primary_key=True),
    )

    # ───────── identity & RBAC ─────────
    op.create_table(
        "permissions", pk(), cr(),
        c("code", S(80)), c("resource", S(48)), c("action", S(48)), c("description", S(250), null=True),
        sa.UniqueConstraint("code"),
    )
    op.create_table(
        "roles", pk(), *ts(),
        fk("organization_id", "organizations.id", null=True),
        c("name", S(64)), c("description", S(250), null=True), flag("is_system", "false"),
    )
    ix("roles", "ix_roles_organization_id", ["organization_id"])
    op.create_index("uq_roles_scope_name", "roles", [sa.text(f"coalesce(organization_id, {ZERO_UUID})"), "name"], unique=True)
    op.create_table(
        "role_permissions",
        sa.Column("role_id", UUID, sa.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("permission_id", UUID, sa.ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_table(
        "users", pk(), *ts(), deleted(),
        fk("organization_id", "organizations.id", null=True),
        c("email", postgresql.CITEXT()), c("password_hash", S(255)), c("full_name", S(200)),
        c("phone", S(32), null=True), c("locale", S(8), default="en"), flag("is_active"),
        c("email_verified_at", TZ, null=True), flag("mfa_enabled", "false"), c("mfa_secret_encrypted", sa.Text, null=True),
        c("failed_login_count", sa.Integer, default="0"), c("locked_until", TZ, null=True),
        c("last_login_at", TZ, null=True), c("token_version", sa.Integer, default="1"),
        sa.UniqueConstraint("email"),
    )
    ix("users", "ix_users_organization_id", ["organization_id"])
    op.create_table(
        "user_roles", pk(), cr(),
        fk("user_id", "users.id", ondelete="CASCADE"), fk("role_id", "roles.id"),
        fk("organization_id", "organizations.id", null=True), fk("branch_id", "branches.id", null=True),
        fk("granted_by_user_id", "users.id", null=True, ondelete="SET NULL"), c("expires_at", TZ, null=True),
    )
    ix("user_roles", "ix_user_roles_user_id", ["user_id"])
    op.create_index("uq_user_roles_grant", "user_roles", ["user_id", "role_id", sa.text(f"coalesce(branch_id, {ZERO_UUID})")], unique=True)
    op.create_table(
        "user_sessions", pk(), cr(),
        fk("user_id", "users.id", ondelete="CASCADE"), c("family_id", UUID), c("refresh_token_hash", S(64)),
        c("ip_address", postgresql.INET(), null=True), c("user_agent", S(400), null=True),
        c("last_used_at", TZ, null=True), c("expires_at", TZ), c("revoked_at", TZ, null=True),
        c("revoked_reason", S(64), null=True), fk("replaced_by_id", "user_sessions.id", null=True, ondelete="SET NULL"),
        sa.UniqueConstraint("refresh_token_hash"),
    )
    ix("user_sessions", "ix_user_sessions_user_id", ["user_id"])
    ix("user_sessions", "ix_user_sessions_family_id", ["family_id"])

    # ───────── patients & consent ─────────
    table(
        "patients", pk(), *ts(), deleted(),
        c("mrn", S(32)), fk("user_id", "users.id", null=True, ondelete="SET NULL"),
        c("first_name", S(100)), c("last_name", S(100)), c("date_of_birth", sa.Date),
        c("gender", S(32), default="UNSPECIFIED"), c("phone_e164", S(20), null=True), c("email", postgresql.CITEXT(), null=True),
        c("national_id_encrypted", sa.Text, null=True), c("national_id_hash", S(64), null=True), c("blood_type", S(4), null=True),
        c("preferred_language", S(8), default="en"), jb("address"), jb("emergency_contact"),
        fk("primary_branch_id", "branches.id", null=True), flag("is_active"), c("deceased_at", TZ, null=True),
        fk("merged_into_patient_id", "patients.id", null=True),
        uq("uq_patients_org_mrn", "organization_id", "mrn"), uq("uq_patients_org_id", "organization_id", "id"),
        uq("uq_patients_org_user", "organization_id", "user_id"),
    )
    ix("patients", "ix_patients_org_phone", ["organization_id", "phone_e164"])
    ix("patients", "ix_patients_org_national_id_hash", ["organization_id", "national_id_hash"])
    ix("patients", "ix_patients_org_name", ["organization_id", "last_name", "first_name"])
    table(
        "patient_consents", pk(), cr(),
        fk("patient_id", "patients.id"), c("consent_type", S(32)), c("status", S(32), default="GRANTED"),
        c("policy_version", S(32)), c("granted_at", TZ, default=NOW), c("revoked_at", TZ, null=True),
        c("expires_at", TZ, null=True), fk("captured_by_user_id", "users.id", null=True, ondelete="SET NULL"), jb("evidence"),
        ck("(status = 'REVOKED') = (revoked_at IS NOT NULL)", "revoked_consistent"),
    )
    ix("patient_consents", "ix_patient_consents_patient_id", ["patient_id"])
    ix("patient_consents", "uq_patient_consents_active", ["patient_id", "consent_type"], unique=True, where="status = 'GRANTED'")

    # ───────── doctors & scheduling ─────────
    table(
        "doctors", pk(), *ts(), deleted(),
        sa.Column("user_id", UUID, sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        c("branch_id", UUID), c("specialty_id", UUID), c("license_number", S(64)), c("title", S(40), null=True),
        c("bio", sa.Text, null=True), c("languages", postgresql.ARRAY(S(8)), default=sa.text("'{}'::varchar[]")),
        c("consultation_fee", MONEY, default="0"), c("follow_up_fee", MONEY, default="0"),
        c("default_slot_minutes", sa.SmallInteger, default="20"), c("max_daily_appointments", sa.SmallInteger, null=True),
        flag("accepts_new_patients"), flag("is_active"),
        sa.UniqueConstraint("user_id"),
        cfk(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"]),
        cfk(["organization_id", "specialty_id"], ["specialties.organization_id", "specialties.id"]),
        cfk(["branch_id", "specialty_id"], ["branch_specialties.branch_id", "branch_specialties.specialty_id"]),
        uq("uq_doctors_org_license", "organization_id", "license_number"), uq("uq_doctors_org_id", "organization_id", "id"),
        ck("default_slot_minutes BETWEEN 5 AND 240", "slot_minutes_range"),
        ck("consultation_fee >= 0 AND follow_up_fee >= 0", "fees_non_negative"),
    )
    ix("doctors", "ix_doctors_branch_specialty_active", ["branch_id", "specialty_id", "is_active"])
    table(
        "doctor_schedules", pk(), *ts(),
        fk("doctor_id", "doctors.id", ondelete="CASCADE"), c("day_of_week", sa.SmallInteger),
        c("start_time", sa.Time), c("end_time", sa.Time), c("slot_minutes", sa.SmallInteger),
        c("buffer_minutes", sa.SmallInteger, default="0"), c("valid_from", sa.Date, default=sa.func.current_date()),
        c("valid_to", sa.Date, null=True), flag("is_active"),
        ck("day_of_week BETWEEN 0 AND 6", "dow_range"), ck("end_time > start_time", "end_after_start"),
        ck("slot_minutes BETWEEN 5 AND 240 AND buffer_minutes BETWEEN 0 AND 120", "durations_valid"),
        ck("valid_to IS NULL OR valid_to >= valid_from", "validity_range"),
    )
    ix("doctor_schedules", "ix_doctor_schedules_doctor_dow", ["doctor_id", "day_of_week", "is_active"])
    table(
        "schedule_exceptions", pk(), cr(),
        fk("doctor_id", "doctors.id", null=True, ondelete="CASCADE"), fk("branch_id", "branches.id", null=True),
        c("kind", S(32)), c("starts_at", TZ), c("ends_at", TZ), c("reason", S(250), null=True),
        fk("created_by_user_id", "users.id", null=True, ondelete="SET NULL"),
        ck("ends_at > starts_at", "end_after_start"), ck("doctor_id IS NOT NULL OR branch_id IS NOT NULL", "has_scope"),
    )
    ix("schedule_exceptions", "ix_schedule_exceptions_doctor_range", ["doctor_id", "starts_at", "ends_at"])
    ix("schedule_exceptions", "ix_schedule_exceptions_branch_range", ["branch_id", "starts_at", "ends_at"])

    # ───────── appointments, waitlist, idempotency ─────────
    blocking = "status IN ('PENDING_CONFIRMATION', 'CONFIRMED', 'CHECKED_IN', 'IN_CONSULTATION', 'COMPLETED')"
    table(
        "appointments", pk(), *ts(),
        c("reference_code", S(20)), c("branch_id", UUID), c("doctor_id", UUID), c("patient_id", UUID), c("specialty_id", UUID),
        c("status", S(32)), c("source", S(32)), c("visit_type", S(32), default="IN_PERSON"),
        c("start_at", TZ), c("end_at", TZ), c("reason_for_visit", sa.Text, null=True), c("internal_notes", sa.Text, null=True),
        c("fee_amount", MONEY, default="0"), c("hold_expires_at", TZ, null=True),
        fk("booked_by_user_id", "users.id", null=True, ondelete="SET NULL"),
        c("confirmed_at", TZ, null=True), c("checked_in_at", TZ, null=True), c("consultation_started_at", TZ, null=True),
        c("completed_at", TZ, null=True), c("cancelled_at", TZ, null=True),
        fk("cancelled_by_user_id", "users.id", null=True, ondelete="SET NULL"), c("status_reason", S(500), null=True),
        fk("rescheduled_from_id", "appointments.id", null=True), fk("rescheduled_to_id", "appointments.id", null=True),
        c("version", sa.Integer, default="1"),
        sa.UniqueConstraint("reference_code"),
        cfk(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"]),
        cfk(["organization_id", "doctor_id"], ["doctors.organization_id", "doctors.id"]),
        cfk(["organization_id", "patient_id"], ["patients.organization_id", "patients.id"]),
        cfk(["organization_id", "specialty_id"], ["specialties.organization_id", "specialties.id"]),
        ck("status IN ('REQUESTED', 'PENDING_CONFIRMATION', 'CONFIRMED', 'CHECKED_IN', 'IN_CONSULTATION', 'COMPLETED', 'CANCELLED', 'RESCHEDULED', 'NO_SHOW', 'REJECTED', 'EXPIRED')", "status_valid"),
        ck("end_at > start_at", "end_after_start"),
        ck("status <> 'PENDING_CONFIRMATION' OR hold_expires_at IS NOT NULL", "hold_has_expiry"),
        ck("status NOT IN ('CANCELLED','REJECTED') OR status_reason IS NOT NULL", "reason_required"),
        postgresql.ExcludeConstraint(
            ("doctor_id", "="), (sa.text("tstzrange(start_at, end_at, '[)')"), "&&"),
            name="ex_appointments_doctor_no_overlap", using="gist", where=sa.text(blocking),
        ),
    )
    ix("appointments", "ix_appointments_status", ["status"])
    ix("appointments", "ix_appointments_org_doctor_start", ["organization_id", "doctor_id", "start_at"])
    op.create_index("ix_appointments_org_patient_start", "appointments", ["organization_id", "patient_id", sa.text("start_at DESC")])
    ix("appointments", "ix_appointments_branch_start", ["branch_id", "start_at"])
    ix("appointments", "ix_appointments_hold_expiry", ["hold_expires_at"], where="status = 'PENDING_CONFIRMATION'")
    table(
        "appointment_status_history", pk(), cr(),
        fk("appointment_id", "appointments.id"), c("from_status", S(32), null=True), c("to_status", S(32)),
        c("actor_type", S(32)), fk("actor_user_id", "users.id", null=True, ondelete="SET NULL"),
        c("reason", S(500), null=True), jb("metadata"),
    )
    ix("appointment_status_history", "ix_appointment_status_history_appointment_id", ["appointment_id"])
    table(
        "waitlist_entries", pk(), *ts(),
        c("branch_id", UUID), c("patient_id", UUID), c("specialty_id", UUID), c("doctor_id", UUID, null=True),
        c("status", S(32), default="ACTIVE"), c("earliest_date", sa.Date), c("latest_date", sa.Date),
        c("preferred_days", postgresql.ARRAY(sa.SmallInteger), default=sa.text("'{}'::smallint[]")),
        c("preferred_start_time", sa.Time, null=True), c("preferred_end_time", sa.Time, null=True),
        c("priority", sa.SmallInteger, default="0"), c("offer_count", sa.SmallInteger, default="0"),
        c("expires_at", TZ, null=True), fk("fulfilled_appointment_id", "appointments.id", null=True),
        cfk(["organization_id", "branch_id"], ["branches.organization_id", "branches.id"]),
        cfk(["organization_id", "patient_id"], ["patients.organization_id", "patients.id"]),
        cfk(["organization_id", "specialty_id"], ["specialties.organization_id", "specialties.id"]),
        cfk(["organization_id", "doctor_id"], ["doctors.organization_id", "doctors.id"]),
        ck("latest_date >= earliest_date", "date_range"),
        ck("(preferred_start_time IS NULL) = (preferred_end_time IS NULL)", "time_window_pair"),
    )
    ix("waitlist_entries", "ix_waitlist_match", ["organization_id", "branch_id", "specialty_id", "priority", "created_at"], where="status = 'ACTIVE'")
    op.create_index(
        "uq_waitlist_patient_active", "waitlist_entries",
        ["patient_id", "specialty_id", sa.text(f"coalesce(doctor_id, {ZERO_UUID})")],
        unique=True, postgresql_where=sa.text("status IN ('ACTIVE','OFFERED')"),
    )
    table(
        "waitlist_offers", pk(), *ts(),
        fk("waitlist_entry_id", "waitlist_entries.id", ondelete="CASCADE"),
        fk("source_appointment_id", "appointments.id", null=True), fk("doctor_id", "doctors.id"),
        c("slot_start", TZ), c("slot_end", TZ), c("status", S(32), default="PENDING"), c("token_hash", S(64)),
        c("offered_at", TZ, default=NOW), c("expires_at", TZ), c("responded_at", TZ, null=True),
        fk("resulting_appointment_id", "appointments.id", null=True),
        sa.UniqueConstraint("token_hash"),
        ck("slot_end > slot_start AND expires_at > offered_at", "ranges_valid"),
    )
    ix("waitlist_offers", "ix_waitlist_offers_waitlist_entry_id", ["waitlist_entry_id"])
    ix("waitlist_offers", "uq_waitlist_offers_live_slot", ["doctor_id", "slot_start"], unique=True, where="status = 'PENDING'")
    ix("waitlist_offers", "ix_waitlist_offers_expiry", ["expires_at"], where="status = 'PENDING'")
    op.create_table(
        "idempotency_keys", pk(), cr(),
        fk("user_id", "users.id", ondelete="CASCADE"), fk("organization_id", "organizations.id", null=True),
        c("scope", S(120)), c("key", S(128)), c("request_hash", S(64)), c("response_status", sa.SmallInteger, null=True),
        c("response_body", JB, null=True), c("resource_type", S(64), null=True), c("resource_id", UUID, null=True),
        c("locked_at", TZ, default=NOW), c("completed_at", TZ, null=True), c("expires_at", TZ),
        uq("uq_idempotency_user_scope_key", "user_id", "scope", "key"),
    )
    ix("idempotency_keys", "ix_idempotency_expires", ["expires_at"])

    # ───────── outbox & audit ─────────
    op.create_table(
        "outbox_events", pk(), cr(),
        sa.Column("seq", sa.BigInteger, sa.Identity(always=True), nullable=False),
        fk("organization_id", "organizations.id", null=True), c("aggregate_type", S(64)), c("aggregate_id", UUID),
        c("event_type", S(96)), c("payload", JB), jb("headers"), c("dedupe_key", S(160), null=True),
        c("status", S(32), default="PENDING"), c("attempts", sa.SmallInteger, default="0"),
        c("max_attempts", sa.SmallInteger, default="8"), c("available_at", TZ, default=NOW),
        c("locked_by", S(80), null=True), c("locked_at", TZ, null=True), c("processed_at", TZ, null=True),
        c("last_error", sa.Text, null=True),
        sa.UniqueConstraint("seq"), sa.UniqueConstraint("dedupe_key"),
        ck("status IN ('PENDING', 'PROCESSING', 'PROCESSED', 'FAILED', 'DEAD')", "status_valid"),
        ck("attempts <= max_attempts + 1", "attempts_bounded"),
    )
    ix("outbox_events", "ix_outbox_relay_queue", ["available_at", "seq"], where="status IN ('PENDING','FAILED')")
    ix("outbox_events", "ix_outbox_aggregate", ["aggregate_type", "aggregate_id"])
    op.create_table(
        "audit_logs",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("seq", sa.BigInteger, sa.Identity(always=True), nullable=False),
        c("occurred_at", TZ, default=NOW), c("organization_id", UUID, null=True), c("branch_id", UUID, null=True),
        c("chain_key", UUID, default=sa.text(ZERO_UUID)), c("category", S(32)), c("action", S(80)), c("actor_type", S(32)),
        c("actor_user_id", UUID, null=True), c("actor_role", S(64), null=True), c("resource_type", S(64), null=True),
        c("resource_id", UUID, null=True), c("patient_id", UUID, null=True), c("before_state", JB, null=True),
        c("after_state", JB, null=True), flag("success"), c("ip_address", postgresql.INET(), null=True),
        c("user_agent", S(400), null=True), c("session_id", UUID, null=True), c("request_id", S(64), null=True),
        jb("metadata"), c("prev_hash", S(64), null=True), c("row_hash", S(64), null=True),
        sa.UniqueConstraint("seq"),
    )
    ix("audit_logs", "ix_audit_logs_organization_id", ["organization_id"])
    ix("audit_logs", "ix_audit_chain", ["chain_key", "seq"])
    ix("audit_logs", "ix_audit_resource", ["resource_type", "resource_id", "occurred_at"])
    ix("audit_logs", "ix_audit_patient", ["patient_id", "occurred_at"])
    ix("audit_logs", "ix_audit_actor", ["actor_user_id", "occurred_at"])
    ix("audit_logs", "ix_audit_org_time", ["organization_id", "occurred_at"])
    table(
        "medical_record_access_logs", pk(),
        c("occurred_at", TZ, default=NOW), fk("patient_id", "patients.id"), fk("accessed_by_user_id", "users.id"),
        c("access_type", S(32)), c("purpose", S(32)), c("resource_type", S(64)), c("resource_id", UUID, null=True),
        flag("break_glass", "false"), c("justification", S(500), null=True), c("ip_address", postgresql.INET(), null=True),
        c("session_id", UUID, null=True),
        ck("NOT break_glass OR (justification IS NOT NULL AND length(justification) >= 10)", "break_glass_justified"),
    )
    ix("medical_record_access_logs", "ix_medical_record_access_logs_patient_id", ["patient_id"])
    ix("medical_record_access_logs", "ix_mral_patient_time", ["patient_id", "occurred_at"])
    ix("medical_record_access_logs", "ix_mral_user_time", ["accessed_by_user_id", "occurred_at"])
    ix("medical_record_access_logs", "ix_mral_break_glass", ["organization_id", "occurred_at"], where="break_glass")

    # ───────── AI insights (before EMR tables that reference them) ─────────
    table(
        "ai_insights", pk(), *ts(),
        fk("branch_id", "branches.id", null=True), fk("patient_id", "patients.id", null=True),
        c("kind", S(32)), c("subject_type", S(48), null=True), c("subject_id", UUID, null=True),
        c("input_hash", S(64)), c("prompt_version", S(32)), c("provider", S(32)), c("model", S(64)), c("output", JB),
        c("output_schema_version", S(16), default="1"), c("review_status", S(32), default="PENDING_REVIEW"),
        flag("requires_human_review"), fk("reviewed_by_user_id", "users.id", null=True, ondelete="SET NULL"),
        c("reviewed_at", TZ, null=True), c("review_notes", S(1000), null=True), c("edited_output", JB, null=True),
        c("applied_resource_type", S(64), null=True), c("applied_resource_id", UUID, null=True),
        fk("generated_by_user_id", "users.id", null=True, ondelete="SET NULL"), flag("is_forecast", "false"),
        c("horizon_start", TZ, null=True), c("horizon_end", TZ, null=True), c("point_estimate", sa.Numeric(14, 4), null=True),
        c("lower_bound", sa.Numeric(14, 4), null=True), c("upper_bound", sa.Numeric(14, 4), null=True),
        c("confidence_level", sa.Numeric(4, 3), null=True), c("expires_at", TZ, null=True),
        ck("review_status IN ('PENDING_REVIEW', 'APPROVED', 'REJECTED', 'NOT_REQUIRED', 'SUPERSEDED')", "review_status_valid"),
        ck("kind NOT IN ('CLINICAL_SUMMARY','VISIT_NOTE_DRAFT','LAB_EXTRACTION') OR (requires_human_review AND review_status <> 'NOT_REQUIRED')", "clinical_requires_review"),
        ck("NOT requires_human_review OR review_status <> 'NOT_REQUIRED'", "review_flag_consistent"),
        ck("review_status NOT IN ('APPROVED','REJECTED') OR NOT requires_human_review OR (reviewed_by_user_id IS NOT NULL AND reviewed_at IS NOT NULL)", "decision_has_reviewer"),
        ck("applied_resource_id IS NULL OR review_status = 'APPROVED' OR NOT requires_human_review", "applied_only_if_approved"),
        ck("NOT is_forecast OR (point_estimate IS NOT NULL AND lower_bound IS NOT NULL AND upper_bound IS NOT NULL AND confidence_level IS NOT NULL AND lower_bound <= point_estimate AND point_estimate <= upper_bound AND confidence_level > 0 AND confidence_level < 1 AND horizon_start IS NOT NULL AND horizon_end IS NOT NULL)", "forecast_has_uncertainty"),
        ck("is_forecast OR kind NOT IN ('DEMAND_FORECAST','NO_SHOW_RISK','PEAK_HOURS','DOCTOR_UTILIZATION')", "forecast_kinds_flagged"),
    )
    ix("ai_insights", "ix_ai_insights_patient_id", ["patient_id"])
    ix("ai_insights", "uq_ai_insights_cache", ["organization_id", "kind", "input_hash", "prompt_version"], unique=True,
       where="review_status IN ('PENDING_REVIEW','APPROVED','NOT_REQUIRED')")
    ix("ai_insights", "ix_ai_insights_review_queue", ["organization_id", "created_at"], where="review_status = 'PENDING_REVIEW'")
    ix("ai_insights", "ix_ai_insights_subject", ["subject_type", "subject_id"])

    # ───────── EMR ─────────
    table(
        "allergies", pk(), *ts(), deleted(),
        fk("patient_id", "patients.id"), c("substance", S(200)), c("category", S(32)), c("reaction", S(300), null=True),
        c("severity", S(32)), c("onset_date", sa.Date, null=True), flag("is_active"), c("notes", sa.Text, null=True),
        fk("recorded_by_user_id", "users.id", null=True, ondelete="SET NULL"),
    )
    ix("allergies", "ix_allergies_patient_id", ["patient_id"])
    table(
        "chronic_conditions", pk(), *ts(), deleted(),
        fk("patient_id", "patients.id"), c("name", S(200)), c("icd10_code", S(12), null=True), c("status", S(32), default="ACTIVE"),
        c("diagnosed_on", sa.Date, null=True), c("resolved_on", sa.Date, null=True), c("notes", sa.Text, null=True),
        fk("recorded_by_user_id", "users.id", null=True, ondelete="SET NULL"),
    )
    ix("chronic_conditions", "ix_chronic_conditions_patient_id", ["patient_id"])
    table(
        "patient_medications", pk(), *ts(), deleted(),
        fk("patient_id", "patients.id"), c("name", S(200)), c("dose", S(100), null=True), c("route", S(50), null=True),
        c("frequency", S(100), null=True), c("status", S(32), default="ACTIVE"), c("started_on", sa.Date, null=True),
        c("stopped_on", sa.Date, null=True), fk("prescribed_by_doctor_id", "doctors.id", null=True), c("notes", sa.Text, null=True),
    )
    ix("patient_medications", "ix_patient_medications_patient_id", ["patient_id"])
    table(
        "visits", pk(), *ts(),
        fk("branch_id", "branches.id"), fk("patient_id", "patients.id"), fk("doctor_id", "doctors.id"),
        sa.Column("appointment_id", UUID, sa.ForeignKey("appointments.id", ondelete="SET NULL"), nullable=True),
        c("status", S(32), default="OPEN"), c("started_at", TZ, default=NOW), c("ended_at", TZ, null=True),
        c("chief_complaint", sa.Text, null=True), c("history_of_present_illness", sa.Text, null=True),
        c("examination", sa.Text, null=True), c("assessment", sa.Text, null=True), c("plan", sa.Text, null=True),
        jb("vitals"), flag("ai_assisted", "false"), fk("source_insight_id", "ai_insights.id", null=True, ondelete="SET NULL"),
        fk("signed_by_doctor_id", "doctors.id", null=True), c("signed_at", TZ, null=True),
        fk("amends_visit_id", "visits.id", null=True), c("version", sa.Integer, default="1"),
        sa.UniqueConstraint("appointment_id"),
        ck("status = 'OPEN' OR (signed_by_doctor_id IS NOT NULL AND signed_at IS NOT NULL)", "signed_has_signer"),
    )
    ix("visits", "ix_visits_patient_id", ["patient_id"])
    op.create_index("ix_visits_patient_started", "visits", ["patient_id", sa.text("started_at DESC")])
    table(
        "diagnoses", pk(), *ts(),
        fk("visit_id", "visits.id", ondelete="CASCADE"), fk("patient_id", "patients.id"),
        c("icd10_code", S(12), null=True), c("description", S(400)), c("diagnosis_type", S(32), default="PRIMARY"),
        fk("diagnosed_by_doctor_id", "doctors.id"),
    )
    ix("diagnoses", "ix_diagnoses_visit_id", ["visit_id"])
    ix("diagnoses", "ix_diagnoses_patient_id", ["patient_id"])
    table(
        "medical_documents", pk(), *ts(), deleted(),
        fk("patient_id", "patients.id"), fk("visit_id", "visits.id", null=True, ondelete="SET NULL"),
        fk("uploaded_by_user_id", "users.id"), c("document_type", S(32)), c("title", S(250)), c("storage_key", S(500)),
        c("mime_type", S(100)), c("size_bytes", sa.BigInteger), c("sha256", S(64)),
        c("ocr_status", S(32), default="NOT_REQUESTED"), c("ocr_text", sa.Text, null=True),
        c("ocr_confidence", sa.Numeric(5, 4), null=True), c("ocr_completed_at", TZ, null=True),
        c("verification_status", S(32), default="UNVERIFIED"), fk("verified_by_doctor_id", "doctors.id", null=True),
        c("verified_at", TZ, null=True), c("rejection_reason", S(400), null=True),
        sa.UniqueConstraint("storage_key"),
        ck("size_bytes > 0", "size_positive"),
        ck("verification_status = 'UNVERIFIED' OR (verified_by_doctor_id IS NOT NULL AND verified_at IS NOT NULL)", "verified_has_verifier"),
    )
    ix("medical_documents", "ix_medical_documents_patient_id", ["patient_id"])
    op.create_index("ix_medical_documents_patient_created", "medical_documents", ["patient_id", sa.text("created_at DESC")])
    ix("medical_documents", "ix_medical_documents_sha256", ["organization_id", "sha256"])
    table(
        "lab_results", pk(), *ts(),
        fk("patient_id", "patients.id"), fk("visit_id", "visits.id", null=True, ondelete="SET NULL"),
        fk("document_id", "medical_documents.id", null=True, ondelete="SET NULL"),
        c("test_code", S(32), null=True), c("test_name", S(200)), c("value_numeric", sa.Numeric(14, 4), null=True),
        c("value_text", S(200), null=True), c("unit", S(32), null=True), c("reference_low", sa.Numeric(14, 4), null=True),
        c("reference_high", sa.Numeric(14, 4), null=True), c("flag", S(32), null=True), c("collected_at", TZ, null=True),
        c("resulted_at", TZ, null=True), c("lab_name", S(200), null=True), c("source", S(32), default="MANUAL"),
        fk("extraction_insight_id", "ai_insights.id", null=True, ondelete="SET NULL"),
        c("verification_status", S(32), default="UNVERIFIED"), fk("verified_by_doctor_id", "doctors.id", null=True),
        c("verified_at", TZ, null=True),
        ck("value_numeric IS NOT NULL OR value_text IS NOT NULL", "has_value"),
        ck("verification_status = 'UNVERIFIED' OR (verified_by_doctor_id IS NOT NULL AND verified_at IS NOT NULL)", "verified_has_verifier"),
    )
    ix("lab_results", "ix_lab_results_patient_id", ["patient_id"])
    op.create_index("ix_lab_results_patient_test", "lab_results", ["patient_id", "test_code", sa.text("collected_at DESC")])
    table(
        "prescriptions", pk(), *ts(),
        fk("visit_id", "visits.id"), fk("patient_id", "patients.id"), fk("doctor_id", "doctors.id"),
        c("status", S(32), default="DRAFT"), c("issued_at", TZ, null=True), c("valid_until", sa.Date, null=True),
        c("notes", sa.Text, null=True),
        ck("status <> 'ISSUED' OR issued_at IS NOT NULL", "issued_has_timestamp"),
    )
    ix("prescriptions", "ix_prescriptions_visit_id", ["visit_id"])
    ix("prescriptions", "ix_prescriptions_patient_id", ["patient_id"])
    table(
        "prescription_items", pk(),
        fk("prescription_id", "prescriptions.id", ondelete="CASCADE"), c("medication_name", S(200)), c("dose", S(100)),
        c("route", S(50), null=True), c("frequency", S(100)), c("duration_days", sa.SmallInteger, null=True),
        c("quantity", sa.Integer, null=True), c("instructions", S(500), null=True), c("sort_order", sa.SmallInteger, default="0"),
    )
    ix("prescription_items", "ix_prescription_items_prescription_id", ["prescription_id"])
    table(
        "timeline_events", pk(), cr(),
        fk("patient_id", "patients.id"), c("event_type", S(32)), c("occurred_at", TZ), c("title", S(250)),
        c("summary", sa.Text, null=True), c("source_type", S(64)), c("source_id", UUID), c("actor_user_id", UUID, null=True),
        flag("is_clinical"), jb("payload"),
        uq("uq_timeline_source_event", "source_type", "source_id", "event_type"),
    )
    ix("timeline_events", "ix_timeline_events_patient_id", ["patient_id"])
    op.create_index("ix_timeline_patient_time", "timeline_events", ["patient_id", sa.text("occurred_at DESC")])

    # ───────── billing ─────────
    table(
        "invoices", pk(), *ts(),
        c("invoice_number", S(32)), fk("branch_id", "branches.id"), fk("patient_id", "patients.id"),
        fk("appointment_id", "appointments.id", null=True), fk("visit_id", "visits.id", null=True),
        c("status", S(32), default="DRAFT"), c("currency", S(3), default="EGP"),
        c("subtotal", MONEY, default="0"), c("discount_total", MONEY, default="0"), c("tax_total", MONEY, default="0"),
        c("total", MONEY, default="0"), c("amount_paid", MONEY, default="0"), c("amount_refunded", MONEY, default="0"),
        sa.Column("balance_due", MONEY, sa.Computed("total - amount_paid + amount_refunded", persisted=True), nullable=False),
        c("discount_reason", S(300), null=True), fk("discount_approved_by_user_id", "users.id", null=True, ondelete="SET NULL"),
        c("issued_at", TZ, null=True), c("due_date", sa.Date, null=True), c("paid_at", TZ, null=True),
        c("voided_at", TZ, null=True), c("void_reason", S(300), null=True), c("notes", sa.Text, null=True),
        fk("created_by_user_id", "users.id", null=True, ondelete="SET NULL"), c("version", sa.Integer, default="1"),
        uq("uq_invoices_org_number", "organization_id", "invoice_number"),
        ck("status IN ('DRAFT', 'ISSUED', 'PARTIALLY_PAID', 'PAID', 'VOID', 'PARTIALLY_REFUNDED', 'REFUNDED')", "status_valid"),
        ck("subtotal >= 0 AND discount_total >= 0 AND tax_total >= 0 AND total >= 0", "amounts_non_negative"),
        ck("amount_paid >= 0 AND amount_refunded >= 0 AND amount_refunded <= amount_paid", "paid_refunded_valid"),
        ck("discount_total <= subtotal", "discount_within_subtotal"),
        ck("total = subtotal - discount_total + tax_total", "total_consistent"),
        ck("discount_total = 0 OR discount_reason IS NOT NULL", "discount_needs_reason"),
    )
    ix("invoices", "ix_invoices_patient_id", ["patient_id"])
    ix("invoices", "ix_invoices_branch_issued", ["branch_id", "issued_at"])
    ix("invoices", "ix_invoices_status", ["organization_id", "status"])
    table(
        "invoice_items", pk(),
        fk("invoice_id", "invoices.id", ondelete="CASCADE"), c("item_code", S(48), null=True), c("description", S(300)),
        c("quantity", sa.Numeric(10, 2), default="1"), c("unit_price", MONEY), c("discount_amount", MONEY, default="0"),
        c("tax_rate", sa.Numeric(5, 4), default="0"), c("line_total", MONEY),
        ck("quantity > 0 AND unit_price >= 0 AND discount_amount >= 0 AND tax_rate BETWEEN 0 AND 1", "values_valid"),
    )
    ix("invoice_items", "ix_invoice_items_invoice_id", ["invoice_id"])
    table(
        "payments", pk(), *ts(),
        fk("invoice_id", "invoices.id"), c("amount", MONEY), c("currency", S(3), default="EGP"), c("method", S(32)),
        c("status", S(32), default="COMPLETED"), c("external_reference", S(120), null=True),
        c("idempotency_key", S(128), null=True), c("paid_at", TZ, default=NOW),
        fk("received_by_user_id", "users.id", null=True, ondelete="SET NULL"), c("notes", S(300), null=True),
        ck("amount > 0", "amount_positive"), uq("uq_payments_org_idem", "organization_id", "idempotency_key"),
    )
    ix("payments", "ix_payments_invoice_id", ["invoice_id"])
    table(
        "refunds", pk(), *ts(),
        fk("payment_id", "payments.id"), fk("invoice_id", "invoices.id"), c("amount", MONEY), c("reason", S(400)),
        c("status", S(32), default="PENDING"), fk("requested_by_user_id", "users.id"),
        fk("approved_by_user_id", "users.id", null=True), c("refunded_at", TZ, null=True),
        ck("amount > 0", "amount_positive"),
        ck("status <> 'COMPLETED' OR (approved_by_user_id IS NOT NULL AND refunded_at IS NOT NULL AND approved_by_user_id <> requested_by_user_id)", "four_eyes_approval"),
    )
    ix("refunds", "ix_refunds_payment_id", ["payment_id"])
    ix("refunds", "ix_refunds_invoice_id", ["invoice_id"])
    table(
        "daily_branch_metrics", pk(), *ts(),
        fk("branch_id", "branches.id"), fk("doctor_id", "doctors.id", null=True), c("metric_date", sa.Date),
        c("appointments_booked", sa.Integer, default="0"), c("appointments_completed", sa.Integer, default="0"),
        c("appointments_cancelled", sa.Integer, default="0"), c("appointments_no_show", sa.Integer, default="0"),
        c("booked_minutes", sa.Integer, default="0"), c("available_minutes", sa.Integer, default="0"),
        c("revenue_collected", MONEY, default="0"), jb("hourly_distribution"),
    )
    op.create_index("uq_daily_metrics_scope", "daily_branch_metrics", ["branch_id", "metric_date", sa.text(f"coalesce(doctor_id, {ZERO_UUID})")], unique=True)

    # ───────── AI call log & notifications ─────────
    table(
        "ai_call_logs", pk(), cr(),
        fk("user_id", "users.id", null=True, ondelete="SET NULL"), fk("patient_id", "patients.id", null=True),
        fk("insight_id", "ai_insights.id", null=True, ondelete="SET NULL"), fk("consent_id", "patient_consents.id", null=True),
        c("kind", S(32)), c("provider", S(32)), c("model", S(64)), c("prompt_version", S(32)), c("input_hash", S(64)),
        c("status", S(32)), flag("cache_hit", "false"), flag("consent_verified", "false"), jb("pii_redaction_report"),
        c("input_tokens", sa.Integer, null=True), c("output_tokens", sa.Integer, null=True), c("latency_ms", sa.Integer, null=True),
        c("error_code", S(64), null=True), c("error_message", S(500), null=True), c("request_id", S(64), null=True),
        ck("status NOT IN ('SUCCESS','CACHE_HIT') OR patient_id IS NULL OR consent_verified", "patient_data_requires_consent"),
    )
    ix("ai_call_logs", "ix_ai_call_logs_org_time", ["organization_id", "created_at"])
    ix("ai_call_logs", "ix_ai_call_logs_patient", ["patient_id", "created_at"])
    table(
        "notifications", pk(), *ts(),
        fk("user_id", "users.id", null=True, ondelete="SET NULL"), fk("patient_id", "patients.id", null=True),
        fk("outbox_event_id", "outbox_events.id", null=True, ondelete="SET NULL"),
        c("channel", S(32)), c("template", S(80)), c("recipient_masked", S(120)), c("subject", S(250), null=True),
        c("status", S(32), default="PENDING"), c("provider_message_id", S(120), null=True),
        c("attempts", sa.SmallInteger, default="0"), c("last_error", S(500), null=True), c("sent_at", TZ, null=True),
        jb("payload"),
    )
    ix("notifications", "ix_notifications_status", ["status", "created_at"])


def downgrade() -> None:
    for t in (
        "notifications", "ai_call_logs", "daily_branch_metrics", "refunds", "payments", "invoice_items", "invoices",
        "timeline_events", "prescription_items", "prescriptions", "lab_results", "medical_documents", "diagnoses",
        "visits", "patient_medications", "chronic_conditions", "allergies", "ai_insights", "medical_record_access_logs",
        "audit_logs", "outbox_events", "idempotency_keys", "waitlist_offers", "waitlist_entries",
        "appointment_status_history", "appointments", "schedule_exceptions", "doctor_schedules", "doctors",
        "patient_consents", "patients", "user_sessions", "user_roles", "users", "role_permissions", "roles",
        "permissions", "branch_specialties", "specialties", "branches", "organizations",
    ):
        op.drop_table(t)
