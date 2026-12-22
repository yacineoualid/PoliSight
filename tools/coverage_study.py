"""Do the intervals of the impact estimators hold what they promise?

Simulates many datasets with a planted effect, and with none, and reports for each
estimator the mean error, the share of 95 % intervals that hold the truth, and the share
of false positives at 5 %. Synthetic data only.

    python tools/coverage_study.py --reps 2000

`pytest -m coverage` runs the same simulations with 200 repetitions.
"""

from __future__ import annotations

import argparse
import os
from concurrent.futures import ProcessPoolExecutor
from typing import Any

os.environ.setdefault("OMP_NUM_THREADS", "1")

import numpy as np
import pandas as pd

from polisight.impact import cells
from polisight.impact.experiment import _fit
from polisight.impact.local_linear import bandwidth, fuzzy, jump
from polisight.impact.panel import group_time, two_stage, two_way, wild_bootstrap
from polisight.impact.randomisation import randomisation_test
from polisight.impact.segmented import Design, fit_series, season_terms
from polisight.impact.synthetic import placebo_test, synthetic_gaps
from polisight.impact.weighting import Effect, effects_on_participants

EFFECT = 0.5
SCENARIOS = ("experiment", "clustered experiment", "few clusters", "selection", "clustered selection",
             "one entry date", "one entry date, few clusters", "staggered entry", "discontinuity",
             "discontinuity, partial take-up", "discontinuity, few values", "one treated place",
             "several treated places", "few treated places", "short series", "monthly series")


