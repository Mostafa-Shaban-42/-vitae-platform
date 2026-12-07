"""Async SQLAlchemy 2.0 engine, session factory, and RLS-aware transaction context."""
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings
from app.core.tenancy import get_current_org_id, is_super_admin_context

_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_async_engine(
            str(settings.database_url),
            pool_size=20,
            max_overflow=30,
            pool_pre_ping=True,
            pool_recycle=1800,
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


async def apply_rls_context(
    session: AsyncSession,
    org_id: uuid.UUID | None = None,
    *,
    bypass_rls: bool = False,
) -> None:
    """Bind tenant ID to the current PostgreSQL transaction for RLS enforcement (migration 0002)."""
    effective_org = org_id if org_id is not None else get_current_org_id()
    effective_bypass = bypass_rls

    await session.execute(
        text("SELECT set_config('app.bypass_rls', :bypass, true)"),
        {"bypass": "on" if effective_bypass else "off"},
    )

    org_val = str(effective_org) if effective_org is not None else ""
    await session.execute(
        text("SELECT set_config('app.current_org_id', :org_id, true)"),
        {"org_id": org_val},
    )


@asynccontextmanager
async def get_uow(
    org_id: uuid.UUID | None = None,
    *,
    bypass_rls: bool = False,
) -> AsyncGenerator[AsyncSession, None]:
    """Explicit Unit-of-Work transactional block with automatic commit/rollback and RLS scoping."""
    factory = get_session_factory()
    async with factory() as session:
        async with session.begin():
            await apply_rls_context(session, org_id=org_id, bypass_rls=bypass_rls)
            yield session


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI request-scoped database dependency."""
    async with get_uow() as session:
        yield session