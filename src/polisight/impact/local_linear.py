"""Regression discontinuity: local linear fits at a cut-off (docs/SPEC_PHASE2.md, 9.6).

Written from the published methods; no permissively licensed implementation exists in
Python. Calonico, Cattaneo and Titiunik (2014) for the bandwidth and the robust
interval, Calonico, Cattaneo and Farrell (2020) for the choice of equal bandwidths,
McCrary (2008) for the density test. `tests/test_oracle_impact.py` compares the results
with the authors' own packages, which are development-only references.

`s` is the score measured from the cut-off, positive or zero on the treated side.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.stats import binomtest, norm

from polisight.impact.weighting import Effect

Array = NDArray[np.float64]
Z = 1.959963984540054
NEIGHBOURS = 3
PILOT = 2.576  # constant of the pilot bandwidth for a triangular kernel


def _kernel(u: Array) -> Array:
    return np.asarray(np.where(np.abs(u) <= 1, 1 - np.abs(u), 0.0))


def _residual_variance(s: Array, y: Array) -> Array:
    """Variance of the outcome at each unit, from its nearest neighbours on the same side."""
    order = np.argsort(s, kind="stable")
    x, v, n = s[order], y[order], len(s)
    out = np.zeros(n)
    for i in range(n):
        low = high = i
        # Take the closest units; units at the same distance come in together.
        while high - low < NEIGHBOURS:
            left = x[i] - x[low - 1] if low > 0 else np.inf
            right = x[high + 1] - x[i] if high < n - 1 else np.inf
            if not np.isfinite(min(left, right)):
                break
            step = min(left, right)
            while low > 0 and x[i] - x[low - 1] <= step:
                low -= 1
            while high < n - 1 and x[high + 1] - x[i] <= step:
                high += 1
        others = high - low
        if others:
            mean = (v[low:high + 1].sum() - v[i]) / others
            out[i] = others / (others + 1) * (v[i] - mean) ** 2
    result = np.zeros(n)
    result[order] = out
    return result


@dataclass(frozen=True)
class _Side:
    """A polynomial fit at the cut-off on one side."""

    coefficients: Array
    linear: Array  # coefficients = linear @ y
    inside: NDArray[np.bool_]


def _fit(s: Array, y: Array, h: float, degree: int) -> _Side:
    w = _kernel(s / h)
    inside = w > 0
    x = (s[inside, None] / h) ** np.arange(degree + 1)
    xw = x * w[inside, None]
    scale = h ** -np.arange(degree + 1, dtype=float)
    linear = scale[:, None] * (np.linalg.pinv(xw.T @ x) @ xw.T)
    return _Side(np.asarray(linear @ y[inside]), np.asarray(linear), inside)


def _pieces(s: Array, y: Array, noise: Array, *, degree: int, order: int, h_v: float, h_b: float
            ) -> tuple[float, float, float]:
    """Variance, leading bias and its uncertainty for the `order`-th derivative at the cut-off."""
    fit = _fit(s, y, h_v, degree)
    weight = fit.linear[order]
    variance = float((weight**2 * noise[fit.inside]).sum())
    # The bias is the next term of the expansion, times what this fit makes of it.
    passed = float(weight @ s[fit.inside] ** (degree + 1)) / h_v ** (degree + 1 - order)
    higher = _fit(s, y, h_b, degree + 1)
    slope = higher.linear[degree + 1]
    bias = passed * float(higher.coefficients[degree + 1])
    doubt = passed**2 * float((slope**2 * noise[higher.inside]).sum())
    return variance * h_v ** (2 * order + 1), bias, doubt


def _best(left: tuple[float, float, float], right: tuple[float, float, float], *, degree: int, order: int,
          regularised: bool) -> float:
    """Bandwidth that minimises the mean squared error of the difference between the sides."""
    variance = left[0] + right[0]
    sign = (-1) ** (degree + 1 + order)      # both sides are measured outwards from the cut-off
    bias = right[1] - sign * left[1]
    penalty = 3 * (left[2] + right[2]) if regularised else 0.0
    ratio = (2 * order + 1) * variance / (2 * (degree + 1 - order) * (bias**2 + penalty))
    return float(ratio ** (1 / (2 * degree + 3)))


def bandwidth(s: Array, y: Array) -> float:
    """Bandwidth of a local linear fit, the same on both sides, by the three-step plug-in rule."""
    right, left = s >= 0, s < 0
    x_r, x_l, y_r, y_l = s[right], -s[left], y[right], y[left]
    noise_r, noise_l = _residual_variance(x_r, y_r), _residual_variance(x_l, y_l)
    iqr = float(np.subtract(*np.percentile(s, [75, 25])))
    spread = min(float(s.std(ddof=1)), iqr / 1.349) if iqr > 0 else float(s.std(ddof=1))
    widest = float(max(x_r.max(), x_l.max()))
    pilot = min(PILOT * spread * len(s) ** (-1 / 5), widest)

    def step(degree: int, order: int, h_b_left: float, h_b_right: float, regularised: bool) -> float:
        return _best(_pieces(x_l, y_l, noise_l, degree=degree, order=order, h_v=pilot, h_b=h_b_left),
                     _pieces(x_r, y_r, noise_r, degree=degree, order=order, h_v=pilot, h_b=h_b_right),
                     degree=degree, order=order, regularised=regularised)

    # Third derivative on the whole range, then curvature, then the fit itself.
    third = min(step(3, 3, float(x_l.max()) * 1.0001, float(x_r.max()) * 1.0001, False), widest)
    curvature = min(step(2, 2, third, third, True), widest)
    return min(step(1, 0, curvature, curvature, True), widest)


@dataclass(frozen=True)
class Jump:
    """A discontinuity at the cut-off."""

    value: float  # difference of the two local linear fits
    corrected: float  # the same, its bias removed (local quadratic at the same bandwidth)
    se: float  # standard error of the corrected value
    h: float
    n_left: int
    n_right: int

    def effect(self, alpha: float, how: str) -> Effect:
        q = float(norm.ppf(1 - alpha / 2))
        p = float(2 * norm.sf(abs(self.corrected / self.se))) if self.se > 0 else 0.0
        return Effect(self.value, self.se, self.corrected - q * self.se, self.corrected + q * self.se, p, how)


def jump(s: Array, y: Array, h: float, clusters: NDArray[np.int64] | None = None) -> Jump:
    right, left = s >= 0, s < 0
    value = corrected = 0.0
    count = []
    scores: list[tuple[Array, NDArray[np.int64] | None]] = []
    variance = 0.0
    for side, sign in ((right, 1.0), (left, -1.0)):
        x, v = np.abs(s[side]), y[side]
        line, curve = _fit(x, v, h, 1), _fit(x, v, h, 2)
        value += sign * float(line.coefficients[0])
        corrected += sign * float(curve.coefficients[0])
        count.append(int(line.inside.sum()))
        if clusters is None:
            noise = _residual_variance(x, v)[curve.inside]
            variance += float((curve.linear[0] ** 2 * noise).sum())
        else:
            fitted = (x[curve.inside, None] ** np.arange(3)) @ curve.coefficients
            scores.append((sign * curve.linear[0] * (v[curve.inside] - fitted), clusters[side][curve.inside]))
    if clusters is not None:
        groups = np.concatenate([g for _, g in scores if g is not None])
        _, codes = np.unique(groups, return_inverse=True)
        total = np.bincount(codes, weights=np.concatenate([v for v, _ in scores]))
        variance = float((total**2).sum() * len(total) / (len(total) - 1))
    return Jump(value, corrected, float(np.sqrt(variance)), h, count[1], count[0])


def fuzzy(s: Array, y: Array, d: Array, h: float, clusters: NDArray[np.int64] | None = None
          ) -> tuple[Jump, Jump]:
    """Effect of treatment for units whose treatment follows the rule, and the jump in treatment."""
    on_y, on_d = jump(s, y, h, clusters), jump(s, d, h, clusters)
    ratio = on_y.value / on_d.value
    # Linearised: the jump of (outcome - ratio x treatment) carries the bias and the error.
    rest = jump(s, (y - ratio * d) / on_d.value, h, clusters)
    return Jump(ratio, ratio + rest.corrected, rest.se, h, on_y.n_left, on_y.n_right), on_d


def density_test(s: Array, narrow: float = 0.5) -> tuple[float, float]:
    """Is the density of the score continuous at the cut-off? Log difference and its p-value.

    McCrary (2008): counts in narrow bins, a local linear fit of their heights on each side. The
    bandwidth is `narrow` times the one that suits an estimate, as recommended for a test: with the
    full one, continuous but skewed scores were rejected up to 9.5 % of the time instead of 5 %.
    """
    n, spread = len(s), float(s.std(ddof=1))
    width = 2 * spread / np.sqrt(n)
    low, high = np.floor(s.min() / width), np.floor(s.max() / width)
    bins = np.arange(low, high + 1)
    centre = (bins + 0.5) * width
    height = np.bincount((np.floor(s / width) - low).astype(int), minlength=len(bins)) / (n * width)
    found = []
    choices = []
    for side in (centre > 0, centre < 0):
        x, f = np.abs(centre[side]), height[side]
        if len(x) < 6:
            return float("nan"), float("nan")
        poly = np.polynomial.Polynomial.fit(x, f, 4)
        second = poly.deriv(2)(x)
        mse = float(((f - poly(x)) ** 2).sum() / (len(x) - 5))
        choices.append(3.348 * (mse * float(x.max()) / max(float((second**2).sum()), 1e-300)) ** (1 / 5))
    h = narrow * float(np.mean(choices))
    h = max(min(h, float(np.abs(centre).max())), 5 * width)
    for side in (centre > 0, centre < 0):
        found.append(float(_fit(np.abs(centre[side]), height[side], h, 1).coefficients[0]))
    if min(found) <= 0:         # no unit on one side next to the cut-off
        return float("inf") if found[0] > found[1] else float("-inf"), 0.0
    difference = float(np.log(found[0]) - np.log(found[1]))
    se = float(np.sqrt(24 / 5 * (1 / found[0] + 1 / found[1]) / (n * h)))
    return difference, float(2 * norm.sf(abs(difference / se)))


def adjacent_counts_test(s: Array) -> float:
    """For a score with few values: are the two values next to the cut-off equally frequent?"""
    above, below = s[s >= 0].min(), s[s < 0].max()
    a, b = int((s == above).sum()), int((s == below).sum())
    return float(binomtest(a, a + b, 0.5).pvalue)
