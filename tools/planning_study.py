"""Share of simulated studies in which the real estimator finds the effect that PoliSight calls detectable.

It should be 80 %. The figure is reached in two ways: from what an evaluator enters before the data, and from
the periods before the start (`polisight.planning.size` and `polisight.advisor.drift`). Outcomes hold a part
that lasts and a part that fades from one period to the next. Everything is simulated.

    python tools/planning_study.py --reps 2000
"""

from __future__ import annotations

import argparse
import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from polisight.advisor.drift import observed, standard_error
from polisight.advisor.mde import multiplier
from polisight.advisor.thresholds import Thresholds
from polisight.core.policy import PolicySpec
from polisight.impact.panel import group_time
from polisight.planning.declared import Expected, Size
from polisight.planning.size import study_size

DRIFTS = ((0.5, 0.0), (0.0, 0.5), (0.0, 0.8), (0.5, 0.5), (0.3, 0.9))
LIMITS = Thresholds()
# name, design, periods before, periods after, dates of entry, units inside, units outside
STUDIES = (("one date, 4 + 4 periods", "impact.did", 4, 4, 1, 100, 100),
           ("one date, 8 + 6 periods", "impact.did", 8, 6, 1, 100, 100),
           ("three dates, 4 + 6 periods", "impact.staggered", 4, 6, 3, 180, 80),
           ("one date, 2 + 4 periods", "impact.did", 2, 4, 1, 100, 100))


def one(job: tuple[int, tuple[float, float], int]) -> str:
    which, (lasting, fade), reps = job
    name, design, before, after, waves, inside, outside = STUDIES[which]
    periods, rng = before + after, np.random.default_rng([which, int(100 * lasting), int(100 * fade)])
    apart = np.abs(np.subtract.outer(np.arange(periods), np.arange(periods)))
    alike = lasting + (1 - lasting) * float(fade) ** apart
    factor = np.linalg.cholesky(alike + 1e-10 * np.eye(periods)).T
    file = Expected(id="f", shape="unit_panel", inside=inside, outside=outside, before=before, after=after,
                    waves=waves)
    near = lasting + (1 - lasting) * fade
    size = Size.model_validate({"indicator": "I", "kind": "mean", **{
        k: {"value": v, "source": "simulated"} for k, v in (("spread", 1.0), ("alike_next", near),
                                                            ("alike_far", lasting))}})
    policy = PolicySpec.model_validate({"assignment": {"mechanism": "application_and_selection"}})
    entered = study_size(design, size, file, policy, LIMITS)["smallest"]["low"]
    cohorts = [(inside // waves, before + i) for i in range(waves)]
    entry = np.concatenate([*(np.full(n, float(s)) for n, s in cohorts), np.full(outside, np.inf)])
    inside_now, codes = np.arange(periods)[None, :] >= entry[:, None], np.arange(len(entry))
    found = {"entered": 0, "read": 0}
    for _ in range(reps):
        table = rng.normal(size=(len(entry), periods)) @ factor
        long = pd.DataFrame({"u": np.repeat(codes, before), "t": np.tile(np.arange(before), len(codes)),
                             "y": table[:, :before].ravel()})
        drift = observed(long, "u", "t", "y")
        assert drift is not None
        read = multiplier(LIMITS.alpha, LIMITS.power) * standard_error(cohorts, outside, periods, drift)
        for how, effect in (("entered", entered), ("read", read)):
            told = group_time(table + inside_now * effect, entry, codes).overall.effect(np.array([1.0]), 0.05)
            found[how] += told.low * told.high > 0
    return (f"| {name} | {lasting:.1f} | {fade:.1f} | {entered:.3f} | {found['entered'] / reps:.2f} | "
            f"{found['read'] / reps:.2f} |")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reps", type=int, default=400)
    reps = parser.parse_args().reps
    print("| Study | Lasting part | Left after one period | Smallest effect | Found, figures entered | "
          "Found, read in the data |\n|---|---|---|---|---|---|")
    with ProcessPoolExecutor(os.cpu_count()) as pool:
        for line in pool.map(one, [(s, d, reps) for s in range(len(STUDIES)) for d in DRIFTS]):
            print(line)


if __name__ == "__main__":
    main()
