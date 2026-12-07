"""AI Guidance, Clinical Draft Generation, and Mandatory Human-in-the-Loop Review Queue."""
from datetime import UTC, datetime
from typing import Any
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.service import AIService
from app.cache.rate_limiter import enforce_rate_limit
from app.core.config import get_settings
from app.core.deps import CurrentPrincipal, require_permissions
from app.core.errors import ConflictError, PermissionDeniedError, ResourceNotFoundError
from app.db.enums import CLINICAL_AI_KINDS, AIInsightKind, AIReviewStatus, AuditCategory
from app.db.models import AIInsight, Appointment, Branch, Doctor, Invoice, Patient, Specialty, WaitlistEntry
from app.db.session import get_db_session
from app.modules.audit.writer import write_audit_log

router = APIRouter(prefix="/ai", tags=["Responsible AI"])
_ai_service = AIService()


class GenerateAIRequest(BaseModel):
    kind: AIInsightKind
    patient_id: uuid.UUID | None = None
    branch_id: uuid.UUID | None = None
    subject_type: str | None = None
    subject_id: uuid.UUID | None = None
    payload: dict[str, Any]


class ReviewAIRequest(BaseModel):
    decision: AIReviewStatus
    review_notes: str | None = None
    edited_output: dict[str, Any] | None = None


class AssistantChatRequest(BaseModel):
    model_config = {"extra": "forbid"}
    message: str = Field(min_length=1, max_length=2000)
    session_id: str = Field(min_length=1, max_length=128)
    context: dict[str, Any] | None = None


