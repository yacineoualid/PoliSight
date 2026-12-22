"""Units observed before and after: the data of difference in differences and staggered entry."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from scipy.stats import t as student

from polisight.core.evaluation import Indicator
from polisight.evaluation.plan import PlanEntry
from polisight.findings.model import Diagnostic
from polisight.impact import common
from polisight.impact.panel import GroupTime, codes_of, pre_trend_test
from polisight.methods.context import MethodContext, MethodError
from polisight.prep.datasets import period_of, to_periods

Array = NDArray[np.float64]
Codes = NDArray[np.int64]
Mask = NDArray[np.bool_]


@dataclass(frozen=True)
class Followed:
    """Units x periods. `entry` is the column of the first treated period, infinite when never."""

    units: pd.DataFrame  # one row per unit: characteristics at its first period
    outcomes: dict[str, Array]  # variable -> units x periods, missing as nan
    characteristics: dict[str, Array]  # numeric covariates of places, same layout
    entry: Array
    cluster: Codes | None
    labels: list[str]
    first: int  # ordinal of the first column
    places: bool = False  # the rows are places of an aggregate, not units

    def restrict(self, mask: Mask) -> Followed:
        return replace(
            self,
            units=self.units[mask],
            entry=self.entry[mask],
            outcomes={k: v[mask] for k, v in self.outcomes.items()},
            characteristics={k: v[mask] for k, v in self.characteristics.items()},
            cluster=None if self.cluster is None else codes_of(self.cluster[mask]),
        )


@dataclass(frozen=True)
class Long:
    """The observed cells of an outcome, one row each."""

    y: Array
    unit: Codes
    period: Codes
    cluster: Codes
    entry: Array

    @classmethod
    def of(cls, table: Array, entry: Array, cluster: Codes) -> Long:
        rows, columns = np.nonzero(~np.isnan(table))
        return cls(
            table[rows, columns],
            codes_of(rows),
            columns.astype(np.int64),
            np.asarray(cluster[rows], dtype=np.int64),
            entry[rows],
        )


def load_panel(ctx: MethodContext, entry: PlanEntry) -> Followed:
    """A prepared panel of units or of places as matrices."""
    spec = ctx.pack.datasets[entry.dataset]
    assert spec.period is not None
    roles = [role for role in spec.roles if role in ctx.spec.roles_of(spec.shape)]
    table = ctx.dataset(entry.dataset, roles)
    places = spec.shape == "place_panel"
    unit, when = str(spec.one("place_id" if places else "unit_id")), str(spec.one("period"))
    order = to_periods(table[when], spec.period.frequency)
    ordinal = order.map(lambda p: p.ordinal).to_numpy(dtype=int)
    first, last = int(ordinal.min()), int(ordinal.max())
    names = np.unique(table[unit])
    row = np.searchsorted(names, table[unit])
    ordered = table.iloc[np.argsort(ordinal, kind="stable")]
    units = ordered.groupby(unit, sort=True).first()
    start, treatment = spec.one("treatment_start"), spec.one("treatment")
    entered = np.full(len(names), np.inf)
    if start:
        known = units[start].dropna()
        if len(known):
            entered[units[start].notna().to_numpy()] = (
                to_periods(known, spec.period.frequency).map(lambda p: p.ordinal).to_numpy(dtype=float)
                - first
            )
    elif treatment:
        on = pd.to_numeric(table[treatment], errors="coerce").fillna(0).to_numpy() > 0
        np.minimum.at(entered, row[on], ordinal[on].astype(float) - first)
    else:
        raise MethodError("the panel has neither a `treatment_start` nor a `treatment` role")
    entered[entered > last - first] = np.inf  # enters after the last period: untreated here

    def by_period(name: str) -> Array:
        values = np.full((len(names), last - first + 1), np.nan)
        values[row, ordinal - first] = pd.to_numeric(table[name], errors="coerce")
        return values

    outcomes = {name: by_period(name) for name in spec.many("outcome")}
    numeric = [
        name
        for name in [*spec.many("covariate"), spec.one("population")]
        if places and name and name in table and pd.api.types.is_numeric_dtype(table[name])
    ]
    frequency = order.iloc[0].freq
    labels = [str(pd.Period(ordinal=k, freq=frequency)) for k in range(first, last + 1)]
    cluster = spec.one("cluster")
    return Followed(
        units,
        outcomes,
        {str(name): by_period(str(name)) for name in numeric},
        entered,
        codes_of(units[cluster].astype(str)) if cluster else None,
        labels,
        first,
        places,
    )


def announced_column(ctx: MethodContext, dataset: str, followed: Followed) -> int | None:
    """Column of the period in which the policy was announced, when it was before its start."""
    timing, spec = ctx.pack.policy.timing, ctx.pack.datasets[dataset]
    if timing.announced is None or timing.start is None or spec.period is None:
        return None
    if timing.announced >= timing.start:
        return None
    return int(period_of(timing.announced, spec.period.frequency).ordinal) - followed.first


def reference_period(ctx: MethodContext, dataset: str, followed: Followed, start: int) -> int:
    """How many periods before the start the last usable one lies: 1, or more when the policy was
    announced earlier. The periods in between are neither before nor after."""
    announced = announced_column(ctx, dataset, followed)
    return max(start - announced, 0) + 1 if announced is not None else 1


def panel_subgroups(
    ctx: MethodContext, dataset: str, followed: Followed, names: list[str]
) -> list[tuple[str, str, Mask]]:
    """(variable, level, units) of each declared subgroup, by the value at the first period."""
    out = []
    for name in names:
        if name == "segment":
            raise MethodError(
                "effects by segment are refused: segments describe the unit registry, "
                "not the units of a panel"
            )
        common.check_covariates(ctx, dataset, [name])
        values = followed.units[name]
        levels = sorted(values.dropna().astype(str).unique())
        if len(levels) > common.MAX_LEVELS:
            raise MethodError(f"subgroup variable `{name}` has more than {common.MAX_LEVELS} values")
        out += [(name, level, (values.astype(str) == level).to_numpy()) for level in levels]
    return out


def scaled(values: Array, outcome: Indicator) -> tuple[Array, str]:
    """A 0/1 outcome is read in percentage points."""
    seen = np.unique(values[~np.isnan(values)])
    if set(seen.tolist()) <= {0.0, 1.0}:
        return values * 100, "percentage points"
    return values, common.unit_of_effect(outcome)


def event_study(found: GroupTime, reference: int, alpha: float) -> list[dict[str, Any]]:
    """One row per period since entry, for the chart and the table. The reference period is zero."""
    rows: list[dict[str, Any]] = []
    for i, k in enumerate(found.relative):
        effect = found.by_period.effect(np.eye(len(found.relative))[i], alpha)
        rows.append(
            {
                "period": k,
                "estimate": round(effect.value, 3),
                "low": round(effect.low, 3),
                "high": round(effect.high, 3),
                "treated_units": found.treated[k],
            }
        )
    rows.append({"period": -reference, "estimate": 0.0, "low": 0.0, "high": 0.0, "treated_units": None})
    return sorted(rows, key=lambda r: r["period"])


def trends_before(
    ctx: MethodContext, found: GroupTime, reference: int, p_value: float | None = None
) -> tuple[list[Diagnostic], common.Text]:
    """The two pre-trend diagnostics and the sentence that says what they do not prove. `p_value`
    replaces the test on clustered errors when few clusters are treated."""
    before = [i for i, k in enumerate(found.relative) if k < -reference]
    if not before:
        return (
            [common.skipped(ctx, "pre_trend"), common.skipped(ctx, "pre_trend_notice")],
            {
                "en": "Only one period before entry can be used: trends before entry cannot be compared.",
                "fr": "Une seule période avant l'entrée est utilisable : les tendances avant l'entrée ne "
                "peuvent pas être comparées.",
            },
        )
    distance = np.array([found.relative[i] + reference for i in before], dtype=float)
    part = replace(
        found.by_period, value=found.by_period.value[before], scores=found.by_period.scores[:, before]
    )
    p = pre_trend_test(distance, part) if p_value is None else p_value
    above: Callable[[float, float], bool] = lambda v, m: v >= m  # noqa: E731
    checks = [common.check(ctx, "pre_trend", p, above), common.check(ctx, "pre_trend_notice", p, above)]
    if checks[0].verdict == "pass":
        return checks, {
            "en": f"The periods before entry show no detectable difference in trends (p = {p:.3f}); this "
            f"does not prove that trends would have stayed parallel.",
            "fr": f"Les périodes avant l'entrée ne montrent pas d'écart de tendance détectable (p = {p:.3f}) "
            f"; cela ne prouve pas que les tendances seraient restées parallèles.",
        }
    return checks, {
        "en": f"The periods before entry already show different trends (p = {p:.3f}).",
        "fr": f"Les périodes avant l'entrée montrent déjà des tendances différentes (p = {p:.3f}).",
    }


def without_trend(found: GroupTime, reference: int) -> float | None:
    """The overall estimate less the straight line that the earlier periods suggest. Reference only."""
    k = np.array(found.relative, dtype=float) + reference
    before = k < 0
    if not before.any():
        return None
    slope = float(k[before] @ found.by_period.value[before] / (k[before] @ k[before]))
    after = np.array(found.relative) >= 0
    weight = np.array([found.treated[r] for r in found.relative], dtype=float)[after]
    return float(found.overall.value[0] - slope * np.average(k[after], weights=weight))


def interval_half_width(df: float, se: float, alpha: float) -> float:
    return float(student.ppf(1 - alpha / 2, df)) * se


PRE_TREND_TEXTS: dict[str, common.Text] = {
    "pre_trend": {
        "en": "test of a difference in trends before entry (p-value)",
        "fr": "test d'un écart de tendance avant l'entrée (valeur p)",
    },
    "pre_trend_notice": {"en": "same test, notice level", "fr": "même test, niveau d'avertissement"},
    "periods_before": {
        "en": "number of periods before entry that can be used",
        "fr": "nombre de périodes utilisables avant l'entrée",
    },
}
PARALLEL_TRENDS: common.Text = {
    "en": "Without the policy, the outcome of the units that entered would have changed as that of the "
    "comparison units did.",
    "fr": "Sans le dispositif, le résultat des unités entrées aurait évolué comme celui des unités de "
    "comparaison.",
}
NO_ANTICIPATION: common.Text = {
    "en": "Units did not change their behaviour before the periods left out of the reference.",
    "fr": "Les unités n'ont pas modifié leur comportement avant les périodes exclues de la référence.",
}
NO_INTERFERENCE: common.Text = {
    "en": "The outcome of a unit does not depend on the entry of others.",
    "fr": "Le résultat d'une unité ne dépend pas de l'entrée des autres.",
}
