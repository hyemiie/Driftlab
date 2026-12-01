
import json
from dataclasses import FrozenInstanceError

import numpy as np
import pytest

from scipy.stats import (
    ks_2samp,
    wasserstein_distance,
)

from driftwatch.driftwatch.services.drift.numeric import (
    MIN_SAMPLE_PER_BIN,
    WASSERSTEIN_MIN_SAMPLE,
    ks_from_histogram,
    psi,
    wasserstein,
)

from driftwatch.driftwatch.services.drift.types import Score


# ================================================================
# PSI TESTS
# ================================================================

def test_psi_identical_counts():
    score = psi([50, 50], [50, 50])
    assert score.value == pytest.approx(0.0)


def test_psi_known_value():
    score = psi([50, 50], [70, 30])
    assert score.value == pytest.approx(0.1695, abs=1e-4)


def test_psi_empty_reference_bin():
    score = psi([10, 0, 90], [5, 5, 90])

    assert np.isfinite(score.value)
    assert score.value == pytest.approx(0.345, abs=0.01)


def test_psi_unseen_category():
    score = psi([50, 50, 0], [40, 40, 20])

    assert np.isfinite(score.value)
    assert score.value == pytest.approx(1.56, abs=0.02)


def test_psi_smoothing_is_clip_then_renormalize():
    assert psi(
        [50, 50, 0],
        [30, 30, 40],
        eps=0.05,
    ).value == pytest.approx(
        0.912761,
        abs=1e-6,
    )

    assert psi(
        [10, 0, 90],
        [30, 20, 50],
        eps=0.05,
    ).value == pytest.approx(
        0.646123,
        abs=1e-6,
    )


def test_psi_contributions_sum_to_value():
    score = psi(
        [10, 20, 70],
        [30, 20, 50],
    )

    assert sum(
        score.details["contributions"]
    ) == pytest.approx(score.value)


def test_psi_is_symmetric():
    a = psi([10, 20, 70], [30, 20, 50])
    b = psi([30, 20, 50], [10, 20, 70])

    assert a.value == pytest.approx(b.value)


def test_psi_scale_invariant():
    a = psi([10, 20, 70], [30, 20, 50])
    b = psi([10, 20, 70], [300, 200, 500])

    assert a.value == pytest.approx(b.value)


def test_psi_details_are_json_safe():
    score = psi([10, 20, 70], [30, 20, 50])

    json.dumps(score.details, allow_nan=False)


def test_psi_low_sample_boundary():
    k = 3
    threshold = MIN_SAMPLE_PER_BIN * k

    below = psi(
        [100] * k,
        [threshold - 1, 0, 0],
    )

    at = psi(
        [100] * k,
        [threshold, 0, 0],
    )

    assert below.low_sample is True
    assert at.low_sample is False


def test_psi_contract():
    score = psi(
        [100, 100, 100],
        [100, 100, 100],
    )

    assert score.metric == "psi"
    assert score.p_value is None
    assert score.n_ref == 300
    assert score.n_cur == 300

    assert score.details["expected_null"] == pytest.approx(
        2 * (1 / 300 + 1 / 300)
    )


def test_psi_null_mean_matches_expected_null():
    rng = np.random.default_rng(0)
    p = np.full(10, 0.1)

    ref = rng.multinomial(1_000, p)

    scores = [
        psi(
            ref,
            rng.multinomial(100, p),
        ).value
        for _ in range(1_000)
    ]

    expected = 9 * (1 / 1_000 + 1 / 100)

    assert np.mean(scores) == pytest.approx(
        expected,
        rel=0.15,
    )


# ================================================================
# KS TESTS
# ================================================================

def test_ks_identical_counts():
    score = ks_from_histogram(
        [50, 50],
        [50, 50],
    )

    assert score.value == pytest.approx(0.0)


def test_ks_two_bins():
    score = ks_from_histogram(
        [50, 50],
        [70, 30],
    )

    assert score.value == pytest.approx(0.2)


