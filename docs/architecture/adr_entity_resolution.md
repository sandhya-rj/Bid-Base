# ADR-001: Canonical Entity Resolution Engine

**Status:** Accepted
**Date:** 2026-12-02
**Scope:** Bid Base Canonical Entity Resolution (`backend/app/services/kg/entity_resolver.py`)

---

## Context

GovCon procurement workspaces ingest entity mentions from multiple heterogeneous sources: user onboarding forms, SAM.gov Entity/Opportunity APIs, and uploaded PDF/DOCX/XLSX vault evidence. Without canonical entity resolution, workspaces suffer from:
1. Duplicate federal agency nodes (`HOMELAND SECURITY, DEPARTMENT OF`, `Department of Homeland Security`, `DHS`).
2. Fragmented supplier aliases (`ABC Technologies`, `ABC Technologies Inc.`, `ABC Tech`, `Reva Federal Systems LLC`, `Reva Fed Systems`).
3. Risk of erroneously collapsing distinct corporate entities (`parent_company` vs `subsidiary`) that share partial brand tokens.

## Benchmark Comparison (`tests/benchmarks/test_entity_resolution_benchmark.py`)

Executed against an 18-record GovCon benchmark dataset (company aliases, parent/subsidiary separation, fragmented agencies, personnel):

| Engine | Precision | Recall | F1 | False Positives (Parent/Sub Leaks) | Latency (ms) | Training Labels Required |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Splink 5.0 (Fellegi-Sunter + DuckDB)** | **1.0000** | **1.0000** | **1.0000** | **0** | 160.31 | None (unsupervised priors) |
| **Supervised Fuzzy Logistic Classifier** | 1.0000 | 0.4167 | 0.5882 | 0 | 5.32 | Requires labelled pairs |

## Decision

Adopt a **3-Tier Canonical Entity Resolution Pipeline** powered by **Splink (Fellegi-Sunter probabilistic linkage via DuckDB)** as the single production linkage engine:

1. **Tier 1 — Deterministic Exact & Hierarchy Pass:** Exact match on normalized UEI, CAGE/NCAGE, EIN, normalized certificate numbers, solicitation IDs, and deterministic federal agency hierarchy normalization (`HOMELAND SECURITY, DEPARTMENT OF` -> `Department of Homeland Security`).
2. **Tier 2 — Probabilistic Linkage (`Splink` on DuckDB):** Multi-level Fellegi-Sunter scoring over `uei`, `cage_code`, corporate-suffix-stripped `core_name`, `entity_name`, and `state`.
   - `>= 0.85`: Auto-merge into canonical entity, preserving `aliases[]` and `original_mentions[]`.
   - `0.50 – 0.85`: Route to Human-in-the-Loop (HITL) Entity Resolution Queue with feature-weight breakdown.
   - `< 0.50`: Keep separate.
   - **Hard Guard:** Never auto-merge entities with conflicting non-null UEI/CAGE identifiers or distinct `parent_company` / `subsidiary` roles.
3. **Tier 3 — HITL Resolution Queue:** Explicit operator actions (`Merge into Canonical`, `Keep Separate`, `Link Parent/Subsidiary`) recorded with SHA-256 audit provenance.
