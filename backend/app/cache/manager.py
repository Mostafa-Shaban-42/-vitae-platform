# backend/app/cache/manager.py
"""Two-tier cache (L1 in-process TTL + L2 Redis) with singleflight stampede protection."""
import asyncio
from collections.abc import Awaitable, Callable
import json
import time
from typing import Any, TypeVar
from redis.exceptions import RedisError
import structlog

from app.cache.redis_client import get_redis

T = TypeVar("T")
log = structlog.get_logger(__name__)


class CacheManager:
    def __init__(self) -> None:
        # L1 store: key -> (expires_monotonic, serialized_json)
        self._l1: dict[str, tuple[float, str]] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    def _get_l1(self, key: str) -> str | None:
        entry = self._l1.get(key)
        if entry is None:
            return None
        expires_at, raw = entry
        if time.monotonic() >= expires_at:
            self._l1.pop(key, None)
            return None
        return raw

    def _set_l1(self, key: str, raw: str, ttl_seconds: int) -> None:
        if len(self._l1) > 10_000:
            # Evict oldest 20% to bound memory
            for k in list(self._l1.keys())[:2000]:
                self._l1.pop(k, None)
        self._l1[key] = (time.monotonic() + min(ttl_seconds, 15), raw)

    async def get_or_load(
        self,
        key: str,
        loader: Callable[[], Awaitable[T]],
        *,
        ttl_seconds: int = 60,
        l1_ttl_seconds: int = 5,
    ) -> Any:
        # 1. L1 check
        if l1_ttl_seconds > 0:
            l1_hit = self._get_l1(key)
            if l1_hit is not None:
                return json.loads(l1_hit)

        # 2. L2 Redis check
        redis = get_redis()
        try:
            l2_hit = await redis.get(key)
            if l2_hit is not None:
                if l1_ttl_seconds > 0:
                    self._set_l1(key, l2_hit, l1_ttl_seconds)
                return json.loads(l2_hit)
        except RedisError as exc:
            log.warning("redis_cache_read_degraded", key=key, error=str(exc))

        # 3. Singleflight lock per key to prevent cache stampede on hot slots
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            try:
                l2_recheck = await redis.get(key)
                if l2_recheck is not None:
                    return json.loads(l2_recheck)
            except RedisError:
                pass

            value = await loader()
            serialized = json.dumps(value, default=str)

            if l1_ttl_seconds > 0:
                self._set_l1(key, serialized, l1_ttl_seconds)
            try:
                await redis.setex(key, ttl_seconds, serialized)
            except RedisError as exc:
                log.warning("redis_cache_write_degraded", key=key, error=str(exc))

            return json.loads(serialized)

    async def delete(self, *keys: str) -> None:
        for k in keys:
            self._l1.pop(k, None)
        if not keys:
            return
        try:
            await get_redis().delete(*keys)
        except RedisError as exc:
            log.warning("redis_cache_delete_degraded", keys=keys, error=str(exc))

    async def delete_pattern(self, pattern: str) -> None:
        prefix = pattern.rstrip("*")
        for k in [k for k in self._l1 if k.startswith(prefix)]:
            self._l1.pop(k, None)
        redis = get_redis()
        try:
            batch: list[str] = []
            async for key in redis.scan_iter(match=pattern, count=200):
                batch.append(key)
                if len(batch) >= 200:
                    await redis.delete(*batch)
                    batch.clear()
            if batch:
                await redis.delete(*batch)
        except RedisError as exc:
            log.warning("redis_cache_scan_delete_degraded", pattern=pattern, error=str(exc))


cache_manager = CacheManager()