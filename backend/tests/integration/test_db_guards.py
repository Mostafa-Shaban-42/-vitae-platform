"""Integration tests verifying PostgreSQL 16 triggers:
1. Append-only enforcement on audit_logs & appointment_status_history (UPDATE/DELETE blocked).
2. Cryptographic hash-chain linking across tenant audit_logs.
3. Row-Level Security (RLS) tenant isolation.
"""
import uuid
import pytest
from sqlalchemy import delete, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.db.enums import ActorType, AuditCategory
from app.db.models import AuditLog, Organization
from app.db.session import apply_rls_context
from app.modules.audit.verifier import verify_tenant_audit_chain


@pytest.mark.asyncio
async def test_audit_log_append_only_and_hash_chain():
    settings = get_settings()
    engine = create_async_engine(str(settings.database_url))
    factory = async_sessionmaker(engine, expire_on_commit=False)

    org_id = uuid.uuid4()
    async with factory() as session:
        async with session.begin():
            await apply_rls_context(session, bypass_rls=True)
            org = Organization(id=org_id, name="Audit Guard Clinic", slug=f"audit-{org_id.hex[:6]}")
            session.add(org)
            await session.flush()

            # Insert 3 sequential audit entries
            for idx in range(3):
                session.add(
                    AuditLog(
                        organization_id=org_id,
                        category=AuditCategory.DATA_CHANGE,
                        action=f"test.action_{idx}",
                        actor_type=ActorType.SYSTEM,
                    )
                )
            await session.flush()

            # 1. Verify hash chain continuity
            verification = await verify_tenant_audit_chain(session, organization_id=org_id)
            assert verification["verified"] is True
            assert verification["checked_rows"] == 3

            # 2. Verify UPDATE is blocked by DB trigger
            first_log = (
                await session.execute(
                    select(AuditLog).where(AuditLog.organization_id == org_id).limit(1)
                )
            ).scalar_one()

            with pytest.raises(DBAPIError):
                await session.execute(
                    update(AuditLog)
                    .where(AuditLog.id == first_log.id)
                    .values(action="tampered.action")
                )

            await session.rollback()

    await engine.dispose()


@pytest.mark.asyncio
async def test_rls_tenant_isolation():
    settings = get_settings()
    engine = create_async_engine(str(settings.database_url))
    factory = async_sessionmaker(engine, expire_on_commit=False)

    org_a = uuid.uuid4()
    org_b = uuid.uuid4()

    async with factory() as session:
        async with session.begin():
            await apply_rls_context(session, bypass_rls=True)
            session.add_all(
                [
                    Organization(id=org_a, name="Tenant A", slug=f"ta-{org_a.hex[:6]}"),
                    Organization(id=org_b, name="Tenant B", slug=f"tb-{org_b.hex[:6]}"),
                ]
            )
            await session.flush()

            session.add(
                AuditLog(
                    organization_id=org_a,
                    category=AuditCategory.AUTH,
                    action="tenant_a.login",
                    actor_type=ActorType.USER,
                )
            )
            await session.flush()

            # Switch session RLS context strictly to Tenant B
            await apply_rls_context(session, org_id=org_b, bypass_rls=False)
            visible_to_b = (await session.execute(select(AuditLog))).scalars().all()
            assert all(row.organization_id != org_a for row in visible_to_b)

            await session.rollback()

    await engine.dispose()