def test_ks_four_bins_and_max_location():
    score = ks_from_histogram(
        [25, 25, 25, 25],
        [10, 20, 30, 40],
    )

    assert score.value == pytest.approx(0.2)
    assert score.details["max_at_bin"] == 1


def test_ks_disjoint():
    score = ks_from_histogram(
        [100, 0],
        [0, 100],
    )

    assert score.value == pytest.approx(1.0)


def test_ks_is_symmetric():
    a = ks_from_histogram(
        [10, 20, 70],
        [30, 20, 50],
    )

    b = ks_from_histogram(
        [30, 20, 50],
        [10, 20, 70],
    )

    assert a.value == pytest.approx(b.value)


def test_ks_scale_invariant():
    a = ks_from_histogram(
        [10, 20, 70],
        [30, 20, 50],
    )

    b = ks_from_histogram(
        [10, 20, 70],
        [300, 200, 500],
    )

    assert a.value == pytest.approx(b.value)


def test_ks_value_in_unit_interval():
    rng = np.random.default_rng(42)

    for _ in range(300):
        ref = rng.integers(0, 100, size=10)
        cur = rng.integers(0, 100, size=10)

        if ref.sum() == 0 or cur.sum() == 0:
            continue

        score = ks_from_histogram(ref, cur)

        assert 0.0 <= score.value <= 1.0


def test_ks_is_lower_bound_on_raw_ks():
    rng = np.random.default_rng(42)

    edges = np.concatenate([
        [-np.inf],
        np.linspace(-4, 4, 11)[1:-1],
        [np.inf],
    ])

    for _ in range(300):
        ref = rng.normal(size=200)
        cur = rng.normal(loc=0.3, size=180)

        ref_counts, _ = np.histogram(
            ref,
            bins=edges,
        )

        cur_counts, _ = np.histogram(
            cur,
            bins=edges,
        )

        histogram_score = ks_from_histogram(
            ref_counts,
            cur_counts,
        )

        raw_score = ks_2samp(
            ref,
            cur,
        ).statistic

        assert histogram_score.value <= raw_score + 1e-12


def test_ks_details_are_json_safe():
    score = ks_from_histogram(
        [10, 20, 70],
        [30, 20, 50],
    )

    json.dumps(score.details, allow_nan=False)


def test_ks_low_sample_boundary():
    k = 3
    threshold = MIN_SAMPLE_PER_BIN * k

    below = ks_from_histogram(
        [100] * k,
        [threshold - 1, 0, 0],
    )

    at = ks_from_histogram(
        [100] * k,
        [threshold, 0, 0],
    )

    assert below.low_sample is True
    assert at.low_sample is False


def test_ks_contract():
    score = ks_from_histogram(
        [100, 100],
        [100, 100],
    )

    assert score.metric == "ks"
    assert score.p_value is None


# ================================================================
# WASSERSTEIN TESTS
# ================================================================

def test_wasserstein_identical_samples():
    sample = np.arange(100)

    score = wasserstein(
        sample,
        sample,
        scale=1,
    )

    assert score.value == pytest.approx(0.0)


def test_wasserstein_identical_repeated_values():
    score = wasserstein(
        [3, 3, 3],
        [3, 3, 3],
        scale=1,
    )

    assert score.value == 0.0


def test_wasserstein_known_shift():
    ref = np.arange(100)
    cur = ref + 5

    score = wasserstein(
        ref,
        cur,
        scale=1,
    )

    assert score.value == pytest.approx(5.0)


def test_wasserstein_matches_scipy():
    rng = np.random.default_rng(42)

    for _ in range(100):
        ref = rng.normal(size=200)
        cur = rng.normal(loc=0.5, size=150)

        score = wasserstein(
            ref,
            cur,
            scale=1,
        )

        expected = wasserstein_distance(
            ref,
            cur,
        )

        assert score.value == pytest.approx(
            expected,
            rel=1e-9,
            abs=1e-12,
        )


