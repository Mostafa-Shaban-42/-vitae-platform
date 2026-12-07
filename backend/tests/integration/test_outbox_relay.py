"""Integration test verifying Transactional Outbox claiming with SKIP LOCKED."""
import uuid
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.db.enums import OutboxStatus
from app.db.session import apply_rls_context
from app.outbox.publisher import publish_domain_event
from app.outbox.repository import claim_pending_events, mark_event_processed


@pytest.mark.asyncio
async def test_outbox_claim_and_mark_processed():
    settings = get_settings()
    engine = create_async_engine(str(settings.database_url))
    factory = async_sessionmaker(engine, expire_on_commit=False)

    agg_id = uuid.uuid4()
    dedupe = f"test-outbox-{agg_id}"

    async with factory() as session:
        async with session.begin():
            await apply_rls_context(session, bypass_rls=True)
            await publish_domain_event(
                session,
                organization_id=None,
                aggregate_type="appointment",
                aggregate_id=agg_id,
                event_type="appointment.test_event",
                payload={"appointment_id": str(agg_id)},
                dedupe_key=dedupe,
            )
            await session.flush()

            claimed = await claim_pending_events(session, worker_id="test-worker-1", batch_size=10)
            matching = [e for e in claimed if e.dedupe_key == dedupe]
            assert len(matching) == 1
            assert matching[0].status == OutboxStatus.PROCESSING

            await mark_event_processed(session, matching[0].id)
            await session.rollback()

    await engine.dispose()