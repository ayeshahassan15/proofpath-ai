"""Google Gemini adapter (google-genai SDK)."""

from __future__ import annotations

import time
from collections.abc import Iterator

from app.core.config import get_settings
from app.llm.base import (
    LLMAuthError,
    LLMError,
    LLMNotConfigured,
    LLMRateLimited,
    LLMRequest,
    LLMResponse,
    LLMServerError,
)

THINKING_HEADROOM = 8192


class GeminiProvider:
    name = "gemini"
    is_mock = False

    def __init__(self) -> None:
        self._client = None

    def configured(self) -> bool:
        return bool(get_settings().google_api_key)

    def _get_client(self):
        if not self.configured():
            raise LLMNotConfigured("GOOGLE_API_KEY is not set", provider=self.name)
        if self._client is None:
            from google import genai

            self._client = genai.Client(api_key=get_settings().google_api_key)
        return self._client

    def _map_error(self, exc: Exception) -> LLMError:
        try:
            from google.genai import errors
        except Exception:  # pragma: no cover
            return LLMError(str(exc), provider=self.name)
        if isinstance(exc, errors.APIError):
            code = getattr(exc, "code", None) or 0
            if code == 429:
                return LLMRateLimited(str(exc), provider=self.name, status=429)
            # Google answers an invalid key with 400 (reason API_KEY_INVALID), not 401.
            if code in (401, 403) or "API_KEY_INVALID" in str(exc):
                return LLMAuthError("Gemini rejected the API key", provider=self.name, status=code)
            if code == 402:
                return LLMError("The Gemini account has no credit left", provider=self.name, status=code)
            if code >= 500:
                return LLMServerError(str(exc), provider=self.name, status=code)
            return LLMError(str(exc), provider=self.name, status=code)
        return LLMServerError(str(exc), provider=self.name)

    def _config(self, request: LLMRequest, timeout: float):
        from google.genai import types

        # Gemini 3 models think before answering, and thinking counts towards max_output_tokens: without headroom
        # the JSON is cut off. They also ignore temperature, so it is not sent.
        cfg: dict = {
            "system_instruction": request.system,
            "max_output_tokens": request.max_tokens + THINKING_HEADROOM,
            "thinking_config": types.ThinkingConfig(thinking_level="low"),
            "http_options": types.HttpOptions(timeout=int(timeout * 1000)),
        }
        if request.json_schema is not None:
            cfg["response_mime_type"] = "application/json"
            cfg["response_json_schema"] = request.json_schema
        return types.GenerateContentConfig(**cfg)

    def _contents(self, request: LLMRequest) -> list[dict]:
        return [
            {"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]}
            for m in request.messages
        ]

    def generate(self, request: LLMRequest, model: str, timeout: float) -> LLMResponse:
        client = self._get_client()
        start = time.perf_counter()
        try:
            resp = client.models.generate_content(
                model=model, contents=self._contents(request), config=self._config(request, timeout)
            )
        except Exception as exc:
            raise self._map_error(exc) from exc
        usage = getattr(resp, "usage_metadata", None)
        return LLMResponse(
            text=resp.text or "",
            provider=self.name,
            model=model,
            tokens_in=getattr(usage, "prompt_token_count", 0) or 0,
            # Thinking tokens are billed as output.
            tokens_out=(getattr(usage, "candidates_token_count", 0) or 0)
            + (getattr(usage, "thoughts_token_count", 0) or 0),
            latency_ms=int((time.perf_counter() - start) * 1000),
        )

    def stream(self, request: LLMRequest, model: str, timeout: float) -> Iterator[str]:
        client = self._get_client()
        try:
            for chunk in client.models.generate_content_stream(
                model=model, contents=self._contents(request), config=self._config(request, timeout)
            ):
                if chunk.text:
                    yield chunk.text
        except Exception as exc:
            raise self._map_error(exc) from exc
