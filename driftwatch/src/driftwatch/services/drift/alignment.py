
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from pandas.api import types as pdt

from driftwatch.db.models import ColumnDtype


OTHER_CATEGORY = "__other__"
UNSEEN_CATEGORY = "__unseen__"
UNDERFLOW = "__underflow__"
OVERFLOW = "__overflow__"


@dataclass(frozen=True)
class AlignedColumn:
    """Aligned reference and current observations for one scorable column."""

    column_name: str
    kind: str
    ref_counts: list[int]
    cur_counts: list[int]
    labels: list[str]
    n_ref: int
    n_cur: int
    ref_missing: int
    cur_missing: int
    ref_unparseable: int = 0
    cur_unparseable: int = 0
    ref_sample: list[float] = field(default_factory=list)
    cur_sample: list[float] = field(default_factory=list)
    scale: float | None = None

    @property
    def missing_rate_ref(self) -> float:
        return self.ref_missing / (
            self.ref_missing + self.n_ref + self.ref_unparseable
        ) if self.ref_missing + self.n_ref + self.ref_unparseable else 0.0

    @property
    def missing_rate_cur(self) -> float:
        return self.cur_missing / (
            self.cur_missing + self.n_cur + self.cur_unparseable
        ) if self.cur_missing + self.n_cur + self.cur_unparseable else 0.0


def _normalize_categories(series: pd.Series) -> pd.Series:
    """Match the categorical normalization used by the reference profiler."""
    values = series.dropna()

    if (
        pdt.is_float_dtype(values)
        and len(values)
        and bool((values % 1 == 0).all())
    ):
        values = values.astype("int64")

    return values.astype(str)


def _numeric_values(series: pd.Series) -> tuple[np.ndarray, int, int]:
    """Return finite numeric values, missing count and unparseable count."""
    converted = pd.to_numeric(series, errors="coerce").astype("float64")
    converted = converted.replace([np.inf, -np.inf], np.nan)

    values = converted.dropna().to_numpy(dtype=float)
    missing = int(series.isna().sum())
    unparseable = int(series.notna().sum() - len(values))

    return values, missing, unparseable


def _categorical_counts(
    series: pd.Series,
    reference_category_counts: dict[str, int],
) -> tuple[list[int], int]:
    """Count current values using the reference category bucket ordering."""
    if not isinstance(reference_category_counts, dict):
        raise ValueError("Reference category_counts must be a dictionary")

    known = set(reference_category_counts)
    labels = _normalize_categories(series)

    top_categories = [
        category
        for category, _ in sorted(
            reference_category_counts.items(),
            key=lambda item: (-item[1], item[0]),
        )[:20]
    ]
    top_set = set(top_categories)
    known_other = known - top_set

    counts = {category: 0 for category in top_categories}
    other_count = 0
    unseen_count = 0

    for value in labels:
        if value in top_set:
            counts[value] += 1
        elif value in known_other:
            other_count += 1
        else:
            unseen_count += 1

    return (
        [counts[c] for c in top_categories]
        + [other_count, unseen_count],
        int(series.isna().sum()),
    )


def _align_numeric(
    name: str,
    stats: dict,
    current: pd.Series,
    reference_sample: pd.Series | None,
) -> AlignedColumn:
    edges = np.asarray(stats.get("bin_edges", []), dtype=float)
    ref_bins = np.asarray(stats.get("bin_counts", []), dtype=np.int64)

    if (
        edges.ndim != 1
        or len(edges) < 2
        or not np.all(np.isfinite(edges))
        or np.any(np.diff(edges) <= 0)
    ):
        raise ValueError(f"Invalid numeric bin_edges for column '{name}'")

    if ref_bins.ndim != 1 or len(ref_bins) != len(edges) - 1:
        raise ValueError(f"Invalid numeric bin_counts for column '{name}'")

    if np.any(ref_bins < 0):
        raise ValueError(f"Negative reference bin count for column '{name}'")

    current_values, cur_missing, cur_unparseable = _numeric_values(current)

    # Values outside the reference range are retained in dedicated buckets.
    cur_underflow = int(np.sum(current_values < edges[0]))
    cur_overflow = int(np.sum(current_values > edges[-1]))

    in_range = current_values[
        (current_values >= edges[0]) & (current_values <= edges[-1])
    ]
    cur_bins, _ = np.histogram(in_range, bins=edges)

    ref_counts = [0, *ref_bins.astype(int).tolist(), 0]
    cur_counts = [
        cur_underflow,
        *cur_bins.astype(int).tolist(),
        cur_overflow,
    ]

    ref_sample_values: list[float] = []
    if reference_sample is not None:
        values, _, _ = _numeric_values(reference_sample)
        ref_sample_values = values.tolist()

    scale = stats.get("std")
    if scale is not None:
        scale = float(scale)
        if not np.isfinite(scale) or scale <= 0:
            scale = None

    return AlignedColumn(
        column_name=name,
        kind="numeric",
        ref_counts=ref_counts,
        cur_counts=cur_counts,
        labels=[UNDERFLOW]
        + [f"bin_{i}" for i in range(len(ref_bins))]
        + [OVERFLOW],
        n_ref=int(ref_bins.sum()),
        n_cur=len(current_values),
        ref_missing=int(
            stats["n_rows"]
            - stats["count"]
            - stats.get("unparseable_count", 0)
        ),        
        cur_missing=cur_missing,
        ref_unparseable=int(stats.get("unparseable_count", 0)),
        cur_unparseable=cur_unparseable,
        ref_sample=ref_sample_values,
        cur_sample=current_values.tolist(),
        scale=scale,
    )


