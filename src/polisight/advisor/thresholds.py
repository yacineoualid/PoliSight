"""Thresholds of the advisor's decision table.

They are conventions of the field, not proofs of validity. Each can be overridden in
the pack (`advisor.thresholds`) and every verdict is printed with the values used.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class Thresholds(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_arm: int = 30  # units in each group behind an estimate
    min_clusters_arm: int = 10  # clusters in an arm of a cluster-randomised experiment
    min_treated_clusters: int = 10  # under this, or under `min_clusters`: resampling inference
    min_clusters: int = 30
    min_side: int = 30  # units on each side of a cut-off, in the pilot window
    min_running_values: int = 20  # distinct values of the score on a side: under this, discrete
    min_donors: int = 5  # untreated places for a synthetic control
    donors_for_p05: int = 19  # fewer donors: a placebo p-value under 0.05 is out of reach
    min_pre_periods_synthetic: int = 8
    max_treated_places_synthetic: int = 5
    min_points_before: int = 12  # interrupted time series
    min_points_after: int = 3
    min_cycles_before: int = 2  # full seasonal cycles before the change
    power: float = 0.80
    alpha: float = 0.05
