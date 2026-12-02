# ADR-003: Downstream GraphRAG Proof-Path Retrieval

**Status:** Accepted
**Date:** 2026-12-02
**Scope:** Bid Base GraphRAG Evidence Service (`backend/app/services/kg/graphrag_service.py`)

---

## Context

Capture managers and proposal leads need to query multi-hop compliance proof paths across the unified Company + Opportunity Knowledge Graph (for example, identifying which active certifications, past-performance contracts, and vault document pages prove compliance with a solicitation requirement).

## Decision

Implement GraphRAG strictly as a **downstream retrieval layer** operating over Bid Base's resolved 18-class canonical ontology in Neo4j and PostgreSQL — never as a substitute for deterministic entity resolution, schema validation, or Policy-as-Code eligibility rules.

1. **Ontology-First Guarantee:** Queries execute only against canonicalized nodes (`LegalEntity`, `Certification`, `Capability`, `PastPerformanceProject`, `Contract`, `FinancialRecord`, `Agency`, `Opportunity`, `Clause`, `EvidenceDocument`) after Tier 1–3 entity resolution.
2. **Mandatory Tenant & Temporal Guards:** Every Cypher and SQL retrieval query injects `$tenant_id` (`workspace_id`) and filters active temporal validity (`valid_to IS NULL` unless `as_of` is explicitly requested).
3. **Grounded Proof Paths Only:** Every returned answer includes explicit graph path hops, canonical node IDs, originating `document_id` / `document_version`, `page_number`, and quoted `text_span` citations. When evidence is missing, the service reports `MISSING_EVIDENCE_FOR` rather than synthesizing ungrounded claims.
