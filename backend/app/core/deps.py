"""FastAPI dependencies for authentication, permission-based RBAC, and tenant isolation."""
from dataclasses import dataclass
import uuid

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AuthenticationError, PermissionDeniedError
from app.core.security import decode_access_token
from app.core.tenancy import set_tenant_context
from app.db.enums import RoleName
from app.db.models import User
from app.db.session import apply_rls_context, get_db_session

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentPrincipal:
    user_id: uuid.UUID
    organization_id: uuid.UUID | None
    session_id: uuid.UUID
    roles: frozenset[str]
    permissions: frozenset[str]
    ip_address: str | None
    user_agent: str | None

    @property
    def is_super_admin(self) -> bool:
        return RoleName.SUPER_ADMIN.value in self.roles

    def has_permission(self, code: str) -> bool:
        return self.is_super_admin or code in self.permissions


async def get_current_principal(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    x_org_id: str | None = Header(default=None, alias="X-Organization-ID"),
    session: AsyncSession = Depends(get_db_session),
) -> CurrentPrincipal:
    token = creds.credentials if creds else request.cookies.get("vitae_access_token")
    if not token:
        raise AuthenticationError("Authentication credentials were not provided.")

    payload = decode_access_token(token)
    user_id = uuid.UUID(payload["sub"])
    session_id = uuid.UUID(payload["sid"])
    roles = frozenset(payload.get("roles", []))
    permissions = frozenset(payload.get("perms", []))
    is_super = RoleName.SUPER_ADMIN.value in roles

    token_org = uuid.UUID(payload["org"]) if payload.get("org") else None
    effective_org = token_org
    if is_super and x_org_id:
        effective_org = uuid.UUID(x_org_id)

    # Verify user is still active and token_version matches (instant revocation support)
    result = await session.execute(
        select(User.is_active, User.token_version, User.deleted_at).where(User.id == user_id)
    )
    row = result.one_or_none()
    if row is None or not row.is_active or row.deleted_at is not None:
        raise AuthenticationError("Account is disabled or does not exist.")
    if row.token_version != payload.get("ver"):
        raise AuthenticationError("Session has been invalidated. Please log in again.")

    set_tenant_context(effective_org, is_super_admin=is_super)
    await apply_rls_context(session, org_id=effective_org, bypass_rls=is_super)

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("User-Agent")

    return CurrentPrincipal(
        user_id=user_id,
        organization_id=effective_org,
        session_id=session_id,
        roles=roles,
        permissions=permissions,
        ip_address=client_ip,
        user_agent=user_agent,
    )


def require_permissions(*required: str):
    """Dependency factory enforcing one or more granular RBAC permissions."""

    async def _guard(principal: CurrentPrincipal = Depends(get_current_principal)) -> CurrentPrincipal:
        missing = [p for p in required if not principal.has_permission(p)]
        if missing:
            raise PermissionDeniedError(
                f"Missing required permission(s): {', '.join(missing)}",
                details={"missing_permissions": missing},
            )
        return principal

    return _guard