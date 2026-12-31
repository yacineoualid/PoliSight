"""Smallest effect a study could detect (docs/SPEC_PHASE2.md, section 8.4).

At a two-sided level `alpha` and a power `power`. Every figure is an approximation
and says what it rests on. The variance comes from outcomes before the start of the
policy; where none exists, from the pooled outcome with the treatment column left
out of the calculation.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import norm

from polisight.advisor.drift import observed, standard_error
from polisight.advisor.facts import CYCLE, Facts, dataset_path, entries
from polisight.advisor.thresholds import Thresholds
from polisight.core.datasets import DatasetSpec
from polisight.core.pack import Pack
from polisight.impact.segmented import Design, expected_error, season_terms
from polisight.impact.synthetic import synthetic_gaps
from polisight.prep.datasets import period_of, to_periods

# Variance of the fit that gives the interval of a discontinuity (local quadratic at the cut-off,
# triangular kernel), relative to a mean of the units inside the bandwidth. With the factor 4.8 of
# a linear fit and a window of one standard deviation, as in milestone 9, the figure was about half
# of what the design achieves.
BOUNDARY_FACTOR = 72 / 7


def multiplier(alpha: float, power: float) -> float:
    return float(norm.ppf(1 - alpha / 2) + norm.ppf(power))


def two_groups(
    n_treated: int,
    n_comparison: int,
    *,
    alpha: float = 0.05,
    power: float = 0.80,
    design_effect: float = 1.0,
    r_squared: float = 0.0,
) -> float:
    """Minimum detectable difference between two groups, in standard deviations of the outcome."""
    if min(n_treated, n_comparison) < 2:
        return float("nan")
    variance = (1 / n_treated + 1 / n_comparison) * (1 - r_squared) * design_effect
    return multiplier(alpha, power) * math.sqrt(variance)


def design_effect(mean_cluster_size: float, intra_cluster_correlation: float) -> float:
    return 1 + (mean_cluster_size - 1) * max(0.0, intra_cluster_correlation)


def intra_cluster_correlation(values: pd.Series, clusters: pd.Series) -> float:
    """One-way analysis of variance estimate. Zero when it cannot be computed."""
    frame = pd.DataFrame({"y": pd.to_numeric(values, errors="coerce"), "c": clusters}).dropna()
    groups = frame.groupby("c")["y"]
    k, n = groups.ngroups, len(frame)
    if k < 2 or n <= k:
        return 0.0
    sizes = groups.size()
    between = float((sizes * (groups.mean() - frame["y"].mean()) ** 2).sum() / (k - 1))
    within = float(((frame["y"] - groups.transform("mean")) ** 2).sum() / (n - k))
    m0 = (n - float((sizes**2).sum()) / n) / (k - 1)
    total = between + (m0 - 1) * within
    return max(0.0, (between - within) / total) if total > 0 else 0.0


def _result(
    sd_units: float, sd: float | None, unit: str, basis: str, inputs: dict[str, Any]
) -> dict[str, Any]:
    finite = sd_units == sd_units
    return {
        "in_standard_deviations": round(sd_units, 3) if finite else None,
        "in_outcome_units": round(sd_units * sd, 3) if finite and sd else None,
        "outcome_unit": unit,
        "variance_from": basis,
        "inputs": inputs,
        "note": "approximation at the stated power and level; not a guarantee",
    }


def _placebo_places(table: pd.DataFrame, spec: DatasetSpec, start: int, facts: Facts, limits: Thresholds
                    ) -> dict[str, Any] | None:
    """Gaps that a synthetic control finds before the start, when nothing had happened yet. The
    weights are chosen on the first part of the earlier window, the gap read on the rest."""
    place, outcome = str(spec.one("place_id")), spec.many("outcome")[0]
    earlier = table[table["_o"] < start]
    wide = earlier.pivot(index=place, columns="_o", values=outcome).dropna(axis=1, how="all").dropna()
    periods = wide.shape[1]
    rest = int(min(max(facts.post_periods, 1), periods // 2))
    if len(wide) < limits.min_donors + 1 or periods - rest < 4:
        return None
    everyone, columns = np.arange(len(wide)), np.arange(periods)
    gaps = synthetic_gaps(wide.to_numpy(dtype=float), np.zeros(0, dtype=np.int64), everyone,
                          columns[:-rest], columns[-rest:])
    level = gaps.table[:, columns[-rest:]].mean(axis=1)
    m = max(facts.treated_places, 1)
    if m > 1:
        rng = np.random.default_rng(0)
        level = level[np.argsort(rng.random((4999, len(level))), axis=1)[:, :min(m, len(level))]].mean(axis=1)
    # What the test has to exceed, and the margin that reaches it at the stated power.
    found = float(np.quantile(np.abs(level), 1 - limits.alpha)) + float(norm.ppf(limits.power) * level.std())
    sd = float(np.std(np.diff(wide.to_numpy(dtype=float), axis=1)))
    return _result(found / sd if sd > 0 else float("nan"), sd, "",
                   "gaps of a synthetic control at an earlier date, before the start",
                   {"treated_places": facts.treated_places, "comparison_places": facts.donor_places,
                    "periods_to_choose_weights": periods - rest, "periods_read": rest})


def _projected_series(table: pd.DataFrame, spec: DatasetSpec, start: int, limits: Thresholds
                      ) -> dict[str, Any] | None:
    """Error that the whole design would have, with the variation seen before the start."""
    assert spec.period is not None
    outcome, frequency = spec.many("outcome")[0], spec.period.frequency
    if spec.shape == "place_panel":
        begins = spec.one("treatment_start") or spec.one("treatment")
        treated = table.groupby(str(spec.one("place_id")))[str(begins)].transform("count") > 0
        table = table[treated].groupby("_o", as_index=False)[outcome].mean()
    table = table.sort_values("_o")
    # Of the periods after the start, only the dates are used, never the outcome.
    y = pd.to_numeric(table[outcome], errors="coerce").where(table["_o"] < start)
    kept = (y.notna() | (table["_o"] >= start)).to_numpy()
    when, values = table["_o"].to_numpy(dtype=np.int64)[kept], y.to_numpy(dtype=float)[kept]
    before, cycle = when < start, CYCLE.get(frequency)
    seasonal = cycle is not None and int(before.sum()) >= limits.min_cycles_before * cycle
    extra = season_terms(when, frequency) if seasonal else np.zeros((len(when), 0))
    if int(before.sum()) - extra.shape[1] - 2 < 3 or before.all():
        return None
    design = Design.build(when, start, extra)
    columns = np.delete(design.x, [2, 3], axis=1)[before]
    se = expected_error(values[before], columns, when[before], design)
    sd = float(np.std(values[before] - columns @ np.linalg.lstsq(columns, values[before], rcond=None)[0]))
    return _result(multiplier(limits.alpha, limits.power) * se / sd if sd > 0 else float("nan"), sd, "",
                   "variation around the trend before the start",
                   {"periods_before": int(before.sum()), "periods_after": int((~before).sum()),
                    "seasons_modelled": bool(seasonal)})


def _followed(table: pd.DataFrame, spec: DatasetSpec, facts: Facts, pack: Pack, limits: Thresholds
              ) -> dict[str, Any] | None:
    """Units or places followed over time: difference in differences and staggered entry. The variance is that
    of the comparison which the estimator makes, with the drift of the outcome seen before the start."""
    assert spec.period is not None
    entity, outcome = str(spec.one("place_id") or spec.one("unit_id")), spec.many("outcome")[0]
    frequency, timing = spec.period.frequency, pack.policy.timing
    table = table.assign(_o=to_periods(table[str(spec.one("period"))], frequency).map(lambda p: p.ordinal))
    entry = entries(spec, table, entity, table["_o"])
    every = sorted(int(o) for o in table["_o"].unique())
    if entry is None or entry.notna().sum() == 0:
        return None
    first = int(entry.min()) if timing.start is None else min(
        int(period_of(timing.start, frequency).ordinal), int(entry.min()))
    earlier = table[table["_o"] < first]        # of the later periods, only the dates are used
    drift = observed(earlier, entity, "_o", outcome) if len(earlier) else None
    reference = 1
    if timing.announced and timing.start and timing.announced < timing.start:
        reference += max(int(period_of(timing.start, frequency).ordinal
                             - period_of(timing.announced, frequency).ordinal), 0)
    sizes = entry.dropna().astype(int).value_counts().sort_index()
    cohorts = [(int(n), int(when) - every[0]) for when, n in sizes.items()]
    inputs: dict[str, Any] = {"treated": facts.n_treated, "comparison": facts.n_comparison}
    if drift is None:
        return _result(float("nan"), None, "", "no pair of periods before the start", inputs)
    deff, cluster = 1.0, spec.one("cluster")
    if cluster and spec.shape == "unit_panel":
        changes = earlier.sort_values([entity, "_o"]).groupby(entity)[outcome].diff()
        clusters = earlier.groupby(entity)[cluster].first().value_counts()
        icc = intra_cluster_correlation(changes, earlier[cluster])
        deff = design_effect(float(clusters.mean()), icc)
        inputs |= {"clusters": len(clusters), "intra_cluster_correlation": round(icc, 3),
                   "design_effect": round(deff, 2)}
    inputs |= {"periods_before": earlier["_o"].nunique(), "left_after_one_period": round(drift.fade, 2)}
    centred = pd.to_numeric(earlier[outcome], errors="coerce")
    sd = float((centred - centred.groupby(earlier["_o"]).transform("mean")).std())
    se = standard_error(cohorts, facts.n_comparison, every[-1] - every[0] + 1, drift, reference=reference,
                        design_effect=deff)
    value = multiplier(limits.alpha, limits.power) * se
    basis = "drift of the outcome over the periods before the start" if drift.known else \
        "two periods before the start: how the outcome drifts beyond is unknown, and read in the cautious way"
    return _result(value / sd if sd > 0 else float("nan"), sd, "", basis, inputs)


def minimum_detectable_effect(
    design: str, facts: Facts, pack: Pack, run_dir: Path, thresholds: Thresholds | None = None
) -> dict[str, Any] | None:
    """Minimum detectable effect of a feasible design on the dataset of `facts`, or None with no formula."""
    limits = thresholds or Thresholds()
    spec = pack.datasets.get(facts.dataset)
    if spec is None:
        return None
    path = dataset_path(run_dir, facts.dataset, spec)
    outcomes = spec.many("outcome")
    if not path.exists() or not outcomes:
        return None
    table = pd.read_csv(path)
    if design in ("impact.synthetic_control", "impact.its"):
        begins = pack.policy.timing.start
        if spec.period is None or begins is None:
            return None
        frequency = spec.period.frequency
        table["_o"] = to_periods(table[str(spec.one("period"))], frequency).map(lambda p: p.ordinal)
        cut = int(period_of(begins, frequency).ordinal)
        if design == "impact.its":
            return _projected_series(table, spec, cut, limits)
        return _placebo_places(table, spec, cut, facts, limits)
    common = {"alpha": limits.alpha, "power": limits.power}
    cluster = spec.one("cluster")
    if spec.shape in ("unit_panel", "place_panel"):
        return _followed(table, spec, facts, pack, limits)
    before = [name for name in outcomes if name not in spec.measured_after]
    column = before[0] if before else outcomes[0]
    # With no earlier outcome, the pooled outcome is used; the treatment column is not read here.
    basis = "outcome before the start" if before else "pooled outcome, treatment column not read"
    sd = float(pd.to_numeric(table[column], errors="coerce").std())
    if design == "impact.rd":
        fuzzy = facts.compliance == "partial" and facts.treatment_received_recorded
        jump = facts.treatment_jump if fuzzy else 1.0
        value = float("nan")
        if facts.n_in_bandwidth >= 2 and jump > 0:
            z = multiplier(limits.alpha, limits.power)
            value = z * math.sqrt(2 * BOUNDARY_FACTOR / facts.n_in_bandwidth)
            value /= jump
        rd_inputs: dict[str, Any] = {
            "units_each_side_in_expected_bandwidth": facts.n_in_bandwidth,
            "boundary_factor": round(BOUNDARY_FACTOR, 2),
            "effect": "of treatment, for units whose treatment follows the rule"
            if fuzzy
            else "of eligibility at the cut-off",
        }
        if fuzzy:
            rd_inputs["jump_in_share_treated"] = jump
        return _result(value, sd, "", basis, rd_inputs)
    deff = 1.0
    inputs: dict[str, Any] = {"treated": facts.n_treated, "comparison": facts.n_comparison}
    if cluster and cluster in table.columns:
        sizes = table[cluster].value_counts()
        icc = intra_cluster_correlation(table[column], table[cluster])
        deff = design_effect(float(sizes.mean()), icc)
        inputs.update(
            {
                "clusters": len(sizes),
                "intra_cluster_correlation": round(icc, 3),
                "design_effect": round(deff, 2),
            }
        )
    value = two_groups(facts.n_treated, facts.n_comparison, design_effect=deff, **common)
    if design == "impact.did":
        # One record before, one after: how alike they are is unknown. At worst they have nothing in common.
        value *= math.sqrt(2)
        basis = "one record before the start: the largest that the smallest effect can be"
    return _result(value, sd, "", basis, inputs)
