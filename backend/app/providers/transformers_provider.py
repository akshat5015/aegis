"""Hugging Face Transformers local inference provider (optional heavy dependency)."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from app.core.exceptions import ProviderUnavailableError
from app.providers.base import LLMProvider, LLMRequest, LLMResponse


class TransformersProvider(LLMProvider):
    """Runs open-weight Hugging Face causal LMs locally without paid APIs.

    Supports CPU execution (slow for 7B models) and optional GPU/4-bit quantization.
    """

    provider_name = "transformers"

    def __init__(
        self,
        model_id: str = "Qwen/Qwen2.5-7B-Instruct",
        device: str = "auto",
        load_in_4bit: bool = False,
    ) -> None:
        self.model_name = model_id
        self.device = device
        self.load_in_4bit = load_in_4bit
        self._pipeline = None
        self._tokenizer = None
        self._load_error: str | None = None

    def _ensure_loaded(self) -> None:
        if self._pipeline is not None:
            return
        try:
            import torch  # type: ignore
            from transformers import AutoModelForCausalLM, AutoTokenizer, pipeline  # type: ignore
        except ImportError as exc:
            self._load_error = (
                "Optional dependencies 'transformers' and 'torch' are not installed. "
                "Install them with: pip install -r requirements-local-ai.txt"
            )
            raise ProviderUnavailableError(self._load_error) from exc

        model_kwargs: dict[str, Any] = {}
        if self.device == "auto":
            model_kwargs["device_map"] = "auto" if torch.cuda.is_available() else None
        if self.load_in_4bit and torch.cuda.is_available():
            model_kwargs["load_in_4bit"] = True

        self._tokenizer = AutoTokenizer.from_pretrained(self.model_name)
        model = AutoModelForCausalLM.from_pretrained(self.model_name, **model_kwargs)
        self._pipeline = pipeline("text-generation", model=model, tokenizer=self._tokenizer)

    def _generate_sync(self, request: LLMRequest) -> LLMResponse:
        self._ensure_loaded()
        assert self._tokenizer is not None and self._pipeline is not None
        start = time.perf_counter()
        messages = [{"role": m.role, "content": m.content} for m in request.messages]
        prompt = self._tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        outputs = self._pipeline(
            prompt,
            max_new_tokens=request.max_tokens,
            temperature=max(request.temperature, 0.01),
            do_sample=request.temperature > 0.0,
            return_full_text=False,
        )
        content = outputs[0]["generated_text"]
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        tokens_in = len(self._tokenizer.encode(prompt))
        tokens_out = len(self._tokenizer.encode(content))
        return LLMResponse(
            content=content,
            provider=self.provider_name,
            model=self.model_name,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            inference_ms=round(elapsed_ms, 2),
            is_demo=False,
            raw_metadata={"device": self.device, "load_in_4bit": self.load_in_4bit},
        )

    async def generate(self, request: LLMRequest) -> LLMResponse:
        return await asyncio.to_thread(self._generate_sync, request)

    async def health_check(self) -> dict[str, Any]:
        try:
            import transformers  # type: ignore  # noqa: F401
            import torch  # type: ignore

            return {
                "provider": self.provider_name,
                "status": "ready" if self._pipeline is not None else "lazy_unloaded",
                "configured_model": self.model_name,
                "cuda_available": bool(torch.cuda.is_available()),
                "mps_available": bool(
                    getattr(torch.backends, "mps", None) and torch.backends.mps.is_available()
                ),
                "note": "CPU inference works for smaller models; 7B models are significantly faster on GPU or via quantized Ollama.",
            }
        except ImportError:
            return {
                "provider": self.provider_name,
                "status": "unavailable",
                "configured_model": self.model_name,
                "error": "Install optional local AI packages: pip install -r requirements-local-ai.txt",
            }
