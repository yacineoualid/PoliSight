"""Interrupted time series: segmented regression with autocorrelated errors
(docs/SPEC_PHASE2.md, sections 9.8 and 22).

Level, trend, change in level and change in trend, with seasonal terms. The strength of the
autocorrelation is not known, and a short series says little about it. Every strength on a grid
(second-order autoregression) is fitted, and the results are averaged with the weight that the
residual likelihood gives to each. The usual Newey-West errors announced false effects in 14 to
37 % of simulated short series with autocorrelation 0.4 to 0.7, instead of 5 %.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import brentq
from scipy.stats import t as student

from polisight.impact.weighting import Effect

Array = NDArray[np.float64]
Index = NDArray[np.int64]
AVERAGED = "autoregressive errors, averaged over the strength of the autocorrelation"
FIRST, SECOND = (
    v.ravel() for v in np.meshgrid(np.linspace(-0.5, 0.98, 34), np.linspace(-0.6, 0.8, 15), indexing="ij")
)
FOURIER_PAIRS = 2


def season_terms(ordinal: Index, frequency: str) -> Array:
    """Indicators by quarter or month; for weeks and days, waves of a year, and days of the week."""
    if frequency in ("quarter", "month"):
        cycle = 4 if frequency == "quarter" else 12
        return (ordinal[:, None] % cycle == np.arange(1, cycle)[None, :]).astype(float)
    if frequency in ("week", "day"):
        angle = 2 * np.pi * ordinal / (365.25 / (7 if frequency == "week" else 1))
        waves = [f(k * angle) for k in range(1, FOURIER_PAIRS + 1) for f in (np.sin, np.cos)]
        days = [(ordinal % 7 == d).astype(float) for d in range(1, 7)] if frequency == "day" else []
        return np.column_stack([*waves, *days])
    return np.zeros((len(ordinal), 0))


@dataclass(frozen=True)
class Design:
    """Columns: constant, trend, change in level, change in trend, then seasons and regressors."""

    x: Array
    ordinal: Index
    after: NDArray[np.bool_]
    unit: float  # periods in one unit of the trend columns

    @classmethod
    def build(cls, ordinal: Index, start: int, extra: Array) -> Design:
        since = (ordinal - start).astype(float)
        after, unit = since >= 0, float(np.ptp(ordinal)) or 1.0
        columns = [np.ones(len(since)), since / unit, after, after * since / unit, extra]
        return cls(np.asarray(np.column_stack(columns), dtype=np.float64), ordinal, after, unit)

    def average_effect(self) -> Array:
        """Contrast: mean over the periods after the start of observed less projected."""
        c = np.zeros(self.x.shape[1])
        c[2], c[3] = 1.0, self.x[self.after, 3].mean()
        return c

    def slope_change(self) -> Array:
        c = np.zeros(self.x.shape[1])
        c[3] = 1 / self.unit
        return c

    def level_change(self) -> Array:
        c = np.zeros(self.x.shape[1])
        c[2] = 1.0
        return c


def _whiten(columns: Array, ordinal: Index, chosen: slice) -> tuple[Array, Array]:
    """`columns` freed from each chosen autocorrelation of the grid (grid x rows x columns), and the log
    determinant of each correlation matrix. A gap in the series starts a new, independent stretch."""
    first, second = FIRST[chosen], SECOND[chosen]
    r1, r2 = first[:, None], second[:, None]
    innovation = (1 - r1**2) * (1 - r2**2)
    out = np.empty((len(first), *columns.shape))
    logs = np.zeros(len(first))
    for stretch in np.split(np.arange(len(ordinal)), np.flatnonzero(np.diff(ordinal) > 1) + 1):
        z = columns[stretch]
        out[:, stretch[0]] = z[0]
        if len(z) > 1:
            out[:, stretch[1]] = (z[1] - r1 * z[0]) / np.sqrt(1 - r1**2)
            logs += np.log(1 - first**2)
        if len(z) > 2:
            left = z[2:] - (r1 * (1 - r2))[:, None] * z[1:-1] - r2[:, None] * z[:-2]
            out[:, stretch[2:]] = left / np.sqrt(innovation)[:, None]
            logs += (len(z) - 2) * np.log(innovation[:, 0])
    return out, logs


def _products(columns: Array, ordinal: Index) -> tuple[Array, Array]:
    """Cross-products of the freed columns for the whole grid, a part at a time to spare memory."""
    size = max(1, 4_000_000 // columns.size)
    grams, logs = [], []
    for start in range(0, len(FIRST), size):
        white, part = _whiten(columns, ordinal, slice(start, start + size))
        grams.append(np.einsum("gni,gnj->gij", white, white))
        logs.append(part)
    return np.concatenate(grams), np.concatenate(logs)


@dataclass(frozen=True)
class SeriesFit:
    weight: Array  # of each autocorrelation of the grid
    beta: Array  # grid x coefficients
    cov: Array  # grid x coefficients x coefficients
    variance: Array  # of the errors, for each autocorrelation of the grid
    df: int
    white: Array  # residuals freed from the most likely autocorrelation
    basis: Array  # orthonormal columns of the model, freed in the same way

    def effect(self, contrast: Array, alpha: float) -> Effect:
        centre = self.beta @ contrast
        spread = np.sqrt(np.einsum("i,gij,j->g", contrast, self.cov, contrast))
        value = float(self.weight @ centre)
        inflate = self.df / (self.df - 2) if self.df > 2 else 1.0
        se = float(np.sqrt(self.weight @ (spread**2 * inflate + (centre - value) ** 2)))

        def below(at: float) -> float:
            return float(self.weight @ student.cdf((at - centre) / spread, self.df))

        far = 60 * (float(spread.max()) + float(np.ptp(centre)))
        low, high = (
            float(brentq(lambda v, q=q: below(v) - q, value - far, value + far))
            for q in (alpha / 2, 1 - alpha / 2)
        )
        tail = below(0.0)
        return Effect(value, se, low, high, min(1.0, 2 * min(tail, 1 - tail)), AVERAGED)

    def left_over(self, lags: int, *, seed: int, draws: int = 999) -> float:
        """Is there dependence that the model did not capture? P-value of the Ljung-Box statistic.

        The usual table ignores that residuals of a fitted model are related to each other: it raised
        a false alarm in 12 to 27 % of simulated series. The statistic is compared instead with the
        one of independent errors that went through the same model."""
        n = len(self.white)
        lags = min(lags, n // 4)

        def statistic(e: Array) -> Array:
            r = np.array([(e[k:] * e[:-k]).sum(axis=0) for k in range(1, lags + 1)]) / (e**2).sum(axis=0)
            return np.asarray((r**2 / (n - np.arange(1, lags + 1))[:, None]).sum(axis=0))

        noise = np.random.default_rng(seed).normal(size=(n, draws))
        drawn = statistic(noise - self.basis @ (self.basis.T @ noise))
        return float(((drawn >= statistic(self.white[:, None])[0]).sum() + 1) / (draws + 1))


def fit_series(y: Array, x: Array, ordinal: Index) -> SeriesFit:
    n, k = x.shape
    columns = np.column_stack([x, y])
    gram, logs = _products(columns, ordinal)
    xx, xy, yy = gram[:, :k, :k], gram[:, :k, k], gram[:, k, k]
    bread = np.linalg.inv(xx)
    beta = np.einsum("gij,gj->gi", bread, xy)
    rss = np.maximum(yy - np.einsum("gi,gi->g", xy, beta), 1e-12 * np.maximum(yy, 1e-300))
    likelihood = -0.5 * ((n - k) * np.log(rss) + np.linalg.slogdet(xx)[1] + logs)
    weight = np.exp(likelihood - likelihood.max())
    best = int(likelihood.argmax())
    white = _whiten(columns, ordinal, slice(best, best + 1))[0][0]
    residual = white[:, k] - white[:, :k] @ beta[best]
    variance = rss / (n - k)
    return SeriesFit(
        weight / weight.sum(),
        beta,
        bread * variance[:, None, None],
        variance,
        n - k,
        residual,
        np.asarray(np.linalg.qr(white[:, :k])[0]),
    )


def expected_error(y: Array, before: Array, ordinal: Index, design: Design) -> float:
    """Standard error the whole design would have, from the errors of the earlier window only.
    `before` holds the columns of the earlier model."""
    earlier = fit_series(y, before, ordinal)
    bread = np.linalg.inv(_products(design.x, design.ordinal)[0])
    c = design.average_effect()
    return float(np.sqrt(earlier.weight @ (earlier.variance * np.einsum("i,gij,j->g", c, bread, c))))
