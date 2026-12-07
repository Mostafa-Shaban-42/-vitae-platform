# backend/app/ai/provider.py
"""Provider-independent AI protocol and structured response container."""
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Protocol
from pydantic import BaseModel


@dataclass(frozen=True)
class AIProviderResponse:
    provider: str
    model: str
    output: dict[str, Any]
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int


class AIProviderProtocol(Protocol):
    provider_name: str

    async def generate_structured(
        self,
        *,
        model: str,
        system_instruction: str,
        user_payload: dict[str, Any],
        response_schema: type[BaseModel],
    ) -> AIProviderResponse: ...

    async def stream_text(
        self,
        *,
        model: str,
        system_instruction: str,
        user_payload: dict[str, Any],
    ) -> AsyncIterator[str]: ...