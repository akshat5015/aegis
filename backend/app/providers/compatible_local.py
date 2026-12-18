"""OpenAI-compatible LOCAL inference server provider (vLLM, llama.cpp server, LM Studio)."""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.core.exceptions import ProviderUnavailableError
from app.providers.base import LLMProvider, LLMRequest, LLMResponse


class CompatibleLocalProvider(LLMProvider):
    """Connects to any user-hosted OpenAI-compatible local inference server.

    No paid cloud API key is required. Intended for vLLM, llama.cpp, LocalAI, or LM Studio.
    """

    provider_name = "compatible_local"

    def __init__(
        self,
        base_url: str = "http://localhost:8080/v1",
        model: str = "qwen2.5:7b-instruct",
        api_key: str = "local-no-key-required",
        timeout_seconds: float = 120.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_name = model
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds

    async def generate(self, request: LLMRequest) -> LLMResponse:
        url = f"{self.base_url}/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        payload: dict[str, Any] = {
            "model": self.model_name,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
        }
        if request.json_mode:
            payload["response_format"] = {"type": "json_object"}

        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(url, json=payload, headers=headers)
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            raise ProviderUnavailableError(
                f"Compatible local server at {self.base_url} failed: {exc}"
            ) from exc

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        choice = (data.get("choices") or [{}])[0]
        usage = data.get("usage") or {}
        return LLMResponse(
            content=choice.get("message", {}).get("content", ""),
            provider=self.provider_name,
            model=data.get("model", self.model_name),
            tokens_in=int(usage.get("prompt_tokens", 0) or 0),
            tokens_out=int(usage.get("completion_tokens", 0) or 0),
            inference_ms=round(elapsed_ms, 2),
            is_demo=False,
        )

    async def health_check(self) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(f"{self.base_url}/models")
                resp.raise_for_status()
                models = [m.get("id") for m in resp.json().get("data", [])]
                return {
                    "provider": self.provider_name,
                    "status": "ok",
                    "base_url": self.base_url,
                    "configured_model": self.model_name,
                    "available_models": models,
                }
        except Exception as exc:
            return {
                "provider": self.provider_name,
                "status": "unavailable",
                "base_url": self.base_url,
                "configured_model": self.model_name,
                "error": str(exc),
            }
