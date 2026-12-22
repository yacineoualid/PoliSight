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
from polisight.impact.randomisation import randomisation_test
from polisight.impact.weighting import Effect, effects_on_participants

EFFECT = 0.5
SCENARIOS = ("experiment", "clustered experiment", "few clusters", "selection", "clustered selection")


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


RUN = dict(zip(SCENARIOS, (experiment, clustered_experiment, few_clusters, selection, clustered_selection),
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
    """One row per estimator: mean error, coverage and false-positive rate."""
    size = 50
    jobs = [(name, seed * 1000 + b, min(size, reps - b * size))
            for name in SCENARIOS for b in range((reps + size - 1) // size)]
    with ProcessPoolExecutor(workers or min(4, os.cpu_count() or 1)) as pool:
        rows = [row for part in pool.map(_batch, jobs) for row in part]
    table = pd.DataFrame(rows, columns=["estimator", "error", "covered", "rejected"])
    return table.groupby("estimator", sort=False).mean().astype(float)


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
