"""Provider factory selecting configured open-weight LLM and embedding backends."""

from __future__ import annotations

from functools import lru_cache

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.providers.base import LLMProvider
from app.providers.compatible_local import CompatibleLocalProvider
from app.providers.demo_provider import DemoProvider
from app.providers.embeddings import (
    EmbeddingProvider,
    LocalHashEmbeddingProvider,
    SentenceTransformersEmbeddingProvider,
)
from app.providers.ollama import OllamaProvider
from app.providers.transformers_provider import TransformersProvider

logger = get_logger(__name__)


def build_llm_provider(settings: Settings | None = None, force_mode: str | None = None) -> LLMProvider:
    cfg = settings or get_settings()
    mode = force_mode or cfg.aegis_mode
    if mode == "demo" or cfg.llm_provider == "demo":
        return DemoProvider()

    if cfg.llm_provider == "ollama":
        return OllamaProvider(
            base_url=cfg.ollama_base_url,
            model=cfg.llm_model,
            timeout_seconds=cfg.llm_request_timeout_seconds,
        )
    if cfg.llm_provider == "transformers":
        return TransformersProvider(
            model_id=cfg.hf_model_id,
            device=cfg.hf_device,
            load_in_4bit=cfg.hf_load_in_4bit,
        )
    if cfg.llm_provider == "compatible_local":
        return CompatibleLocalProvider(
            base_url=cfg.compatible_local_base_url,
            model=cfg.llm_model,
            api_key=cfg.compatible_local_api_key,
            timeout_seconds=cfg.llm_request_timeout_seconds,
        )
    return OllamaProvider(base_url=cfg.ollama_base_url, model=cfg.llm_model)


@lru_cache
def get_embedding_provider() -> EmbeddingProvider:
    cfg = get_settings()
    if cfg.embedding_provider == "sentence_transformers":
        try:
            import sentence_transformers  # type: ignore  # noqa: F401

            return SentenceTransformersEmbeddingProvider(
                model_name=cfg.embedding_model,
                dimension=cfg.embedding_dimension,
            )
        except ImportError:
            logger.info(
                "sentence-transformers not installed; falling back to local feature-hash embeddings "
                "(install backend/requirements-local-ai.txt for neural embeddings)."
            )
            return LocalHashEmbeddingProvider(dimension=cfg.embedding_dimension)
    return LocalHashEmbeddingProvider(dimension=cfg.embedding_dimension)
