# Bid Base — Phase 1 System Architecture Contract

## 1. 10-Layer Architecture Mapping (`backend/app/`)

1. **API & Auth Layer (`app/api/v1/`, `app/core/security.py`):** FastAPI routers, JWT auth, RBAC (`Admin`, `Capture Manager`, `Proposal Lead`, `Approver`).
2. **PRISM Shared State (`app/models/prism.py`, `app/services/prism_state.py`):** Strict separation between `source_fact` / `company_profile_fact` (immutable ingested/uploaded facts with provenance) and `derived_assessment` (AI/rule evaluations referencing fact IDs).
3. **Ingestion & Monitoring (`app/services/ingestion/`):** Resumable, quota-aware SAM.gov API v2 & bulk CSV ingestion, attachment downloader, PyMuPDF/pdfplumber/python-docx/openpyxl/OCR extractors, deduplication, amendment diffing, Source Health telemetry (`last_sync_timestamp`).
4. **Knowledge Graph (`app/services/graph/`):** `NetworkX` traversal/impact analysis backed by PostgreSQL relational/graph tables linking company entities, certifications, past performance, opportunities, and amendments.
5. **Hybrid Retrieval (`app/services/retrieval/`):** Sparse BM25 (`rank-bm25` / PostgreSQL `tsvector`) + Dense embeddings (`sentence-transformers` + `pgvector`) + deterministic Reciprocal Rank Fusion (`RRF_score(d) = sum(1 / (k + rank_i(d)))` with `k = 60`) + `BAAI/bge-reranker-v2-m3`.
6. **Deterministic Compliance Rule Engine (`app/services/rules/`):** `pydantic` + `jsonschema` Policy-as-Code rules (*Strictest Policy Wins*). Hard pass/fail disqualifications (NAICS, set-aside, cert expiry, turnover) are never masked by semantic scores.
7. **Convergence Guard (`app/services/guard/`):**
   - `Confidence > 0.70` and no conflicts -> Proceed to evidence report.
   - `Confidence 0.50–0.70` or conflict -> Bounded Critique & Re-retrieval loop.
   - `Confidence < 0.50` or retries exhausted -> Escalate to Human Reviewer with partial findings.
   - Requirement classification: `VERIFIED`, `NOT_SATISFIED`, `UNKNOWN`, `HUMAN_DECISION_REQUIRED` (distinguishing missing documents from true capability gaps).
8. **Deterministic Costing Engine (`app/services/costing/`):** 100% `decimal.Decimal` arithmetic for labour, licensing, infrastructure, subcontractor, contingency, and margin checks. Zero `float` usage for currency, rates, or margins.
9. **Proposal Studio & Hybrid Evaluator (`app/services/proposals/`):** Inline-cited drafting (Technical Proposal, Company Credentials, Past Performance, Implementation Plan, Compliance Matrix) + deterministic schema/completeness checks + calibrated LLM-as-a-Judge.
10. **Immutable Audit Trail & Human Gate (`app/services/audit/`):** Every bid/no-bid decision, compliance check, and approval lock writes `Named Rule + Evidence + Provenance + SHA-256 Hash` + OpenTelemetry tracing. Mandatory Human-in-the-Loop: Bid Base exports DOCX/PDF/XLSX bundles and logs manual SAM.gov submission receipts; it **never** auto-submits externally.