def experiment(rng: np.random.Generator, effect: float) -> dict[str, Effect]:
    n = 200
    z, strata = rng.normal(size=(n, 2)), np.repeat([0.0, 1.0], n // 2)
    t = np.zeros(n)
    for s in (0, 1):
        t[rng.permutation(np.flatnonzero(strata == s))[: n // 4]] = 1
    y = z @ [0.8, -0.4] + 0.5 * strata + effect * t + rng.normal(size=n) * (1 + 0.5 * t)
    x = np.column_stack([np.ones(n), z])
    return {"experiment (HC2)": _fit(y, t, x, strata, None, 0.05)}


def clustered(rng: np.random.Generator, effect: float, groups: int) -> tuple[Any, ...]:
    g = np.repeat(np.arange(groups), 15)
    drawn = np.zeros(groups)
    drawn[rng.permutation(groups)[: groups // 2]] = 1
    t, n = drawn[g], len(g)
    y = effect * t + rng.normal(size=groups)[g] * 0.5 + rng.normal(size=n)
    return y, t, g.astype(float), n


def clustered_experiment(rng: np.random.Generator, effect: float) -> dict[str, Effect]:
    y, t, g, n = clustered(rng, effect, 40)
    return {"experiment (40 clusters)": _fit(y, t, np.ones((n, 1)), np.zeros(n), g, 0.05)}


def few_clusters(rng: np.random.Generator, effect: float) -> dict[str, Effect]:
    y, t, g, n = clustered(rng, effect, 12)
    return {"randomisation test (12 clusters)": randomisation_test(
        y, t, np.ones((n, 1)), g, np.zeros(n), seed=int(rng.integers(1 << 30)), draws=499)}


def selection(rng: np.random.Generator, effect: float) -> dict[str, Effect]:
    n = 500
    z, c = rng.normal(size=n), rng.integers(0, 3, n)
    t = (rng.random(n) < 1 / (1 + np.exp(-(-0.4 + 0.7 * z + 0.4 * (c == 2))))).astype(float)
    y = z + 0.6 * (c == 2) + effect * t + rng.normal(size=n)
    x = np.column_stack([np.ones(n), z, c == 1, c == 2]).astype(float)
    out = {f"selection ({k.replace('_', ' ')})": e for k, e in effects_on_participants(y, t, x).items()}
    # Exact matching on the categories, where they are the only source of selection.
    t2 = (rng.random(n) < 0.3 + 0.15 * c).astype(float)
    y2 = pd.Series(0.6 * c + effect * t2 + rng.normal(size=n))
    frame = pd.DataFrame({"c": c})
    ct, cc = cells.cells(frame[t2 == 1], frame[t2 == 0], ["c"], {})
    m = cells.matched("m", y2[t2 == 1], y2[t2 == 0], ct, cc, cells.supported_cells(ct, cc, 5))
    assert m.value is not None and m.se is not None
    out["selection (exact cells)"] = Effect.normal(m.value, m.se, 0.05, "")
    return out


def clustered_selection(rng: np.random.Generator, effect: float) -> dict[str, Effect]:
    groups = 60
    g = np.repeat(np.arange(groups), 10)
    n, z = len(g), rng.normal(size=groups)[g]
    t = (rng.random(groups) < 1 / (1 + np.exp(-0.6 * z[::10]))).astype(float)[g]
    y = z + effect * t + rng.normal(size=groups)[g] * 0.6 + rng.normal(size=n)
    found = effects_on_participants(y, t, np.column_stack([np.ones(n), z]), clusters=g.astype(float))
    return {"selection, 60 clusters (doubly robust)": found["doubly_robust"]}


def panel(rng: np.random.Generator, effect: float, starts: list[float], per: int) -> tuple[Any, ...]:
    """Units x periods. Clusters of eight units, each with a disturbance that lasts from one period
    to the next, enter together."""
    entry_of = np.repeat(starts, per)
    cluster = np.repeat(np.arange(len(entry_of)), 8)
    entry, periods = entry_of[cluster], 8
    shock = rng.normal(size=(len(entry_of), periods)) * 0.4
    for t in range(1, periods):
        shock[:, t] += 0.5 * shock[:, t - 1]
    after = np.arange(periods)[None, :] >= entry[:, None]
    y = (rng.normal(size=len(entry))[:, None] + rng.normal(size=periods)[None, :] + shock[cluster]
         + rng.normal(size=after.shape) + effect * after)
    return y, entry, cluster, after.astype(float)


def _long(y: Any, entry: Any, cluster: Any, d: Any) -> tuple[Any, ...]:
    unit, period = (v.ravel() for v in np.indices(y.shape))
    return y.ravel(), d.ravel(), unit, period, cluster[unit], entry[unit]


def one_date(rng: np.random.Generator, effect: float) -> dict[str, Effect]:
    y, d, unit, period, cluster, _ = _long(*panel(rng, effect, [4.0, np.inf], 20))
    return {"one entry date (40 clusters)": two_way(y, d[:, None], unit, period, cluster).effect(
        np.ones(1), 0.05)}


def one_date_few(rng: np.random.Generator, effect: float) -> dict[str, Effect]:
    y, d, unit, period, cluster, _ = _long(*panel(rng, effect, [4.0, np.inf], 6))
    return {"one entry date (12 clusters, bootstrap)": wild_bootstrap(
        two_way(y, d[:, None], unit, period, cluster), seed=int(rng.integers(1 << 30)), draws=499)}


def staggered(rng: np.random.Generator, effect: float) -> dict[str, Effect]:
    table, entry, cluster, treated = panel(rng, effect, [3.0, 5.0, np.inf], 10)
    y, d, unit, period, of_unit, starts = _long(table, entry, cluster, treated)
    main = two_stage(y, d, unit, period, of_unit, starts)
    other = group_time(table, entry, cluster)
    return {"staggered entry (two stages)": main.effect(np.ones(1), 0.05),
            "staggered entry (cohort by period)": other.overall.effect(np.ones(1), 0.05)}


def _score(rng: np.random.Generator, n: int) -> tuple[Any, Any]:
    s = rng.normal(size=n) * 0.6
    return s, 0.8 * s + 0.6 * s**2 - 0.5 * s**3 + rng.normal(size=n) * 0.8


def discontinuity(rng: np.random.Generator, effect: float) -> dict[str, Effect]:
    s, noise = _score(rng, 1000)
    y = noise + effect * (s >= 0)
    return {"discontinuity (local linear)": jump(s, y, bandwidth(s, y)).effect(0.05, "")}


def partial(rng: np.random.Generator, effect: float) -> dict[str, Effect]:
    s, noise = _score(rng, 1500)
    d = (rng.random(1500) < np.where(s >= 0, 0.85, 0.05)).astype(float)
    y = noise + effect * d
    return {"discontinuity (partial take-up)": fuzzy(s, y, d, bandwidth(s, y))[0].effect(0.05, "")}


def few_values(rng: np.random.Generator, effect: float) -> dict[str, Effect]:
    """One value of the score on each side, no trend of the outcome between the two."""
    t = np.repeat([0.0, 1.0], 60)
    d = (rng.random(120) < np.where(t == 1, 0.8, 0.1)).astype(float)
    y = rng.normal(size=120) + effect * d
    return {"discontinuity (window, partial take-up)": randomisation_test(
        y, t, np.ones((120, 1)), np.arange(120.0), np.zeros(120), seed=int(rng.integers(1 << 30)), draws=499,
        received=d)}


def places(rng: np.random.Generator, effect: float, treated: int) -> tuple[Any, ...]:
    """36 places over 13 periods, treated from the tenth; a common shock that places follow unequally."""
    shock = np.cumsum(rng.normal(0, 0.5, 13))
    y = (rng.normal(0, 1.5, 36)[:, None] + rng.normal(1, 0.3, 36)[:, None] * shock
         + related(rng, (36, 13), 0.3) * 0.3)
    y[:treated, 9:] += effect
    return y, np.arange(treated), np.arange(treated, 36)


def related(rng: np.random.Generator, size: tuple[int, int], strength: float) -> Any:
    """Rows of a first-order autoregression of unit variance."""
    e = rng.normal(size=size)
    for t in range(1, size[1]):
        e[:, t] = strength * e[:, t - 1] + np.sqrt(1 - strength**2) * e[:, t]
    return e


def _synthetic(rng: np.random.Generator, effect: float, treated: int) -> dict[str, Effect]:
    y, own, others = places(rng, effect, treated)
    gaps = synthetic_gaps(y, own, others, np.arange(9), np.arange(9, 13))
    word = "place" if treated == 1 else "places"
    return {f"synthetic control ({treated} {word})": placebo_test(
        gaps, seed=int(rng.integers(1 << 30)), draws=199).effect}


def one_place(rng: np.random.Generator, effect: float) -> dict[str, Effect]:
    return _synthetic(rng, effect, 1)


def several_places(rng: np.random.Generator, effect: float) -> dict[str, Effect]:
    return _synthetic(rng, effect, 5)


def few_places(rng: np.random.Generator, effect: float) -> dict[str, Effect]:
    y, own, _ = places(rng, effect, 3)
    t = np.zeros(36)
    t[own] = 1
    change = y[:, 9:].mean(axis=1) - y[:, :9].mean(axis=1)
    return {"3 treated places, places redrawn": randomisation_test(
        change, t, np.ones((36, 1)), np.arange(36.0), np.zeros(36), seed=int(rng.integers(1 << 30)),
        draws=499)}


def _series(rng: np.random.Generator, effect: float, n: int, start: int, frequency: str) -> Effect:
    when = np.arange(n)
    y = 0.02 * when + 0.3 * related(rng, (1, n), 0.5)[0] + effect * (when >= start)
    if frequency == "month":
        y += np.cos(2 * np.pi * when / 12)
    design = Design.build(when, start, season_terms(when, frequency))
    return fit_series(y, design.x, when).effect(design.average_effect(), 0.05)


def short_series(rng: np.random.Generator, effect: float) -> dict[str, Effect]:
    return {"interrupted series (20 years)": _series(rng, effect, 20, 14, "year")}


def monthly_series(rng: np.random.Generator, effect: float) -> dict[str, Effect]:
    return {"interrupted series (96 months)": _series(rng, effect, 96, 60, "month")}


RUN = dict(zip(SCENARIOS, (experiment, clustered_experiment, few_clusters, selection, clustered_selection,
                           one_date, one_date_few, staggered, discontinuity, partial, few_values, one_place,
                           several_places, few_places, short_series, monthly_series),
               strict=True))


def _batch(job: tuple[str, int, int]) -> list[tuple[str, float, bool, bool]]:
    scenario, seed, reps = job
    rows = []
    for i in range(reps):
        planted = RUN[scenario](np.random.default_rng([seed, i, 1]), EFFECT)
        nothing = RUN[scenario](np.random.default_rng([seed, i, 0]), 0.0)
        rows += [(name, e.value - EFFECT, e.low <= EFFECT <= e.high, nothing[name].p_value <= 0.05)
                 for name, e in planted.items()]
    return rows


def study(reps: int, seed: int = 20, workers: int | None = None) -> pd.DataFrame:
    """One row per estimator: mean error, its simulation error, coverage and false-positive rate."""
    size = 50
    jobs = [(name, seed * 1000 + b, min(size, reps - b * size))
            for name in SCENARIOS for b in range((reps + size - 1) // size)]
    with ProcessPoolExecutor(workers or min(4, os.cpu_count() or 1)) as pool:
        rows = [row for part in pool.map(_batch, jobs) for row in part]
    table = pd.DataFrame(rows, columns=["estimator", "error", "covered", "rejected"])
    by = table.groupby("estimator", sort=False)
    means = by.mean().astype(float)
    means.insert(1, "noise", by["error"].std() / np.sqrt(by.size()))
    return means


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reps", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=20)
    args = parser.parse_args()
    table = study(args.reps, args.seed)
    print(f"{args.reps} datasets per scenario, planted effect {EFFECT}, seed {args.seed}")
    print(f"{'estimator':<42}{'mean error':>11}{'coverage':>10}{'false pos.':>11}")
    for name, row in table.iterrows():
        print(f"{name!s:<42}{row['error']:>11.3f}{row['covered']:>10.3f}{row['rejected']:>11.3f}")


if __name__ == "__main__":
    main()
