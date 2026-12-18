"""Modular LLM Provider abstraction for open-weight local models."""

from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod
from typing import Any, Literal, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T", bound=BaseModel)


class LLMMessage(BaseModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str


class LLMRequest(BaseModel):
    messages: list[LLMMessage]
    temperature: float = 0.1
    max_tokens: int = 2048
    json_mode: bool = False
    task_hint: str | None = None
    context: dict[str, Any] = Field(default_factory=dict)


class LLMResponse(BaseModel):
    content: str
    provider: str
    model: str
    tokens_in: int = 0
    tokens_out: int = 0
    inference_ms: float = 0.0
    is_demo: bool = False
    raw_metadata: dict[str, Any] = Field(default_factory=dict)


def extract_json_object(text: str) -> dict[str, Any]:
    """Safely extract the first valid JSON object from model text output.

    Local open-weight models sometimes wrap JSON in markdown fences or include
    brief framing prose. This handles those cases cleanly without eval().
    """
    stripped = text.strip()
    if not stripped:
        raise ValueError("Empty model response; expected JSON object.")

    # Direct parse
    if stripped.startswith("{"):
        try:
            obj = json.loads(stripped)
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass

    # Fenced code block ```json ... ```
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", stripped, re.DOTALL | re.IGNORECASE)
    if fence_match:
        try:
            obj = json.loads(fence_match.group(1))
            if isinstance(obj, dict):
                return obj
        except json.JSONDecodeError:
            pass

    # Brace scanning for first balanced JSON object
    start = stripped.find("{")
    while start != -1:
        depth = 0
        in_str = False
        escape = False
        for i in range(start, len(stripped)):
            ch = stripped[i]
            if in_str:
                if escape:
                    escape = False
                elif ch == "\\":
                    escape = True
                elif ch == '"':
                    in_str = False
            else:
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        candidate = stripped[start : i + 1]
                        try:
                            obj = json.loads(candidate)
                            if isinstance(obj, dict):
                                return obj
                        except json.JSONDecodeError:
                            break
        start = stripped.find("{", start + 1)

    raise ValueError(f"Could not extract valid JSON object from model output: {stripped[:240]}")


class LLMProvider(ABC):
    """Abstract base class for local/open-weight LLM providers."""

    provider_name: str = "base"
    model_name: str = "unknown"
    is_demo: bool = False

    @abstractmethod
    async def generate(self, request: LLMRequest) -> LLMResponse:
        """Generate a text completion."""

    @abstractmethod
    async def health_check(self) -> dict[str, Any]:
        """Return connectivity/availability metadata for the provider."""

    async def generate_structured(
        self,
        request: LLMRequest,
        schema: type[T],
    ) -> tuple[T, LLMResponse]:
        """Generate a validated Pydantic object using JSON mode and controlled parsing."""
        schema_json = json.dumps(schema.model_json_schema(), indent=2)
        enriched_messages = list(request.messages)
        enriched_messages.append(
            LLMMessage(
                role="system",
                content=(
                    "Respond ONLY with a single valid JSON object matching this JSON Schema. "
                    "Do not include markdown commentary or text outside the JSON.\n"
                    f"Schema:\n{schema_json}"
                ),
            )
        )
        req = request.model_copy(update={"messages": enriched_messages, "json_mode": True})
        response = await self.generate(req)
        payload = extract_json_object(response.content)
        parsed = schema.model_validate(payload)
        return parsed, response
