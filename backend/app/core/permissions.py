"""Permission catalogue + system role matrix, and an idempotent DB synchroniser."""
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.enums import RoleName

PERMISSIONS: dict[str, str] = {
    "org:manage": "Manage organisation settings",
    "branch:manage": "Create/update branches",
    "specialty:manage": "Manage specialties",
    "user:manage": "Manage staff users",
    "role:manage": "Manage roles and permissions",
    "doctor:manage": "Manage doctor profiles",
    "schedule:manage": "Manage doctor schedules and exceptions",
    "schedule:read": "Read schedules and slots",
    "patient:create": "Register patients",
    "patient:read": "Read patient demographics",
    "patient:update": "Update patient demographics",
    "patient:read_own": "Read own patient profile",
    "consent:manage": "Record or revoke consent on behalf of patients",
    "consent:manage_own": "Manage own consent",
    "appointment:create": "Book appointments for patients",
    "appointment:create_own": "Book own appointments",
    "appointment:read": "Read appointments",
    "appointment:read_own": "Read own appointments",
    "appointment:confirm": "Confirm appointments",
    "appointment:reject": "Reject appointments",
    "appointment:cancel": "Cancel appointments",
    "appointment:cancel_own": "Cancel own appointments",
    "appointment:reschedule": "Reschedule appointments",
    "appointment:reschedule_own": "Reschedule own appointments",
    "appointment:check_in": "Check patients in",
    "appointment:start_consultation": "Start consultation",
    "appointment:complete": "Complete consultation",
    "appointment:mark_no_show": "Mark no-show",
    "waitlist:manage": "Manage waitlist",
    "waitlist:join_own": "Join waitlist as patient",
    "emr:read": "Read medical records",
    "emr:read_own": "Read own medical record",
    "emr:write": "Write medical records",
    "emr:sign": "Sign visit notes and prescriptions",
    "emr:break_glass": "Emergency access to records outside care relationship",
    "document:upload": "Upload medical documents",
    "document:verify": "Verify OCR-extracted documents and lab values",
    "billing:read": "Read invoices and payments",
    "billing:read_own": "Read own invoices",
    "billing:invoice": "Create and issue invoices",
    "billing:payment": "Record payments",
    "billing:discount": "Apply discounts",
    "billing:refund_request": "Request refunds",
    "billing:refund_approve": "Approve refunds",
    "report:branch_revenue": "View branch revenue reports",
    "audit:read": "Read audit trail",
    "ai:appointment_assistant": "Use the AI appointment assistant",
    "ai:clinical_assistant": "Use the AI clinical assistant",
    "ai:review": "Approve or reject AI drafts",
    "ai:operational_intelligence": "View AI operational insights",
}

_ALL = set(PERMISSIONS)
_STAFF_BASE = {"schedule:read", "patient:read", "appointment:read"}

ROLE_PERMISSIONS: dict[RoleName, set[str]] = {
    RoleName.SUPER_ADMIN: _ALL,
    RoleName.CLINIC_ADMIN: _ALL - {"emr:break_glass", "ai:review", "emr:sign"},
    RoleName.RECEPTIONIST: _STAFF_BASE
    | {
        "patient:create", "patient:update", "consent:manage", "appointment:create", "appointment:confirm",
        "appointment:reject", "appointment:cancel", "appointment:reschedule", "appointment:check_in",
        "appointment:mark_no_show", "waitlist:manage", "billing:read", "billing:invoice", "billing:payment",
        "ai:appointment_assistant",
    },
    RoleName.DOCTOR: _STAFF_BASE
    | {
        "appointment:start_consultation", "appointment:complete", "appointment:reschedule", "emr:read",
        "emr:write", "emr:sign", "emr:break_glass", "document:upload", "document:verify", "ai:clinical_assistant",
        "ai:review", "ai:operational_intelligence", "waitlist:manage",
    },
    RoleName.NURSE: _STAFF_BASE
    | {"appointment:check_in", "emr:read", "emr:write", "document:upload", "ai:clinical_assistant"},
    RoleName.ACCOUNTANT: {
        "patient:read", "appointment:read", "billing:read", "billing:invoice", "billing:payment",
        "billing:discount", "billing:refund_request", "billing:refund_approve", "report:branch_revenue",
    },
    RoleName.PATIENT: {
        "patient:read_own", "appointment:create_own", "appointment:read_own", "appointment:cancel_own",
        "appointment:reschedule_own", "waitlist:join_own", "emr:read_own", "billing:read_own",
        "consent:manage_own", "ai:appointment_assistant", "schedule:read",
    },
}

# Permission required to move an appointment INTO a target status (staff path). Patients use *_own variants.
TRANSITION_PERMISSIONS: dict[str, tuple[str, str | None]] = {
    "PENDING_CONFIRMATION": ("appointment:create", "appointment:create_own"),
    "CONFIRMED": ("appointment:confirm", None),
    "REJECTED": ("appointment:reject", None),
    "CANCELLED": ("appointment:cancel", "appointment:cancel_own"),
    "RESCHEDULED": ("appointment:reschedule", "appointment:reschedule_own"),
    "CHECKED_IN": ("appointment:check_in", None),
    "IN_CONSULTATION": ("appointment:start_consultation", None),
    "COMPLETED": ("appointment:complete", None),
    "NO_SHOW": ("appointment:mark_no_show", None),
}


async def sync_rbac(session: AsyncSession) -> None:
    """Idempotently upsert permissions, system roles and role->permission grants."""
    from app.db.models import Permission, Role, RolePermission

    for code, description in PERMISSIONS.items():
        resource, _, action = code.partition(":")
        await session.execute(
            pg_insert(Permission)
            .values(code=code, resource=resource, action=action, description=description)
            .on_conflict_do_update(index_elements=["code"], set_={"description": description})
        )
    perm_ids = {p.code: p.id for p in (await session.execute(select(Permission))).scalars()}

    for role_name, codes in ROLE_PERMISSIONS.items():
        role = (
            await session.execute(
                select(Role).where(Role.organization_id.is_(None), Role.name == role_name.value)
            )
        ).scalar_one_or_none()
        if role is None:
            role = Role(name=role_name.value, description=f"System role {role_name.value}", is_system=True)
            session.add(role)
            await session.flush()
        for code in codes:
            await session.execute(
                pg_insert(RolePermission)
                .values(role_id=role.id, permission_id=perm_ids[code])
                .on_conflict_do_nothing()
            )
        await session.execute(
            RolePermission.__table__.delete().where(
                RolePermission.role_id == role.id,
                RolePermission.permission_id.not_in([perm_ids[c] for c in codes]),
            )
        )
    await session.commit()
