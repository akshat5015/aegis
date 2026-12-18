"""Ollama local LLM provider (default: qwen2.5:7b-instruct, Apache 2.0)."""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.core.exceptions import ProviderUnavailableError
from app.providers.base import LLMProvider, LLMRequest, LLMResponse


class OllamaProvider(LLMProvider):
    provider_name = "ollama"

    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "qwen2.5:7b-instruct",
        timeout_seconds: float = 120.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_name = model
        self.timeout_seconds = timeout_seconds

    async def generate(self, request: LLMRequest) -> LLMResponse:
        url = f"{self.base_url}/api/chat"
        payload: dict[str, Any] = {
            "model": self.model_name,
            "messages": [{"role": m.role, "content": m.content} for m in request.messages],
            "stream": False,
            "options": {
                "temperature": request.temperature,
                "num_predict": request.max_tokens,
            },
        }
        if request.json_mode:
            payload["format"] = "json"

        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(url, json=payload)
                resp.raise_for_status()
                data = resp.json()
        except httpx.ConnectError as exc:
            raise ProviderUnavailableError(
                f"Ollama server is unreachable at {self.base_url}. "
                f"Start Ollama and pull the model with: ollama pull {self.model_name}"
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise ProviderUnavailableError(
                f"Ollama returned HTTP {exc.response.status_code}: {exc.response.text[:300]}"
            ) from exc
        except Exception as exc:
            raise ProviderUnavailableError(f"Ollama inference failed: {exc}") from exc

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        content = data.get("message", {}).get("content", "")
        return LLMResponse(
            content=content,
            provider=self.provider_name,
            model=data.get("model", self.model_name),
            tokens_in=int(data.get("prompt_eval_count", 0) or 0),
            tokens_out=int(data.get("eval_count", 0) or 0),
            inference_ms=round(elapsed_ms, 2),
            is_demo=False,
            raw_metadata={
                "done_reason": data.get("done_reason"),
                "total_duration_ns": data.get("total_duration"),
                "load_duration_ns": data.get("load_duration"),
            },
        )

    async def health_check(self) -> dict[str, Any]:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                tags = resp.json().get("models", [])
                names = [m.get("name", "") for m in tags]
                installed = any(
                    n == self.model_name or n.startswith(f"{self.model_name}:")
                    for n in names
                )
                return {
                    "provider": self.provider_name,
                    "status": "ok" if installed else "model_missing",
                    "base_url": self.base_url,
                    "configured_model": self.model_name,
                    "installed_models": names,
                    "model_installed": installed,
                    "license": "Apache-2.0 (for qwen2.5:7b-instruct)",
                }
        except Exception as exc:
            return {
                "provider": self.provider_name,
                "status": "unavailable",
                "base_url": self.base_url,
                "configured_model": self.model_name,
                "error": str(exc),
                "hint": f"Install Ollama (https://ollama.com) and run: ollama pull {self.model_name}",
            }