def _align_categorical(
    name: str,
    stats: dict,
    current: pd.Series,
) -> AlignedColumn:
    reference_category_counts = stats.get("category_counts")
    if reference_category_counts is None:
        raise ValueError(
            f"Reference profile for '{name}' has no category_counts; "
            "re-profile the reference data before aligning categorical columns"
        )

    # Stable ordering: descending reference frequency, then lexical value.

    top_categories = [
        str(item["value"])
        for item in stats.get("categories", [])
    ]
    top_set = set(top_categories)
    known_other = set(reference_category_counts) - top_set

    labels = _normalize_categories(current)
    current_counts = {category: 0 for category in top_categories}
    other_count = 0
    unseen_count = 0

    for value in labels:
        if value in top_set:
            current_counts[value] += 1
        elif value in known_other:
            other_count += 1
        else:
            unseen_count += 1

    ref_other = sum(
        int(count)
        for category, count in reference_category_counts.items()
        if category in known_other
    )

    ref_counts = [
        int(reference_category_counts[category])
        for category in top_categories
    ] + [ref_other, 0]

    cur_counts = [
        current_counts[category]
        for category in top_categories
    ] + [other_count, unseen_count]

    return AlignedColumn(
        column_name=name,
        kind="categorical",
        ref_counts=ref_counts,
        cur_counts=cur_counts,
        labels=top_categories + [OTHER_CATEGORY, UNSEEN_CATEGORY],
        n_ref=int(stats["count"]),
        n_cur=len(labels),
        ref_missing=int(stats["n_rows"] - stats["count"]),
        cur_missing=int(current.isna().sum()),
    )


def align_column(
    name: str,
    reference_stats: dict,
    current: pd.Series,
    *,
    reference_sample: pd.Series | None = None,
) -> AlignedColumn:
    """Align one current column to its stored reference profile."""
    kind = reference_stats.get("kind")

    if kind == ColumnDtype.numeric.value:
        return _align_numeric(
            name,
            reference_stats,
            current,
            reference_sample,
        )

    if kind == ColumnDtype.categorical.value:
        return _align_categorical(name, reference_stats, current)

    raise ValueError(
        f"Column '{name}' has unsupported drift kind '{kind}'"
    )


def align_profiled_columns(
    reference_stats: dict[str, dict],
    current_df: pd.DataFrame,
    *,
    reference_df: pd.DataFrame | None = None,
) -> dict[str, AlignedColumn]:
    """Align all numeric and categorical columns in a reference profile.

    `current_df` is the loaded window data (or its stored sample).
    `reference_df`, when supplied, provides raw reference observations
    for sample-based Wasserstein scoring.

    Non-numeric and non-categorical columns are skipped.
    """
    aligned: dict[str, AlignedColumn] = {}

    for name, stats in reference_stats.items():
        kind = stats.get("kind")
        if kind not in {
            ColumnDtype.numeric.value,
            ColumnDtype.categorical.value,
        }:
            continue

        if name not in current_df.columns:
            raise ValueError(
                f"Current window is missing profiled column '{name}'"
            )

        reference_sample = None
        if reference_df is not None and name in reference_df.columns:
            reference_sample = reference_df[name]

        aligned[name] = align_column(
            name,
            stats,
            current_df[name],
            reference_sample=reference_sample,
        )

    return aligned
