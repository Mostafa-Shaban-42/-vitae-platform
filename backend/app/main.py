"""VITA FastAPI Application Factory."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.cache.redis_client import close_redis, get_redis
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestContextMiddleware
from app.db.session import get_engine
from app.modules.ai_insights.router import router as ai_router
from app.modules.analytics.router import router as analytics_router
from app.modules.appointments.router import router as appointments_router
from app.modules.audit.router import router as audit_router
from app.modules.billing.router import router as billing_router
from app.modules.doctors.router import router as doctors_router
from app.modules.emr.router import router as emr_router
from app.modules.identity.router import router as identity_router
from app.modules.patients.router import router as patients_router
from app.modules.realtime.router import router as realtime_router
from app.modules.tenancy.router import router as tenancy_router
from app.ai.chat_router import router as chat_ai_router
from app.specialties.router import router as specialties_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.environment)
    if settings.environment.lower() == "production":
        async with get_engine().connect() as conn:
            role = (
                await conn.execute(
                    text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
                )
            ).one_or_none()
        if role is None or role.rolsuper or role.rolbypassrls:
            raise RuntimeError("Production database role must not be a superuser or have BYPASSRLS.")
    # Warm up Redis connection
    await get_redis().ping()
    yield
    await close_redis()
    await get_engine().dispose()

def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="VITA HealthTech Platform API",
        version="0.1.0",
        docs_url="/docs" if settings.environment != "production" else None,
        redoc_url="/redoc" if settings.environment != "production" else None,
        lifespan=lifespan,
    )

    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)

    @app.get("/health", tags=["System"])
    async def health_check():
        async with get_engine().connect() as conn:
            await conn.execute(text("SELECT 1"))
        await get_redis().ping()
        return {"status": "healthy", "service": "vita-frontend"}

    api_v1_prefix = "/v1"
    app.include_router(identity_router, prefix=api_v1_prefix)
    app.include_router(tenancy_router, prefix=api_v1_prefix)
    app.include_router(doctors_router, prefix=api_v1_prefix)
    app.include_router(patients_router, prefix=api_v1_prefix)
    app.include_router(appointments_router, prefix=api_v1_prefix)
    app.include_router(emr_router, prefix=api_v1_prefix)
    app.include_router(billing_router, prefix=api_v1_prefix)
    app.include_router(ai_router, prefix=api_v1_prefix)
    app.include_router(audit_router, prefix=api_v1_prefix)
    app.include_router(realtime_router, prefix=api_v1_prefix)
    app.include_router(analytics_router, prefix=api_v1_prefix)

    # --- Vita ChatGPT-like Assistant - Gemini ---
    # من غير prefix عشان الـ Frontend بيكلم /api/ai/chat على طول
    app.include_router(chat_ai_router)

    # --- Specialties - Single Source of Truth ---
    # من غير prefix عشان الـ Router نفسه فيه prefix /api/specialties
    # الأدمن يضيف / يخفي تخصص، يظهر فوراً في Home + Doctors + Booking
    app.include_router(specialties_router)

    return app

app = create_app()