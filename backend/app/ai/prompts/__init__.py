# backend/app/ai/prompts/__init__.py
"""Versioned clinical & operational system prompts enforcing safety guardrails."""
from pydantic import BaseModel, Field
from app.db.enums import AIInsightKind


class AppointmentGuidanceOutput(BaseModel):
    recommended_specialty_code: str
    urgency_level: str = Field(description="ROUTINE | SOON | URGENT_CARE_RECOMMENDED")
    reasoning_summary: str
    clarifying_questions: list[str]
    disclaimer: str


class ClinicalSummaryOutput(BaseModel):
    chief_complaint_summary: str
    relevant_history_highlights: list[str]
    active_allergies_and_meds_alert: list[str]
    suggested_questions_for_clinician: list[str]
    disclaimer: str


class VisitNoteDraftOutput(BaseModel):
    subjective: str
    objective: str
    assessment_considerations: list[str]
    proposed_plan_items: list[str]
    disclaimer: str


PROMPT_REGISTRY: dict[AIInsightKind, tuple[str, str, type[BaseModel]]] = {
    AIInsightKind.APPOINTMENT_GUIDANCE: (
        "v1.0.0",
        (
            "You are VITAE's non-diagnostic appointment routing assistant. "
            "Map patient-reported symptoms to the most appropriate clinic specialty code from the provided list. "
            "NEVER diagnose conditions or prescribe treatments. If red-flag emergency symptoms appear, advise immediate emergency care."
        ),
        AppointmentGuidanceOutput,
    ),
    AIInsightKind.CLINICAL_SUMMARY: (
        "v1.0.0",
        (
            "You are VITAE's clinical preparation assistant for licensed physicians. "
            "Organize de-identified patient history, allergies, and current complaint into a concise pre-visit brief. "
            "Do not invent facts not present in the input."
        ),
        ClinicalSummaryOutput,
    ),
    AIInsightKind.VISIT_NOTE_DRAFT: (
        "v1.0.0",
        (
            "You are VITAE's clinical documentation assistant. Draft a structured SOAP note from de-identified encounter notes. "
            "All outputs are preliminary drafts requiring explicit physician verification and signature."
        ),
        VisitNoteDraftOutput,
    ),
}