"""Staggered entry (docs/SPEC_PHASE2.md, section 9.5).

The primary estimate fits unit and period effects on untreated observations only. A
second estimator, cohort by period, gives the event study and has to agree. The usual
two-way regression is shown as a reference and is never the estimate.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict

from polisight.advisor.facts import dataset_facts
from polisight.evaluation.plan import PlanEntry
from polisight.impact import common
from polisight.impact.common import Result
from polisight.impact.longitudinal import (
    NO_ANTICIPATION,
    NO_INTERFERENCE,
    PARALLEL_TRENDS,
    PRE_TREND_TEXTS,
    Array,
    Followed,
    Long,
    codes_of,
    event_study,
    load_panel,
    panel_subgroups,
    scaled,
    trends_before,
)
from polisight.impact.panel import group_time, two_stage, two_way
from polisight.methods.context import MethodContext, MethodError
from polisight.methods.spec import Assumption, DiagnosticSpec, MethodResult, MethodSpec, Requirement

FEWEST_CLUSTERS = 10


class StaggeredParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    horizon: int | None = None  # periods after entry that the estimate covers; all when not given
    anticipation: int = 0  # periods before entry in which units may already react


class Staggered:
    spec = MethodSpec(
        id="impact.staggered",
        version="1.0.0",
        family="impact",
        title={"en": "Staggered entry", "fr": "Entrées échelonnées"},
        answers=frozenset({"effect_on_outcome", "effect_heterogeneity", "persistence"}),
        requires=(
            Requirement(
                shape="unit_panel",
                roles=frozenset({"unit_id", "period", "outcome", "treatment_start"}),
                optional_roles=frozenset({"treatment", "cluster", "covariate", "equity_dimension"}),
            ),
            Requirement(shape="unit_panel", roles=frozenset({"unit_id", "period", "outcome", "treatment"})),
            Requirement(
                shape="place_panel",
                roles=frozenset({"place_id", "period", "outcome", "treatment_start"}),
                optional_roles=frozenset({"treatment", "covariate", "population"}),
            ),
            Requirement(shape="place_panel", roles=frozenset({"place_id", "period", "outcome", "treatment"})),
        ),
        finding_kinds=frozenset({"impact_estimate", "impact_subgroup"}),
        needs_locked_plan=True,
        assignment=frozenset({"phased_rollout", "undeclared"}),
        estimand={
            "en": "average effect over the periods after entry, on the units that entered",
            "fr": "effet moyen sur les périodes après l'entrée, pour les unités entrées",
        },
        assumptions=(
            Assumption("parallel_trends", PARALLEL_TRENDS, "partly", ("pre_trend", "pre_trend_notice")),
            Assumption("no_anticipation", NO_ANTICIPATION, "no"),
            Assumption("no_interference", NO_INTERFERENCE, "no"),
        ),
        diagnostics=(
            DiagnosticSpec(
                "pre_trend", PRE_TREND_TEXTS["pre_trend"], {"min": 0.05}, "not_credible", "statistical"
            ),
            DiagnosticSpec(
                "pre_trend_notice",
                PRE_TREND_TEXTS["pre_trend_notice"],
                {"min": 0.10},
                "warning",
                "statistical",
            ),
            DiagnosticSpec(
                "clusters_by_cohort",
                {
                    "en": "smallest number of clusters that entered at the same date",
                    "fr": "plus petit nombre de grappes entrées à la même date",
                },
                {"min": 2.0},
                "warning",
                "statistical",
            ),
            DiagnosticSpec(
                "estimators_agree",
                {
                    "en": "distance between the two estimators, in half-widths of the interval",
                    "fr": "distance entre les deux estimateurs, en demi-largeurs de l'intervalle",
                },
                {"max": 1.0},
                "not_credible",
                "robustness",
            ),
        ),
        limits=("L-effect-assumptions", "L-effect-missing-outcome"),
        parameters=StaggeredParameters,
    )

    def run(self, ctx: MethodContext, params: BaseModel) -> MethodResult:
        assert isinstance(params, StaggeredParameters)
        entry = common.planned_entry(ctx)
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
            results += self._estimate(ctx, entry, params, followed, outcome, role, None, "")
            if role == "primary":
                for name, level, mask in panel_subgroups(ctx, entry.dataset, followed, entry.subgroups):
                    results += self._estimate(
                        ctx,
                        entry,
                        params,
                        followed.restrict(mask),
                        outcome,
                        "subgroup",
                        {"en": f"{name}: {level}", "fr": f"{name} : {level}"},
                        f"{name}={level}",
                    )
        common.adjust(results, entry.multiplicity, entry.alpha)
        common.test_difference(results)
        missing = any(np.isnan(followed.outcomes[o.variable]).any() for o, _ in outcomes)
        ids = ["L-effect-assumptions", *(["L-effect-missing-outcome"] if missing else [])]
        common.emit(ctx, entry, results, ids)
        return MethodResult(findings=ctx.findings.findings, limits=common.limits_of(ids))

    def _estimate(
        self,
        ctx: MethodContext,
        entry: PlanEntry,
        params: StaggeredParameters,
        followed: Followed,
        outcome: Any,
        role: Any,
        group: common.Text | None,
        group_id: str,
    ) -> list[Result]:
        table, unit = scaled(followed.outcomes[outcome.variable].copy(), outcome)
        starts, reference = followed.entry, params.anticipation + 1
        column = np.arange(table.shape[1], dtype=float)
        since = column[None, :] - starts[:, None]  # -inf for units never treated
        if params.anticipation:
            table[(since < 0) & (since >= -params.anticipation)] = np.nan
        if params.horizon is not None:
            table[since > params.horizon] = np.nan
        least, arm = (2, 2) if followed.places else (ctx.min_cell, common.MIN_ARM)
        table = self._comparable(table, since, least)
        used = (~np.isnan(table)).any(axis=1)
        table, starts, since = table[used], starts[used], since[used]
        seen = ~np.isnan(table)
        n_t = int((seen & (since >= 0)).any(axis=1).sum())
        never = np.isinf(starts)
        n_c = (
            int((seen & (since < 0)).any(axis=1).sum()) - n_t
            if never.any()
            else int((seen & (since < 0)).any(axis=1).sum())
        )
        if min(n_t, n_c) < arm:
            common.withheld(ctx, "fewer than the minimum number of units in a group")
            return []
        clusters = (
            codes_of(followed.cluster[used])
            if followed.cluster is not None
            else np.arange(int(used.sum()), dtype=np.int64)
        )
        if len(np.unique(clusters)) < FEWEST_CLUSTERS:
            common.withheld(ctx, f"fewer than {FEWEST_CLUSTERS} clusters")
            return []
        rows = Long.of(table, starts, clusters)
        treated = (rows.period >= rows.entry).astype(float)
        periods = codes_of(rows.period)
        main = two_stage(rows.y, treated, rows.unit, periods, rows.cluster, rows.entry)
        effect = main.effect(np.ones(1), entry.alpha)
        never_only = int(never.sum()) >= arm and len(np.unique(clusters[never])) >= 2
        by_period = group_time(
            table,
            starts,
            clusters,
            reference=reference,
            min_units=1 if followed.places else least,
            horizon=params.horizon,
            never_only=never_only,
        )
        checks, remark = trends_before(ctx, by_period, reference)
        per_cohort = [len(np.unique(clusters[starts == s])) for s in np.unique(starts)]
        checks.append(common.check(ctx, "clusters_by_cohort", min(per_cohort), lambda v, m: v >= m))
        half = (effect.high - effect.low) / 2
        other = float(by_period.overall.value[0])
        checks.append(
            common.check(ctx, "estimators_agree", abs(other - effect.value) / half, lambda v, m: v <= m)
        )
        naive = two_way(rows.y, treated[:, None], rows.unit, periods, rows.cluster)
        references: list[tuple[common.Text, float]] = [
            ({"en": "cohort-by-period estimator", "fr": "estimateur par cohorte et période"}, other),
            (
                {
                    "en": "two-way fixed effects, biased when effects differ between cohorts or over time",
                    "fr": "effets fixes unité et période, biaisé quand les effets diffèrent entre cohortes "
                    "ou dans "
                    "le temps",
                },
                float(naive.beta[0]),
            ),
        ]
        comparison: common.Text = (
            {
                "en": "Units that never entered are the comparison of the event study.",
                "fr": "Les unités jamais entrées servent de comparaison à l'étude par période.",
            }
            if never_only
            else {
                "en": "Units not yet entered are the comparison: effects are read only until the last cohort "
                "enters.",
                "fr": "Les unités pas encore entrées servent de comparaison : les effets ne sont lus que "
                "jusqu'à "
                "l'entrée de la dernière cohorte.",
            }
        )
        first = int(starts[~never].min())
        last = int(np.nonzero(seen.any(axis=0))[0].max())
        return [
            Result(
                outcome,
                role,
                effect,
                n_t,
                n_c,
                checks,
                {
                    "en": "the places treated during the period observed, each counting the same",
                    "fr": "les lieux traités pendant la période observée, chacun comptant autant",
                }
                if followed.places
                else {
                    "en": "the units that entered during the period observed",
                    "fr": "les unités entrées pendant la période observée",
                },
                {"from": followed.labels[first], "to": followed.labels[last]},
                unit,
                dict(self.spec.estimand or {}),
                "ATT",
                {"en": "a staggered-entry design", "fr": "un plan à entrées échelonnées"},
                group,
                group_id,
                robustness={"event_study": event_study(by_period, reference, entry.alpha)},
                remark=remark,
                note=comparison,
                counted="places" if followed.places else "units",
                references=references,
            )
        ]

    @staticmethod
    def _comparable(table: Array, since: Array, min_units: int) -> Array:
        """Drop what has no untreated comparison: units already treated at their first period, and
        periods in which fewer than the minimum number of units are untreated."""
        table = table.copy()
        while True:
            seen = ~np.isnan(table)
            free = seen & (since < 0)
            alone = seen.any(axis=1) & ~free.any(axis=1)
            closed = seen.any(axis=0) & (free.sum(axis=0) < min_units)
            if not alone.any() and not closed.any():
                return table
            table[alone] = np.nan
            table[:, closed] = np.nan
