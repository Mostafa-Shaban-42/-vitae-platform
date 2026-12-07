# backend/app/ai/redaction.py
"""Deterministic PII stripping prior to external AI provider calls."""
from dataclasses import dataclass
import re
from typing import Any

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{2,4}\)?[-.\s]?){2,4}\d{2,4}")
_NATIONAL_ID_RE = re.compile(r"\b\d{10,16}\b")
_MRN_RE = re.compile(r"\bMRN[-:\s]*[A-Z0-9-]{4,20}\b", re.IGNORECASE)


@dataclass
class RedactionResult:
    sanitized_payload: dict[str, Any]
    report: dict[str, int]


def redact_text(text: str, *, extra_tokens: list[str] | None = None) -> tuple[str, dict[str, int]]:
    counts: dict[str, int] = {}
    out = text

    if extra_tokens:
        for token in sorted({t.strip() for t in extra_tokens if t and len(t.strip()) >= 2}, key=len, reverse=True):
            pattern = re.compile(re.escape(token), re.IGNORECASE)
            out, n = pattern.subn("[REDACTED_NAME]", out)
            if n:
                counts["NAME"] = counts.get("NAME", 0) + n

    for label, regex in [
        ("EMAIL", _EMAIL_RE),
        ("MRN", _MRN_RE),
        ("NATIONAL_ID", _NATIONAL_ID_RE),
        ("PHONE", _PHONE_RE),
    ]:
        out, n = regex.subn(f"[REDACTED_{label}]", out)
        if n:
            counts[label] = counts.get(label, 0) + n

    return out, counts


def redact_payload(
    payload: dict[str, Any],
    *,
    patient_identifiers: list[str] | None = None,
) -> RedactionResult:
    total_counts: dict[str, int] = {}

    def _walk(node: Any) -> Any:
        if isinstance(node, str):
            cleaned, c = redact_text(node, extra_tokens=patient_identifiers)
            for k, v in c.items():
                total_counts[k] = total_counts.get(k, 0) + v
            return cleaned
        if isinstance(node, list):
            return [_walk(item) for item in node]
        if isinstance(node, dict):
            return {k: _walk(v) for k, v in node.items()}
        return node

    return RedactionResult(sanitized_payload=_walk(payload), report=total_counts)