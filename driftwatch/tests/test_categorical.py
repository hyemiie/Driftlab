
import json

import numpy as np
import pytest
from scipy.stats import chi2_contingency

from driftwatch.services.drift.categorical import (
    MIN_EXPECTED_COUNT,
    chi_square,
    jensen_shannon,
)
from driftwatch.services.drift.types import Score


def test_jsd_identical_distributions():
    result = jensen_shannon([10, 20, 30], [10, 20, 30])
    assert result.value == pytest.approx(0.0)
    assert result.p_value is None


def test_jsd_known_disjoint_distributions():
    result = jensen_shannon([100, 0], [0, 100])
    assert result.value == pytest.approx(np.log(2))
    assert result.details["max_value"] == pytest.approx(np.log(2))


def test_jsd_is_symmetric():
    a = jensen_shannon([10, 20, 70], [30, 40, 30])
    b = jensen_shannon([30, 40, 30], [10, 20, 70])
    assert a.value == pytest.approx(b.value)


def test_jsd_handles_zero_categories_without_smoothing():
    result = jensen_shannon([100, 0, 0], [0, 100, 0])
    assert np.isfinite(result.value)
    assert result.value == pytest.approx(np.log(2))
    assert result.details["ref_props"] == [1.0, 0.0, 0.0]


def test_jsd_is_within_theoretical_range():
    result = jensen_shannon([5, 15, 80], [60, 30, 10])
    assert 0 <= result.value <= np.log(2)


def test_jsd_contributions_sum_to_score():
    result = jensen_shannon([10, 20, 70], [30, 40, 30])
    assert sum(result.details["contributions"]) == pytest.approx(
        result.value
    )


def test_jsd_scale_invariant():
    a = jensen_shannon([10, 20, 70], [30, 40, 30])
    b = jensen_shannon([100, 200, 700], [300, 400, 300])
    assert a.value == pytest.approx(b.value)


def test_jsd_low_sample_boundary():
    assert jensen_shannon([100, 100], [19, 1]).low_sample
    assert not jensen_shannon([100, 100], [20, 20]).low_sample


def test_jsd_returns_score_and_json_safe_details():
    result = jensen_shannon([10, 20, 70], [30, 40, 30])
    assert isinstance(result, Score)
    json.dumps(result.details)


def test_chi_square_matches_scipy():
    ref = [40, 30, 30]
    cur = [20, 40, 40]

    result = chi_square(ref, cur)
    expected_stat, expected_p, _, _ = chi2_contingency(
        np.array([ref, cur]),
        correction=False,
    )

    assert result.value == pytest.approx(expected_stat)
    assert result.p_value == pytest.approx(expected_p)


def test_chi_square_identical_distributions():
    result = chi_square([10, 20, 30], [10, 20, 30])
    assert result.value == pytest.approx(0.0)
    assert result.p_value == pytest.approx(1.0)


def test_chi_square_detects_different_distributions():
    result = chi_square([90, 10], [10, 90])
    assert result.value > 0
    assert result.p_value < 0.001


def test_chi_square_excludes_categories_empty_in_both_samples():
    result = chi_square([10, 20, 0], [20, 10, 0])
    assert result.details["excluded_zero_total_categories"] == 1
    assert result.details["degrees_of_freedom"] == 1


def test_chi_square_single_active_category():
    result = chi_square([10, 0, 0], [20, 0, 0])
    assert result.value == 0
    assert result.p_value == 1
    assert result.details["degrees_of_freedom"] == 0


def test_chi_square_low_expected_count_flag():
    result = chi_square([98, 2], [99, 1])
    assert result.low_sample
    assert result.details["min_expected_count"] < MIN_EXPECTED_COUNT


def test_chi_square_high_expected_counts_not_flagged():
    result = chi_square([100, 100], [120, 80])
    assert not result.low_sample


def test_chi_square_returns_json_safe_details():
    result = chi_square([40, 30, 30], [20, 40, 40])
    json.dumps(result.details)


@pytest.mark.parametrize(
    "ref,cur",
    [
        ([1], [1]),
        ([1, 2], [1]),
        ([1, -1], [1, 1]),
        ([1.5, 2], [1, 1]),
        ([0, 0], [1, 1]),
        ([np.inf, 1], [1, 1]),
        ([[1, 2]], [[1, 2]]),
    ],
)
def test_categorical_metrics_reject_invalid_counts(ref, cur):
    with pytest.raises(ValueError):
        jensen_shannon(ref, cur)
    with pytest.raises(ValueError):
        chi_square(ref, cur)
