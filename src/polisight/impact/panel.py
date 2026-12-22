"""Estimators for units observed over several periods (docs/SPEC_PHASE2.md, 9.4 and 9.5).

- `two_way`: unit and period effects, one entry date; clustered errors.
- `wild_bootstrap`: inference for the same regression when few clusters were assigned.
- `two_stage`: several entry dates. Unit and period effects are fitted on untreated
  observations only, then the effect is read on what they leave (Gardner, 2022).
- `group_time`: several entry dates. Each entry cohort against units not treated, period by
  period, from the last period before entry (Callaway and Sant'Anna, 2021; with a
  never-treated comparison, also the estimator of Sun and Abraham, 2021).

Written on numpy. `tests/test_oracle_impact.py` compares each with an established package,
which is a development-only reference and never a dependency of the product.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.stats import t as student

from polisight.impact.weighting import Effect

Array = NDArray[np.float64]
Codes = NDArray[np.int64]
CORRECTED = "cluster-robust standard errors, corrected for few clusters by cohort"
WEBB = np.array([-np.sqrt(1.5), -1.0, -np.sqrt(0.5), np.sqrt(0.5), 1.0, np.sqrt(1.5)])


def codes_of(values: object) -> Codes:
    return np.asarray(np.unique(np.asarray(values), return_inverse=True)[1], dtype=np.int64)


def _sum_by(values: Array, codes: Codes, size: int) -> Array:
    out = np.zeros((size, *values.shape[1:]))
    np.add.at(out, codes, values)
    return out


def _demean(values: Array, unit: Codes) -> Array:
    size = int(unit.max()) + 1
    count = np.bincount(unit, minlength=size).astype(float)
    means = _sum_by(values, unit, size) / count.reshape(-1, *([1] * (values.ndim - 1)))
    return np.asarray(values - means[unit])


@dataclass(frozen=True)
class Fit:
    """Coefficients of the treatment columns, their clustered covariance, and what the
    bootstrap needs."""

    beta: Array
    cov: Array
    clusters: int
    y: Array  # outcome, unit means removed
    d: Array  # treatment columns, unit means removed
    p: Array  # period indicators, unit means removed
    cluster: Codes

    def effect(self, contrast: Array, alpha: float) -> Effect:
        value, se = float(contrast @ self.beta), float(np.sqrt(contrast @ self.cov @ contrast))
        return student_effect(value, se, self.clusters - 1, alpha, "cluster-robust standard errors")


def student_effect(value: float, se: float, df: float, alpha: float, how: str) -> Effect:
    q = float(student.ppf(1 - alpha / 2, df))
    p = float(2 * student.sf(abs(value / se), df)) if se > 0 else 0.0
    return Effect(value, se, value - q * se, value + q * se, p, how)


def two_way(y: Array, d: Array, unit: Codes, period: Codes, cluster: Codes) -> Fit:
    """Least squares of `y` on the columns of `d` with unit and period effects."""
    periods = np.unique(period)[1:]
    dummies = (period[:, None] == periods[None, :]).astype(float)
    y_in, d_in, p_in = _demean(y, unit), _demean(d, unit), _demean(dummies, unit)
    x = np.column_stack([d_in, p_in])
    bread = np.linalg.pinv(x.T @ x)
    coefficients = bread @ (x.T @ y_in)
    residual = y_in - x @ coefficients
    groups = int(cluster.max()) + 1
    scores = _sum_by(x * residual[:, None], cluster, groups)
    n, k = len(y), x.shape[1] + 1
    factor = groups / (groups - 1) * (n - 1) / (n - k)
    m = d.shape[1]
    cov = (bread @ (scores.T @ scores) @ bread * factor)[:m, :m]
    return Fit(coefficients[:m], cov, groups, y_in, d_in, p_in, cluster)


def pre_trend_test(distance: Array, found: Scored) -> float:
    """P-value that the periods before entry show no difference in trends.

    `distance` is the number of periods between each estimate and the reference period. Two
    questions are asked, and the smaller p-value is doubled: is there a steady trend, and does
    any single period depart? The usual joint Wald test is not used: with 16 to 30 clusters and
    parallel trends it rejected 24 to 54 % of simulated studies instead of 5 %.
    """
    if not len(distance):
        return float("nan")
    se = np.sqrt(np.diag(found.cov))
    each = 2 * student.sf(np.abs(found.value) / np.where(se > 0, se, np.inf), found.df) * len(distance)
    line = distance / float(distance @ distance)
    steady = student_effect(float(line @ found.value), float(np.sqrt(line @ found.cov @ line)), found.df,
                            0.05, "").p_value
    return float(min(1.0, 2 * min(steady, float(each.min()))))


def pre_trend_redrawn(table: Array, treated: Array, cluster: Codes, reference: int, *, seed: int,
                      draws: int = 4999) -> float:
    """The same two questions when few clusters are treated: the treated ones are drawn again.

    `table` holds the periods before entry without missing values, `reference` the column of the
    reference period, `treated` is 1 or 0. With 3 treated places among 40, the clustered errors of
    `pre_trend_test` rejected 29 % of simulated studies with parallel trends instead of 5 %.
    """
    others = np.delete(np.arange(table.shape[1]), reference)
    if not len(others):
        return float("nan")
    size = int(cluster.max()) + 1
    change = _sum_by(table[:, others] - table[:, [reference]], cluster, size)
    count = np.bincount(cluster, minlength=size).astype(float)
    own = np.zeros(size)
    own[cluster] = treated
    m = int(own.sum())
    drawn = np.zeros((draws + 1, size))
    drawn[0] = own
    order = np.argsort(np.random.default_rng(seed).random((draws, size)), axis=1)[:, :m]
    np.put_along_axis(drawn[1:], order, 1.0, axis=1)
    inside, total = drawn @ change, drawn @ count
    gaps = inside / total[:, None] - (change.sum(axis=0) - inside) / (count.sum() - total)[:, None]
    line = (others - reference) / float(((others - reference) ** 2).sum())
    asked = np.abs(np.column_stack([gaps, gaps @ line]))
    asked /= np.maximum(np.sqrt((asked[1:] ** 2).mean(axis=0)), 1e-12)
    # Each question weighs the same: the steady trend is not drowned by the single periods.
    single, steady = asked[:, :-1].max(axis=1), asked[:, -1]
    ranks = [((v[1:] >= v[0] - 1e-12).sum() + 1) / (draws + 1) for v in (single, steady)]
    return float(min(1.0, 2 * min(ranks)))


def wild_bootstrap(fit: Fit, *, seed: int, alpha: float = 0.05, draws: int = 9999) -> Effect:
    """Wild cluster bootstrap of the first coefficient, with the null imposed.

    The interval holds the values that the bootstrap test does not reject. Units are nested
    in clusters, so only the period effects have to be fitted again in each draw.
    """
    others = np.column_stack([fit.d[:, 1:], fit.p])
    inverse = np.linalg.pinv(others.T @ others)
    d = fit.d[:, 0] - others @ (inverse @ (others.T @ fit.d[:, 0]))
    y = fit.y - others @ (inverse @ (others.T @ fit.y))
    g, size = fit.cluster, fit.clusters
    spread = float(d @ d)
    d_by, y_by = _sum_by(d * d, g, size), _sum_by(d * y, g, size)
    cross = _sum_by(d[:, None] * others, g, size) @ inverse
    on_y, on_d = _sum_by(others * y[:, None], g, size), _sum_by(others * d[:, None], g, size)
    rng = np.random.default_rng(seed)
    weights = rng.choice(WEBB, (draws, size)) if size < 12 else rng.choice([-1.0, 1.0], (draws, size))
    observed = float(d @ y) / spread

    def statistic(shift: Array | float, scores: Array) -> Array:
        total = np.sqrt((scores**2).sum(axis=-1))
        return np.asarray(np.abs(shift) * spread / np.where(total > 0, total, np.inf))

    def p_value(null: float) -> float:
        own = y_by - null * d_by                     # scores of the restricted residuals
        moved = weights * own
        shift = moved.sum(axis=1) / spread
        fitted = weights @ (on_y - null * on_d) @ cross.T
        drawn = statistic(shift, moved - fitted - shift[:, None] * d_by)
        actual = statistic(observed - null, y_by - observed * d_by)
        return float((drawn >= actual - 1e-12).mean())

    residual = y_by - observed * d_by
    scale = float(np.sqrt((residual**2).sum()) / spread) or 1.0

    def bound(direction: int) -> float:
        inside, step = observed, 2 * scale
        outside = observed + direction * step
        for _ in range(40):
            if p_value(outside) <= alpha:
                break
            step *= 1.5
            outside = observed + direction * step
        else:
            return direction * float("inf")
        for _ in range(30):
            middle = (inside + outside) / 2
            inside, outside = (middle, outside) if p_value(middle) > alpha else (inside, middle)
        return (inside + outside) / 2

    return Effect(observed, None, bound(-1), bound(1), p_value(0.0),
                  f"wild cluster bootstrap, {draws} draws, {size} clusters")


@dataclass(frozen=True)
class Scored:
    """An estimate with the contribution of each cluster to its error."""

    value: Array
    scores: Array  # clusters x estimates; the error is their sum
    df: float  # degrees of freedom of the clusters

    @property
    def cov(self) -> Array:
        return np.asarray(self.scores.T @ self.scores)

    def effect(self, contrast: Array, alpha: float) -> Effect:
        value, se = float(contrast @ self.value), float(np.sqrt(contrast @ self.cov @ contrast))
        return student_effect(value, se, self.df, alpha, CORRECTED)


def _corrected(scores: Array, entry: Array, cluster: Codes) -> tuple[Array, float]:
    """Scores enlarged for the clusters that estimated their own mean.

    A cluster that entered with m - 1 others pulls its cohort's mean towards itself: its score
    is multiplied by sqrt(m / (m - 1)). Without this the intervals are too short when a cohort
    holds few clusters (coverage 0.89 to 0.94 instead of 0.94 to 0.96 in simulations). When units
    of one cluster entered at different dates, the usual overall factor is used.
    """
    groups = len(scores)
    first = np.full(groups, np.nan)
    first[cluster] = np.where(np.isinf(entry), -1.0, entry)
    if not np.array_equal(first[cluster], np.where(np.isinf(entry), -1.0, entry)):
        return scores * np.sqrt(groups / (groups - 1)), groups - 1
    _, cohort, size = np.unique(first, return_inverse=True, return_counts=True)
    m = size[cohort].astype(float)
    factor = np.sqrt(np.where(m > 1, m / np.maximum(m - 1, 1), 1.0))
    return scores * factor[:, None], max(groups - len(size), 1)


def two_stage(y: Array, treated: Array, unit: Codes, period: Codes, cluster: Codes, entry: Array
              ) -> Scored:
    """Average effect over the treated observations. Every unit and every period must have at
    least one untreated observation. `entry` holds the entry period of each observation's unit."""
    units, periods = int(unit.max()) + 1, int(period.max()) + 1
    free = treated == 0
    present = np.zeros((units, periods))
    np.add.at(present, (unit[free], period[free]), 1.0)
    per_unit, per_period = present.sum(axis=1), present.sum(axis=0)
    if (per_unit == 0).any() or (per_period == 0).any():
        raise ValueError("a unit or a period has no untreated observation")
    # Normal equations of unit and period effects, units eliminated.
    reduced = np.linalg.pinv(np.diag(per_period) - present.T @ (present / per_unit[:, None]))

    def solve(by_unit: Array, by_period: Array) -> tuple[Array, Array]:
        effect_period = reduced @ (by_period - present.T @ (by_unit / per_unit))
        return (by_unit - present @ effect_period) / per_unit, effect_period

    a, b = solve(_sum_by(y[free], unit[free], units), _sum_by(y[free], period[free], periods))
    rest = y - a[unit] - b[period]
    total = float(treated.sum())
    value = float((treated * rest).sum() / total)
    # The first stage is estimated: its error enters through the untreated residuals.
    v, w = solve(_sum_by(treated, unit, units), _sum_by(treated, period, periods))
    own = treated * (rest - value) - free * (v[unit] + w[period]) * rest
    scores = _sum_by(own[:, None], cluster, int(cluster.max()) + 1) / total
    return Scored(np.array([value]), *_corrected(scores, entry, cluster))


