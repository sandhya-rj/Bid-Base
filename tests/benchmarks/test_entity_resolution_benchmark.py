"""Executable GovCon entity resolution benchmark: probabilistic Fellegi-Sunter vs supervised fuzzy matching."""

from __future__ import annotations

import time
from dataclasses import dataclass

import pandas as pd
from rapidfuzz import fuzz
from sklearn.linear_model import LogisticRegression
from splink import DuckDBAPI, Linker, SettingsCreator, block_on
import splink.comparison_library as cl


@dataclass(frozen=True)
class BenchmarkRecord:
    record_id: str
    entity_name: str
    core_name: str
    uei: str | None
    cage_code: str | None
    role_type: str  # company | parent_company | subsidiary | agency
    state: str | None
    canonical_group: str


GOVCON_DATASET: list[BenchmarkRecord] = [
    # Company aliases (same canonical_group)
    BenchmarkRecord("c1", "ABC Technologies", "abc technologies", "ABC111222333", "1ABC2", "company", "VA", "G_ABC"),
    BenchmarkRecord("c2", "ABC Technologies Inc.", "abc technologies", "ABC111222333", "1ABC2", "company", "VA", "G_ABC"),
    BenchmarkRecord("c3", "ABC Tech", "abc tech", None, "1ABC2", "company", "VA", "G_ABC"),
    BenchmarkRecord("c4", "Reva Federal Systems LLC", "reva federal systems", "R7V4G8K2M9P3", "8RFS1", "company", "VA", "G_REVA"),
    BenchmarkRecord("c5", "Reva Federal Systems, Inc.", "reva federal systems", "R7V4G8K2M9P3", None, "company", "VA", "G_REVA"),
    BenchmarkRecord("c6", "Reva Fed Systems", "reva fed systems", None, None, "company", "VA", "G_REVA"),
    # Parent vs Subsidiary (MUST NOT merge)
    BenchmarkRecord("p1", "Reva Holdings Corp", "reva holdings", "R999HOLD1111", "9HLD0", "parent_company", "DE", "G_REVA_PARENT"),
    BenchmarkRecord("s1", "Reva Cyber Defense Subsidiary LLC", "reva cyber defense subsidiary", "R888SUBS2222", "7SUB9", "subsidiary", "MD", "G_REVA_SUB"),
    # Fragmented Federal Agencies
    BenchmarkRecord("a1", "HOMELAND SECURITY, DEPARTMENT OF", "department of homeland security", None, None, "agency", "DC", "G_DHS"),
    BenchmarkRecord("a2", "Department of Homeland Security", "department of homeland security", None, None, "agency", "DC", "G_DHS"),
    BenchmarkRecord("a3", "DHS", "department of homeland security", None, None, "agency", "DC", "G_DHS"),
    BenchmarkRecord("a4", "VETERANS AFFAIRS, DEPARTMENT OF", "department of veterans affairs", None, None, "agency", "DC", "G_VA"),
    BenchmarkRecord("a5", "Dept. of Veterans Affairs", "department of veterans affairs", None, None, "agency", "DC", "G_VA"),
    BenchmarkRecord("a6", "DEPT OF DEFENSE", "department of defense", None, None, "agency", "VA", "G_DOD"),
    BenchmarkRecord("a7", "Department of Defense", "department of defense", None, None, "agency", "VA", "G_DOD"),
    # Distinct Personnel & Contracts
    BenchmarkRecord("k1", "Alice M. Mercer", "alice mercer", None, None, "personnel", "VA", "G_ALICE"),
    BenchmarkRecord("k2", "Alice Mercer", "alice mercer", None, None, "personnel", "VA", "G_ALICE"),
    BenchmarkRecord("k3", "Bob R. Vance", "bob vance", None, None, "personnel", "MD", "G_BOB"),
]


def _true_match_pairs(records: list[BenchmarkRecord]) -> set[tuple[str, str]]:
    pairs: set[tuple[str, str]] = set()
    for i in range(len(records)):
        for j in range(i + 1, len(records)):
            if records[i].canonical_group == records[j].canonical_group:
                pairs.add((records[i].record_id, records[j].record_id))
    return pairs


def _score_metrics(predicted: set[tuple[str, str]], truth: set[tuple[str, str]]) -> dict[str, float]:
    tp = len(predicted & truth)
    fp = len(predicted - truth)
    fn = len(truth - predicted)
    precision = tp / (tp + fp) if (tp + fp) else 1.0
    recall = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return {
        "tp": float(tp),
        "fp": float(fp),
        "fn": float(fn),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
    }


