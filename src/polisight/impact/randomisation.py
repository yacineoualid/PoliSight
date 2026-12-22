"""Randomisation test: the assignment is redrawn as it could have been drawn.

Used when few clusters were randomised, and as a check of the analytic p-value of any
experiment. The statistic is the least-squares coefficient of assignment given the
adjustment variables. Because it is linear in the outcome, the interval is obtained by
inverting the test: it holds the constant effects that the test does not reject.
"""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from polisight.impact.weighting import Effect

Array = NDArray[np.float64]
CHUNK = 100


def _draws(rng: np.random.Generator, size: int, assigned: Array, strata: Array) -> Array:
    """`size` assignments of the groups, with the same number assigned in each stratum."""
    out = np.zeros((size, len(assigned)))
    for stratum in np.unique(strata):
        where = np.flatnonzero(strata == stratum)
        count = int(assigned[where].sum())
        order = np.argsort(rng.random((size, len(where))), axis=1)
        chosen = where[order[:, :count]]
        np.put_along_axis(out, chosen, 1.0, axis=1)
    return out


def randomisation_test(y: Array, t: Array, z: Array, groups: Array, strata: Array, *, seed: int,
                       draws: int = 1999, alpha: float = 0.05, received: Array | None = None) -> Effect:
    """Effect of assignment with its randomisation p-value and interval.

    `z` holds a constant and the adjustment variables; `groups` is what was randomised (a
    unit, or a cluster); `strata` is constant within a group. With `received`, the effect is that
    of treatment received, for units whose treatment follows the assignment: the test is applied
    to the outcome less the effect times the treatment received, and may leave an open interval.
    """
    _, first, codes = np.unique(groups, return_index=True, return_inverse=True)
    n_groups = len(first)
    gram = np.linalg.pinv(z.T @ z)

    def by_group(v: Array) -> Array:
        total = np.zeros((n_groups, *v.shape[1:]))
        np.add.at(total, codes, v)
        return total

    sizes, z_sum = by_group(np.ones(len(y))), by_group(z)
    dose = t if received is None else received
    residual_y = by_group(y - z @ (gram @ (z.T @ y)))
    residual_t = by_group(dose - z @ (gram @ (z.T @ dose)))

    def coefficients(a: Array) -> tuple[Array, Array]:
        """Coefficient of each drawn assignment, on the outcome and on the true assignment."""
        az = a @ z_sum
        spread = (a * a) @ sizes - np.einsum("ij,jk,ik->i", az, gram, az)
        return (a @ residual_y) / spread, (a @ residual_t) / spread

    assigned = t[first]
    on_outcome, on_dose = (float(v[0]) for v in coefficients(assigned[None, :]))
    observed = on_outcome / on_dose
    rng = np.random.default_rng(seed)
    parts = [coefficients(_draws(rng, min(CHUNK, draws - i), assigned, strata[first]))
             for i in range(0, draws, CHUNK)]
    on_y = np.concatenate([p[0] for p in parts])
    on_t = np.concatenate([p[1] for p in parts])

    def p_value(effect: float) -> float:
        extreme = np.abs(on_y - effect * on_t) >= abs(on_outcome - effect * on_dose) - 1e-12
        return float((extreme.sum() + 1) / (draws + 1))

    def bound(direction: int) -> float:
        inside, step = observed, float(on_y.std()) / abs(on_dose) or 1.0
        outside = observed + direction * step
        for _ in range(60):
            if p_value(outside) <= alpha:
                break
            step *= 1.6
            outside = observed + direction * step
        else:
            return direction * float("inf")
        for _ in range(40):
            middle = (inside + outside) / 2
            inside, outside = (middle, outside) if p_value(middle) > alpha else (inside, middle)
        return (inside + outside) / 2

    return Effect(observed, None, bound(-1), bound(1), p_value(0.0),
                  f"randomisation test, {draws} draws")
