# backend/app/modules/audit/writer.py
"""Append-only audit and PHI access log writers."""
from typing import Any
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import CurrentPrincipal
from app.db.enums import AccessPurpose, AccessType, ActorType, AuditCategory
from app.db.models import AuditLog, MedicalRecordAccessLog


async def write_audit_log(
    session: AsyncSession,
    *,
    category: AuditCategory,
    action: str,
    actor_type: ActorType = ActorType.USER,
    principal: CurrentPrincipal | None = None,
    organization_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    resource_type: str | None = None,
    resource_id: uuid.UUID | None = None,
    patient_id: uuid.UUID | None = None,
    before_state: dict[str, Any] | None = None,
    after_state: dict[str, Any] | None = None,
    success: bool = True,
    request_id: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> None:
    effective_org = organization_id or (principal.organization_id if principal else None)
    entry = AuditLog(
        organization_id=effective_org,
        branch_id=branch_id,
        category=category,
        action=action,
        actor_type=actor_type,
        actor_user_id=principal.user_id if principal else None,
        actor_role=",".join(sorted(principal.roles)) if principal else None,
        resource_type=resource_type,
        resource_id=resource_id,
        patient_id=patient_id,
        before_state=before_state,
        after_state=after_state,
        success=success,
        ip_address=principal.ip_address if principal else None,
        user_agent=principal.user_agent if principal else None,
        session_id=principal.session_id if principal else None,
        request_id=request_id,
        meta=metadata or {},
    )
    session.add(entry)
    await session.flush()


async def log_medical_record_access(
    session: AsyncSession,
    *,
    principal: CurrentPrincipal,
    organization_id: uuid.UUID,
    patient_id: uuid.UUID,
    access_type: AccessType,
    purpose: AccessPurpose,
    resource_type: str,
    resource_id: uuid.UUID | None = None,
    break_glass: bool = False,
    justification: str | None = None,
) -> None:
    session.add(
        MedicalRecordAccessLog(
            organization_id=organization_id,
            patient_id=patient_id,
            accessed_by_user_id=principal.user_id,
            access_type=access_type,
            purpose=purpose,
            resource_type=resource_type,
            resource_id=resource_id,
            break_glass=break_glass,
            justification=justification,
            ip_address=principal.ip_address,
            session_id=principal.session_id,
        )
    )
    await session.flush()