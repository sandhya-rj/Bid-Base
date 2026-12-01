"""Second-stage BAAI cross-encoder reranker with deterministic lexical fallback."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from app.core.config import get_settings
from app.services.retrieval.embeddings import tokenize_procurement

DEFAULT_RERANKER_MODEL = "BAAI/bge-reranker-v2-m3"


@dataclass(frozen=True)
class RerankResult:
    """Scored candidate returned by the reranker."""

    doc_id: str
    score: float
    model: str


class BgeCrossEncoderReranker:
    """Lazy-loaded BAAI/bge-reranker-v2-m3 with deterministic lexical overlap fallback."""

    def __init__(self, model_name: str = DEFAULT_RERANKER_MODEL) -> None:
        self.model_name = model_name
        self._model: Any | None = None

    def _can_use_transformers(self) -> bool:
        settings = get_settings()
        if not settings.ENABLE_LOCAL_TRANSFORMERS:
            return False
        try:
            import sentence_transformers  # noqa: F401

            return True
        except ImportError:
            return False

    def _get_model(self) -> Any:
        if self._model is None:
            from sentence_transformers import CrossEncoder

            self._model = CrossEncoder(self.model_name)
        return self._model

    def rerank(
        self,
        query: str,
        candidates: list[tuple[str, str]],
        top_k: int = 20,
    ) -> list[RerankResult]:
        """Rerank (doc_id, text) pairs against query and return normalized [0, 1] scores."""
        if not query.strip() or not candidates or top_k <= 0:
            return []

        if self._can_use_transformers():
            pairs = [(query, text) for _doc_id, text in candidates]
            raw_scores = self._get_model().predict(pairs)
            scored = [
                RerankResult(
                    doc_id=doc_id,
                    score=1.0 / (1.0 + math.exp(-float(s))),
                    model=self.model_name,
                )
                for (doc_id, _text), s in zip(candidates, raw_scores)
            ]
            scored.sort(key=lambda r: (-r.score, r.doc_id))
            return scored[:top_k]

        # Deterministic lexical coverage + bigram overlap fallback
        q_tokens = tokenize_procurement(query)
        q_set = set(q_tokens)
        q_bigrams = set(zip(q_tokens, q_tokens[1:])) if len(q_tokens) > 1 else set()

        results: list[RerankResult] = []
        for doc_id, text in candidates:
            d_tokens = tokenize_procurement(text)
            if not d_tokens or not q_set:
                results.append(
                    RerankResult(
                        doc_id=doc_id,
                        score=0.0,
                        model="deterministic-lexical-fallback",
                    )
                )
                continue

            d_set = set(d_tokens)
            token_overlap = len(q_set & d_set) / len(q_set)
            d_bigrams = set(zip(d_tokens, d_tokens[1:])) if len(d_tokens) > 1 else set()
            bigram_overlap = (
                (len(q_bigrams & d_bigrams) / len(q_bigrams)) if q_bigrams else 0.0
            )
            score = min(1.0, (0.75 * token_overlap) + (0.25 * bigram_overlap))
            results.append(
                RerankResult(
                    doc_id=doc_id,
                    score=round(score, 6),
                    model="deterministic-lexical-fallback",
                )
            )

        results.sort(key=lambda r: (-r.score, r.doc_id))
        return results[:top_k]
