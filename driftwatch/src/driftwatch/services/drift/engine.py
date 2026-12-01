"""Score persisted production-window summaries against a reference profile."""
from __future__ import annotations

from math import sqrt
from typing import Any
from uuid import UUID

import numpy as np
import pandas as pd
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from driftwatch.driftwatch.db.models import (
    ColumnStat, DriftResult, PredictionRow, Window, WindowColumnSummary,
)
from driftwatch.driftwatch.services.drift.categorical import chi_square, jensen_shannon
from driftwatch.driftwatch.services.drift.missing import missing_rate
from driftwatch.driftwatch.services.drift.numeric import ks_from_histogram, psi
from driftwatch.driftwatch.services.drift.types import Score
from driftwatch.driftwatch.services.window_profile import CategoricalRef, NumericRef, profile_window, summary_to_dict

P_VALUE_LIMIT = 0.05


def benjamini_hochberg(values: list[float | None]) -> list[float | None]:
    """Adjust a family of p-values while preserving input order and None entries."""
    indexed = sorted((i, float(p)) for i, p in enumerate(values) if p is not None)
    adjusted: list[float | None] = [None] * len(values)
    running = 1.0
    m = len(indexed)
    for rank_i in range(m - 1, -1, -1):
        original_i, p_value = indexed[rank_i]
        running = min(running, p_value * m / (rank_i + 1))
        adjusted[original_i] = min(1.0, running)
    return adjusted


def _wasserstein_histogram(ref: list[int], cur: list[int], edges: list[float], scale: float | None) -> Score:
    """Normalized Wasserstein approximation from fixed-bin counts."""
    ref_a, cur_a = np.asarray(ref, dtype=float), np.asarray(cur, dtype=float)
    n_ref, n_cur = int(ref_a.sum()), int(cur_a.sum())
    if not n_ref or not n_cur:
        return Score("wasserstein", 0.0, None, n_ref, n_cur, True, {"reason": "empty_sample"})
    positions = [edges[0], *((a + b) / 2 for a, b in zip(edges, edges[1:])), edges[-1]]
    if len(positions) != len(ref):
        return Score("wasserstein", 0.0, None, n_ref, n_cur, True, {"reason": "invalid_bin_layout"})
    widths = np.diff(np.asarray(positions, dtype=float))
    distance = float(np.sum(np.abs(np.cumsum(ref_a / n_ref)[:-1] - np.cumsum(cur_a / n_cur)[:-1]) * widths))
    denom = float(scale) if scale is not None and np.isfinite(scale) and scale > 0 else max(edges[-1] - edges[0], 1.0)
    return Score("wasserstein", distance / denom, None, n_ref, n_cur, n_cur < 50,
                 {"raw_wasserstein": distance, "scale": denom, "histogram_approximation": True})


def _thresholds(metric: str) -> tuple[float, float]:
    return {
        "psi": (0.10, 0.25), "ks": (0.05, 0.10), "wasserstein": (0.10, 0.25),
        "jsd": (0.01, 0.10), "chi_square": (0.10, 0.30),
        "missing_rate_diff": (0.01, 0.05), "invalid_rate_diff": (0.01, 0.05),
    }.get(metric, (0.10, 0.25))


def _effect(score: Score) -> float:
    if score.metric == "chi_square":
        table = score.details.get("observed") or []
        if len(table) < 2 or not table[0]:
            return 0.0
        dimension = min(len(table) - 1, len(table[0]) - 1)
        n = score.n_ref + score.n_cur
        return sqrt(max(score.value, 0.0) / (n * dimension)) if n and dimension else 0.0
    return abs(float(score.value))


def _severity(score: Score, adjusted_p: float | None) -> str:
    warn, critical = _thresholds(score.metric)
    effect = _effect(score)
    if effect < warn:
        return "no_drift"
    if score.low_sample and score.p_value is not None and score.details.get("test") != "fisher_exact":
        return "insufficient_data"
    if score.p_value is not None and (adjusted_p is None or adjusted_p > P_VALUE_LIMIT):
        return "no_drift"
    return "critical" if effect >= critical else "warning"


