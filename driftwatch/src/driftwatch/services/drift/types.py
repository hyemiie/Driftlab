
from dataclasses import dataclass, field

import numpy as np


@dataclass(frozen=True)
class Score:
    """Common result returned by all drift scorers."""

    metric: str
    value: float
    p_value: float | None
    n_ref: int
    n_cur: int
    low_sample: bool
    details: dict = field(default_factory=dict)


def _check_counts(ref_counts, cur_counts):
    """Validate two histogram count vectors.

    Validation:
        - Both inputs must be one-dimensional.
        - Both vectors must have equal lengths.
        - At least two bins are required.
        - Counts must be finite and nonnegative.
        - Counts must be integer-valued.
        - Both vectors must have nonzero totals.

    Returns:
        tuple: (ref, cur, n_ref, n_cur)
    """
    ref = np.asarray(ref_counts, dtype=float)
    cur = np.asarray(cur_counts, dtype=float)

    if ref.ndim != 1 or cur.ndim != 1:
        raise ValueError("Counts must be one-dimensional")

    if len(ref) != len(cur):
        raise ValueError("Count vectors must have equal lengths")

    if len(ref) < 2:
        raise ValueError("At least two bins are required")

    if not np.all(np.isfinite(ref)) or not np.all(np.isfinite(cur)):
        raise ValueError("Counts must be finite")

    if np.any(ref < 0) or np.any(cur < 0):
        raise ValueError("Counts cannot be negative")

    if not (
        np.allclose(ref, np.round(ref))
        and np.allclose(cur, np.round(cur))
    ):
        raise ValueError("Counts must be integer-valued")

    n_ref = int(round(float(ref.sum())))
    n_cur = int(round(float(cur.sum())))

    if n_ref == 0 or n_cur == 0:
        raise ValueError("Both count vectors must have nonzero totals")

    return ref, cur, n_ref, n_cur
