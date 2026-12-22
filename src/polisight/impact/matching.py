"""Matching and weighting (docs/SPEC_PHASE2.md, section 9.3).

Effect on participants, on those who have comparable units. Four estimators are
computed; the plan declares which one is primary (doubly robust by default), and the
others are reported beside it.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from polisight.advisor.facts import dataset_facts
from polisight.impact import cells, common
from polisight.impact.common import Array, Result
from polisight.impact.experiment import balance_rows
from polisight.impact.sensitivity import sensitivity
from polisight.impact.weighting import (
    Effect,
    OverlapError,
    effective_size,
    effects_on_participants,
    propensity,
)
from polisight.methods.context import MethodContext, MethodError
from polisight.methods.spec import Assumption, DiagnosticSpec, MethodResult, MethodSpec, Requirement

ESTIMATORS: dict[str, dict[str, str]] = {
    "doubly_robust": {"en": "matching and weighting (doubly robust)",
                      "fr": "appariement et pondération (doublement robuste)"},
    "regression": {"en": "matching and weighting (regression adjustment)",
                   "fr": "appariement et pondération (ajustement par régression)"},
    "weighting": {"en": "matching and weighting (inverse-probability weighting)",
                  "fr": "appariement et pondération (pondération par l'inverse de la probabilité)"},
    "matched": {"en": "matching and weighting (exact matching in cells)",
                "fr": "appariement et pondération (appariement exact par cellules)"},
}


class MatchingParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    covariates: list[str] = Field(min_length=1)
    exact: list[str] = []
    binned: dict[str, int] = {}
    within_entry_period: bool = True
    primary: Literal["doubly_robust", "regression", "weighting", "matched"] = "doubly_robust"
    trim: tuple[float, float] = (0.05, 0.95)


class Matching:
    spec = MethodSpec(
        id="impact.matching", version="1.0.0", family="impact",
        title={"en": "Matching and weighting", "fr": "Appariement et pondération"},
        answers=frozenset({"effect_on_outcome", "effect_heterogeneity"}),
        requires=(
            Requirement(shape="unit_cross_section", roles=frozenset({"treatment", "outcome", "covariate"}),
                        optional_roles=frozenset({"equity_dimension", "entry_period", "running_variable",
                                                  "cluster", "stratum"})),
            # Without a treatment variable the comparison units come from a declared pool.
            Requirement(shape="unit_cross_section", roles=frozenset({"outcome", "covariate"}), registry=True),
        ),
        finding_kinds=frozenset({"impact_estimate", "impact_subgroup"}), needs_locked_plan=True,
        assignment=frozenset({"application_and_selection", "threshold", "place_based", "undeclared"}),
        estimand={"en": "average effect on participants who have comparable units",
                  "fr": "effet moyen sur les participants qui ont des unités comparables"},
        assumptions=(
            Assumption("recorded_selection", {
                "en": "Given the recorded characteristics, entry is unrelated to what the outcome would have "
                      "been without the policy.",
                "fr": "À caractéristiques enregistrées égales, l'entrée est sans lien avec ce qu'aurait été "
                      "le résultat sans le dispositif."}, "partly",
                ("earlier_outcome", "earlier_outcome_notice")),
            Assumption("common_support", {
                "en": "Comparable units exist for the participants kept in the estimate.",
                "fr": "Des unités comparables existent pour les participants retenus dans l'estimation."},
                "partly", ("support", "support_notice")),
            Assumption("no_interference", {
                "en": "The outcome of a unit does not depend on the entry of others.",
                "fr": "Le résultat d'une unité ne dépend pas de l'entrée des autres."}, "no"),
            Assumption("same_measure", {
                "en": "The outcome and the characteristics are measured in the same way in both groups.",
                "fr": "Le résultat et les caractéristiques sont mesurés de la même façon dans les deux "
                      "groupes."}, "no"),
        ),
        diagnostics=(
            DiagnosticSpec("balance", {
                "en": "largest standardised difference of a characteristic after weighting",
                "fr": "plus grand écart standardisé d'une caractéristique après pondération"},
                {"max": 0.25}, "not_credible", "statistical"),
            DiagnosticSpec("balance_notice", {
                "en": "same difference, notice level", "fr": "même écart, niveau d'avertissement"},
                {"max": 0.10}, "warning", "statistical"),
            DiagnosticSpec("support", {
                "en": "share of participants who have comparable units, in %",
                "fr": "part des participants qui ont des unités comparables, en %"},
                {"min": 50.0}, "not_credible", "statistical"),
            DiagnosticSpec("support_notice", {
                "en": "same share, notice level", "fr": "même part, niveau d'avertissement"},
                {"min": 80.0}, "warning", "statistical"),
            DiagnosticSpec("earlier_outcome", {
                "en": "standardised difference that remains on the outcome before entry",
                "fr": "écart standardisé qui subsiste sur le résultat avant l'entrée"},
                {"max": 0.25}, "not_credible", "statistical"),
            DiagnosticSpec("earlier_outcome_notice", {
                "en": "same difference, notice level", "fr": "même écart, niveau d'avertissement"},
                {"max": 0.10}, "warning", "statistical"),
            DiagnosticSpec("estimators_agree", {
                "en": "largest distance between the primary estimate and the other model-based ones, in "
                      "half-widths of the interval",
                "fr": "plus grande distance entre l'estimation principale et les autres estimations par "
                      "modèle, en demi-largeurs de l'intervalle"},
                {"max": 1.0}, "not_credible", "robustness"),
            DiagnosticSpec("cells_agree", {
                "en": "distance between the primary estimate and exact matching in cells, in half-widths of "
                      "the interval",
                "fr": "distance entre l'estimation principale et l'appariement exact par cellules, en "
                      "demi-largeurs de l'intervalle"}, {"max": 1.0}, "warning", "robustness"),
        ),
        limits=("L-effect-assumptions", "L-effect-missing-outcome"), parameters=MatchingParameters)

    def run(self, ctx: MethodContext, params: BaseModel) -> MethodResult:
        assert isinstance(params, MatchingParameters)
        entry = common.planned_entry(ctx)
        data = ctx.pack.datasets[entry.dataset]
        covariates = list(dict.fromkeys(params.covariates))
        period = data.one("entry_period")
        if params.within_entry_period and period and period not in covariates:
            covariates.append(period)
        common.check_covariates(ctx, entry.dataset, covariates)
        stray = sorted((set(params.exact) | set(params.binned)) - set(covariates))
        if stray:
            raise MethodError(f"cell variables that are not declared covariates: {stray}")
        sample = common.load_sample(ctx, entry, [c for c in covariates if c != period], allow_pool=True)
        frame = sample.frame
        if period in covariates:            # compared within the entry period: a category, not a trend
            frame[period] = frame[period].map(lambda v: f"{v:g}" if isinstance(v, float) else str(v))
        earlier = [v for v in data.many("outcome") if v not in data.measured_after and v in frame
                   and v not in covariates and frame.loc[frame["_t"] == 0, v].notna().any()]
        if sample.pool and not earlier:
            earlier = [v for v in self._earlier_in_pool(ctx, sample, entry.dataset) if v not in covariates]
        first = sample.outcomes[0][0].variable
        known = frame[frame[first].notna()]
        common.require_feasible(ctx, self.spec.id, replace(
            dataset_facts(ctx.pack, ctx.run_dir, entry.dataset), comparison_units=True,
            n_treated=int((known["_t"] == 1).sum()), n_comparison=int((known["_t"] == 0).sum()),
            covariates_before=len(covariates), outcome_after=True))
        groups = common.subgroups(ctx, sample, entry.subgroups, covariates)
        results: list[Result] = []
        for outcome, role in sample.outcomes:
            results += self._estimate(ctx, frame, outcome, role, params, covariates, earlier, None, "")
            if role == "primary":
                for name, level, mask, independent in groups:
                    inside = [c for c in covariates if c != name]
                    found = self._estimate(ctx, frame[mask], outcome, "subgroup", params, inside, earlier,
                                           {"en": f"{name}: {level}", "fr": f"{name} : {level}"},
                                           f"{name}={level}")
                    if not independent:     # one pool for every segment: no test between them
                        found = [replace(f, robustness={**f.robustness, "shared_comparison": True})
                                 for f in found]
                    results += found
        common.adjust(results, entry.multiplicity, entry.alpha)
        common.test_difference([r for r in results if not r.robustness.get("shared_comparison")])
        missing = any(frame[i.variable].isna().any() for i, _ in sample.outcomes)
        ids = ["L-effect-assumptions", *(["L-effect-missing-outcome"] if missing else [])]
        common.emit(ctx, entry, results, ids)
        return MethodResult(findings=ctx.findings.findings, limits=common.limits_of(ids))

    @staticmethod
    def _earlier_in_pool(ctx: MethodContext, sample: common.Sample, dataset: str) -> list[str]:
        """The outcome before entry, when the pool records it: used to probe, not to adjust."""
        data = ctx.pack.datasets[dataset]
        found = []
        for name in data.many("outcome"):
            if name in data.measured_after or name not in sample.frame:
                continue
            try:
                values = ctx.comparison_pool([name])[name]
            except MethodError:
                continue
            sample.frame.loc[sample.frame["_t"] == 0, name] = values.to_numpy()
            found.append(name)
        return found

    def _estimate(self, ctx: MethodContext, frame: pd.DataFrame, outcome: Any, role: Any,
                  params: MatchingParameters, covariates: list[str], earlier: list[str],
                  group: common.Text | None, group_id: str) -> list[Result]:
        entry = common.planned_entry(ctx)
        values, unit = common.outcome_values(frame, outcome)
        keep = ~np.isnan(values) & frame[covariates].notna().all(axis=1).to_numpy()
        used, y = frame[keep], values[keep]
        t = used["_t"].to_numpy(dtype=float)
        if min(t.sum(), (1 - t).sum()) < common.MIN_ARM:
            return self._withhold(ctx, "fewer than the minimum number of units in a group")
        clusters = _clusters(ctx, used, entry.dataset)
        try:
            found_sample = adjusted(y, t, used, covariates, min_cell=ctx.min_cell, trim=params.trim,
                                    clusters=clusters, alpha=entry.alpha)
        except OverlapError as exc:
            raise MethodError(str(exc)) from exc
        if found_sample is None:
            return self._withhold(ctx, "fewer than the minimum number of units have comparable units")
        effects, support, inside = found_sample.effects, found_sample.support, found_sample.kept
        used, y, t, p = used[inside], y[inside], t[inside], found_sample.probability
        x, where = found_sample.x, found_sample.where
        weights = (1 - t) * p / (1 - p)
        matched = self._cells(ctx, used, y, t, params, entry.alpha)
        if matched is not None:
            effects["matched"] = matched
        if params.primary not in effects:
            return self._withhold(ctx, "too few units in cells that hold both groups")
        effect = effects[params.primary]
        half = (effect.high - effect.low) / 2

        before, after = balance_rows(used, t, covariates, None), balance_rows(used, t, covariates, weights)
        balance = [{"variable": name, "before": round(b, 3), "after": round(a, 3)}
                   for (name, b), (_, a) in zip(before, after, strict=True)]
        worst = max(abs(a) for _, a in after)
        checks = [common.check(ctx, "balance", worst, lambda v, m: v <= m),
                  common.check(ctx, "balance_notice", worst, lambda v, m: v <= m),
                  common.check(ctx, "support", support, lambda v, m: v >= m),
                  common.check(ctx, "support_notice", support, lambda v, m: v >= m)]
        for name in earlier:
            both = used[name].notna().to_numpy()
            left = balance_rows(used[both], t[both], [name], weights[both])[0][1]
            raw = balance_rows(used[both], t[both], [name], None)[0][1]
            balance.append({"variable": name, "before": round(raw, 3), "after": round(left, 3)})
            checks += [common.check(ctx, "earlier_outcome", abs(left), lambda v, m: v <= m),
                       common.check(ctx, "earlier_outcome_notice", abs(left), lambda v, m: v <= m)]
        others = {k: e for k, e in effects.items() if k != params.primary}
        by_model = [abs(e.value - effect.value) / half for k, e in others.items() if k != "matched"]
        checks.append(common.check(ctx, "estimators_agree", max(by_model), lambda v, m: v <= m))
        if "matched" in others:
            checks.append(common.check(ctx, "cells_agree", abs(others["matched"].value - effect.value) / half,
                                       lambda v, m: v <= m))
        found = sensitivity(y, t, x, where, entry.alpha)
        figures = [("raw_difference", float(y[t == 1].mean() - y[t == 0].mean()), unit)]
        figures += [(f"estimate_{k}", e.value, unit) for k, e in others.items()]
        figures += [("comparison_units_effective", effective_size(weights), ""),
                    ("robustness_value", 100 * found.to_zero, "%"),
                    ("robustness_value_interval", 100 * found.to_interval, "%"),
                    ("strongest_recorded_entry", 100 * found.strongest_entry, "%"),
                    ("strongest_recorded_outcome", 100 * found.strongest_outcome, "%")]
        n_t, n_c = int(t.sum()), int((1 - t).sum())
        return [Result(
            outcome, role, effect, n_t, n_c, checks,
            {"en": "participants who have comparable units and a recorded outcome",
             "fr": "les participants qui ont des unités comparables et un résultat enregistré"},
            common.period_of_units(ctx, used.assign(_t=t), entry.dataset), unit,
            dict(self.spec.estimand or {}), "ATT", ESTIMATORS[params.primary], group, group_id,
            robustness={"balance": balance, "primary_estimator": params.primary},
            sensitivity={"text": _sensitivity_text(found)}, figures=figures)]

    def _withhold(self, ctx: MethodContext, why: str) -> list[Result]:
        ctx.journal.log("impact", self.spec.id, "withheld", f"estimate withheld: {why}")
        return []

    @staticmethod
    def _cells(ctx: MethodContext, used: pd.DataFrame, y: Array, t: Array, params: MatchingParameters,
               alpha: float) -> Effect | None:
        period = ctx.pack.datasets[common.planned_entry(ctx).dataset].one("entry_period")
        exact = [*([period] if params.within_entry_period and period else []), *params.exact]
        exact = [name for name in exact if name in used]
        binned = {k: v for k, v in params.binned.items() if k in used}
        if not exact and not binned:
            return None
        treated, others = used[t == 1], used[t == 0]
        cell_t, cell_c = cells.cells(treated, others, exact, binned)
        kept = cells.supported_cells(cell_t, cell_c, ctx.min_cell)
        if not kept or int(cell_t.isin(kept).sum()) < common.MIN_ARM:
            return None
        found = cells.matched("matched", pd.Series(y[t == 1], index=treated.index),
                              pd.Series(y[t == 0], index=others.index), cell_t, cell_c, kept)
        if found.value is None or not found.se:
            return None
        return Effect.normal(found.value, found.se, alpha, "standard errors within cells")


@dataclass(frozen=True)
class Adjusted:
    """Estimates on the units that have comparable units, and what they rest on."""

    effects: dict[str, Effect]
    support: float  # share of participants kept, in %
    kept: Any  # mask of the units used
    probability: Array
    x: Array
    where: dict[str, list[int]]


def adjusted(y: Array, t: Array, frame: pd.DataFrame, covariates: list[str], *, min_cell: int,
             trim: tuple[float, float], clusters: Array | None, alpha: float) -> Adjusted | None:
    """Regression, weighting and doubly robust estimates inside common support, or None when
    too few units are left. Raises `OverlapError` when the groups do not overlap at all."""
    participants = float(t.sum())
    kept = _shared_categories(frame, t, covariates, min_cell)
    if min(t[kept].sum(), (1 - t[kept]).sum()) < common.MIN_ARM:
        return None
    p = propensity(t[kept], common.design_matrix(frame[kept], covariates)[0])
    inside = (p >= trim[0]) & (p <= trim[1])
    kept[np.flatnonzero(kept)[~inside]] = False
    if min(t[kept].sum(), (1 - t[kept]).sum()) < common.MIN_ARM:
        return None
    x, where = common.design_matrix(frame[kept], covariates)
    effects = effects_on_participants(y[kept], t[kept], x, alpha=alpha,
                                      clusters=None if clusters is None else clusters[kept])
    support = 100 * float(t[kept].sum()) / participants
    return Adjusted(effects, support, kept, propensity(t[kept], x), x, where)


def _clusters(ctx: MethodContext, frame: pd.DataFrame, dataset: str) -> Array | None:
    cluster = ctx.pack.datasets[dataset].one("cluster")
    return pd.factorize(frame[cluster])[0].astype(float) if cluster and cluster in frame else None


def _shared_categories(frame: pd.DataFrame, t: Array, covariates: list[str], min_cell: int) -> Any:
    """Units whose every category is held by at least `min_cell` units of each group.

    The others have no comparable unit: they are outside common support, and are counted as such.
    """
    keep = np.ones(len(frame), dtype=bool)
    for name in covariates:
        if pd.api.types.is_numeric_dtype(frame[name]):
            continue
        text = frame[name].astype(str).to_numpy()
        for level in np.unique(text):
            of_level = text == level
            if min((of_level & (t == 1)).sum(), (of_level & (t == 0)).sum()) < min_cell:
                keep &= ~of_level
    return keep


def _sensitivity_text(s: Any) -> dict[str, str]:
    zero, interval = 100 * s.to_zero, 100 * s.to_interval
    on_entry, on_outcome = 100 * s.strongest_entry, 100 * s.strongest_outcome
    return {
        "en": f"An unrecorded characteristic would have to explain {zero:.1f} % of the remaining variance of "
              f"both entry and outcome to bring the estimate to zero, and {interval:.1f} % to bring zero "
              f"into its interval. The strongest recorded characteristic (`{s.strongest}`) explains "
              f"{on_entry:.1f} % of entry and {on_outcome:.1f} % of the outcome.",
        "fr": f"Une caractéristique non enregistrée devrait expliquer {zero:.1f} % de la variance restante "
              f"de l'entrée et du résultat pour ramener l'estimation à zéro, et {interval:.1f} % pour que "
              f"son intervalle contienne zéro. La caractéristique enregistrée la plus forte "
              f"(`{s.strongest}`) explique {on_entry:.1f} % de l'entrée et {on_outcome:.1f} % du résultat."}
