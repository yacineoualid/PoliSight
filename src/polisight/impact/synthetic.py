"""Synthetic control: weights, gaps and placebo inference (docs/SPEC_PHASE2.md, section 9.7).

The comparison of a treated place is a weighted average of untreated places, with weights
that are not negative and sum to one, chosen on the periods before the start (Abadie, Diamond
and Hainmueller, 2010). Inference repeats the procedure on every untreated place.

Written on numpy and scipy. `tests/test_oracle_impact.py` compares the weights with pysyncon,
a development-only reference.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import minimize, nnls

from polisight.impact.weighting import Effect

Array = NDArray[np.float64]
Index = NDArray[np.int64]


def simplex_weights(donors: Array, target: Array) -> Array:
    """Weights of the columns of `donors`, not negative and summing to one, closest to `target`.

    With weights that sum to one, the error is (donors - target) w. The extra row only fixes the
    scale of the solution, which is then divided by its sum: the result is exact.
    """
    error = donors - target[:, None]
    scale = float(np.sqrt((error**2).mean())) or 1.0
    system = np.vstack([error, np.full(donors.shape[1], scale)])
    found = nnls(system, np.r_[np.zeros(len(target)), scale])[0]
    return np.asarray(found / found.sum())


@dataclass(frozen=True)
class Match:
    """What the weights of a place are chosen on: rows for every place, and their importance."""

    rows: Array  # what is matched x places, each row divided by its spread
    importance: Array
    tie: float  # importance of the earlier outcome when several weights match equally well

    def weights(self, outcome: Array, place: int, pool: Index) -> Array:
        scale = np.sqrt(self.importance)[:, None]
        system = np.vstack([self.rows * scale, self.tie * outcome])
        return simplex_weights(system[:, pool], system[:, place])


def best_match(rows: Array, outcome: Array, place: int, pool: Index) -> Match:
    """Importance of each characteristic such that the outcome before the start (`outcome`, periods
    x places) is matched best.

    Few characteristics are often matched equally well by many weights. The earlier outcome then
    decides between them: it enters with an importance too small to change the match itself."""
    used = np.r_[place, pool]
    spread = rows[:, used].std(axis=1)
    x = rows[spread > 0] / spread[spread > 0, None]
    tie = 1e-3 / (float(outcome[:, used].std()) or 1.0)

    def match(logs: Array) -> Match:
        return Match(x, np.exp(np.clip(np.r_[0.0, logs], -12, 12)), tie)

    def loss(logs: Array) -> float:
        found = match(logs).weights(outcome, place, pool)
        return float(((outcome[:, place] - outcome[:, pool] @ found) ** 2).mean())

    if len(x) == 0:
        return Match(x, np.zeros(0), tie)
    if len(x) == 1:
        return match(np.zeros(0))
    # Two starting points: equal importance, and what a regression of the outcome suggests.
    design = np.column_stack([np.ones(len(pool)), x[:, pool].T])
    slopes = np.linalg.lstsq(design, outcome[:, pool].T, rcond=None)[0][1:]
    size = np.log((slopes**2).sum(axis=1) + 1e-8)
    options = {"maxiter": 150 * len(x), "xatol": 1e-3, "fatol": 1e-9}
    found = [
        minimize(loss, start, method="Nelder-Mead", options=options)
        for start in (np.zeros(len(x) - 1), size[1:] - size[0])
    ]
    return match(np.asarray(min(found, key=lambda r: float(r.fun)).x))


@dataclass(frozen=True)
class Predictors:
    """What the weights match: every earlier outcome when `covariates` is empty."""

    covariates: Array | None = None  # characteristics x places
    columns: tuple[int, ...] = ()  # earlier outcomes used next to the characteristics


@dataclass(frozen=True)
class Gaps:
    """Observed less synthetic, for the treated places and for each untreated one in turn."""

    observed: Array  # places x periods
    table: Array  # gaps, same layout
    weights: Array  # treated places x donors
    treated: Index
    donors: Index
    before: Index  # columns the weights are chosen on
    after: Index
    matches: dict[int, Match]  # by place; empty when every earlier outcome is matched

    def average(self) -> Array:
        """Mean gap of the treated places, by period."""
        return np.asarray(self.table[self.treated].mean(axis=0))

    @property
    def value(self) -> float:
        return float(self.average()[self.after].mean())

    def rmse(self) -> float:
        return float(np.sqrt((self.average()[self.before] ** 2).mean()))

    def choose(self, place: int, pool: Index) -> Array:
        """Weights of a place on any pool, with the importance found for that place."""
        if place in self.matches:
            return self.matches[place].weights(self.observed[:, self.before].T, place, pool)
        return simplex_weights(self.observed[np.ix_(pool, self.before)].T, self.observed[place, self.before])


def synthetic_gaps(
    table: Array,
    treated: Index,
    donors: Index,
    before: Index,
    after: Index,
    predictors: Predictors | None = None,
    *,
    placebos: bool = True,
) -> Gaps:
    """`table` is places x periods without missing values on the columns used."""
    predictors = predictors or Predictors()
    pools = {int(place): donors for place in treated}
    if placebos:
        pools |= {int(place): donors[donors != place] for place in donors}
    matches = {}
    if predictors.covariates is not None:
        columns = [c for c in predictors.columns if c in before]
        rows = np.vstack([predictors.covariates, table[:, columns].T])
        matches = {p: best_match(rows, table[:, before].T, p, pool) for p, pool in pools.items()}
    # Without a treated place, only the gaps matter.
    gaps = Gaps(
        table,
        np.full(table.shape, np.nan),
        np.zeros((len(treated), len(donors))),
        treated,
        donors,
        before,
        after,
        matches,
    )
    for i, (place, pool) in enumerate(pools.items()):
        weights = gaps.choose(place, pool)
        gaps.table[place] = table[place] - weights @ table[pool]
        if i < len(treated):
            gaps.weights[i] = weights
    return gaps


@dataclass(frozen=True)
class Placebo:
    effect: Effect
    placebos: int  # places, or sets of places, compared with the treated ones
    ratio_p_value: float  # same test on the ratio of root mean squared errors after and before
    # The test without the places fitted worst: (limit, p-value, comparisons left).
    limited: list[tuple[float, float, int]]


def _drawn_sets(gaps: Gaps, sets: Index) -> tuple[Array, Array]:
    """Mean gap of each set by period, and how much of a treatment effect it holds.

    Each set is handled exactly as the treated places are: none of its places is a comparison for
    another. A set reused from the gaps of single places would break that rule, and rejected 6.5 to
    7 % of simulated studies without effect instead of 5 %.
    """
    everyone = np.r_[gaps.treated, gaps.donors]
    is_treated = np.isin(np.arange(len(gaps.observed)), gaps.treated)
    mean, share = np.empty((len(sets), gaps.observed.shape[1])), np.empty(len(sets))
    for i, members in enumerate(sets):
        pool = everyone[~np.isin(everyone, members)]
        weights = np.zeros(len(pool))
        for place in members:
            weights += gaps.choose(int(place), pool) / len(members)
        mean[i] = gaps.observed[members].mean(axis=0) - weights @ gaps.observed[pool]
        share[i] = is_treated[members].mean() - weights @ is_treated[pool]
    return mean, share


def placebo_test(
    gaps: Gaps, *, seed: int, alpha: float = 0.05, draws: int = 1999, limits: tuple[float, ...] = ()
) -> Placebo:
    """Is the average gap after the start unusual among places?

    One treated place is compared with each untreated one, each gap being divided by the error of
    that place before the start. Several are compared with sets of the same size drawn among all
    places; their average gap is not divided, because a set may hold treated places, and the
    interval then stayed open in up to 42 % of simulated studies. The interval holds the constant
    effects that the test does not reject; it is open when too few placebos exist to reject
    anything. Each of `limits` repeats the test without the untreated places whose error before the
    start is more than that many times the one of the treated places.
    """
    m, everyone = len(gaps.treated), np.r_[gaps.treated, gaps.donors]
    if m == 1:
        sets, mean, share = gaps.donors[:, None], gaps.table[gaps.donors], np.zeros(len(gaps.donors))
    else:
        order = np.argsort(np.random.default_rng(seed).random((draws, len(everyone))), axis=1)[:, :m]
        sets = everyone[order]
        mean, share = _drawn_sets(gaps, sets)
    own = gaps.average()
    tiny = 1e-9 * (float(np.abs(gaps.observed[everyone]).max()) or 1.0)
    level, observed = mean[:, gaps.after].mean(axis=1), float(own[gaps.after].mean())

    def error(gap: Array, columns: Index) -> Array:
        return np.asarray(np.maximum(np.sqrt((gap[..., columns] ** 2).mean(axis=-1)), tiny))

    scale, own_scale = np.ones(len(sets)), 1.0
    if m == 1:
        scale, own_scale = error(mean, gaps.before), float(error(own, gaps.before))

    def extreme(effect: float) -> Array:
        return np.asarray(
            np.abs(level - effect * share) / scale >= abs(observed - effect) / own_scale - 1e-12
        )

    def p_value(effect: float) -> float:
        return float((extreme(effect).sum() + 1) / (len(sets) + 1))

    def bound(direction: int) -> float:
        inside, step = observed, float(level.std()) or 1.0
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

    ratio = error(mean, gaps.after) / error(mean, gaps.before)
    more = ratio >= float(error(own, gaps.after) / error(own, gaps.before)) - 1e-12
    squared = np.zeros(len(gaps.observed))
    squared[everyone] = (gaps.table[np.ix_(everyone, gaps.before)] ** 2).mean(axis=1)
    allowed = float(squared[gaps.treated].mean())
    limited = []
    for limit in limits:
        close = (squared <= limit * allowed) | np.isin(np.arange(len(squared)), gaps.treated)
        kept = close[sets].all(axis=1)
        limited.append((limit, float((extreme(0.0)[kept].sum() + 1) / (kept.sum() + 1)), int(kept.sum())))
    how = (
        f"placebo test over {len(sets)} untreated places"
        if m == 1
        else f"placebo test, {len(sets)} draws of {m} places among {len(everyone)}"
    )
    effect = Effect(observed, None, bound(-1), bound(1), p_value(0.0), how)
    return Placebo(effect, len(sets), float((more.sum() + 1) / (len(sets) + 1)), limited)


def fit_index(gaps: Gaps, table: Array) -> float:
    """1 less the squared error before the start, relative to the variance of the treated outcome."""
    outcome = table[gaps.treated][:, gaps.before].mean(axis=0)
    variance = float(outcome.var())
    return 1 - gaps.rmse() ** 2 / variance if variance > 0 else float("-inf")
