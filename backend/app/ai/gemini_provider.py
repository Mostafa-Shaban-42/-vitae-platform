# backend/app/ai/gemini_provider.py
"""Google Gemini implementation using google-genai SDK with Structured JSON Outputs."""
from collections.abc import AsyncIterator
import json
import time
from typing import Any

from google import genai
from google.genai import types
from pydantic import BaseModel

from app.ai.provider import AIProviderResponse
from app.core.config import get_settings
from app.core.errors import ExternalServiceUnavailableError


class GeminiAIProvider:
    provider_name = "google_gemini"

    def _get_client(self) -> genai.Client:
        api_key = get_settings().gemini_api_key
        if api_key is None or not api_key.get_secret_value():
            raise ExternalServiceUnavailableError("VITAE_GEMINI_API_KEY is not configured.")
        return genai.Client(api_key=api_key.get_secret_value())

    async def generate_structured(
        self,
        *,
        model: str,
        system_instruction: str,
        user_payload: dict[str, Any],
        response_schema: type[BaseModel],
    ) -> AIProviderResponse:
        client = self._get_client()
        started = time.perf_counter()
        prompt_text = json.dumps(user_payload, ensure_ascii=False)

        response = await client.aio.models.generate_content(
            model=model,
            contents=prompt_text,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                response_mime_type="application/json",
                response_schema=response_schema,
                temperature=0.2,
            ),
        )
        latency_ms = int((time.perf_counter() - started) * 1000)
        parsed = response_schema.model_validate_json(response.text or "{}")

        usage = getattr(response, "usage_metadata", None)
        return AIProviderResponse(
            provider=self.provider_name,
            model=model,
            output=parsed.model_dump(mode="json"),
            input_tokens=getattr(usage, "prompt_token_count", None),
            output_tokens=getattr(usage, "candidates_token_count", None),
            latency_ms=latency_ms,
        )

    async def stream_text(
        self,
        *,
        model: str,
        system_instruction: str,
        user_payload: dict[str, Any],
    ) -> AsyncIterator[str]:
        client = self._get_client()
        prompt_text = json.dumps(user_payload, ensure_ascii=False)
        stream = await client.aio.models.generate_content_stream(
            model=model,
            contents=prompt_text,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=0.3,
            ),
        )
        async for chunk in stream:
            if chunk.text:
                yield chunk.text