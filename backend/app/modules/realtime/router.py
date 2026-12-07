"""Real-time clinic queue and appointment feed over Server-Sent Events (SSE) backed by Redis Pub/Sub."""
import asyncio
from collections.abc import AsyncIterator
import json
import uuid

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from app.cache.redis_client import get_redis
from app.core.deps import CurrentPrincipal, require_permissions
from app.core.errors import PermissionDeniedError

router = APIRouter(prefix="/realtime", tags=["Realtime Clinic Feed"])


def clinic_channel_name(org_id: uuid.UUID) -> str:
    return f"vitae:v1:org:{org_id}:clinic_feed"


async def publish_clinic_event(org_id: uuid.UUID, event_type: str, data: dict[str, object]) -> None:
    payload = json.dumps({"type": event_type, "data": data}, default=str)
    await get_redis().publish(clinic_channel_name(org_id), payload)


@router.get("/clinic-feed")
async def stream_clinic_feed(
    request: Request,
    principal: CurrentPrincipal = Depends(require_permissions("appointment:read")),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context required.")
    org_id = principal.organization_id

    async def _event_stream() -> AsyncIterator[str]:
        pubsub = get_redis().pubsub()
        await pubsub.subscribe(clinic_channel_name(org_id))
        try:
            yield 'event: connected\ndata: {"status":"subscribed"}\n\n'
            while True:
                if await request.is_disconnected():
                    break
                msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=15.0)
                if msg and msg.get("type") == "message":
                    yield f"event: clinic_update\ndata: {msg['data']}\n\n"
                else:
                    yield ": keepalive\n\n"
                await asyncio.sleep(0.05)
        finally:
            await pubsub.unsubscribe(clinic_channel_name(org_id))
            await pubsub.aclose()

    return StreamingResponse(_event_stream(), media_type="text/event-stream")