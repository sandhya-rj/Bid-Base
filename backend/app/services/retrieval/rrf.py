"""Deterministic Reciprocal Rank Fusion (RRF) implementation."""

from __future__ import annotations


def rrf_fuse(rankings: list[list[str]], k: int = 60) -> list[tuple[str, float]]:
    """Fuse multiple ranked document-ID lists via RRF_score(d) = sum(1 / (k + rank_i(d)))."""
    if k <= 0:
        raise ValueError("RRF smoothing constant k must be positive")

    scores: dict[str, float] = {}
    for ranked_list in rankings:
        seen_in_list: set[str] = set()
        for idx, doc_id in enumerate(ranked_list, start=1):
            if doc_id in seen_in_list:
                continue
            seen_in_list.add(doc_id)
            scores[doc_id] = scores.get(doc_id, 0.0) + (1.0 / (k + idx))

    fused = list(scores.items())
    fused.sort(key=lambda item: (-item[1], item[0]))
    return fused
