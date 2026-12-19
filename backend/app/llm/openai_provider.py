"""OpenAI adapter (Responses API)."""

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
    LLMTimeout,
)


class OpenAIProvider:
    name = "openai"
    is_mock = False

    def __init__(self) -> None:
        self._client = None

    def configured(self) -> bool:
        return bool(get_settings().openai_api_key)

    def _get_client(self):
        if not self.configured():
            raise LLMNotConfigured("OPENAI_API_KEY is not set", provider=self.name)
        if self._client is None:
            import openai

            self._client = openai.OpenAI(api_key=get_settings().openai_api_key, max_retries=0)
        return self._client

    def _map_error(self, exc: Exception) -> LLMError:
        import openai

        if isinstance(exc, openai.APITimeoutError):
            return LLMTimeout(str(exc), provider=self.name)
        if isinstance(exc, openai.RateLimitError):
            return LLMRateLimited(str(exc), provider=self.name, status=429)
        if isinstance(exc, openai.AuthenticationError | openai.PermissionDeniedError):
            return LLMAuthError("OpenAI rejected the API key", provider=self.name, status=401)
        if isinstance(exc, openai.APIStatusError):
            if exc.status_code >= 500:
                return LLMServerError(str(exc), provider=self.name, status=exc.status_code)
            return LLMError(str(exc), provider=self.name, status=exc.status_code)
        if isinstance(exc, openai.APIConnectionError):
            return LLMServerError(str(exc), provider=self.name)
        return LLMError(str(exc), provider=self.name)

    def _kwargs(self, request: LLMRequest, model: str) -> dict:
        kwargs: dict = {
            "model": model,
            "instructions": request.system,
            "input": [{"role": m.role, "content": m.content} for m in request.messages],
            "max_output_tokens": request.max_tokens,
        }
        if request.json_schema is not None:
            kwargs["text"] = {
                "format": {
                    "type": "json_schema",
                    "name": request.schema_name,
                    "schema": request.json_schema,
                    "strict": True,
                }
            }
        return kwargs

    def generate(self, request: LLMRequest, model: str, timeout: float) -> LLMResponse:
        client = self._get_client()
        start = time.perf_counter()
        try:
            resp = client.responses.create(**self._kwargs(request, model), timeout=timeout)
        except Exception as exc:
            raise self._map_error(exc) from exc
        usage = getattr(resp, "usage", None)
        return LLMResponse(
            text=resp.output_text or "",
            provider=self.name,
            model=model,
            tokens_in=getattr(usage, "input_tokens", 0) or 0,
            tokens_out=getattr(usage, "output_tokens", 0) or 0,
            latency_ms=int((time.perf_counter() - start) * 1000),
            raw_stop_reason=getattr(resp, "status", None),
        )

    def stream(self, request: LLMRequest, model: str, timeout: float) -> Iterator[str]:
        client = self._get_client()
        try:
            with client.responses.stream(**self._kwargs(request, model), timeout=timeout) as stream:
                for event in stream:
                    if getattr(event, "type", "") == "response.output_text.delta":
                        yield event.delta
        except Exception as exc:
            raise self._map_error(exc) from exc
