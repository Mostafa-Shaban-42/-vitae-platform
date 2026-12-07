# backend/app/cache/keys.py
"""Deterministic tenant-isolated Redis key builders."""
from datetime import date
import uuid


def slots_key(org_id: uuid.UUID, doctor_id: uuid.UUID, target_date: date) -> str:
    return f"vitae:v1:org:{org_id}:slots:doc:{doctor_id}:date:{target_date.isoformat()}"


def slots_doctor_pattern(org_id: uuid.UUID, doctor_id: uuid.UUID) -> str:
    return f"vitae:v1:org:{org_id}:slots:doc:{doctor_id}:*"


def doctor_profile_key(org_id: uuid.UUID, doctor_id: uuid.UUID) -> str:
    return f"vitae:v1:org:{org_id}:doctor:{doctor_id}"


def branch_specialties_key(org_id: uuid.UUID, branch_id: uuid.UUID) -> str:
    return f"vitae:v1:org:{org_id}:branch:{branch_id}:specialties"


def ai_insight_cache_key(org_id: uuid.UUID, kind: str, input_hash: str, prompt_version: str) -> str:
    return f"vitae:v1:org:{org_id}:ai:{kind}:{prompt_version}:{input_hash}"


def rate_limit_key(scope: str, identifier: str) -> str:
    return f"vitae:v1:rl:{scope}:{identifier}"


def circuit_breaker_key(service_name: str) -> str:
    return f"vitae:v1:cb:{service_name}"