def _score_numeric(name: str, ref: dict[str, Any], cur: dict[str, Any], n_rows: int) -> list[tuple[str, Score]]:
    edges = [float(v) for v in ref.get("bin_edges", [])]
    ref_bins = [int(v) for v in ref.get("bin_counts", [])]
    cur_bins = [int(v) for v in cur.get("counts", [])]
    if len(edges) < 2 or len(ref_bins) != len(edges) - 1 or len(cur_bins) != len(edges) + 1:
        return []
    ref_counts = [0, *ref_bins, 0]
    out = [(name, psi(ref_counts, cur_bins)), (name, ks_from_histogram(ref_counts, cur_bins)),
           (name, chi_square(ref_counts, cur_bins)),
           (name, _wasserstein_histogram(ref_counts, cur_bins, edges, ref.get("std")))]
    ref_total = int(ref.get("n_rows", 0))
    ref_count = int(ref.get("count", sum(ref_bins)))
    ref_invalid = int(ref.get("unparseable_count", 0))
    ref_missing = max(0, ref_total - ref_count - ref_invalid)
    cur_total = int(cur.get("n_rows", n_rows))
    cur_missing, cur_invalid = int(cur.get("missing", 0)), int(cur.get("invalid", 0))
    if ref_total and cur_total:
        out.append((name, missing_rate(ref_missing, ref_total, cur_missing, cur_total)))
        invalid = missing_rate(ref_invalid, ref_total, cur_invalid, cur_total)
        out.append((name, Score("invalid_rate_diff", invalid.value, invalid.p_value,
                                invalid.n_ref, invalid.n_cur, invalid.low_sample, invalid.details)))
    return out


def _score_categorical(name: str, ref: dict[str, Any], cur: dict[str, Any], n_rows: int) -> list[tuple[str, Score]]:
    cats = [str(x["value"]) for x in ref.get("categories", [])]
    ref_map = {str(x["value"]): int(x["count"]) for x in ref.get("categories", [])}
    cur_map = cur.get("counts", {})
    # The final bucket captures reference tail categories versus current unseen values.
    ref_counts = [ref_map.get(c, 0) for c in cats] + [int(ref.get("other_count", 0))]
    unseen = cur.get("unseen_total")
    if unseen is None:
        unseen = sum(int(v) for v in cur.get("unseen", {}).values()) + int(cur.get("unseen_other", 0))
    unseen = int(unseen)
    cur_counts = [int(cur_map.get(c, 0)) for c in cats] + [unseen]
    if not sum(ref_counts) or not sum(cur_counts):
        return []
    out = [(name, jensen_shannon(ref_counts, cur_counts)), (name, chi_square(ref_counts, cur_counts))]
    ref_total, cur_total = int(ref.get("n_rows", 0)), int(cur.get("n_rows", n_rows))
    if ref_total and cur_total:
        ref_missing = max(0, ref_total - int(ref.get("count", sum(ref_counts))) - int(ref.get("unparseable_count", 0)))
        out.append((name, missing_rate(ref_missing, ref_total, int(cur.get("missing", 0)), cur_total)))
    return out


def score_summary_pair(reference: dict[str, dict[str, Any]], current: dict[str, dict[str, Any]], *, n_rows: int,
                       scope: str = "feature") -> list[dict[str, Any]]:
    """Score reference and window summaries; store p-values and adjusted values."""
    scored: list[tuple[str, Score]] = []
    for name, stats in reference.items():
        if stats.get("kind") == "numeric":
            scored.extend(_score_numeric(name, stats, current.get(name, {}), n_rows))
        elif stats.get("kind") == "categorical":
            scored.extend(_score_categorical(name, stats, current.get(name, {}), n_rows))
    adjusted = benjamini_hochberg([score.p_value for _, score in scored])
    records = []
    for (name, score), adj in zip(scored, adjusted, strict=True):
        detail = dict(score.details)
        detail["effect_size"] = _effect(score)
        records.append({"column_name": name, "metric": score.metric, "scope": scope,
                        "value": float(score.value), "p_value": score.p_value,
                        "adjusted_p_value": adj, "severity": _severity(score, adj),
                        "n_reference": score.n_ref, "n_current": score.n_cur, "details": detail})
    return records


