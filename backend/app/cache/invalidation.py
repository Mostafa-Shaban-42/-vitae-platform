# backend/app/cache/invalidation.py
"""Event-driven cache invalidation triggered on booking, schedule, and exception mutations."""
from datetime import date
import uuid

from app.cache.keys import doctor_profile_key, slots_doctor_pattern, slots_key
from app.cache.manager import cache_manager


async def invalidate_doctor_date_slots(
    org_id: uuid.UUID,
    doctor_id: uuid.UUID,
    target_date: date,
) -> None:
    await cache_manager.delete(slots_key(org_id, doctor_id, target_date))


async def invalidate_doctor_all_slots(org_id: uuid.UUID, doctor_id: uuid.UUID) -> None:
    await cache_manager.delete_pattern(slots_doctor_pattern(org_id, doctor_id))
    await cache_manager.delete(doctor_profile_key(org_id, doctor_id))