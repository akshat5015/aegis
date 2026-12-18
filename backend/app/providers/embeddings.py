"""Local embedding providers.

Primary default: sentence-transformers/all-MiniLM-L6-v2 (Apache 2.0, local).
Offline fallback: deterministic feature-hashing bag-of-words vectors (384-dim) used
ONLY when sentence-transformers is not installed or explicitly configured.
The active embedding backend is always transparently surfaced in API metadata.
"""

from __future__ import annotations

import hashlib
import math
import re
from abc import ABC, abstractmethod
from typing import Any

TOKEN_RE = re.compile(r"[a-z0-9]{2,}")


class EmbeddingProvider(ABC):
    provider_name: str = "base"
    model_name: str = "unknown"
    dimension: int = 384
    is_neural: bool = False

    @abstractmethod
    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts into float vectors of length `self.dimension`."""

    def embed_query(self, text: str) -> list[float]:
        return self.embed_texts([text])[0]

    @abstractmethod
    def health_check(self) -> dict[str, Any]:
        """Return embedding backend status."""


class SentenceTransformersEmbeddingProvider(EmbeddingProvider):
    provider_name = "sentence_transformers"
    is_neural = True

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2", dimension: int = 384) -> None:
        self.model_name = model_name
        self.dimension = dimension
        self._model = None

    def _ensure_loaded(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer  # type: ignore

            self._model = SentenceTransformer(self.model_name)
        return self._model

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._ensure_loaded()
        vectors = model.encode(texts, normalize_embeddings=True)
        return [[float(x) for x in vec] for vec in vectors]

    def health_check(self) -> dict[str, Any]:
        try:
            import sentence_transformers  # type: ignore  # noqa: F401

            return {
                "provider": self.provider_name,
                "model": self.model_name,
                "dimension": self.dimension,
                "is_neural": True,
                "license": "Apache-2.0",
                "status": "loaded" if self._model is not None else "available",
            }
        except ImportError:
            return {
                "provider": self.provider_name,
                "model": self.model_name,
                "dimension": self.dimension,
                "is_neural": True,
                "status": "unavailable",
                "hint": "Install optional local AI packages: pip install -r requirements-local-ai.txt",
            }


class LocalHashEmbeddingProvider(EmbeddingProvider):
    """Deterministic local lexical feature-hashing embedding (zero external dependencies).

    Explicitly NOT a neural embedding model; clearly labeled in metadata so offline
    tests, Demo Mode, and minimal environments can run full RAG retrieval pipelines.
    """

    provider_name = "tfidf_hash_fallback"
    model_name = "local-feature-hash-384"
    is_neural = False

    def __init__(self, dimension: int = 384) -> None:
        self.dimension = dimension

    def _embed_one(self, text: str) -> list[float]:
        vec = [0.0] * self.dimension
        tokens = TOKEN_RE.findall(text.lower())
        if not tokens:
            return vec
        # Unigrams + bigrams for better semantic phrase recall
        features = list(tokens)
        for i in range(len(tokens) - 1):
            features.append(f"{tokens[i]}_{tokens[i + 1]}")
        for feat in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self.dimension
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            weight = 1.5 if "_" in feat else 1.0
            vec[idx] += sign * weight
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [round(v / norm, 6) for v in vec]

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    def health_check(self) -> dict[str, Any]:
        return {
            "provider": self.provider_name,
            "model": self.model_name,
            "dimension": self.dimension,
            "is_neural": False,
            "status": "ok",
            "note": (
                "Using local lexical feature-hashing fallback because sentence-transformers "
                "is not installed or configured. Install requirements-local-ai.txt for neural "
                "embeddings (sentence-transformers/all-MiniLM-L6-v2)."
            ),
        }


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)
