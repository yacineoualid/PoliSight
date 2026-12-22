"""Synthetic control on places (docs/SPEC_PHASE2.md, sections 9.7 and 22)."""

from __future__ import annotations

from math import comb
from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict

from polisight.advisor.facts import dataset_facts
from polisight.advisor.thresholds import Thresholds
from polisight.evaluation.plan import PlanEntry
from polisight.findings.model import Diagnostic
from polisight.impact import common
from polisight.impact.common import Result, fmt
from polisight.impact.longitudinal import (
    NO_ANTICIPATION,
    Array,
    Followed,
    load_panel,
    reference_period,
    scaled,
)
from polisight.impact.synthetic import (
    Gaps,
    Index,
    Placebo,
    Predictors,
    fit_index,
    placebo_test,
    synthetic_gaps,
)
from polisight.methods.context import MethodContext, MethodError
from polisight.methods.spec import Assumption, DiagnosticSpec, MethodResult, MethodSpec, Requirement

MIN_FIT, FLAT = 0.75, 0.02  # under a spread of 2 % of the mean, the fit is judged on the error itself
FEWEST_PERIODS = 4  # to choose weights on, in the test with an earlier date
LIMITS_SHOWN = (2.0, 5.0, 20.0)


class SyntheticParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    covariates: list[str] = []  # matched on their mean before the start, next to a few earlier outcomes
    outcome_periods: list[str] = []  # the earlier outcomes used with `covariates`; default: 3 of them
    exclude_places: list[str] = []  # untreated places exposed to the policy or to a similar one
    donor_range: dict[str, tuple[float, float]] = {}  # characteristic -> range kept in the comparison
    no_anticipation: bool = False  # keep the periods between announcement and start
    draws: int = 1999


