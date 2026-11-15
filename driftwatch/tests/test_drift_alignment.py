
import numpy as np
import pandas as pd
import pytest

from driftwatch.services.drift.alignment import (
    OVERFLOW,
    OTHER_CATEGORY,
    UNDERFLOW,
    UNSEEN_CATEGORY,
    align_column,
    align_profiled_columns,
)


def numeric_profile():
    return {
        "kind": "numeric",
        "role": "feature",
        "n_rows": 5,
        "count": 4,
        "missing_rate": 0.2,
        "unparseable_count": 0,
        "mean": 1.0,
        "std": 0.8,
        "min": 0.0,
        "max": 2.0,
        "quantiles": {},
        "bin_edges": [0.0, 1.0, 2.0],
        "bin_counts": [2, 2],
        "bin_proportions": [0.5, 0.5],
    }


def categorical_profile():
    return {
        "kind": "categorical",
        "role": "feature",
        "n_rows": 16,
        "count": 16,
        "missing_rate": 0.0,
        "n_distinct": 3,
        "categories": [
            {"value": "a", "count": 10, "proportion": 10 / 16},
            {"value": "b", "count": 5, "proportion": 5 / 16},
        ],
        "other_count": 1,
        "other_proportion": 1 / 16,
        "category_counts": {"a": 10, "b": 5, "c": 1},
    }


def test_numeric_alignment_uses_reference_bins():
    result = align_column(
        "amount",
        numeric_profile(),
        pd.Series([0.1, 0.5, 1.1, 1.9]),
    )

    assert result.ref_counts == [0, 2, 2, 0]
    assert result.cur_counts == [0, 2, 2, 0]
    assert result.labels == [
        UNDERFLOW,
        "bin_0",
        "bin_1",
        OVERFLOW,
    ]


def test_numeric_alignment_keeps_underflow_and_overflow():
    result = align_column(
        "amount",
        numeric_profile(),
        pd.Series([-1.0, 0.5, 1.5, 3.0]),
    )

    assert result.cur_counts == [1, 1, 1, 1]
    assert result.cur_counts[0] == 1
    assert result.cur_counts[-1] == 1
    assert sum(result.cur_counts) == result.n_cur == 4


def test_numeric_alignment_includes_last_bin_edge():
    result = align_column(
        "amount",
        numeric_profile(),
        pd.Series([2.0]),
    )

    assert result.cur_counts == [0, 0, 1, 0]


def test_numeric_alignment_tracks_missing_and_unparseable():
    result = align_column(
        "amount",
        numeric_profile(),
        pd.Series([0.5, None, "bad", np.inf]),
    )

    assert result.n_cur == 1
    assert result.cur_missing == 1
    assert result.cur_unparseable == 2
    assert result.ref_missing == 1
    assert result.ref_unparseable == 0


def test_numeric_alignment_preserves_reference_counts():
    result = align_column(
        "amount",
        numeric_profile(),
        pd.Series([0.5, 1.5]),
    )

    assert result.ref_counts == [0, 2, 2, 0]
    assert sum(result.ref_counts) == 4


def test_numeric_alignment_returns_samples_for_wasserstein():
    result = align_column(
        "amount",
        numeric_profile(),
        pd.Series([0.5, 1.5]),
        reference_sample=pd.Series([0.2, 0.8, 1.2]),
    )

    assert result.ref_sample == [0.2, 0.8, 1.2]
    assert result.cur_sample == [0.5, 1.5]
    assert result.scale == pytest.approx(0.8)


def test_numeric_alignment_invalid_edges():
    stats = numeric_profile()
    stats["bin_edges"] = [0.0, 2.0, 1.0]

    with pytest.raises(ValueError, match="bin_edges"):
        align_column("amount", stats, pd.Series([1.0]))


def test_numeric_alignment_invalid_bin_count_length():
    stats = numeric_profile()
    stats["bin_counts"] = [4]

    with pytest.raises(ValueError, match="bin_counts"):
        align_column("amount", stats, pd.Series([1.0]))


def test_categorical_alignment_separates_known_other_and_unseen():
    result = align_column(
        "colour",
        categorical_profile(),
        pd.Series(["a", "c", "new", "b", None]),
    )

    assert result.labels == ["a", "b", OTHER_CATEGORY, UNSEEN_CATEGORY]
    assert result.ref_counts == [10, 5, 1, 0]
    assert result.cur_counts == [1, 1, 1, 1]
    assert result.cur_missing == 1
    assert result.n_cur == 4


def test_categorical_alignment_keeps_known_tail_category_in_other():
    result = align_column(
        "colour",
        categorical_profile(),
        pd.Series(["c", "c", "a"]),
    )

    assert result.cur_counts == [1, 0, 2, 0]


def test_categorical_alignment_detects_unseen_category():
    result = align_column(
        "colour",
        categorical_profile(),
        pd.Series(["brand_new"]),
    )

    assert result.cur_counts[-1] == 1
    assert result.cur_counts[-2] == 0


def test_categorical_alignment_does_not_count_missing_as_unseen():
    result = align_column(
        "colour",
        categorical_profile(),
        pd.Series([None, np.nan]),
    )

    assert result.cur_counts == [0, 0, 0, 0]
    assert result.cur_missing == 2
    assert result.n_cur == 0


def test_categorical_alignment_requires_complete_reference_categories():
    stats = categorical_profile()
    del stats["category_counts"]

    with pytest.raises(ValueError, match="category_counts"):
        align_column("colour", stats, pd.Series(["a"]))


def test_profile_alignment_skips_non_scorable_columns():
    profiles = {
        "amount": numeric_profile(),
        "colour": categorical_profile(),
        "identifier": {"kind": "id", "role": "id"},
        "event_time": {"kind": "datetime", "role": "time"},
        "notes": {"kind": "text", "role": "feature"},
    }
    current = pd.DataFrame({
        "amount": [0.5, 1.5],
        "colour": ["a", "new"],
        "identifier": ["x", "y"],
        "event_time": ["2025-01-01", "2025-01-02"],
        "notes": ["hello", "world"],
    })

    result = align_profiled_columns(profiles, current)

    assert set(result) == {"amount", "colour"}


def test_profile_alignment_fails_if_scorable_column_is_missing():
    with pytest.raises(ValueError, match="missing profiled column"):
        align_profiled_columns(
            {"amount": numeric_profile()},
            pd.DataFrame({"other": [1, 2]}),
        )


def test_profile_alignment_returns_both_scorable_columns():
    result = align_profiled_columns(
        {
            "amount": numeric_profile(),
            "colour": categorical_profile(),
        },
        pd.DataFrame({
            "amount": [0.5, 1.5],
            "colour": ["a", "new"],
        }),
    )

    assert set(result) == {"amount", "colour"}
    assert result["amount"].kind == "numeric"
    assert result["colour"].kind == "categorical"
