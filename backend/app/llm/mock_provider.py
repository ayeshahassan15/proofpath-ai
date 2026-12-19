"""Deterministic mock provider for development and automated tests ONLY.

Every response is labelled as mock (`is_mock=True`, provider "mock", and text prefixed with "[MOCK]").
It is never available when ENVIRONMENT is staging or production.
"""

from __future__ import annotations

import json
from collections import deque
from collections.abc import Callable, Iterator
from typing import Any

from app.llm.base import LLMError, LLMRequest, LLMResponse

MOCK_LABEL = "[MOCK]"


def _instance_from_schema(schema: dict[str, Any], name: str = "value") -> Any:
    if "anyOf" in schema:
        non_null = [s for s in schema["anyOf"] if s.get("type") != "null"]
        return _instance_from_schema(non_null[0], name) if non_null else None
    if "enum" in schema:
        return schema["enum"][0]
    t = schema.get("type")
    if isinstance(t, list):
        t = next((x for x in t if x != "null"), "string")
    if t == "object":
        return {k: _instance_from_schema(v, k) for k, v in schema.get("properties", {}).items()}
    if t == "array":
        return [_instance_from_schema(schema.get("items", {"type": "string"}), name)]
    if t == "integer":
        return 1
    if t == "number":
        return 0.5
    if t == "boolean":
        return False
    return f"{MOCK_LABEL} {name}"


class MockProvider:
    name = "mock"
    is_mock = True

    def __init__(self) -> None:
        # Scripted replies used by tests: either a string/dict or an exception to raise.
        self.queue: deque[Any] = deque()
        self.handlers: dict[str, Callable[[LLMRequest], Any]] = {}
        self.calls: list[LLMRequest] = []

    def configured(self) -> bool:
        return True

    def reset(self) -> None:
        self.queue.clear()
        self.handlers.clear()
        self.calls.clear()

    def _reply(self, request: LLMRequest) -> str:
        if self.queue:
            item = self.queue.popleft()
            if isinstance(item, Exception):
                raise item
            return item if isinstance(item, str) else json.dumps(item)
        handler = self.handlers.get(request.schema_name)
        if handler is not None:
            out = handler(request)
            if isinstance(out, Exception):
                raise out
            return out if isinstance(out, str) else json.dumps(out)
        if request.json_schema is not None:
            return json.dumps(_instance_from_schema(request.json_schema))
        return f"{MOCK_LABEL} This is a development mock response. No real model was called."

    def generate(self, request: LLMRequest, model: str, timeout: float) -> LLMResponse:
        self.calls.append(request)
        text = self._reply(request)
        prompt_len = len(request.system) + sum(len(m.content) for m in request.messages)
        return LLMResponse(
            text=text,
            provider=self.name,
            model=model or "mock-1",
            tokens_in=prompt_len // 4,
            tokens_out=len(text) // 4,
            latency_ms=1,
            is_mock=True,
        )

    def stream(self, request: LLMRequest, model: str, timeout: float) -> Iterator[str]:
        text = self.generate(request, model, timeout).text
        for i in range(0, len(text), 24):
            yield text[i : i + 24]


class FailingProvider(MockProvider):
    """Test helper that always fails with the given error."""

    def __init__(self, error: LLMError):
        super().__init__()
        self.error = error

    def generate(self, request: LLMRequest, model: str, timeout: float) -> LLMResponse:
        self.calls.append(request)
        raise self.error
