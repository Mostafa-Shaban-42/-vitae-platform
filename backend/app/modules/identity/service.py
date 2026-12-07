"""Authentication service with Argon2id, brute-force lockout, and refresh-token rotation."""
from datetime import UTC, datetime, timedelta
import uuid

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AuthenticationError
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    sha256_hex,
    verify_password,
)
from app.db.enums import ActorType, AuditCategory
from app.db.models import Permission, Role, RolePermission, User, UserRole, UserSession
from app.modules.audit.writer import write_audit_log


async def _resolve_roles_and_permissions(
    session: AsyncSession,
    user_id: uuid.UUID,
) -> tuple[list[str], list[str]]:
    now = datetime.now(UTC)
    role_rows = (
        await session.execute(
            select(Role.id, Role.name)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(
                UserRole.user_id == user_id,
                or_(UserRole.expires_at.is_(None), UserRole.expires_at > now),
            )
        )
    ).all()
    if not role_rows:
        return [], []

    role_ids = [r.id for r in role_rows]
    role_names = sorted({r.name for r in role_rows})

    perm_codes = (
        await session.execute(
            select(Permission.code)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id.in_(role_ids))
        )
    ).scalars().all()

    return role_names, sorted(set(perm_codes))


async def authenticate_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    ip_address: str | None = None,
    user_agent: str | None = None,
    request_id: str | None = None,
) -> dict[str, object]:
    user = (
        await session.execute(
            select(User).where(User.email == email.strip().lower(), User.deleted_at.is_(None))
        )
    ).scalar_one_or_none()

    now = datetime.now(UTC)
    if user is None or not user.is_active:
        raise AuthenticationError("Invalid email or password.")

    if user.locked_until and user.locked_until > now:
        raise AuthenticationError("Account temporarily locked due to repeated failed attempts.")

    if not verify_password(password, user.password_hash):
        user.failed_login_count += 1
        if user.failed_login_count >= 5:
            user.locked_until = now + timedelta(minutes=15)
        await session.flush()
        raise AuthenticationError("Invalid email or password.")

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now

    roles, permissions = await _resolve_roles_and_permissions(session, user.id)
    settings = get_settings()

    raw_refresh = generate_opaque_token(32)
    family_id = uuid.uuid4()
    db_session = UserSession(
        user_id=user.id,
        family_id=family_id,
        refresh_token_hash=sha256_hex(raw_refresh),
        ip_address=ip_address,
        user_agent=user_agent[:400] if user_agent else None,
        last_used_at=now,
        expires_at=now + timedelta(seconds=settings.jwt_refresh_ttl_seconds),
    )
    session.add(db_session)
    await session.flush()

    access_token = create_access_token(
        user_id=user.id,
        organization_id=user.organization_id,
        session_id=db_session.id,
        token_version=user.token_version,
        roles=roles,
        permissions=permissions,
    )

    await write_audit_log(
        session,
        category=AuditCategory.AUTH,
        action="user.login",
        actor_type=ActorType.USER,
        organization_id=user.organization_id,
        resource_type="user",
        resource_id=user.id,
        request_id=request_id,
    )

    return {
        "access_token": access_token,
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "expires_in": settings.jwt_access_ttl_seconds,
        "user": {
            "id": str(user.id),
            "email": user.email,
            "full_name": user.full_name,
            "organization_id": str(user.organization_id) if user.organization_id else None,
            "roles": roles,
            "permissions": permissions,
        },
    }


async def rotate_refresh_token(
    session: AsyncSession,
    *,
    raw_refresh_token: str,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> dict[str, object]:
    token_hash = sha256_hex(raw_refresh_token)
    existing = (
        await session.execute(
            select(UserSession)
            .where(UserSession.refresh_token_hash == token_hash)
            .with_for_update()
        )
    ).scalar_one_or_none()

    if existing is None:
        raise AuthenticationError("Invalid refresh token.")

    now = datetime.now(UTC)
    # Reuse detection: if an already-rotated token is presented again, revoke the entire family
    if existing.revoked_at is not None or existing.replaced_by_id is not None:
        await session.execute(
            update(UserSession)
            .where(UserSession.family_id == existing.family_id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now, revoked_reason="REFRESH_TOKEN_REUSE_DETECTED")
        )
        raise AuthenticationError("Refresh token reuse detected. Session family revoked.")

    if existing.expires_at <= now:
        existing.revoked_at = now
        existing.revoked_reason = "EXPIRED"
        raise AuthenticationError("Refresh token has expired.")

    user = (await session.execute(select(User).where(User.id == existing.user_id))).scalar_one()
    if not user.is_active or user.deleted_at is not None:
        raise AuthenticationError("Account is inactive.")

    roles, permissions = await _resolve_roles_and_permissions(session, user.id)
    settings = get_settings()

    new_raw_refresh = generate_opaque_token(32)
    new_session = UserSession(
        user_id=user.id,
        family_id=existing.family_id,
        refresh_token_hash=sha256_hex(new_raw_refresh),
        ip_address=ip_address,
        user_agent=user_agent[:400] if user_agent else None,
        last_used_at=now,
        expires_at=now + timedelta(seconds=settings.jwt_refresh_ttl_seconds),
    )
    session.add(new_session)
    await session.flush()

    existing.revoked_at = now
    existing.revoked_reason = "ROTATED"
    existing.replaced_by_id = new_session.id

    access_token = create_access_token(
        user_id=user.id,
        organization_id=user.organization_id,
        session_id=new_session.id,
        token_version=user.token_version,
        roles=roles,
        permissions=permissions,
    )

    return {
        "access_token": access_token,
        "refresh_token": new_raw_refresh,
        "token_type": "bearer",
        "expires_in": settings.jwt_access_ttl_seconds,
    }