def test_wasserstein_is_symmetric():
    ref = np.arange(100)
    cur = np.arange(100) + 5

    a = wasserstein(ref, cur, scale=2)
    b = wasserstein(cur, ref, scale=2)

    assert a.value == pytest.approx(b.value)


def test_wasserstein_scale_invariant():
    ref = np.arange(100, dtype=float)
    cur = ref + 5

    a = wasserstein(ref, cur, scale=2)

    b = wasserstein(
        ref * 10,
        cur * 10,
        scale=20,
    )

    assert a.value == pytest.approx(b.value)


def test_wasserstein_half_standard_deviation_shift():
    rng = np.random.default_rng(42)

    ref = rng.normal(size=100_000)
    scale = float(np.std(ref))

    cur = ref + 0.5 * scale

    score = wasserstein(
        ref,
        cur,
        scale=scale,
    )

    assert score.value == pytest.approx(
        0.5,
        abs=1e-10,
    )


@pytest.mark.parametrize(
    "ref, cur, scale",
    [
        ([], [1], 1),
        ([1], [], 1),
        ([1, np.nan], [1, 2], 1),
        ([1, np.inf], [1, 2], 1),
        ([1, 2], [1, np.nan], 1),
        ([1, 2], [1, np.inf], 1),
        ([1], [2], 0),
        ([1], [2], -1),
        ([1], [2], np.nan),
        ([1], [2], np.inf),
    ],
)
def test_wasserstein_invalid_inputs(ref, cur, scale):
    with pytest.raises(ValueError):
        wasserstein(ref, cur, scale=scale)


def test_wasserstein_details_are_json_safe():
    score = wasserstein(
        [1, 2, 3],
        [2, 3, 4],
        scale=1,
    )

    json.dumps(score.details, allow_nan=False)


def test_wasserstein_low_sample_boundary():
    below = wasserstein(
        np.arange(100),
        np.arange(WASSERSTEIN_MIN_SAMPLE - 1),
        scale=1,
    )

    at = wasserstein(
        np.arange(100),
        np.arange(WASSERSTEIN_MIN_SAMPLE),
        scale=1,
    )

    assert below.low_sample is True
    assert at.low_sample is False


def test_wasserstein_contract():
    score = wasserstein(
        [1, 2],
        [2, 3],
        scale=1,
    )

    assert score.metric == "wasserstein"
    assert score.p_value is None
    assert score.n_ref == 2
    assert score.n_cur == 2


# ================================================================
# SHARED VALIDATION TESTS
# ================================================================

@pytest.mark.parametrize(
    "ref, cur",
    [
        ([1, 2], [1, 2, 3]),
        ([5], [5]),
        ([1, -1], [1, 1]),
        ([1, np.nan], [1, 1]),
        ([1, np.inf], [1, 1]),
        ([0, 0], [1, 1]),
        ([1, 1], [0, 0]),
        ([[1, 2], [3, 4]], [[1, 2], [3, 4]]),
    ],
)
@pytest.mark.parametrize(
    "scorer",
    [psi, ks_from_histogram],
)
def test_invalid_counts_raise(scorer, ref, cur):
    with pytest.raises(ValueError):
        scorer(ref, cur)


def test_fractional_counts_raise():
    with pytest.raises(ValueError, match="integer-valued"):
        psi([10.5, 10.5], [10, 10])

    with pytest.raises(ValueError, match="integer-valued"):
        ks_from_histogram([10.5, 10.5], [10, 10])


@pytest.mark.parametrize(
    "eps",
    [0, 1, -0.1, np.nan, np.inf],
)
def test_psi_rejects_bad_eps(eps):
    with pytest.raises(ValueError):
        psi([1, 1], [1, 1], eps=eps)


# ================================================================
# SCORE CONTRACT
# ================================================================

def test_score_is_frozen():
    score = Score(
        metric="psi",
        value=0.0,
        p_value=None,
        n_ref=100,
        n_cur=100,
        low_sample=False,
    )

    with pytest.raises(FrozenInstanceError):
        score.value = 1.0
