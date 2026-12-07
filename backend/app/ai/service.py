# backend/app/ai/service.py
"""Responsible AI Orchestrator:
Consent Gate -> PII Redaction -> Semantic Hash Cache -> Circuit Breaker -> Provider Call -> Audit Log.
"""
import hashlib
import json
from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.consent import verify_patient_consent
from app.ai.gemini_provider import GeminiAIProvider
from app.ai.prompts import PROMPT_REGISTRY
from app.ai.provider import AIProviderProtocol
from app.ai.redaction import redact_payload
from app.cache.circuit_breaker import DistributedCircuitBreaker
from app.cache.rate_limiter import enforce_rate_limit
from app.core.config import get_settings
from app.core.errors import ConsentRequiredError, ExternalServiceUnavailableError, VitaeError
from app.db.enums import (
    CLINICAL_AI_KINDS,
    FORECAST_AI_KINDS,
    AICallStatus,
    AIInsightKind,
    AIReviewStatus,
    ConsentType,
)
from app.db.models import AICallLog, AIInsight, Organization, Patient

_ai_breaker = DistributedCircuitBreaker("ai_provider", failure_threshold=5, recovery_timeout_seconds=45)


def _canonical_input_hash(kind: AIInsightKind, prompt_version: str, sanitized_payload: dict[str, Any]) -> str:
    raw = json.dumps(
        {"kind": kind.value, "prompt_version": prompt_version, "payload": sanitized_payload},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class AIService:
    def __init__(self, provider: AIProviderProtocol | None = None) -> None:
        self.provider = provider or GeminiAIProvider()

    async def generate_insight(
        self,
        session: AsyncSession,
        *,
        organization_id: uuid.UUID,
        kind: AIInsightKind,
        raw_payload: dict[str, Any],
        actor_user_id: uuid.UUID | None = None,
        patient_id: uuid.UUID | None = None,
        branch_id: uuid.UUID | None = None,
        subject_type: str | None = None,
        subject_id: uuid.UUID | None = None,
        request_id: str | None = None,
    ) -> AIInsight:
        settings = get_settings()
        model_name = settings.ai_model

        if kind not in PROMPT_REGISTRY:
            raise VitaeError(f"Unsupported AI insight kind: {kind.value}")
        prompt_version, system_instruction, response_schema = PROMPT_REGISTRY[kind]

        org = (await session.execute(select(Organization).where(Organization.id == organization_id))).scalar_one()
        if not org.ai_enabled:
            raise VitaeError("AI capabilities are disabled for this organization.")

        # 1. Consent Gate & Patient Identifier lookup for redaction
        consent_id: uuid.UUID | None = None
        consent_verified = False
        patient_identifiers: list[str] = []

        if patient_id is not None:
            patient = (
                await session.execute(
                    select(Patient).where(
                        Patient.organization_id == organization_id,
                        Patient.id == patient_id,
                    )
                )
            ).scalar_one_or_none()
            if patient is not None:
                patient_identifiers = [
                    patient.first_name,
                    patient.last_name,
                    patient.mrn,
                    patient.email or "",
                    patient.phone_e164 or "",
                ]
            try:
                consent = await verify_patient_consent(
                    session,
                    organization_id=organization_id,
                    patient_id=patient_id,
                    consent_type=ConsentType.AI_PROCESSING,
                )
                consent_id = consent.id
                consent_verified = True
            except ConsentRequiredError as exc:
                session.add(
                    AICallLog(
                        organization_id=organization_id,
                        user_id=actor_user_id,
                        patient_id=patient_id,
                        kind=kind,
                        provider=self.provider.provider_name,
                        model=model_name,
                        prompt_version=prompt_version,
                        input_hash="blocked_no_consent",
                        status=AICallStatus.BLOCKED_NO_CONSENT,
                        consent_verified=False,
                        error_code=exc.error_code,
                        error_message=exc.message,
                        request_id=request_id,
                    )
                )
                await session.flush()
                raise

        # 2. Deterministic PII Stripping
        redacted = redact_payload(raw_payload, patient_identifiers=patient_identifiers)
        input_hash = _canonical_input_hash(kind, prompt_version, redacted.sanitized_payload)

        # 3. Semantic Hash Cache lookup in ai_insights
        cached = (
            await session.execute(
                select(AIInsight).where(
                    AIInsight.organization_id == organization_id,
                    AIInsight.kind == kind,
                    AIInsight.input_hash == input_hash,
                    AIInsight.prompt_version == prompt_version,
                    AIInsight.review_status.in_(
                        [
                            AIReviewStatus.PENDING_REVIEW,
                            AIReviewStatus.APPROVED,
                            AIReviewStatus.NOT_REQUIRED,
                        ]
                    ),
                )
            )
        ).scalar_one_or_none()

        if cached is not None:
            session.add(
                AICallLog(
                    organization_id=organization_id,
                    user_id=actor_user_id,
                    patient_id=patient_id,
                    insight_id=cached.id,
                    consent_id=consent_id,
                    kind=kind,
                    provider=cached.provider,
                    model=cached.model,
                    prompt_version=prompt_version,
                    input_hash=input_hash,
                    status=AICallStatus.CACHE_HIT,
                    cache_hit=True,
                    consent_verified=consent_verified,
                    pii_redaction_report=redacted.report,
                    request_id=request_id,
                )
            )
            await session.flush()
            return cached

        # 4. Per-tenant AI rate limiting & Circuit Breaker
        await enforce_rate_limit(
            scope="ai_generate",
            identifier=str(organization_id),
            limit=60,
            window_seconds=60,
        )
        await _ai_breaker.before_call()

        # 5. Execute external provider call
        try:
            res = await self.provider.generate_structured(
                model=model_name,
                system_instruction=system_instruction,
                user_payload=redacted.sanitized_payload,
                response_schema=response_schema,
            )
            await _ai_breaker.record_success()
        except Exception as exc:
            await _ai_breaker.record_failure()
            session.add(
                AICallLog(
                    organization_id=organization_id,
                    user_id=actor_user_id,
                    patient_id=patient_id,
                    consent_id=consent_id,
                    kind=kind,
                    provider=self.provider.provider_name,
                    model=model_name,
                    prompt_version=prompt_version,
                    input_hash=input_hash,
                    status=AICallStatus.FAILED,
                    consent_verified=consent_verified,
                    pii_redaction_report=redacted.report,
                    error_message=str(exc)[:500],
                    request_id=request_id,
                )
            )
            await session.flush()
            if isinstance(exc, ExternalServiceUnavailableError):
                raise
            raise ExternalServiceUnavailableError(f"AI provider call failed: {exc}") from exc

        requires_review = kind in CLINICAL_AI_KINDS
        review_status = (
            AIReviewStatus.PENDING_REVIEW if requires_review else AIReviewStatus.NOT_REQUIRED
        )

        insight = AIInsight(
            organization_id=organization_id,
            branch_id=branch_id,
            patient_id=patient_id,
            kind=kind,
            subject_type=subject_type,
            subject_id=subject_id,
            input_hash=input_hash,
            prompt_version=prompt_version,
            provider=res.provider,
            model=res.model,
            output=res.output,
            review_status=review_status,
            requires_human_review=requires_review,
            generated_by_user_id=actor_user_id,
            is_forecast=(kind in FORECAST_AI_KINDS),
        )
        session.add(insight)
        await session.flush()

        session.add(
            AICallLog(
                organization_id=organization_id,
                user_id=actor_user_id,
                patient_id=patient_id,
                insight_id=insight.id,
                consent_id=consent_id,
                kind=kind,
                provider=res.provider,
                model=res.model,
                prompt_version=prompt_version,
                input_hash=input_hash,
                status=AICallStatus.SUCCESS,
                cache_hit=False,
                consent_verified=consent_verified,
                pii_redaction_report=redacted.report,
                input_tokens=res.input_tokens,
                output_tokens=res.output_tokens,
                latency_ms=res.latency_ms,
                request_id=request_id,
            )
        )
        await session.flush()
        return insight