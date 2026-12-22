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

import pandas as pd
from scipy.stats import norm

from polisight.advisor.facts import Facts, dataset_path
from polisight.advisor.thresholds import Thresholds
from polisight.core.pack import Pack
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


def minimum_detectable_effect(
    design: str, facts: Facts, pack: Pack, run_dir: Path, thresholds: Thresholds | None = None
) -> dict[str, Any] | None:
    """Minimum detectable effect of a feasible design on the dataset of `facts`, or None with no formula."""
    limits = thresholds or Thresholds()
    if design in ("impact.synthetic_control", "impact.its"):
        return {
            "in_standard_deviations": None,
            "in_outcome_units": None,
            "outcome_unit": "",
            "variance_from": "placebo effects before the start",
            "inputs": {},
            "note": "computed with the design itself, from placebo effects before the start",
        }
    spec = pack.datasets.get(facts.dataset)
    if spec is None:
        return None
    path = dataset_path(run_dir, facts.dataset, spec)
    outcomes = spec.many("outcome")
    if not path.exists() or not outcomes:
        return None
    table = pd.read_csv(path)
    common = {"alpha": limits.alpha, "power": limits.power}
    cluster = spec.one("cluster")
    if spec.shape in ("unit_panel", "place_panel"):
        assert spec.period is not None
        entity = str(spec.one("place_id") or spec.one("unit_id"))
        start = pack.policy.timing.start
        periods = to_periods(table[str(spec.one("period"))], spec.period.frequency)
        if start is not None:
            cut = period_of(start, spec.period.frequency)
            table = table[periods.map(lambda p: p < cut).to_numpy()]
        # Changes between consecutive earlier periods: the variance a difference in differences meets.
        changes = table.sort_values([entity, str(spec.one("period"))]).groupby(entity)[outcomes[0]].diff()
        sd = float(changes.std()) if changes.notna().sum() > 2 else None
        deff = 1.0
        inputs: dict[str, Any] = {"treated": facts.n_treated, "comparison": facts.n_comparison}
        if cluster and spec.shape == "unit_panel":
            units = table.groupby(entity)[cluster].first()
            sizes = units.value_counts()
            icc = intra_cluster_correlation(changes, table[cluster])
            deff = design_effect(float(sizes.mean()), icc)
            inputs.update(
                {
                    "clusters": len(sizes),
                    "intra_cluster_correlation": round(icc, 3),
                    "design_effect": round(deff, 2),
                }
            )
        value = two_groups(facts.n_treated, facts.n_comparison, design_effect=deff, **common)
        return _result(value, sd, "", "change of the outcome between periods before the start", inputs)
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
    inputs = {"treated": facts.n_treated, "comparison": facts.n_comparison}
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
    return _result(value, sd, "", basis, inputs)
