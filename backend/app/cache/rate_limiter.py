# backend/app/cache/rate_limiter.py
"""Atomic sliding-window rate limiter implemented via Redis Lua script."""
import time
import uuid
from redis.exceptions import RedisError
import structlog

from app.cache.keys import rate_limit_key
from app.cache.redis_client import get_redis
from app.core.errors import RateLimitExceededError

log = structlog.get_logger(__name__)

_SLIDING_WINDOW_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]

redis.call('ZREMRANGEBYSCORE', key, 0, now - window)
local current = redis.call('ZCARD', key)
if current >= limit then
    return 0
end
redis.call('ZADD', key, now, member)
redis.call('PEXPIRE', key, window)
return 1
"""


async def enforce_rate_limit(
    *,
    scope: str,
    identifier: str,
    limit: int,
    window_seconds: int,
) -> None:
    """Fail-open on Redis outage so external/cache glitches never block core bookings."""
    key = rate_limit_key(scope, identifier)
    now_ms = int(time.time() * 1000)
    window_ms = window_seconds * 1000
    member = f"{now_ms}:{uuid.uuid4().hex[:8]}"

    try:
        allowed = await get_redis().eval(
            _SLIDING_WINDOW_LUA,
            1,
            key,
            now_ms,
            window_ms,
            limit,
            member,
        )
    except RedisError as exc:
        log.warning("rate_limiter_fail_open", scope=scope, error=str(exc))
        return

    if int(allowed) == 0:
        raise RateLimitExceededError(
            f"Too many requests for {scope}. Retry after {window_seconds}s.",
            details={"scope": scope, "retry_after_seconds": window_seconds},
        )