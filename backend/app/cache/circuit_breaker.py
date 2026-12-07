# backend/app/cache/circuit_breaker.py
"""Distributed Redis-backed circuit breaker protecting external AI and email providers."""
import time
from redis.exceptions import RedisError
import structlog

from app.cache.keys import circuit_breaker_key
from app.cache.redis_client import get_redis
from app.core.errors import ExternalServiceUnavailableError

log = structlog.get_logger(__name__)


class DistributedCircuitBreaker:
    def __init__(
        self,
        service_name: str,
        *,
        failure_threshold: int = 5,
        recovery_timeout_seconds: int = 45,
    ) -> None:
        self.service_name = service_name
        self.failure_threshold = failure_threshold
        self.recovery_timeout_seconds = recovery_timeout_seconds
        self._key = circuit_breaker_key(service_name)

    async def before_call(self) -> None:
        try:
            data = await get_redis().hgetall(self._key)
        except RedisError:
            return
        if not data:
            return
        state = data.get("state", "CLOSED")
        opened_at = float(data.get("opened_at", "0"))
        if state == "OPEN":
            if (time.time() - opened_at) < self.recovery_timeout_seconds:
                raise ExternalServiceUnavailableError(
                    f"Provider '{self.service_name}' circuit is OPEN due to recent failures."
                )
            # Move to HALF_OPEN for probe request
            try:
                await get_redis().hset(self._key, "state", "HALF_OPEN")
            except RedisError:
                pass

    async def record_success(self) -> None:
        try:
            await get_redis().delete(self._key)
        except RedisError:
            pass

    async def record_failure(self) -> None:
        redis = get_redis()
        try:
            failures = await redis.hincrby(self._key, "failures", 1)
            await redis.expire(self._key, self.recovery_timeout_seconds * 4)
            if failures >= self.failure_threshold:
                await redis.hset(
                    self._key,
                    mapping={"state": "OPEN", "opened_at": str(time.time())},
                )
                log.error("circuit_breaker_opened", service=self.service_name, failures=failures)
        except RedisError:
            pass