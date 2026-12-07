"""Request-scoped tenant context propagated into PostgreSQL Row-Level Security via SET LOCAL."""
from contextvars import ContextVar
import uuid

_current_org_id: ContextVar[uuid.UUID | None] = ContextVar("current_org_id", default=None)
_is_super_admin: ContextVar[bool] = ContextVar("is_super_admin", default=False)


def set_tenant_context(org_id: uuid.UUID | None, *, is_super_admin: bool = False) -> None:
    _current_org_id.set(org_id)
    _is_super_admin.set(is_super_admin)


def clear_tenant_context() -> None:
    _current_org_id.set(None)
    _is_super_admin.set(False)


def get_current_org_id() -> uuid.UUID | None:
    return _current_org_id.get()


def is_super_admin_context() -> bool:
    return _is_super_admin.get()