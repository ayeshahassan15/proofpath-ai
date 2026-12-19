"""Provider-agnostic LLM interface."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Protocol

from pydantic import BaseModel


class LLMError(Exception):
    """Base class for provider errors."""

    code = "llm_error"
    retryable = False

    def __init__(self, message: str, *, provider: str = "", status: int | None = None):
        super().__init__(message)
        self.provider = provider
        self.status = status


class LLMTimeout(LLMError):
    code = "timeout"
    retryable = True


class LLMRateLimited(LLMError):
    code = "rate_limited"
    retryable = True


class LLMServerError(LLMError):
    code = "server_error"
    retryable = True


class LLMAuthError(LLMError):
    code = "auth_error"


class LLMInvalidOutput(LLMError):
    code = "invalid_output"


class LLMNotConfigured(LLMError):
    code = "not_configured"


@dataclass
class Message:
    role: str  # "user" | "assistant"
    content: str


@dataclass
class LLMRequest:
    system: str
    messages: list[Message]
    max_tokens: int = 2048
    temperature: float | None = 0.2
    json_schema: dict[str, Any] | None = None  # when set, request structured JSON
    schema_name: str = "output"


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: int = 0
    is_mock: bool = False
    raw_stop_reason: str | None = None
    parsed: Any = None
    meta: dict[str, Any] = field(default_factory=dict)


class LLMProvider(Protocol):
    name: str
    is_mock: bool

    def configured(self) -> bool: ...

    def generate(self, request: LLMRequest, model: str, timeout: float) -> LLMResponse: ...

    def stream(self, request: LLMRequest, model: str, timeout: float) -> Iterator[str]: ...


def strict_json_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Pydantic JSON schema adapted for strict structured-output modes.

    - inline $defs references
    - every object: additionalProperties false and all properties required
    - drop unsupported keywords (formats/limits are re-checked by Pydantic after parsing)
    """
    schema = model.model_json_schema()
    defs = schema.pop("$defs", {})
    drop = {"title", "default", "minLength", "maxLength", "minimum", "maximum", "minItems", "maxItems",
            "exclusiveMinimum", "exclusiveMaximum", "pattern", "format", "examples"}

    def resolve(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                ref = node["$ref"].split("/")[-1]
                return resolve(dict(defs[ref]))
            out = {k: resolve(v) for k, v in node.items() if k not in drop}
            if out.get("type") == "object" or "properties" in out:
                out["type"] = "object"
                props = out.get("properties", {})
                out["required"] = list(props.keys())
                out["additionalProperties"] = False
            return out
        if isinstance(node, list):
            return [resolve(v) for v in node]
        return node

    return resolve(schema)


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.M)


def extract_json(text: str) -> Any:
    """Parse JSON from a model reply, tolerating code fences and leading prose."""
    cleaned = _FENCE.sub("", text.strip())
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        start = min([i for i in (cleaned.find("{"), cleaned.find("[")) if i >= 0], default=-1)
        if start < 0:
            raise
        end = max(cleaned.rfind("}"), cleaned.rfind("]"))
        return json.loads(cleaned[start : end + 1])
