# backend/app/workers/broker.py
"""Dramatiq Redis broker configuration."""
import dramatiq
from dramatiq.brokers.redis import RedisBroker
from dramatiq.middleware import AgeLimit, CurrentMessage, Retries, TimeLimit

from app.core.config import get_settings

settings = get_settings()

redis_broker = RedisBroker(
    url=str(settings.redis_url),
    middleware=[
        AgeLimit(max_age=3_600_000),
        TimeLimit(time_limit=120_000),
        Retries(max_retries=5, min_backoff=2000, max_backoff=300_000),
        CurrentMessage(),
    ],
)
dramatiq.set_broker(redis_broker)