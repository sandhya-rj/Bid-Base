"""Hybrid opportunity matching combining BM25, dense vectors, RRF (k=60), and reranking."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from app.models.company import CompanyCapability, CompanyProfile
from app.models.opportunity import Opportunity
from app.services.retrieval.bm25 import BM25Index
from app.services.retrieval.embeddings import cosine_similarity, get_embedder
from app.services.retrieval.reranker import BgeCrossEncoderReranker
from app.services.retrieval.rrf import rrf_fuse


@dataclass(frozen=True)
class HybridMatchScore:
    """Explainable hybrid retrieval score breakdown for an opportunity."""

    opportunity_id: str
    bm25_rank: int
    dense_rank: int
    rrf_score: Decimal
    rerank_score: Decimal
    reranker_model: str
    semantic_score_100: Decimal


def build_company_query(
    company: CompanyProfile,
    capabilities: list[CompanyCapability],
) -> str:
    """Build deterministic company capability query text."""
    parts = [
        company.legal_name,
        company.capabilities_summary or "",
        " ".join(company.services or []),
        " ".join(company.naics_codes or []),
        " ".join(company.psc_codes or []),
    ]
    for cap in capabilities:
        parts.append(cap.name)
        if cap.description:
            parts.append(cap.description)
        if cap.naics_codes:
            parts.append(" ".join(cap.naics_codes))
    return " ".join(p.strip() for p in parts if p and p.strip())


def build_opportunity_doc_text(
    opp: Opportunity,
    attachment_texts: list[str] | None = None,
) -> str:
    """Build combined opportunity corpus text including attachments."""
    parts = [
        opp.title or "",
        opp.agency_name or "",
        opp.naics_code or "",
        opp.psc_code or "",
        opp.set_aside_label or opp.set_aside_code or "",
        opp.description_text or "",
        *(attachment_texts or []),
    ]
    return " ".join(p.strip() for p in parts if p and p.strip())


class HybridOpportunityMatcher:
    """Ranks opportunities against a company profile using BM25 + Dense + RRF + Reranker."""

    def __init__(self, rrf_k: int = 60) -> None:
        self.rrf_k = rrf_k
        self.embedder = get_embedder()
        self.reranker = BgeCrossEncoderReranker()

    def rank(
        self,
        company: CompanyProfile,
        capabilities: list[CompanyCapability],
        opportunities: list[Opportunity],
        attachments_by_opp: dict[str, list[str]] | None = None,
    ) -> dict[str, HybridMatchScore]:
        """Compute HybridMatchScore keyed by str(opportunity.id)."""
        if not opportunities:
            return {}

        query = build_company_query(company, capabilities)
        att_map = attachments_by_opp or {}

        doc_ids = [str(opp.id) for opp in opportunities]
        doc_texts = [
            build_opportunity_doc_text(opp, att_map.get(str(opp.id), []))
            for opp in opportunities
        ]
        text_by_id = dict(zip(doc_ids, doc_texts))

        # 1. Sparse BM25
        bm25 = BM25Index(doc_ids, doc_texts)
        bm25_ranked = [doc_id for doc_id, _score in bm25.search(query, top_k=len(doc_ids))]
        bm25_ranks = {doc_id: idx for idx, doc_id in enumerate(bm25_ranked, start=1)}

        # 2. Dense vector cosine similarity
        q_vec = self.embedder.embed_query(query)
        doc_vecs = self.embedder.embed_documents(doc_texts)
        dense_pairs = [
            (doc_id, cosine_similarity(q_vec, vec))
            for doc_id, vec in zip(doc_ids, doc_vecs)
        ]
        dense_pairs.sort(key=lambda item: (-item[1], item[0]))
        dense_ranked = [doc_id for doc_id, _sim in dense_pairs]
        dense_ranks = {doc_id: idx for idx, doc_id in enumerate(dense_ranked, start=1)}

        # 3. Deterministic RRF (k=60)
        fused = rrf_fuse([bm25_ranked, dense_ranked], k=self.rrf_k)
        rrf_by_id = {doc_id: score for doc_id, score in fused}
        max_possible_rrf = 2.0 / (self.rrf_k + 1)

        # 4. Second-stage cross-encoder rerank
        candidates = [(doc_id, text_by_id[doc_id]) for doc_id, _s in fused]
        reranked = self.reranker.rerank(query, candidates, top_k=len(candidates))
        rerank_by_id = {r.doc_id: r for r in reranked}

        out: dict[str, HybridMatchScore] = {}
        for doc_id in doc_ids:
            rrf_raw = rrf_by_id.get(doc_id, 0.0)
            rrf_norm = min(1.0, rrf_raw / max_possible_rrf) if max_possible_rrf > 0 else 0.0
            rr = rerank_by_id.get(doc_id)
            rerank_val = rr.score if rr is not None else 0.0
            rerank_model = rr.model if rr is not None else "none"

            combined_100 = Decimal(str((0.55 * rerank_val + 0.45 * rrf_norm) * 100.0)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            out[doc_id] = HybridMatchScore(
                opportunity_id=doc_id,
                bm25_rank=bm25_ranks.get(doc_id, len(doc_ids)),
                dense_rank=dense_ranks.get(doc_id, len(doc_ids)),
                rrf_score=Decimal(str(round(rrf_raw, 6))).quantize(Decimal("0.000001")),
                rerank_score=Decimal(str(round(rerank_val, 4))).quantize(Decimal("0.0001")),
                reranker_model=rerank_model,
                semantic_score_100=combined_100,
            )

        return out