@router.post("/generate")
async def generate_ai_insight(
    body: GenerateAIRequest,
    request: Request,
    principal: CurrentPrincipal = Depends(require_permissions("schedule:read")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context required.")

    required_perm = (
        "ai:clinical_assistant"
        if body.kind in CLINICAL_AI_KINDS
        else "ai:appointment_assistant"
    )
    if not principal.has_permission(required_perm):
        raise PermissionDeniedError(f"Missing required permission: {required_perm}")

    insight = await _ai_service.generate_insight(
        session,
        organization_id=principal.organization_id,
        kind=body.kind,
        raw_payload=body.payload,
        actor_user_id=principal.user_id,
        patient_id=body.patient_id,
        branch_id=body.branch_id,
        subject_type=body.subject_type,
        subject_id=body.subject_id,
        request_id=getattr(request.state, "request_id", None),
    )
    return {
        "id": str(insight.id),
        "kind": insight.kind.value,
        "review_status": insight.review_status.value,
        "requires_human_review": insight.requires_human_review,
        "output": insight.output,
    }


@router.post("/insights/{insight_id}/review")
async def review_ai_insight(
    insight_id: uuid.UUID,
    body: ReviewAIRequest,
    request: Request,
    principal: CurrentPrincipal = Depends(require_permissions("ai:review")),
    session: AsyncSession = Depends(get_db_session),
):
    if not principal.organization_id:
        raise PermissionDeniedError("Organization context required.")
    if body.decision not in {AIReviewStatus.APPROVED, AIReviewStatus.REJECTED}:
        raise ConflictError("Review decision must be APPROVED or REJECTED.")

    insight = (
        await session.execute(
            select(AIInsight)
            .where(
                AIInsight.organization_id == principal.organization_id,
                AIInsight.id == insight_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if insight is None:
        raise ResourceNotFoundError("AI insight not found.")

    insight.review_status = body.decision
    insight.reviewed_by_user_id = principal.user_id
    insight.reviewed_at = datetime.now(UTC)
    insight.review_notes = body.review_notes
    if body.edited_output is not None:
        insight.edited_output = body.edited_output

    await write_audit_log(
        session,
        category=AuditCategory.AI,
        action=f"ai_insight.{body.decision.value.lower()}",
        principal=principal,
        resource_type="ai_insight",
        resource_id=insight.id,
        patient_id=insight.patient_id,
        request_id=getattr(request.state, "request_id", None),
    )

    return {
        "id": str(insight.id),
        "review_status": insight.review_status.value,
        "reviewed_at": insight.reviewed_at.isoformat(),
    }


@router.post("/assistant/chat")
async def assistant_chat(
    body: AssistantChatRequest,
    request: Request,
    session: AsyncSession = Depends(get_db_session),
):
    client_ip = request.client.host if request.client else "unknown"
    await enforce_rate_limit(scope="ai_assistant_chat", identifier=client_ip, limit=30, window_seconds=60)

    organization_id = get_settings().public_organization_id
    if organization_id is None:
        raise HTTPException(status_code=503, detail="مساعد VITA مش متاح دلوقتي، ولا يهمك جرب بعد دقيقة")

    message = body.message.strip().lower()
    branches = (await session.execute(select(Branch).where(Branch.organization_id == organization_id, Branch.is_active.is_(True), Branch.deleted_at.is_(None)))).scalars().all()
    specialties = (await session.execute(select(Specialty).where(Specialty.organization_id == organization_id, Specialty.is_active.is_(True)))).scalars().all()
    doctors = (await session.execute(select(Doctor).where(Doctor.organization_id == organization_id, Doctor.is_active.is_(True), Doctor.deleted_at.is_(None)))).scalars().all()

    is_admin = bool(body.context and body.context.get("admin") is True)
    if is_admin and any(word in message for word in ("حجوزات النهاردة", "حجز النهاردة", "مواعيد النهاردة", "today appointments")):
        today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        count = await session.scalar(select(func.count()).select_from(Appointment).where(Appointment.organization_id == organization_id, Appointment.start_at >= today_start)) or 0
        reply = f"تمام، عندنا النهاردة {count} حجز في العيادة. تحب أشوفلك حجوزات المواعيد الحالية؟"
        actions = ["إيه الإيراد النهاردة؟", "احجز موعد", "شوف قائمة الانتظار"]
        next_step = "admin_appointments"
    elif is_admin and any(word in message for word in ("إيراد النهاردة", "الإيراد", "revenue today", "income")):
        today_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        revenue = await session.scalar(select(func.coalesce(func.sum(Invoice.amount_paid), 0)).where(Invoice.organization_id == organization_id, Invoice.created_at >= today_start)) or 0
        reply = f"الإيراد المسجل النهاردة حوالي {float(revenue):,.2f} جنيه. تمام؟"
        actions = ["فين حجوزات النهاردة؟", "شوف قائمة الانتظار"]
        next_step = "admin_revenue"
    elif is_admin and any(word in message for word in ("قائمة الانتظار", "waitlist")):
        waitlist_count = await session.scalar(select(func.count()).select_from(WaitlistEntry).where(WaitlistEntry.organization_id == organization_id, WaitlistEntry.status == "ACTIVE")) or 0
        reply = f"فهمتك، عندنا {waitlist_count} طلب نشط في قائمة الانتظار."
        actions = ["فين حجوزات النهاردة؟", "إيه الإيراد النهاردة؟"]
        next_step = "admin_waitlist"
    elif any(word in message for word in ("مواعيد العيادة", "مواعيد العمل", "ساعات العمل", "clinic hours", "hours")):
        reply = "مواعيد العيادة من السبت للخميس، تقريبًا من 9 صباحًا لحد 5 مساءً بحسب الدكتور والفرع. تحب أشوفلك المواعيد المتاحة؟"
        actions = ["احجز موعد", "شوف الدكاترة", "مواعيد العيادة"]
        next_step = "hours"
    elif any(word in message for word in ("فرع", "فروع", "عنوان", "مكان")):
        names = "، ".join(f"{b.name} - {b.city or ''}" for b in branches)
        reply = f"تمام، عندنا فروع {names}. تحب أحجزلك في أنهي فرع؟"
        actions = ["احجز موعد", "شوف الدكاترة"]
        next_step = "branch_selection"
    elif any(word in message for word in ("تخصص", "باطنة", "قلب", "عظام", "أسنان", "جلدية", "أطفال")):
        names = "، ".join(s.name_ar or s.name_en for s in specialties)
        reply = f"فهمتك، التخصصات المتاحة عندنا: {names}. تحب أساعدك تحجز مع أنهي تخصص؟"
        actions = ["احجز موعد", "شوف الدكاترة"]
        next_step = "specialty_selection"
    elif any(word in message for word in ("دكتور", "دكاترة", "دكتورة", "طبيب")):
        reply = f"تمام، عندنا {len(doctors)} دكتور متاحين دلوقتي. تحب تشوف الأطباء حسب التخصص ولا الفرع؟"
        actions = ["شوف الدكاترة", "احجز موعد"]
        next_step = "doctor_selection"
    elif any(word in message for word in ("سعر", "كشف", "فاتورة", "مصاريف", "أسعار")):
        fees = sorted({int(d.consultation_fee) for d in doctors if d.consultation_fee is not None})
        fee_text = " و".join(str(fee) for fee in fees) if fees else "500"
        reply = f"سعر الكشف يبدأ تقريبًا من {fee_text} جنيه، والمتابعة من 250 جنيه بحسب الدكتور والتخصص. تحب أحجزلك كشف؟"
        actions = ["احجز موعد", "شوف الدكاترة"]
        next_step = "booking"
    elif any(word in message for word in ("موعد", "حجز", "احجز")):
        reply = "تمام، أقدر أساعدك تحجز بسهولة. تحب تحجز في أنهي تخصص؟ باطنة ولا قلب ولا عظام ولا أسنان؟"
        actions = ["احجز موعد", "شوف الدكاترة", "مواعيد العيادة"]
        next_step = "booking"
    elif any(word in message for word in ("وجع", "ألم", "مرض", "تشخيص", "دواء")):
        reply = "أنا مش دكتور، بس ممكن أحجزلك مع دكتور متخصص يطمنك، تحب؟"
        actions = ["احجز موعد", "شوف الدكاترة"]
        next_step = "medical_question"
    else:
        reply = "فهمتك، ولا يهمك. تحب أساعدك في إيه؟ احجز موعد، أشوفلك الدكاترة، أو أعرفك بمواعيد العيادة؟"
        actions = ["احجز موعد", "شوف الدكاترة", "مواعيد العيادة", "أسعار الكشف"]
        next_step = "help"

    return {
        "reply": reply,
        "suggested_actions": actions,
        "next_step": next_step,
    }