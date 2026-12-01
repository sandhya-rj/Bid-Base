"""Sparse lexical BM25 retrieval index using rank-bm25."""

from __future__ import annotations

from rank_bm25 import BM25Okapi

from app.services.retrieval.embeddings import tokenize_procurement


class BM25Index:
    """In-memory BM25Okapi index over workspace documents."""

    def __init__(self, doc_ids: list[str], texts: list[str]) -> None:
        if len(doc_ids) != len(texts):
            raise ValueError("doc_ids and texts must have identical length")
        self._doc_ids = list(doc_ids)
        self._tokenized = [tokenize_procurement(t) or ["_empty_"] for t in texts]
        self._bm25 = BM25Okapi(self._tokenized) if self._doc_ids else None

    def search(self, query: str, top_k: int = 20) -> list[tuple[str, float]]:
        """Return (doc_id, bm25_score) sorted descending."""
        if not self._doc_ids or self._bm25 is None or top_k <= 0:
            return []
        q_tokens = tokenize_procurement(query)
        if not q_tokens:
            return []
        scores = self._bm25.get_scores(q_tokens)
        paired = [
            (doc_id, float(score))
            for doc_id, score in zip(self._doc_ids, scores)
        ]
        paired.sort(key=lambda item: (-item[1], item[0]))
        return paired[:top_k]
