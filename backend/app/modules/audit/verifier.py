# backend/app/modules/audit/verifier.py
"""Verifies cryptographic hash-chain continuity across tenant audit_logs."""
import uuid
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditLog


async def verify_tenant_audit_chain(
    session: AsyncSession,
    *,
    organization_id: uuid.UUID,
    limit: int = 5000,
) -> dict[str, object]:
    stmt = (
        select(AuditLog)
        .where(AuditLog.organization_id == organization_id)
        .order_by(AuditLog.seq.asc())
        .limit(limit)
    )
    rows = list((await session.execute(stmt)).scalars().all())
    broken_seq = await session.scalar(text("SELECT vitae_audit_verify(:org)"), {"org": organization_id})
    if broken_seq is not None:
        return {"verified": False, "checked_rows": len(rows), "broken_at_seq": broken_seq}
    if not rows:
        return {"verified": True, "checked_rows": 0, "broken_at_seq": None}

    expected_prev: str | None = None
    for row in rows:
        if expected_prev is not None and row.prev_hash != expected_prev:
            return {
                "verified": False,
                "checked_rows": len(rows),
                "broken_at_seq": row.seq,
            }
        expected_prev = row.row_hash

    return {"verified": True, "checked_rows": len(rows), "broken_at_seq": None}