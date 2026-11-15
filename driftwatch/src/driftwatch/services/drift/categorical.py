
from __future__ import annotations

import numpy as np
from scipy.stats import chi2_contingency

from .numeric import MIN_SAMPLE_PER_BIN, _check_counts
from .types import Score


MIN_EXPECTED_COUNT = 5.0


def jensen_shannon(
    ref_counts: list[int] | np.ndarray,
    cur_counts: list[int] | np.ndarray,
) -> Score:
    """Calculate Jensen-Shannon divergence between two categorical distributions.

    Uses natural logarithms, so the score is in [0, ln(2)].
    No pseudocounts are added: zero-probability terms contribute zero.

    The score is symmetric and finite, including when a category appears
    in only one of the two samples.
    """
    ref, cur, n_ref, n_cur = _check_counts(ref_counts, cur_counts)

    p = ref.astype(float) / n_ref
    q = cur.astype(float) / n_cur
    midpoint = 0.5 * (p + q)

    def kl_term(a: np.ndarray, m: np.ndarray) -> float:
        mask = a > 0
        return float(np.sum(a[mask] * np.log(a[mask] / m[mask])))

    value = 0.5 * kl_term(p, midpoint) + 0.5 * kl_term(q, midpoint)

    # Guard against tiny floating-point excursions outside the theoretical range.
    value = float(np.clip(value, 0.0, np.log(2.0)))

    contributions = np.zeros(len(p), dtype=float)
    for i in range(len(p)):
        if p[i] > 0:
            contributions[i] += 0.5 * p[i] * np.log(p[i] / midpoint[i])
        if q[i] > 0:
            contributions[i] += 0.5 * q[i] * np.log(q[i] / midpoint[i])

    return Score(
        metric="jsd",
        value=value,
        p_value=None,
        n_ref=n_ref,
        n_cur=n_cur,
        low_sample=n_cur < MIN_SAMPLE_PER_BIN * len(ref),
        details={
            "ref_props": p.tolist(),
            "cur_props": q.tolist(),
            "midpoint_props": midpoint.tolist(),
            "contributions": contributions.tolist(),
            "log_base": "e",
            "max_value": float(np.log(2.0)),
        },
    )


def chi_square(
    ref_counts: list[int] | np.ndarray,
    cur_counts: list[int] | np.ndarray,
) -> Score:
    """Pearson's chi-square test of homogeneity for two categorical samples.

    The returned value is the Pearson chi-square statistic. The p-value is
    the asymptotic p-value. `low_sample` is True if any expected cell count
    is below MIN_EXPECTED_COUNT.

    Categories with zero observations in both samples are excluded from the
    test because they contain no information.
    """
    ref, cur, n_ref, n_cur = _check_counts(ref_counts, cur_counts)

    table = np.vstack((ref, cur))
    active = table.sum(axis=0) > 0
    active_table = table[:, active]

    # With only one observed category, the two distributions must be identical.
    if active_table.shape[1] < 2:
        return Score(
            metric="chi_square",
            value=0.0,
            p_value=1.0,
            n_ref=n_ref,
            n_cur=n_cur,
            low_sample=False,
            details={
                "degrees_of_freedom": 0,
                "expected": active_table.astype(float).tolist(),
                "observed": active_table.tolist(),
                "excluded_zero_total_categories": int((~active).sum()),
                "test": "pearson_chi_square_homogeneity",
            },
        )

    statistic, p_value, degrees_of_freedom, expected = chi2_contingency(
        active_table,
        correction=False,
    )

    return Score(
        metric="chi_square",
        value=float(statistic),
        p_value=float(p_value),
        n_ref=n_ref,
        n_cur=n_cur,
        low_sample=bool(np.any(expected < MIN_EXPECTED_COUNT)),
        details={
            "degrees_of_freedom": int(degrees_of_freedom),
            "expected": expected.astype(float).tolist(),
            "observed": active_table.tolist(),
            "min_expected_count": float(expected.min()),
            "excluded_zero_total_categories": int((~active).sum()),
            "test": "pearson_chi_square_homogeneity",
            "correction": False,
        },
    )