def _profile_to_window_reference(stats: dict[str, Any], summary: dict[str, Any], window: Window) -> dict[str, Any]:
    """Use the prior window's sufficient statistics while preserving fixed profile bins."""
    result = dict(stats)
    if stats.get("kind") == "numeric" and summary.get("kind") == "numeric":
        counts = summary.get("counts", [])
        result["bin_counts"] = counts[1:-1]
        result["count"] = int(summary.get("n_finite", sum(counts)))
        result["n_rows"] = window.n_rows
        result["unparseable_count"] = int(summary.get("invalid", 0))
        n = result["count"]
        if n:
            mean = float(summary.get("total", 0.0)) / n
            variance = max(0.0, float(summary.get("total_sq", 0.0)) / n - mean * mean)
            result["mean"], result["std"] = mean, sqrt(variance)
    elif stats.get("kind") == "categorical" and summary.get("kind") == "categorical":
        counts = summary.get("counts", {})
        result["categories"] = [{**item, "count": int(counts.get(str(item["value"]), 0))}
                                 for item in stats.get("categories", [])]
        result["other_count"] = int(
            summary.get("unseen_total", sum(int(v) for v in summary.get("unseen", {}).values())
                        + int(summary.get("unseen_other", 0)))
        )
        result["count"] = sum(int(v) for v in counts.values()) + result["other_count"]
        result["n_rows"] = window.n_rows
    return result


def _prediction_summary(session: Session, window_id: UUID, target_stats: dict[str, Any]) -> dict[str, dict]:
    """Summarize logged model outputs against the reference target distribution."""
    output = {}
    rows = session.scalars(select(PredictionRow).where(PredictionRow.window_id == window_id)).all()
    for name, stats in target_stats.items():
        if stats.get("kind") == "numeric":
            edges = stats.get("bin_edges", [])
            if len(edges) < 2:
                continue
            values = [r.prediction_num for r in rows if r.prediction_num is not None]
            ref = NumericRef(tuple(float(v) for v in edges))
        else:
            values = [r.prediction_cat for r in rows if r.prediction_cat is not None]
            ref = CategoricalRef(tuple(str(x["value"]) for x in stats.get("categories", [])))
        if len(values) == 0:
            continue
        data = pd.DataFrame({name: values})
        output[name] = summary_to_dict(profile_window(data, {name: ref}).columns[name])
        output[name]["n_rows"] = len(values)
    return output


