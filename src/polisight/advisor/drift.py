"""How an outcome drifts from one period to the next, and what it does to the size of a study.

docs/SPEC_PHASE4.md, sections 1.2 and 4.3. Two periods that follow each other look more alike than two that
are far apart. A formula with one correlation for every pair of periods then promises too much: in simulated
studies, 12 to 80 % found the effect that it calls detectable, instead of 80 %.

The outcome of a unit is taken as the sum of a part that lasts, which a comparison before and after removes,
and a part that fades: what is left of it after k periods is `fade ** k`. The weights are those of the
estimators of difference in differences and of staggered entry (`impact/panel.py`, `group_time`).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd
from numpy.typing import NDArray

Array = NDArray[np.float64]
GRID = np.concatenate([np.arange(0.0, 0.95, 0.01), np.arange(0.95, 0.996, 0.005)])


@dataclass(frozen=True)
class Drift:
    spread: float  # standard deviation of the part that fades, in the unit of the outcome
    fade: float  # what is left of it from one period to the next, 0 to 1
    known: bool = True  # False when a single gap between periods was seen: read in the cautious way


def _weights(start: int, periods: int, reference: int) -> Array:
    """What a cohort compares: the mean of its periods since entry, less its last period before."""
    weights = np.zeros(periods)
    weights[start:] = 1 / (periods - start)
    weights[start - reference] -= 1
    return weights


def comparison_variance(cohorts: list[tuple[int, int]], n_comparison: int, periods: int, fade: float,
                        *, reference: int = 1) -> float:
    """Variance of the estimated effect, for a fading part of variance 1.

    `cohorts` lists, for each date of entry, its number of units and the index of its first period inside.
    Every period of every treated unit weighs the same, as in the estimator."""
    used = [(n, start) for n, start in cohorts if n > 0 and start - reference >= 0 and start < periods]
    if not used or n_comparison < 1:
        return float("nan")
    alike = fade ** np.abs(np.subtract.outer(np.arange(periods), np.arange(periods))).astype(float)
    total = sum(n * (periods - start) for n, start in used)
    treated, others = 0.0, np.zeros(periods)
    for n, start in used:
        weights = _weights(start, periods, reference)
        treated += n * ((periods - start) / total) ** 2 * float(weights @ alike @ weights)
        others += n * (periods - start) / total * weights
    return treated + float(others @ alike @ others) / n_comparison


def standard_error(cohorts: list[tuple[int, int]], n_comparison: int, periods: int, drift: Drift, *,
                   reference: int = 1, design_effect: float = 1.0) -> float:
    """In the unit of the outcome."""
    variance = comparison_variance(cohorts, n_comparison, periods, drift.fade, reference=reference)
    return drift.spread * math.sqrt(variance * design_effect)


def from_correlations(sd: float, near: float, far: float) -> Drift:
    """From what an evaluator can find in an earlier study: how alike a unit is from one period to the next
    (`near`), and between two periods far apart (`far`)."""
    if not 0 <= far <= near < 1:
        raise ValueError("two periods far apart are not more alike than two that follow each other, and "
                         "neither figure reaches 1")
    return Drift(sd * math.sqrt(1 - far), (near - far) / (1 - far))


def observed(table: pd.DataFrame, entity: str, order: str, outcome: str) -> Drift | None:
    """From the periods before the start. Half the mean square of the change over k periods grows as the
    outcome drifts, whatever makes two units differ for good. None with fewer than two periods."""
    wide = table.assign(_y=pd.to_numeric(table[outcome], errors="coerce")).pivot_table(
        index=entity, columns=order, values="_y", aggfunc="mean")
    first, last = int(wide.columns.min()), int(wide.columns.max())
    values = wide.reindex(columns=range(first, last + 1)).to_numpy(dtype=float)
    with np.errstate(all="ignore"):
        values = values - np.nanmean(values, axis=0, keepdims=True)
    gaps, half, pairs = [], [], []
    for gap in range(1, values.shape[1]):
        change = values[:, gap:] - values[:, :-gap]
        known = ~np.isnan(change)
        if known.sum() > 2:
            gaps.append(gap)
            half.append(float((change[known] ** 2).mean() / 2))
            pairs.append(float(known.sum()))
    if not gaps:
        return None
    if len(gaps) == 1:
        # One gap does not say how the outcome drifts beyond it. The cautious reading: nothing lasts.
        level = float(np.nanvar(values))
        left = max(0.0, 1 - half[0] / level) if level > 0 else 0.0
        return Drift(math.sqrt(max(level, half[0])), left, False)
    k, g, w = np.array(gaps), np.array(half), np.array(pairs)
    best = (math.inf, 0.0, 0.0)
    for fade in GRID:
        grown = 1 - fade**k
        size = float((w * g * grown).sum() / (w * grown**2).sum())
        gap_left = float((w * (g - size * grown) ** 2).sum())
        if gap_left < best[0]:
            best = (gap_left, float(fade), size)
    return Drift(math.sqrt(max(best[2], 0.0)), best[1])