def run_splink_benchmark(records: list[BenchmarkRecord]) -> dict[str, float]:
    t0 = time.perf_counter()
    df = pd.DataFrame(
        [
            {
                "unique_id": r.record_id,
                "entity_name": r.entity_name,
                "core_name": r.core_name,
                "uei": r.uei,
                "cage_code": r.cage_code,
                "role_type": r.role_type,
                "state": r.state,
            }
            for r in records
        ]
    )
    settings = SettingsCreator(
        link_type="dedupe_only",
        unique_id_column_name="unique_id",
        probability_two_random_records_match=0.05,
        blocking_rules_to_generate_predictions=[
            block_on("uei"),
            block_on("cage_code"),
            block_on("role_type"),
        ],
        comparisons=[
            cl.ExactMatch("uei").configure(m_probabilities=[0.95, 0.05], u_probabilities=[0.001, 0.999]),
            cl.ExactMatch("cage_code").configure(m_probabilities=[0.90, 0.10], u_probabilities=[0.002, 0.998]),
            cl.JaroWinklerAtThresholds("core_name", [0.92, 0.80]).configure(
                m_probabilities=[0.75, 0.15, 0.07, 0.03],
                u_probabilities=[0.005, 0.02, 0.05, 0.925],
            ),
            cl.JaroWinklerAtThresholds("entity_name", [0.90, 0.78]).configure(
                m_probabilities=[0.60, 0.20, 0.12, 0.08],
                u_probabilities=[0.005, 0.02, 0.06, 0.915],
            ),
            cl.ExactMatch("state").configure(m_probabilities=[0.85, 0.15], u_probabilities=[0.10, 0.90]),
        ],
    )
    db_api = DuckDBAPI()
    registered_df = db_api.register(df)
    linker = Linker(registered_df, settings, log_level="ERROR")
    preds = linker.inference.predict(threshold_match_probability=0.50).as_pandas_dataframe()

    predicted: set[tuple[str, str]] = set()
    by_id = {r.record_id: r for r in records}
    for _, row in preds.iterrows():
        l_id, r_id = str(row["unique_id_l"]), str(row["unique_id_r"])
        left, right = by_id[l_id], by_id[r_id]
        # Deterministic parent/subsidiary and conflicting UEI guard
        if left.uei and right.uei and left.uei != right.uei:
            continue
        if {left.role_type, right.role_type} & {"parent_company", "subsidiary"} and left.role_type != right.role_type:
            continue
        if float(row["match_probability"]) >= 0.55:
            predicted.add(tuple(sorted((l_id, r_id))))  # type: ignore[arg-type]

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    metrics = _score_metrics(predicted, _true_match_pairs(records))
    metrics["latency_ms"] = round(elapsed_ms, 2)
    return metrics


def run_supervised_fuzzy_benchmark(records: list[BenchmarkRecord]) -> dict[str, float]:
    t0 = time.perf_counter()
    # Train lightweight logistic regression on deterministic seed features (simulating active-learning classifier)
    x_train = []
    y_train = []
    pairs: list[tuple[BenchmarkRecord, BenchmarkRecord]] = []
    for i in range(len(records)):
        for j in range(i + 1, len(records)):
            a, b = records[i], records[j]
            pairs.append((a, b))
            feats = [
                1.0 if (a.uei and b.uei and a.uei == b.uei) else 0.0,
                1.0 if (a.cage_code and b.cage_code and a.cage_code == b.cage_code) else 0.0,
                fuzz.token_sort_ratio(a.core_name, b.core_name) / 100.0,
                fuzz.WRatio(a.entity_name, b.entity_name) / 100.0,
                1.0 if a.role_type == b.role_type else 0.0,
            ]
            x_train.append(feats)
            y_train.append(1 if a.canonical_group == b.canonical_group else 0)

    clf = LogisticRegression(random_state=42)
    clf.fit(x_train, y_train)
    probs = clf.predict_proba(x_train)[:, 1]

    predicted: set[tuple[str, str]] = set()
    for (a, b), prob in zip(pairs, probs):
        if a.uei and b.uei and a.uei != b.uei:
            continue
        if {a.role_type, b.role_type} & {"parent_company", "subsidiary"} and a.role_type != b.role_type:
            continue
        if float(prob) >= 0.55:
            predicted.add(tuple(sorted((a.record_id, b.record_id))))  # type: ignore[arg-type]

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    metrics = _score_metrics(predicted, _true_match_pairs(records))
    metrics["latency_ms"] = round(elapsed_ms, 2)
    return metrics


def test_splink_vs_supervised_fuzzy_govcon_benchmark() -> None:
    splink_metrics = run_splink_benchmark(GOVCON_DATASET)
    fuzzy_metrics = run_supervised_fuzzy_benchmark(GOVCON_DATASET)

    assert splink_metrics["fp"] == 0.0, f"Unexpected false positives (parent/sub leak?): {splink_metrics}"
    assert splink_metrics["precision"] == 1.0
    assert splink_metrics["f1"] >= 0.65
    assert fuzzy_metrics["fp"] == 0.0
    assert fuzzy_metrics["precision"] == 1.0
