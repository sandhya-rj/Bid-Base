"""Dense embeddings with lazy sentence-transformers support and deterministic fallback."""

from __future__ import annotations

import hashlib
import math
import re
from typing import Protocol

import numpy as np

from app.core.config import get_settings

_TOKEN_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def tokenize_procurement(text: str) -> list[str]:
    """Tokenize procurement text preserving NAICS/PSC/FAR codes and hyphenated terms."""
    return _TOKEN_RE.findall((text or "").lower())


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    a = np.asarray(vec_a, dtype=np.float64)
    b = np.asarray(vec_b, dtype=np.float64)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom <= 0.0:
        return 0.0
    return float(np.dot(a, b) / denom)


class TextEmbedder(Protocol):
    """Protocol for dense text embedders."""

    dim: int

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of documents."""

    def embed_query(self, text: str) -> list[float]:
        """Embed a single query string."""


class DeterministicHashEmbedder:
    """Deterministic unit-normalized 384-dim feature-hashed embedder (no network/GPU)."""

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    def _embed_one(self, text: str) -> list[float]:
        vec = np.zeros(self.dim, dtype=np.float64)
        tokens = tokenize_procurement(text)
        if not tokens:
            return vec.tolist()

        features: list[tuple[str, float]] = [(tok, 1.0) for tok in tokens]
        for tok in tokens:
            if len(tok) >= 4:
                for i in range(len(tok) - 2):
                    features.append((f"tri:{tok[i:i+3]}", 0.35))

        for feat, weight in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self.dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign * weight

        norm = float(np.linalg.norm(vec))
        if norm > 0.0:
            vec /= norm
        return [round(float(x), 8) for x in vec]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_one(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed_one(text)


class SentenceTransformerEmbedder:
    """Lazy-loaded sentence-transformers embedder for production ML environments."""

    def __init__(self, model_name: str, dim: int = 384) -> None:
        self.model_name = model_name
        self.dim = dim
        self._model = None

    def _get_model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        return self._model

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vecs = self._get_model().encode(texts, normalize_embeddings=True)
        return [[float(x) for x in row] for row in vecs]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


def get_embedder() -> TextEmbedder:
    """Return configured dense embedder (local transformer if enabled, else deterministic hash)."""
    settings = get_settings()
    if settings.ENABLE_LOCAL_TRANSFORMERS:
        try:
            import sentence_transformers  # noqa: F401

            return SentenceTransformerEmbedder(settings.EMBEDDING_MODEL, dim=384)
        except ImportError:
            pass
    return DeterministicHashEmbedder(dim=384)
