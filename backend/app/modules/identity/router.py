from fastapi import APIRouter, Cookie, Depends, Request, Response
from pydantic import BaseModel, EmailStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache.rate_limiter import enforce_rate_limit
from app.core.config import get_settings
from app.core.deps import CurrentPrincipal, get_current_principal
from app.core.errors import AuthenticationError
from app.core.security import hash_password
from app.db.models import Organization, User
from app.db.session import get_db_session
from app.modules.identity.service import authenticate_user, rotate_refresh_token

router = APIRouter(prefix="/auth", tags=["Identity & Auth"])

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class RegisterRequest(BaseModel):
    full_name: str
    email: EmailStr
    password: str
    phone: str | None = None

class RefreshRequest(BaseModel):
    refresh_token: str | None = None

@router.post("/login")
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
):
    client_ip = request.client.host if request.client else "unknown"
    await enforce_rate_limit(scope="auth_login", identifier=client_ip, limit=5, window_seconds=60)
    result = await authenticate_user(
        session,
        email=body.email,
        password=body.password,
        ip_address=client_ip,
        user_agent=request.headers.get("User-Agent"),
        request_id=getattr(request.state, "request_id", None),
    )
    secure = get_settings().environment.lower() == "production"
    response.set_cookie("vitae_access_token", str(result["access_token"]), httponly=True, secure=secure, samesite="lax", max_age=get_settings().jwt_access_ttl_seconds, path="/")
    response.set_cookie("vitae_refresh_token", str(result["refresh_token"]), httponly=True, secure=secure, samesite="lax", max_age=get_settings().jwt_refresh_ttl_seconds, path="/v1/auth")
    return result

@router.post("/register", status_code=201)
async def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db_session),
):
    client_ip = request.client.host if request.client else "unknown"
    await enforce_rate_limit(scope="auth_register", identifier=client_ip, limit=5, window_seconds=60)

    existing = (await session.execute(select(User).where(User.email == body.email.lower()))).scalar_one_or_none()
    if existing is not None:
        raise AuthenticationError("Email already registered. Please login.")

    org = (await session.execute(select(Organization).where(Organization.slug == "vita-egypt"))).scalar_one_or_none()
    if org is None:
        org = (await session.execute(select(Organization).limit(1))).scalar_one_or_none()
    if org is None:
        raise AuthenticationError("Organization not found. Please contact admin.")

    if len(body.password) < 8:
        raise AuthenticationError("Password must be at least 8 characters.")

    user = User(
        organization_id=org.id,
        email=body.email.lower(),
        password_hash=hash_password(body.password),
        full_name=body.full_name,
        is_active=True,
    )
    session.add(user)
    await session.flush()

    result = await authenticate_user(
        session,
        email=body.email.lower(),
        password=body.password,
        ip_address=client_ip,
        user_agent=request.headers.get("User-Agent"),
        request_id=getattr(request.state, "request_id", None),
    )
    await session.commit()
    secure = get_settings().environment.lower() == "production"
    response.set_cookie("vitae_access_token", str(result["access_token"]), httponly=True, secure=secure, samesite="lax", max_age=get_settings().jwt_access_ttl_seconds, path="/")
    response.set_cookie("vitae_refresh_token", str(result["refresh_token"]), httponly=True, secure=secure, samesite="lax", max_age=get_settings().jwt_refresh_ttl_seconds, path="/v1/auth")
    return result

@router.post("/refresh")
async def refresh(
    body: RefreshRequest,
    request: Request,
    response: Response,
    cookie_token: str | None = Cookie(default=None, alias="vitae_refresh_token"),
    session: AsyncSession = Depends(get_db_session),
):
    client_ip = request.client.host if request.client else "unknown"
    refresh_token = cookie_token
    raw_refresh = body.refresh_token or cookie_token
    if not raw_refresh:
        raise AuthenticationError("Refresh token was not provided.")
    result = await rotate_refresh_token(
        session,
        raw_refresh_token=raw_refresh,
        ip_address=client_ip,
        user_agent=request.headers.get("User-Agent"),
    )
    secure = get_settings().environment.lower() == "production"
    response.set_cookie("vitae_access_token", str(result["access_token"]), httponly=True, secure=secure, samesite="lax", max_age=get_settings().jwt_access_ttl_seconds, path="/")
    response.set_cookie("vitae_refresh_token", str(result["refresh_token"]), httponly=True, secure=secure, samesite="lax", max_age=get_settings().jwt_refresh_ttl_seconds, path="/v1/auth")
    return result

@router.get("/me")
async def me(principal: CurrentPrincipal = Depends(get_current_principal)):
    return {
        "user_id": str(principal.user_id),
        "organization_id": str(principal.organization_id) if principal.organization_id else None,
        "roles": sorted(principal.roles),
        "permissions": sorted(principal.permissions),
    }