@dataclass(frozen=True)
class GroupTime:
    relative: list[int]  # periods since entry, the reference period left out
    by_period: Scored  # one estimate per entry of `relative`
    treated: dict[int, int]  # treated units behind each
    overall: Scored  # average over treated observations after entry
    comparison: str  # `never` or `not_yet`


def group_time(table: Array, entry: Array, cluster: Codes, *, reference: int = 1, min_units: int = 5,
               horizon: int | None = None, never_only: bool = True) -> GroupTime:
    """`table` is units x periods, missing as nan; `entry` the index of the first treated period,
    infinite when never treated. The reference is `reference` periods before entry."""
    units, periods = table.shape
    never = np.isinf(entry)
    size = int(cluster.max()) + 1
    cells: list[tuple[int, int, float, Array]] = []  # (relative period, treated units, estimate, scores)
    for g in sorted({int(e) for e in entry[~never]}):
        base = g - reference
        if base < 0:
            continue
        for t in range(periods):
            k = t - g
            if t == base or (horizon is not None and k > horizon):
                continue
            change = table[:, t] - table[:, base]
            known = ~np.isnan(change)
            mine = known & (entry == g)
            others = known & (never if never_only else entry > max(t, base + reference - 1))
            if others.sum() < min_units or mine.sum() < 1:
                continue
            n1, n0 = int(mine.sum()), int(others.sum())
            m1, m0 = float(change[mine].mean()), float(change[others].mean())
            own = np.zeros(units)
            own[mine] = (change[mine] - m1) / n1
            own[others] = -(change[others] - m0) / n0
            cells.append((k, n1, m1 - m0, _sum_by(own, cluster, size)))

    def average(chosen: list[tuple[int, int, float, Array]]) -> tuple[float, Array]:
        weight = np.array([c[1] for c in chosen], dtype=float)
        weight /= weight.sum()
        return float(weight @ [c[2] for c in chosen]), np.asarray(weight @ np.array([c[3] for c in chosen]))

    relative = [k for k in sorted({c[0] for c in cells})
                if sum(c[1] for c in cells if c[0] == k) >= min_units]
    pieces = [average([c for c in cells if c[0] == k]) for k in relative]
    after = [c for c in cells if c[0] >= 0]
    if not after:
        raise ValueError("no period after entry has an untreated comparison")
    value, scores = average(after)
    by_period = Scored(np.array([p[0] for p in pieces]),
                       *_corrected(np.column_stack([p[1] for p in pieces]), entry, cluster))
    return GroupTime(relative, by_period, {k: sum(c[1] for c in cells if c[0] == k) for k in relative},
                     Scored(np.array([value]), *_corrected(scores[:, None], entry, cluster)),
                     "never" if never_only else "not_yet")
