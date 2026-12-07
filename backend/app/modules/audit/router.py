from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import CurrentPrincipal, require_permissions
from app.core.errors import PermissionDeniedError
from app.db.models import AuditLog
from app.db.session import get_db_session
from app.modules.audit.verifier import verify_tenant_audit_chain

router = APIRouter(prefix="/audit", tags=["Audit"])


@router.get("/logs")
async def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    principal: CurrentPrincipal = Depends(require_permissions("audit:read")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context is required.")
    rows = (
        await session.execute(
            select(AuditLog)
            .where(AuditLog.organization_id == principal.organization_id)
            .order_by(AuditLog.seq.desc())
            .limit(limit)
        )
    ).scalars().all()
    return [
        {
            "id": str(r.id),
            "seq": r.seq,
            "occurred_at": r.occurred_at.isoformat(),
            "category": r.category.value,
            "action": r.action,
            "actor_user_id": str(r.actor_user_id) if r.actor_user_id else None,
            "resource_type": r.resource_type,
            "resource_id": str(r.resource_id) if r.resource_id else None,
            "row_hash": r.row_hash,
        }
        for r in rows
    ]


@router.get("/verify-chain")
async def verify_chain(
    principal: CurrentPrincipal = Depends(require_permissions("audit:read")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context is required.")
    return await verify_tenant_audit_chain(session, organization_id=principal.organization_id)