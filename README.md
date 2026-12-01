# Bid Base

**Bid Base** is an end-to-end, supplier-side, governed **Agentic Procurement Intelligence Platform** (Phase 1 Enterprise MVP).

## Core Architecture (10-Layer Production AI)

- **LLM for Interpretation; Deterministic Code for Compliance & Math:** LLMs parse unstructured RFPs/PDFs and draft cited prose, while deterministic Python rules (`pydantic` + `jsonschema`) and exact `decimal.Decimal` arithmetic govern eligibility, disqualifications, and pricing.
- **Hybrid Retrieval:** Dense vector embeddings (`pgvector` / `sentence-transformers`) + sparse keyword search (`rank-bm25` / PostgreSQL `tsvector`) + deterministic Reciprocal Rank Fusion (`k = 60`) + `BAAI/bge-reranker-v2-m3`.
- **PRISM Shared State & Knowledge Graph:** Strict separation between `source_fact` / `company_profile_fact` and `derived_assessment`, backed by `NetworkX` and PostgreSQL relational/graph tables.
- **Convergence Guard:**
  - `Confidence > 0.70` & no conflicts -> Proceed to evidence report.
  - `Confidence 0.50–0.70` or conflict -> Bounded Critique & Re-retrieval loop.
  - `Confidence < 0.50` or retries exhausted -> Escalate to Human Reviewer.
- **Immutable Audit Trail:** Every bid/no-bid decision and compliance check records `Named Rule + Evidence + Provenance + SHA-256 Hash`.
- **Mandatory Human-in-the-Loop:** Bid Base prepares, verifies, and packages the submission bundle; the human approves and submits on the official government portal (never auto-submits).

## Monorepo Layout

- `backend/` — FastAPI, SQLAlchemy (async), Alembic, Hybrid Retrieval, Rule Engine, Costing, Proposal Studio
- `frontend/` — Next.js 14 (App Router), TypeScript, Tailwind CSS
- `infra/` — PostgreSQL (`pgvector`) initialization and infrastructure configs
- `tests/` — Backend unit/integration tests (`pytest`) and E2E tests (`Playwright`)
- `docs/` — Architecture contracts, ADRs, and design tokens

## Quickstart

```bash
cp .env.example .env
docker compose up --build
```