def score_and_persist_window(session: Session, window_id: UUID, *, reference_window_id: UUID | None = None,
                             schema_findings: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    window = session.get(Window, window_id)
    if window is None or window.reference_profile_id is None:
        raise ValueError("Window or its reference profile was not found")
    profile_id = window.reference_profile_id
    stats_rows = session.scalars(select(ColumnStat).where(ColumnStat.profile_id == profile_id)).all()
    stats = {r.column_name: dict(r.stats) for r in stats_rows}
    current_rows = session.scalars(select(WindowColumnSummary).where(WindowColumnSummary.window_id == window_id)).all()
    current = {r.column_name: r.summary for r in current_rows}

    ref_window = None
    if reference_window_id is not None:
        ref_window = session.get(Window, reference_window_id)
        if (ref_window is None or ref_window.project_id != window.project_id
                or ref_window.window_size != window.window_size or ref_window.window_start >= window.window_start):
            raise ValueError("Reference window must be earlier and in the same project/window size")
        prior_rows = session.scalars(select(WindowColumnSummary).where(WindowColumnSummary.window_id == reference_window_id)).all()
        prior = {r.column_name: r.summary for r in prior_rows}
        for name in list(stats):
            if name in prior:
                stats[name] = _profile_to_window_reference(stats[name], prior[name], ref_window)

    reference_key = str(reference_window_id or profile_id)
    records = []
    feature_stats = {name: value for name, value in stats.items() if value.get("role") == "feature"}
    feature_records = score_summary_pair(feature_stats, current, n_rows=window.n_rows, scope="feature")
    records.extend(feature_records)

    target_stats = {name: value for name, value in stats.items() if value.get("role") == "target"}
    if target_stats:
        prediction_current = _prediction_summary(session, window_id, target_stats)
        if ref_window is not None:
            prediction_baseline = _prediction_summary(session, ref_window.id, target_stats)
            for name, summary in prediction_baseline.items():
                stats[name] = _profile_to_window_reference(stats[name], summary, ref_window)
            target_stats = {name: stats[name] for name in target_stats}
        prediction_records = score_summary_pair(target_stats, prediction_current, n_rows=window.n_rows, scope="prediction")
        records.extend(prediction_records)

    # Missing/retyped/new columns are retained as a separate schema-drift scope.
    for name, ref in feature_stats.items():
        cur = current.get(name)
        if cur is None or cur.get("absent"):
            records.append({"column_name": name, "metric": "missing_column", "scope": "schema", "value": 1.0,
                            "p_value": None, "adjusted_p_value": None, "severity": "warning",
                            "n_reference": int(ref.get("n_rows", 0)), "n_current": window.n_rows,
                            "details": {"expected_kind": ref.get("kind"), "observed_kind": None}})
    for finding in schema_findings or []:
        code = finding.get("code")
        if code not in {"new_column", "missing_column", "type_mismatch"}:
            continue
        metric = {"new_column": "new_column", "missing_column": "missing_column",
                  "type_mismatch": "retyped_column"}[code]
        records.append({"column_name": str(finding.get("column") or "unknown"), "metric": metric,
                        "scope": "schema", "value": 1.0, "p_value": None, "adjusted_p_value": None,
                        "severity": "warning", "n_reference": 0, "n_current": window.n_rows,
                        "details": {"message": finding.get("message"), **(finding.get("detail") or {})}})

    # Replace distribution scores for this selected reference. Preserve schema
    # observations because they are emitted from each accepted upload.
    session.execute(delete(DriftResult).where(
        DriftResult.window_id == window_id,
        DriftResult.reference_key == reference_key,
        DriftResult.scope.in_(["feature", "prediction"]),
    ))
    session.add_all(DriftResult(
        project_id=window.project_id, window_id=window.id,
        column_name=item["column_name"], metric=item["metric"], scope=item["scope"],
        reference_key=reference_key, reference_kind="window" if ref_window else "profile",
        reference_profile_id=profile_id, reference_window_id=reference_window_id,
        value=float(item["value"]), p_value=item["p_value"], adjusted_p_value=item["adjusted_p_value"],
        severity=item["severity"], n_reference=int(item["n_reference"]), n_current=int(item["n_current"]),
        details=item["details"],
    ) for item in records if item["scope"] != "schema")

    # Upsert schema events separately by this window/column/type.
    existing_schema = session.scalars(select(DriftResult).where(
        DriftResult.window_id == window_id, DriftResult.reference_key == reference_key,
        DriftResult.scope == "schema",
    )).all()
    existing_keys = {(r.column_name, r.metric): r for r in existing_schema}
    for item in (r for r in records if r["scope"] == "schema"):
        old = existing_keys.get((item["column_name"], item["metric"]))
        if old:
            old.value = float(item["value"])
            old.severity = item["severity"]
            old.n_current = int(item["n_current"])
            old.details = item["details"]
        else:
            session.add(DriftResult(
                project_id=window.project_id, window_id=window.id,
                column_name=item["column_name"], metric=item["metric"], scope="schema",
                reference_key=reference_key, reference_kind="window" if ref_window else "profile",
                reference_profile_id=profile_id, reference_window_id=reference_window_id,
                value=float(item["value"]), p_value=None, adjusted_p_value=None,
                severity=item["severity"], n_reference=int(item["n_reference"]),
                n_current=int(item["n_current"]), details=item["details"],
            ))
    return records
