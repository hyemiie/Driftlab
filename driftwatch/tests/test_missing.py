
import json

import pytest

from driftwatch.services.drift.missing import missing_rate
from driftwatch.services.drift.types import Score


def test_missing_rate_identical_rates():
    result = missing_rate(10, 100, 20, 200)
    assert result.value == pytest.approx(0)
    assert result.details["signed_delta"] == pytest.approx(0)


def test_missing_rate_known_difference():
    result = missing_rate(10, 100, 30, 100)
    assert result.value == pytest.approx(0.2)
    assert result.details["signed_delta"] == pytest.approx(0.2)


def test_missing_rate_signed_delta_when_rate_decreases():
    result = missing_rate(30, 100, 10, 100)
    assert result.value == pytest.approx(0.2)
    assert result.details["signed_delta"] == pytest.approx(-0.2)


def test_missing_rate_is_scale_invariant():
    a = missing_rate(10, 100, 30, 100)
    b = missing_rate(100, 1000, 300, 1000)
    assert a.value == pytest.approx(b.value)


def test_missing_rate_uses_fisher_for_small_expected_counts():
    result = missing_rate(1, 20, 5, 20)
    assert result.details["test"] == "fisher_exact"
    assert result.low_sample
    assert result.p_value is not None


def test_missing_rate_uses_chi_square_for_large_expected_counts():
    result = missing_rate(50, 200, 100, 200)
    assert result.details["test"] == "pearson_chi_square"
    assert not result.low_sample
    assert result.details["statistic"] is not None


def test_missing_rate_all_values_missing():
    result = missing_rate(10, 10, 20, 20)
    assert result.value == 0
    assert result.p_value == pytest.approx(1)
    assert result.details["test"] == "fisher_exact"


def test_missing_rate_no_values_missing():
    result = missing_rate(0, 10, 0, 20)
    assert result.value == 0
    assert result.p_value == pytest.approx(1)
    assert result.details["test"] == "fisher_exact"


def test_missing_rate_returns_score():
    result = missing_rate(10, 100, 30, 100)
    assert isinstance(result, Score)
    assert result.metric == "missing_rate_diff"
    assert result.n_ref == 100
    assert result.n_cur == 100


def test_missing_rate_details_are_json_safe():
    result = missing_rate(10, 100, 30, 100)
    json.dumps(result.details)


@pytest.mark.parametrize(
    "args",
    [
        (-1, 100, 10, 100),
        (10, 100, -1, 100),
        (101, 100, 10, 100),
        (10, 100, 101, 100),
        (0, 0, 10, 100),
        (10, 100, 0, 0),
        (1.5, 100, 10, 100),
        (10, 100, 2.5, 100),
        (True, 100, 10, 100),
    ],
)
def test_missing_rate_rejects_invalid_inputs(args):
    with pytest.raises(ValueError):
        missing_rate(*args)
