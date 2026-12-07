import asyncio
import socket
import structlog

from app.db.session import get_uow
from app.outbox.repository import claim_pending_events, mark_event_failed, mark_event_processed
from app.workers.outbox_tasks import dispatch_outbox_event

logger = structlog.get_logger(__name__)


async def process_outbox_batch(worker_id: str, batch_size: int = 50) -> int:
    async with get_uow(bypass_rls=True) as session:
        events = await claim_pending_events(session, worker_id=worker_id, batch_size=batch_size)
        for event in events:
            try:
                dispatch_outbox_event.send(
                    event_id=str(event.id),
                    event_type=event.event_type,
                    organization_id=str(event.organization_id) if event.organization_id else None,
                    payload=event.payload,
                )
                await mark_event_processed(session, event.id)
            except Exception as exc:
                logger.error("outbox.dispatch_failed", event_id=str(event.id), error=str(exc))
                await mark_event_failed(session, event.id, str(exc))
        return len(events)


async def run_relay_loop(poll_interval_seconds: float = 1.0) -> None:
    worker_id = f"relay-{socket.gethostname()}"
    logger.info("outbox.relay_started", worker_id=worker_id)
    while True:
        try:
            processed = await process_outbox_batch(worker_id=worker_id)
            if processed == 0:
                await asyncio.sleep(poll_interval_seconds)
        except Exception as exc:
            logger.error("outbox.relay_loop_error", error=str(exc))
            await asyncio.sleep(poll_interval_seconds * 2)


if __name__ == "__main__":
    asyncio.run(run_relay_loop())