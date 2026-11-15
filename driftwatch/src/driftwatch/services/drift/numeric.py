
"""Numeric drift metrics.

Contains:
    - psi: Population Stability Index
    - ks_from_histogram: Histogram-based KS lower bound
    - wasserstein: Sample-based normalized Wasserstein distance
"""

import numpy as np

from .types import Score, _check_counts


# Shared configuration
MIN_SAMPLE_PER_BIN = 10
WASSERSTEIN_MIN_SAMPLE = 50


def psi(ref_counts, cur_counts, *, eps: float = 1e-4) -> Score:
    """Calculate Population Stability Index (PSI).

    Formula:
        PSI = sum((cur - ref) * log(cur / ref))

    Smoothing convention:
        1. Convert counts to proportions.
        2. Clip both proportion vectors at eps.
        3. Renormalize each vector to sum to one.
        4. Calculate PSI using the smoothed proportions.

    This convention avoids logarithms of zero while preserving
    valid probability distributions.

    Args:
        ref_counts: Reference histogram counts.
        cur_counts: Current histogram counts.
        eps: Minimum allowed proportion before renormalization.

    Returns:
        Score containing PSI, per-bin contributions and metadata.

    Raises:
        ValueError: If counts are invalid or eps is outside (0, 1).
    """
    if not np.isfinite(eps) or not 0 < eps < 1:
        raise ValueError("eps must be finite and between 0 and 1")

    ref, cur, n_ref, n_cur = _check_counts(
        ref_counts,
        cur_counts,
    )

    k = len(ref)

    # Convert counts to proportions.
    ref_props = ref / float(ref.sum())
    cur_props = cur / float(cur.sum())

    # Clip and renormalize.
    ref_props = np.maximum(ref_props, eps)
    cur_props = np.maximum(cur_props, eps)

    ref_props /= ref_props.sum()
    cur_props /= cur_props.sum()

    # Per-bin PSI contributions.
    contributions = (
        (cur_props - ref_props)
        * np.log(cur_props / ref_props)
    )

    value = float(np.sum(contributions))

    # Approximate PSI expected from sampling noise alone.
    expected_null = float(
        (k - 1) * (1.0 / n_ref + 1.0 / n_cur)
    )

    return Score(
        metric="psi",
        value=value,
        p_value=None,
        n_ref=n_ref,
        n_cur=n_cur,
        low_sample=n_cur < MIN_SAMPLE_PER_BIN * k,
        details={
            "contributions": [
                float(x) for x in contributions
            ],
            "ref_props": [
                float(x) for x in ref_props
            ],
            "cur_props": [
                float(x) for x in cur_props
            ],
            "expected_null": float(expected_null),
            "eps": float(eps),
        },
    )


def ks_from_histogram(ref_counts, cur_counts) -> Score:
    """Calculate a histogram-based Kolmogorov-Smirnov statistic.

    The statistic is the maximum absolute difference between
    the reference and current empirical CDFs at interior
    histogram boundaries.

    This is a lower bound on the true two-sample KS statistic
    because the histogram only exposes CDF values at bin
    boundaries.

    The final boundary is excluded because both CDFs equal 1.

    No smoothing is required, including when bins have zero
    counts.

    A p-value is intentionally not calculated. The standard
    two-sample KS p-value is not valid for this approximation.

    Args:
        ref_counts: Reference histogram counts.
        cur_counts: Current histogram counts.

    Returns:
        Score containing the KS lower bound and CDF details.
    """
    ref, cur, n_ref, n_cur = _check_counts(
        ref_counts,
        cur_counts,
    )

    k = len(ref)

    # Empirical cumulative proportions.
    ref_cdf = np.cumsum(ref / float(ref.sum()))
    cur_cdf = np.cumsum(cur / float(cur.sum()))

    # Exclude the final boundary, where both CDFs equal 1.
    differences = np.abs(
        ref_cdf[:-1] - cur_cdf[:-1]
    )

    max_index = int(np.argmax(differences))
    value = float(differences[max_index])

    return Score(
        metric="ks",
        value=value,
        p_value=None,
        n_ref=n_ref,
        n_cur=n_cur,
        low_sample=n_cur < MIN_SAMPLE_PER_BIN * k,
        details={
            "max_at_bin": max_index,
            "ref_cdf": [
                float(x) for x in ref_cdf
            ],
            "cur_cdf": [
                float(x) for x in cur_cdf
            ],
        },
    )


def wasserstein(
    ref_sample,
    cur_sample,
    *,
    scale,
) -> Score:
    """Calculate normalized one-dimensional Wasserstein distance.

    Uses exact integration of the area between two empirical CDFs.

    Algorithm:
        1. Sort both samples.
        2. Find the union of their observation locations.
        3. Evaluate each empirical CDF at every location using
           searchsorted(side="right") / sample_size.
        4. Integrate the absolute CDF difference over each gap.

    Normalization:
        value = raw_wasserstein / scale

    The scale should be the reference standard deviation.

    A value of 0.5 therefore represents a Wasserstein distance
    equal to half the reference standard deviation.

    n_ref and n_cur represent the supplied sample sizes.
    These may be capped samples rather than full population
    counts.

    Missing values must be removed by the alignment layer before
    calling this function.

    Args:
        ref_sample: Reference observations.
        cur_sample: Current observations.
        scale: Positive reference standard deviation.

    Returns:
        Score containing normalized and raw Wasserstein distances.

    Raises:
        ValueError: For empty, non-finite or invalid samples,
                    or a non-positive scale.
    """
    try:
        ref = np.asarray(ref_sample, dtype=float)
        cur = np.asarray(cur_sample, dtype=float)
        scale = float(scale)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(
            "Samples and scale must be numeric"
        ) from exc

    if ref.ndim != 1 or cur.ndim != 1:
        raise ValueError("Samples must be one-dimensional")

    if ref.size == 0 or cur.size == 0:
        raise ValueError("Samples cannot be empty")

    if not np.all(np.isfinite(ref)):
        raise ValueError("Reference samples must be finite")

    if not np.all(np.isfinite(cur)):
        raise ValueError("Current samples must be finite")

    if not np.isfinite(scale) or scale <= 0:
        raise ValueError(
            "scale must be finite and greater than zero"
        )

    n_ref = int(ref.size)
    n_cur = int(cur.size)

    ref = np.sort(ref)
    cur = np.sort(cur)

    # Unique combined observation locations.
    x = np.union1d(ref, cur)

    # Empirical CDF values immediately after each location.
    ref_cdf = (
        np.searchsorted(ref, x, side="right") / n_ref
    )

    cur_cdf = (
        np.searchsorted(cur, x, side="right") / n_cur
    )

    # Integrate the area between empirical CDFs.
    gaps = np.diff(x)

    differences = np.abs(
        ref_cdf[:-1] - cur_cdf[:-1]
    )

    raw_distance = float(
        np.sum(differences * gaps)
    )

    value = float(raw_distance / scale)

    return Score(
        metric="wasserstein",
        value=value,
        p_value=None,
        n_ref=n_ref,
        n_cur=n_cur,
        low_sample=n_cur < WASSERSTEIN_MIN_SAMPLE,
        details={
            "raw_wasserstein": float(raw_distance),
            "scale": float(scale),
        },
    )
