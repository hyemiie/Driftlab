
# from __future__ import annotations

# import numpy as np
# from scipy.stats import chi2_contingency, fisher_exact

# from .types import Score


# MIN_EXPECTED_COUNT = 5.0


# def missing_rate(
#     ref_missing: int,
#     ref_total: int,
#     cur_missing: int,
#     cur_total: int,
# ) -> Score:
#     """Compare missing-value rates between reference and current samples.

#     `value` is the absolute difference in missing rates, in [0, 1].
#     `details["signed_delta"]` is current_rate - reference_rate.

#     Uses Fisher's exact test when any expected 2x2 cell count is below 5;
#     otherwise uses Pearson's chi-square test without continuity correction.
#     """
#     values = {
#         "ref_missing": ref_missing,
#         "ref_total": ref_total,
#         "cur_missing": cur_missing,
#         "cur_total": cur_total,
#     }

#     for name, value in values.items():
#         if isinstance(value, (bool, np.bool_)):
#             raise ValueError(f"{name} must be an integer, not bool")
#         if not isinstance(value, (int, np.integer)):
#             raise ValueError(f"{name} must be an integer")
#         if value < 0:
#             raise ValueError(f"{name} must be nonnegative")

#     if ref_total == 0 or cur_total == 0:
#         raise ValueError("sample totals must be greater than zero")
#     if ref_missing > ref_total:
#         raise ValueError("ref_missing cannot exceed ref_total")
#     if cur_missing > cur_total:
#         raise ValueError("cur_missing cannot exceed cur_total")

#     ref_observed = ref_total - ref_missing
#     cur_observed = cur_total - cur_missing

#     table = np.array(
#         [
#             [ref_missing, ref_observed],
#             [cur_missing, cur_observed],
#         ],
#         dtype=np.int64,
#     )

#     ref_rate = ref_missing / ref_total
#     cur_rate = cur_missing / cur_total
#     signed_delta = cur_rate - ref_rate

#     _, _, _, expected = chi2_contingency(table, correction=False)

#     if np.any(expected < MIN_EXPECTED_COUNT):
#         odds_ratio, p_value = fisher_exact(table, alternative="two-sided")
#         test_name = "fisher_exact"
#         expected_low = True
#         odds_ratio_value = float(odds_ratio)
#     else:
#         statistic, p_value, _, _ = chi2_contingency(
#             table,
#             correction=False,
#         )
#         test_name = "pearson_chi_square"
#         expected_low = False
#         odds_ratio_value = None

#     # Fisher's exact test does not return a chi-square statistic.
#     if test_name == "fisher_exact":
#         statistic_value = None
#     else:
#         statistic_value = float(statistic)

#     return Score(
#         metric="missing_rate_diff",
#         value=float(abs(signed_delta)),
#         p_value=float(p_value),
#         n_ref=int(ref_total),
#         n_cur=int(cur_total),
#         low_sample=bool(expected_low),
#         details={
#             "ref_missing": int(ref_missing),
#             "ref_observed": int(ref_observed),
#             "cur_missing": int(cur_missing),
#             "cur_observed": int(cur_observed),
#             "ref_rate": float(ref_rate),
#             "cur_rate": float(cur_rate),
#             "signed_delta": float(signed_delta),
#             "observed": table.tolist(),
#             "expected": expected.astype(float).tolist(),
#             "test": test_name,
#             "statistic": statistic_value,
#             "odds_ratio": odds_ratio_value,
#             "min_expected_count": float(expected.min()),
#         },
#     )




from __future__ import annotations

import numpy as np
from scipy.stats import chi2_contingency, fisher_exact

from .types import Score


MIN_EXPECTED_COUNT = 5.0


def missing_rate(
    ref_missing: int,
    ref_total: int,
    cur_missing: int,
    cur_total: int,
) -> Score:
    """Compare missing-value rates between reference and current samples.

    `value` is the absolute difference in missing rates, in [0, 1].
    `details["signed_delta"]` is current_rate - reference_rate.

    Uses Fisher's exact test when any expected 2x2 cell count is below 5;
    otherwise uses Pearson's chi-square test without continuity correction.
    """
    values = {
        "ref_missing": ref_missing,
        "ref_total": ref_total,
        "cur_missing": cur_missing,
        "cur_total": cur_total,
    }

    for name, value in values.items():
        if isinstance(value, (bool, np.bool_)):
            raise ValueError(f"{name} must be an integer, not bool")
        if not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} must be an integer")
        if value < 0:
            raise ValueError(f"{name} must be nonnegative")

    if ref_total == 0 or cur_total == 0:
        raise ValueError("sample totals must be greater than zero")
    if ref_missing > ref_total:
        raise ValueError("ref_missing cannot exceed ref_total")
    if cur_missing > cur_total:
        raise ValueError("cur_missing cannot exceed cur_total")

    ref_observed = ref_total - ref_missing
    cur_observed = cur_total - cur_missing

    table = np.array(
        [
            [ref_missing, ref_observed],
            [cur_missing, cur_observed],
        ],
        dtype=np.int64,
    )

    ref_rate = ref_missing / ref_total
    cur_rate = cur_missing / cur_total
    signed_delta = cur_rate - ref_rate

    row_totals = table.sum(axis=1, keepdims=True)
    col_totals = table.sum(axis=0, keepdims=True)
    grand_total = int(table.sum())
    expected = (row_totals @ col_totals) / grand_total

    if np.any(expected < MIN_EXPECTED_COUNT):
        odds_ratio, p_value = fisher_exact(table, alternative="two-sided")
        test_name = "fisher_exact"
        statistic_value = None
        odds_ratio_value = (
            float(odds_ratio) if np.isfinite(odds_ratio) else None
        )
    else:
        statistic, p_value, _, _ = chi2_contingency(
            table,
            correction=False,
        )
        test_name = "pearson_chi_square"
        statistic_value = float(statistic)
        odds_ratio_value = None

    return Score(
        metric="missing_rate_diff",
        value=float(abs(signed_delta)),
        p_value=float(p_value),
        n_ref=int(ref_total),
        n_cur=int(cur_total),
        low_sample=bool(np.any(expected < MIN_EXPECTED_COUNT)),
        details={
            "ref_missing": int(ref_missing),
            "ref_observed": int(ref_observed),
            "cur_missing": int(cur_missing),
            "cur_observed": int(cur_observed),
            "ref_rate": float(ref_rate),
            "cur_rate": float(cur_rate),
            "signed_delta": float(signed_delta),
            "observed": table.tolist(),
            "expected": expected.astype(float).tolist(),
            "test": test_name,
            "statistic": statistic_value,
            "odds_ratio": odds_ratio_value,
            "min_expected_count": float(expected.min()),
        },
    )
