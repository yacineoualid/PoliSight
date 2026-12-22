"""Average effect on participants by regression, weighting, and both.

Three estimators on one sample, solved as one system of estimating equations, so that
the standard errors account for the estimated propensity and outcome models and can be
clustered (docs/SPEC_PHASE2.md, section 9.3). The models are fitted by statsmodels.
`tests/test_impact.py` compares the first two with statsmodels' `TreatmentEffect`.

Notation: `t` is 1 for participants; `x` holds a constant and the covariates; `p` is
the estimated probability of entry; comparison units are weighted by p / (1 - p).
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
import statsmodels.api as sm
from numpy.typing import NDArray
from scipy.stats import norm

Array = NDArray[np.float64]


class OverlapError(ValueError):
    """The two groups do not overlap: the model of entry cannot be fitted."""


@dataclass(frozen=True)
class Effect:
    value: float
    se: float | None
    low: float
    high: float
    p_value: float
    inference: str = ""

    @classmethod
    def normal(cls, value: float, se: float, alpha: float, inference: str) -> Effect:
        z = float(norm.ppf(1 - alpha / 2))
        p = float(2 * norm.sf(abs(value / se))) if se > 0 else 0.0
        return cls(value, se, value - z * se, value + z * se, p, inference)


def propensity(t: Array, x: Array) -> Array:
    """Estimated probability of entry, logistic in the declared covariates."""
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        try:
            fit = sm.Logit(t, x).fit(disp=0, maxiter=200)
        except Exception as exc:
            raise OverlapError("the model of entry cannot be fitted: the recorded characteristics "
                               "separate the two groups") from exc
    return np.asarray(fit.predict(x), dtype=float)


def meat(psi: Array, clusters: Array | None) -> Array:
    """Mean outer product of the estimating functions, summed within clusters when given."""
    n = len(psi)
    if clusters is None:
        return np.asarray(psi.T @ psi / n)
    _, codes = np.unique(clusters, return_inverse=True)
    groups = int(codes.max()) + 1
    totals = np.zeros((groups, psi.shape[1]))
    np.add.at(totals, codes, psi)
    return np.asarray(totals.T @ totals / n * groups / (groups - 1))


def effects_on_participants(y: Array, t: Array, x: Array, *, clusters: Array | None = None,
                            alpha: float = 0.05) -> dict[str, Effect]:
    """`regression`, `weighting` and `doubly_robust` estimates of the effect on participants."""
    n, k = x.shape
    p = propensity(t, x)
    w = (1 - t) * p / (1 - p)
    gamma = np.asarray(sm.OLS(y[t == 0], x[t == 0]).fit().params, dtype=float)
    r = y - x @ gamma
    regression = float(r[t == 1].mean())
    mean_1, mean_0 = float(y[t == 1].mean()), float(np.average(y, weights=w))
    rest_1, rest_0 = regression, float(np.average(r, weights=w))

    # Estimating functions: entry model (k), outcome model (k), then the five means.
    psi = np.column_stack([
        (t - p)[:, None] * x, ((1 - t) * r)[:, None] * x,
        t * (r - regression), t * (y - mean_1), w * (y - mean_0), t * (r - rest_1), w * (r - rest_0)])
    a = np.zeros((2 * k + 5, 2 * k + 5))
    a[:k, :k] = -(x * (p * (1 - p))[:, None]).T @ x / n
    a[k:2 * k, k:2 * k] = -(x * (1 - t)[:, None]).T @ x / n
    treated_x, share, total_w = (x * t[:, None]).mean(axis=0), t.mean(), w.mean()
    a[2 * k, k:2 * k], a[2 * k, 2 * k] = -treated_x, -share
    a[2 * k + 1, 2 * k + 1] = -share
    a[2 * k + 2, :k], a[2 * k + 2, 2 * k + 2] = (x * (w * (y - mean_0))[:, None]).mean(axis=0), -total_w
    a[2 * k + 3, k:2 * k], a[2 * k + 3, 2 * k + 3] = -treated_x, -share
    a[2 * k + 4, :k] = (x * (w * (r - rest_0))[:, None]).mean(axis=0)
    a[2 * k + 4, k:2 * k], a[2 * k + 4, 2 * k + 4] = -(x * w[:, None]).mean(axis=0), -total_w
    bread = np.linalg.inv(a)
    variance = bread @ meat(psi, clusters) @ bread.T / n

    def contrast(plus: int, minus: int | None) -> float:
        c = np.zeros(2 * k + 5)
        c[2 * k + plus] = 1
        if minus is not None:
            c[2 * k + minus] = -1
        return float(np.sqrt(c @ variance @ c))

    how = "robust standard errors" if clusters is None else "cluster-robust standard errors"
    return {
        "regression": Effect.normal(regression, contrast(0, None), alpha, how),
        "weighting": Effect.normal(mean_1 - mean_0, contrast(1, 2), alpha, how),
        "doubly_robust": Effect.normal(rest_1 - rest_0, contrast(3, 4), alpha, how),
    }


def effective_size(w: Array) -> float:
    """Number of equally weighted units that would give the same precision."""
    return float(w.sum() ** 2 / (w**2).sum()) if (w > 0).any() else 0.0


def standardised_gap(x_t: Array, x_c: Array, w_c: Array | None = None) -> float:
    """Difference of means in standard deviations of the participants."""
    spread = float(x_t.std(ddof=1))
    if spread == 0:
        return 0.0
    return float((x_t.mean() - np.average(x_c, weights=w_c)) / spread)
