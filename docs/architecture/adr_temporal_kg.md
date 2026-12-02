# ADR-002: Bi-Temporal Canonical Knowledge Graph Architecture

**Status:** Accepted
**Date:** 2026-12-02
**Scope:** Bid Base Canonical Knowledge Graph (`backend/app/services/kg/`, PostgreSQL + Neo4j)

---

## Context

Bid Base requires a governed, multi-tenant Knowledge Graph uniting company profile entities, uploaded vault evidence, federal agency hierarchies, and live procurement solicitations. Every node, attribute, and relationship must preserve:
1. Strict separation between immutable `source_fact` / `company_profile_fact` records and `derived_assessment` outputs.
2. Exact `decimal.Decimal` precision for financial turnover, contract ceilings, and margins.
3. Page-level document provenance (`document_id`, `document_version`, `page_number`, `text_span`, `bbox`, `source_type`, `confidence`, `verification_status`).
4. Bi-temporal validity (`valid_from`, `valid_to`, `recorded_at`, `superseded_by_id`) so certificate renewals (`v1 -> v2 SUPERSEDES`) and cross-document contradictions (`CONFLICTS_WITH`) never overwrite or destroy original evidence.
5. Strict `tenant_id` (`workspace_id`) isolation across all relational and graph queries.

## Options Evaluated

1. **LLM-Driven Temporal Episode Wrapper as Primary Store:** Delegates entity extraction, edge invalidation, and graph storage to an external LLM-orchestrated episode pipeline backed directly by Neo4j.
2. **Canonical PostgreSQL Source of Truth + Bi-Temporal Neo4j Projection (Selected):** Stores all 18 canonical entity classes, validated relationships, bi-temporal columns, `Decimal` financials, and SHA-256 audit chains natively in PostgreSQL (`pgvector`), and synchronizes an explicit tenant-scoped projection into Neo4j for multi-hop graph traversal and GraphRAG.

## Decision

Select **Option 2 (Canonical PostgreSQL Source of Truth + Bi-Temporal Neo4j Projection)**.

- Delegating primary graph writes and edge invalidation to an LLM-centric episode wrapper risks non-deterministic edge drops, lacks native `Decimal` financial constraints, and weakens deterministic SHA-256 auditability.
- Bid Base replicates clean bi-temporal invalidation semantics (`valid_from`, `valid_to`, `recorded_at`, `superseded_by_id`, `CONFLICTS_WITH`, `SUPERSEDES`) natively in PostgreSQL + Neo4j (`backend/app/services/kg/temporal_store.py`), ensuring 100% deterministic provenance and zero silent overwrites.

## Consequences

- Every mutation in onboarding, evidence vault, or entity resolution is transactionally committed to PostgreSQL with an immutable SHA-256 audit record and projected idempotently to Neo4j scoped by `tenant_id`.
- Point-in-time (`as_of`) and superseded-history queries work identically in both PostgreSQL and Neo4j.