class SyntheticControl:
    spec = MethodSpec(
        id="impact.synthetic_control",
        version="1.0.0",
        family="impact",
        title={"en": "Synthetic control", "fr": "Contrôle synthétique"},
        answers=frozenset({"effect_on_outcome", "persistence"}),
        requires=(
            Requirement(
                shape="place_panel",
                roles=frozenset({"place_id", "period", "outcome", "treatment_start"}),
                optional_roles=frozenset({"treatment", "covariate", "population"}),
            ),
            Requirement(shape="place_panel", roles=frozenset({"place_id", "period", "outcome", "treatment"})),
        ),
        finding_kinds=frozenset({"impact_estimate"}),
        needs_locked_plan=True,
        assignment=frozenset({"place_based", "undeclared"}),
        estimand={
            "en": "average effect on the treated places over the periods after the start, each place "
            "counting "
            "the same",
            "fr": "effet moyen sur les lieux traités, sur les périodes après le début, chaque lieu comptant "
            "autant",
        },
        assumptions=(
            Assumption(
                "weights_carry_over",
                {
                    "en": "Without the policy, the weighted average of the comparison places would have kept "
                    "following the treated places.",
                    "fr": "Sans le dispositif, la moyenne pondérée des lieux de comparaison aurait continué "
                    "à "
                    "suivre les lieux traités.",
                },
                "partly",
                ("fit", "placebo_in_time"),
            ),
            Assumption(
                "no_spillover",
                {
                    "en": "The policy did not change the outcome of the comparison places.",
                    "fr": "Le dispositif n'a pas modifié le résultat des lieux de comparaison.",
                },
                "no",
            ),
            Assumption(
                "no_other_shock",
                {
                    "en": "Nothing else changed the outcome of the treated places alone after the start.",
                    "fr": "Rien d'autre n'a modifié le résultat des seuls lieux traités après le début.",
                },
                "no",
            ),
            Assumption("no_anticipation", NO_ANTICIPATION, "no"),
        ),
        diagnostics=(
            DiagnosticSpec(
                "fit",
                {
                    "en": "fit before the start (1 is perfect)",
                    "fr": "ajustement avant le début (1 est parfait)",
                },
                {"min": MIN_FIT},
                "not_credible",
                "statistical",
            ),
            DiagnosticSpec(
                "fit_flat",
                {
                    "en": "error before the start, in % of the mean (outcome that hardly moves)",
                    "fr": "erreur avant le début, en % de la moyenne (résultat presque constant)",
                },
                {"max": 5.0},
                "not_credible",
                "statistical",
            ),
            DiagnosticSpec(
                "poorly_fitted_places",
                {
                    "en": "share of the treated places that are poorly fitted on their own, in %",
                    "fr": "part des lieux traités mal ajustés pris un à un, en %",
                },
                {"max": 50.0},
                "warning",
                "statistical",
            ),
            DiagnosticSpec(
                "placebo_in_time",
                {
                    "en": "test of an effect at an earlier date, when there was none (p-value)",
                    "fr": "test d'un effet à une date antérieure, où il n'y en avait pas (valeur p)",
                },
                {"min": 0.05},
                "not_credible",
                "statistical",
            ),
            DiagnosticSpec(
                "leave_one_out",
                {
                    "en": "comparison places whose removal changes the conclusion",
                    "fr": "lieux de comparaison dont le retrait change la conclusion",
                },
                {"max": 0.0},
                "not_credible",
                "robustness",
            ),
            DiagnosticSpec(
                "largest_weight",
                {
                    "en": "largest weight of one comparison place",
                    "fr": "plus grand poids d'un lieu de comparaison",
                },
                {"max": 0.8},
                "warning",
                "robustness",
            ),
        ),
        limits=("L-effect-assumptions",),
        parameters=SyntheticParameters,
    )

    def run(self, ctx: MethodContext, params: BaseModel) -> MethodResult:
        assert isinstance(params, SyntheticParameters)
        entry = common.planned_entry(ctx)
        if entry.subgroups:
            raise MethodError("a synthetic control has no subgroups: plan difference in differences for them")
        common.check_covariates(ctx, entry.dataset, params.covariates)
        common.require_feasible(ctx, self.spec.id, dataset_facts(ctx.pack, ctx.run_dir, entry.dataset))
        followed = load_panel(ctx, entry)
        outcomes: list[tuple[Any, Any]] = [
            (ctx.pack.evaluation.indicator(str(entry.primary_outcome)), "primary"),
            *((ctx.pack.evaluation.indicator(i), "secondary") for i in entry.secondary_outcomes),
        ]
        results: list[Result] = []
        for outcome, role in outcomes:
            if outcome.variable not in followed.outcomes:
                raise MethodError(f"outcome {outcome.id} is not in dataset `{entry.dataset}`")
            results += self._estimate(ctx, entry, params, followed, outcome, role)
        common.adjust(results, entry.multiplicity, entry.alpha)
        common.emit(ctx, entry, results, ["L-effect-assumptions"])
        return MethodResult(findings=ctx.findings.findings, limits=common.limits_of(["L-effect-assumptions"]))

    def _estimate(
        self,
        ctx: MethodContext,
        entry: PlanEntry,
        params: SyntheticParameters,
        followed: Followed,
        outcome: Any,
        role: Any,
    ) -> list[Result]:
        table, unit = scaled(followed.outcomes[outcome.variable].copy(), outcome)
        entered = np.isfinite(followed.entry)
        start = int(followed.entry[entered].min())
        gap = 0 if params.no_anticipation else reference_period(ctx, entry.dataset, followed, start) - 1
        seen = np.flatnonzero((~np.isnan(table)).any(axis=0))
        before, after = seen[seen < start - gap], seen[seen >= start]
        treated, donors = self._pool(ctx, params, followed, table, entered, before, after)
        limits = Thresholds.model_validate(ctx.pack.advisor.get("thresholds", {}))
        if not len(treated) or len(donors) < limits.min_donors:
            common.withheld(ctx, "no treated place, or too few comparison places, with a complete series")
            return []
        if len(before) < limits.min_pre_periods_synthetic or not len(after):
            common.withheld(ctx, "too few periods before the start")
            return []
        predictors, matched = self._predictors(params, followed, before)
        gaps = synthetic_gaps(table, treated, donors, before, after, predictors)
        found = placebo_test(gaps, seed=ctx.seed, alpha=entry.alpha, draws=params.draws, limits=LIMITS_SHOWN)
        effect = found.effect
        without = self._without_each(table, gaps, predictors)
        checks = self._checks(ctx, entry, params, table, gaps, found, without, predictors)
        rest = [min([*without.values(), effect.value]), max([*without.values(), effect.value])]
        level = table[donors]
        change = table[treated][:, after].mean(axis=1) - table[treated][:, before].mean(axis=1)
        equal = float(change.mean() - (level[:, after].mean(axis=1) - level[:, before].mean(axis=1)).mean())
        weight = gaps.weights.mean(axis=0)
        names = [str(name) for name in followed.units.index]
        observed = table[treated].mean(axis=0)
        columns = [int(c) for c in seen]
        series = [
            {
                "period": followed.labels[c],
                "observed": round(float(observed[c]), 3),
                "comparison": round(float(observed[c] - gaps.average()[c]), 3),
                "difference": round(float(gaps.average()[c]), 3),
                "used": "before" if c in before else "after" if c in after else "left_out",
            }
            for c in columns
        ]
        robustness = {
            "series": {"kind": "synthetic", "start": followed.labels[start], "points": series},
            "weights": [
                {"place": names[int(donors[i])], "weight": round(float(weight[i]), 3)}
                for i in np.argsort(-weight, kind="stable")
                if weight[i] >= 0.0005
            ],
            "placebo_limits": [
                {"limit": limit, "p_value": round(p, 4), "placebos": count}
                for limit, p, count in found.limited
            ],
            "leave_one_out": {"low": round(rest[0], 3), "high": round(rest[1], 3)},
        }
        one = len(treated) == 1
        return [
            Result(
                outcome,
                role,
                effect,
                len(treated),
                len(donors),
                checks,
                {"en": "the treated place", "fr": "le lieu traité"}
                if one
                else {"en": f"the {len(treated)} treated places", "fr": f"les {len(treated)} lieux traités"},
                {"from": followed.labels[int(after[0])], "to": followed.labels[int(after[-1])]},
                unit,
                dict(self.spec.estimand or {}),
                "ATT",
                {"en": "a synthetic control", "fr": "un contrôle synthétique"},
                robustness=robustness,
                counted="places",
                figures=[
                    ("error_before", gaps.rmse(), unit),
                    ("leave_one_out_low", rest[0], unit),
                    ("leave_one_out_high", rest[1], unit),
                    ("placebo_ratio_p_value", found.ratio_p_value, ""),
                ],
                remark=self._remark(gaps, rest),
                note=self._note(matched),
                references=[
                    (
                        {
                            "en": "all comparison places with the same weight",
                            "fr": "tous les lieux de comparaison avec le même poids",
                        },
                        equal,
                    )
                ],
            )
        ]

    @staticmethod
    def _remark(gaps: Gaps, rest: list[float]) -> common.Text:
        used = int((gaps.weights.mean(axis=0) >= 0.0005).sum())
        return {
            "en": f"The comparison is a weighted average of {used} untreated places. When any one of them is "
            f"left out, the estimate stays between {fmt(rest[0])} and {fmt(rest[1])}.",
            "fr": f"La comparaison est une moyenne pondérée de {used} lieux non traités. Quand l'un "
            f"quelconque d'entre eux est retiré, l'estimation reste entre {fmt(rest[0])} et "
            f"{fmt(rest[1])}.",
        }

    @staticmethod
    def _note(matched: common.Text) -> common.Text:
        return {
            "en": f"The interval holds the constant effects that the placebo test does not reject; it is "
            f"open "
            f"when too few untreated places exist to reject any. Weights are chosen on {matched['en']}.",
            "fr": f"L'intervalle contient les effets constants que le test placebo ne rejette pas ; il est "
            f"ouvert quand trop peu de lieux non traités existent pour en rejeter. Les poids sont "
            f"choisis sur {matched['fr']}.",
        }

    def _pool(
        self,
        ctx: MethodContext,
        params: SyntheticParameters,
        followed: Followed,
        table: Array,
        entered: Any,
        before: Index,
        after: Index,
    ) -> tuple[Index, Index]:
        """Treated and comparison places, by rules declared in the plan and counted in the journal."""
        names = np.array([str(name) for name in followed.units.index])
        unknown = sorted(set(params.exclude_places) - set(names[~entered]))
        if unknown:
            raise MethodError(f"`exclude_places` names places that are not untreated places: {unknown}")
        complete = ~np.isnan(table[:, np.r_[before, after]]).any(axis=1)
        kept = ~entered
        counts: dict[str, int | float] = {"untreated": int(kept.sum())}
        kept &= complete
        counts["complete_series"] = int(kept.sum())
        kept &= ~np.isin(names, params.exclude_places)
        counts["not_excluded"] = int(kept.sum())
        for name, (low, high) in params.donor_range.items():
            values = self._before(followed, name, before)
            kept &= (values >= low) & (values <= high)
        counts["in_range"] = int(kept.sum())
        ctx.journal.log(
            "impact",
            self.spec.id,
            "comparison_places",
            "comparison places kept at each rule",
            {"treated": int(entered.sum()), "treated_complete": int((entered & complete).sum()), **counts},
        )
        return np.flatnonzero(entered & complete), np.flatnonzero(kept)

    @staticmethod
    def _before(followed: Followed, name: str, before: Index) -> Array:
        """Mean of a characteristic of each place over the periods before the start."""
        if name not in followed.characteristics:
            raise MethodError(f"`{name}` is not a characteristic of the places")
        values = followed.characteristics[name][:, before]
        known = ~np.isnan(values)
        total = np.where(known, values, 0.0).sum(axis=1)
        return np.asarray(np.where(known.any(axis=1), total / np.maximum(known.sum(axis=1), 1), np.nan))

    def _predictors(
        self, params: SyntheticParameters, followed: Followed, before: Index
    ) -> tuple[Predictors, common.Text]:
        if not params.covariates:
            return Predictors(), {
                "en": "every period before the start",
                "fr": "toutes les périodes avant le début",
            }
        rows = np.vstack([self._before(followed, name, before) for name in params.covariates])
        if np.isnan(rows).any():
            raise MethodError("a characteristic is missing for some places before the start")
        labels = {followed.labels[int(c)]: int(c) for c in before}
        unknown = sorted(set(params.outcome_periods) - set(labels))
        if unknown:
            raise MethodError(f"`outcome_periods` names periods that are not before the start: {unknown}")
        chosen = [labels[p] for p in params.outcome_periods] or [
            int(before[0]),
            int(before[len(before) // 2]),
            int(before[-1]),
        ]
        at = ", ".join(followed.labels[c] for c in chosen)
        listed = ", ".join(params.covariates)
        return Predictors(rows, tuple(chosen)), {
            "en": f"declared characteristics ({listed}) and the outcome in {at}",
            "fr": f"les caractéristiques déclarées ({listed}) et le résultat en {at}",
        }

    @staticmethod
    def _without_each(table: Array, gaps: Gaps, predictors: Predictors) -> dict[int, float]:
        """Estimate when each comparison place that carries weight is left out in turn."""
        out = {}
        for i in np.flatnonzero((gaps.weights > 1e-6).any(axis=0)):
            rest = np.delete(gaps.donors, i)
            out[int(gaps.donors[i])] = synthetic_gaps(
                table, gaps.treated, rest, gaps.before, gaps.after, predictors, placebos=False
            ).value
        return out

    def _checks(
        self,
        ctx: MethodContext,
        entry: PlanEntry,
        params: SyntheticParameters,
        table: Array,
        gaps: Gaps,
        found: Placebo,
        without: dict[int, float],
        predictors: Predictors,
    ) -> list[Diagnostic]:
        effect, outcome = found.effect, table[gaps.treated][:, gaps.before].mean(axis=0)
        mean = abs(float(outcome.mean()))
        at_least, at_most = (lambda v, m: v >= m), (lambda v, m: v <= m)
        flat = mean > 0 and float(outcome.std()) < FLAT * mean
        checks = [
            common.skipped(ctx, "fit")
            if flat
            else common.check(ctx, "fit", fit_index(gaps, table), at_least),
            common.check(ctx, "fit_flat", 100 * gaps.rmse() / mean, at_most)
            if flat
            else common.skipped(ctx, "fit_flat"),
        ]
        if len(gaps.treated) > 1:
            own = [
                1 - float((gaps.table[i, gaps.before] ** 2).mean() / max(table[i, gaps.before].var(), 1e-300))
                for i in gaps.treated
            ]
            checks.append(
                common.check(
                    ctx, "poorly_fitted_places", 100 * float(np.mean(np.less(own, MIN_FIT))), at_most
                )
            )
        else:
            checks.append(common.skipped(ctx, "poorly_fitted_places"))
        # The same procedure with the start moved back to the middle of the earlier window.
        half = len(gaps.before) // 2
        m, places = len(gaps.treated), len(gaps.treated) + len(gaps.donors)
        if half >= FEWEST_PERIODS and comb(places, m) * entry.alpha >= 1:
            earlier = synthetic_gaps(
                table, gaps.treated, gaps.donors, gaps.before[:half], gaps.before[half:], predictors
            )
            p = placebo_test(earlier, seed=ctx.seed, alpha=entry.alpha, draws=params.draws).effect.p_value
            checks.append(common.check(ctx, "placebo_in_time", p, at_least))
        else:
            checks.append(common.skipped(ctx, "placebo_in_time"))
        detected = not effect.low <= 0 <= effect.high
        moved = [
            v
            for v in without.values()
            if not effect.low <= v <= effect.high or (detected and v * effect.value <= 0)
        ]
        checks.append(common.check(ctx, "leave_one_out", len(moved), at_most))
        checks.append(common.check(ctx, "largest_weight", float(gaps.weights.mean(axis=0).max()), at_most))
        return checks
