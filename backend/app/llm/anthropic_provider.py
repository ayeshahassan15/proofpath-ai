"""Anthropic Claude adapter (Messages API with structured outputs)."""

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


class AnthropicProvider:
    name = "anthropic"
    is_mock = False

    def __init__(self) -> None:
        self._client = None

    def configured(self) -> bool:
        return bool(get_settings().anthropic_api_key)

    def _get_client(self):
        if not self.configured():
            raise LLMNotConfigured("ANTHROPIC_API_KEY is not set", provider=self.name)
        if self._client is None:
            import anthropic

            self._client = anthropic.Anthropic(api_key=get_settings().anthropic_api_key, max_retries=0)
        return self._client

    def _map_error(self, exc: Exception) -> LLMError:
        import anthropic

        if isinstance(exc, anthropic.APITimeoutError):
            return LLMTimeout(str(exc), provider=self.name)
        if isinstance(exc, anthropic.RateLimitError):
            return LLMRateLimited(str(exc), provider=self.name, status=429)
        if isinstance(exc, anthropic.AuthenticationError | anthropic.PermissionDeniedError):
            return LLMAuthError("Anthropic rejected the API key", provider=self.name, status=401)
        if isinstance(exc, anthropic.APIStatusError):
            if exc.status_code >= 500 or exc.status_code == 529:
                return LLMServerError(str(exc), provider=self.name, status=exc.status_code)
            return LLMError(str(exc), provider=self.name, status=exc.status_code)
        if isinstance(exc, anthropic.APIConnectionError):
            return LLMServerError(str(exc), provider=self.name)
        return LLMError(str(exc), provider=self.name)

    def _kwargs(self, request: LLMRequest, model: str) -> dict:
        kwargs: dict = {
            "model": model,
            "max_tokens": request.max_tokens,
            "system": request.system,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
        }
        if request.json_schema is not None:
            kwargs["output_config"] = {"format": {"type": "json_schema", "schema": request.json_schema}}
        return kwargs

    def generate(self, request: LLMRequest, model: str, timeout: float) -> LLMResponse:
        client = self._get_client()
        start = time.perf_counter()
        try:
            resp = client.messages.create(**self._kwargs(request, model), timeout=timeout)
        except Exception as exc:
            raise self._map_error(exc) from exc
        text = "".join(block.text for block in resp.content if getattr(block, "type", "") == "text")
        return LLMResponse(
            text=text,
            provider=self.name,
            model=model,
            tokens_in=resp.usage.input_tokens or 0,
            tokens_out=resp.usage.output_tokens or 0,
            latency_ms=int((time.perf_counter() - start) * 1000),
            raw_stop_reason=resp.stop_reason,
        )

    def stream(self, request: LLMRequest, model: str, timeout: float) -> Iterator[str]:
        client = self._get_client()
        try:
            with client.messages.stream(**self._kwargs(request, model), timeout=timeout) as stream:
                yield from stream.text_stream
        except Exception as exc:
            raise self._map_error(exc) from exc
