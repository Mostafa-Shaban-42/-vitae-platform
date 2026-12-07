# backend/app/ai/streaming.py
"""Server-Sent Events (SSE) formatting helper for real-time AI assistant responses."""
from collections.abc import AsyncIterator
import json


async def sse_event_generator(chunks: AsyncIterator[str]) -> AsyncIterator[str]:
    async for token in chunks:
        payload = json.dumps({"delta": token}, ensure_ascii=False)
        yield f"event: token\ndata: {payload}\n\n"
    yield "event: done\ndata: {}\n\n"