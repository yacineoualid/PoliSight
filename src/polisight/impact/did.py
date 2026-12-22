"""Difference in differences, one entry date (docs/SPEC_PHASE2.md, section 9.4).

Works on a unit panel, or on units whose outcome is recorded once before and once after
entry (the comparison units may then come from a declared pool).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict

from polisight.advisor.facts import Facts, dataset_facts
from polisight.evaluation.plan import PlanEntry
from polisight.impact import common
from polisight.impact.common import Result
from polisight.impact.experiment import balance_rows
from polisight.impact.longitudinal import (
    NO_ANTICIPATION,
    NO_INTERFERENCE,
    PARALLEL_TRENDS,
    PRE_TREND_TEXTS,
    Array,
    Codes,
    Followed,
    Long,
    codes_of,
    event_study,
    load_panel,
    panel_subgroups,
    reference_period,
    scaled,
    trends_before,
    without_trend,
)
from polisight.impact.matching import adjusted
from polisight.impact.panel import group_time, pre_trend_redrawn, two_way, wild_bootstrap
from polisight.impact.randomisation import randomisation_test
from polisight.impact.weighting import Effect, OverlapError
from polisight.methods.context import MethodContext, MethodError
from polisight.methods.spec import Assumption, DiagnosticSpec, MethodResult, MethodSpec, Requirement

MIN_CLUSTERS, MIN_TREATED_CLUSTERS, FEWEST_CLUSTERS = 30, 10, 6
# Under this many clusters in a group, the bootstrap hardly ever rejects: with 2 or 3 treated places
# among 40 it announced a true effect in 0 to 47 % of simulated studies, a redraw in 67 to 82 %.
FEW_IN_A_GROUP = 5


REDRAWN: common.Text = {
    "en": "Very few clusters are in one of the groups: the interval comes from drawing again which clusters "
    "are "
    "treated, and takes their outcomes to vary to the same extent.",
    "fr": "L'un des groupes compte très peu de grappes : l'intervalle vient d'un nouveau tirage des grappes "
    "traitées, et suppose que leurs résultats varient dans la même mesure.",
}


class DidParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    covariates: list[str] = []  # measured before entry; the estimate is then doubly robust
    earlier: dict[str, str] = {}  # indicator -> its measure before entry (units without a panel)
    no_anticipation: bool = False  # keep the periods between announcement and start
    trim: tuple[float, float] = (0.05, 0.95)
    draws: int = 9999


class DifferenceInDifferences:
    spec = MethodSpec(
        id="impact.did",
        version="1.0.0",
        family="impact",
        title={"en": "Difference in differences", "fr": "Différence de différences"},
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
            Requirement(
                shape="unit_cross_section",
                roles=frozenset({"outcome", "treatment"}),
                optional_roles=frozenset({"covariate", "equity_dimension", "entry_period", "cluster"}),
            ),
            Requirement(shape="unit_cross_section", roles=frozenset({"outcome", "covariate"}), registry=True),
        ),
        finding_kinds=frozenset({"impact_estimate", "impact_subgroup"}),
        needs_locked_plan=True,
        assignment=frozenset({"place_based", "phased_rollout", "application_and_selection", "undeclared"}),
        estimand={
            "en": "average effect on the units that entered, over the periods after entry",
            "fr": "effet moyen sur les unités entrées, sur les périodes après l'entrée",
        },
        assumptions=(
            Assumption("parallel_trends", PARALLEL_TRENDS, "partly", ("pre_trend", "pre_trend_notice")),
            Assumption("no_anticipation", NO_ANTICIPATION, "no"),
            Assumption("no_interference", NO_INTERFERENCE, "no"),
            Assumption(
                "same_measure",
                {
                    "en": "The outcome is measured in the same way in both groups and in every period.",
                    "fr": "Le résultat est mesuré de la même façon dans les deux groupes et à chaque "
                    "période.",
                },
                "no",
            ),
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
                "periods_before", PRE_TREND_TEXTS["periods_before"], {"min": 2.0}, "warning", "statistical"
            ),
            DiagnosticSpec(
                "balance",
                {
                    "en": "largest standardised difference of a characteristic after weighting",
                    "fr": "plus grand écart standardisé d'une caractéristique après pondération",
                },
                {"max": 0.25},
                "not_credible",
                "statistical",
            ),
            DiagnosticSpec(
                "support",
                {
                    "en": "share of the units that entered and have comparable units, in %",
                    "fr": "part des unités entrées qui ont des unités comparables, en %",
                },
                {"min": 50.0},
                "not_credible",
                "statistical",
            ),
            DiagnosticSpec(
                "estimators_agree",
                {
                    "en": "distance between the estimates with and without the characteristics, in "
                    "half-widths "
                    "of the interval",
                    "fr": "distance entre les estimations avec et sans les caractéristiques, en "
                    "demi-largeurs de "
                    "l'intervalle",
                },
                {"max": 1.0},
                "warning",
                "robustness",
            ),
        ),
        limits=("L-effect-assumptions", "L-effect-missing-outcome"),
        parameters=DidParameters,
    )

    def run(self, ctx: MethodContext, params: BaseModel) -> MethodResult:
        assert isinstance(params, DidParameters)
        entry = common.planned_entry(ctx)
        common.check_covariates(ctx, entry.dataset, params.covariates)
        panel = ctx.pack.datasets[entry.dataset].shape in ("unit_panel", "place_panel")
        followed, facts = (self._panel if panel else self._twice)(ctx, entry, params)
        common.require_feasible(ctx, self.spec.id, facts)
        outcomes: list[tuple[Any, Any]] = [
            (ctx.pack.evaluation.indicator(str(entry.primary_outcome)), "primary"),
            *((ctx.pack.evaluation.indicator(i), "secondary") for i in entry.secondary_outcomes),
        ]
        results: list[Result] = []
        missing = False
        for outcome, role in outcomes:
            if outcome.variable not in followed.outcomes:
                raise MethodError(
                    f"outcome {outcome.id} is not recorded before and after entry in "
                    f"dataset `{entry.dataset}`"
                )
            missing |= bool(np.isnan(followed.outcomes[outcome.variable]).any())
            results += self._estimate(ctx, entry, params, followed, outcome, role, None, "")
            if role == "primary":
                for name, level, mask in panel_subgroups(ctx, entry.dataset, followed, entry.subgroups):
                    kept = params.model_copy(
                        update={"covariates": [c for c in params.covariates if c != name]}
                    )
                    results += self._estimate(
                        ctx,
                        entry,
                        kept,
                        followed.restrict(mask),
                        outcome,
                        "subgroup",
                        {"en": f"{name}: {level}", "fr": f"{name} : {level}"},
                        f"{name}={level}",
                    )
        common.adjust(results, entry.multiplicity, entry.alpha)
        common.test_difference(results)
        ids = ["L-effect-assumptions", *(["L-effect-missing-outcome"] if missing else [])]
        common.emit(ctx, entry, results, ids)
        return MethodResult(findings=ctx.findings.findings, limits=common.limits_of(ids))

    @staticmethod
    def _panel(ctx: MethodContext, entry: PlanEntry, params: DidParameters) -> tuple[Followed, Facts]:
        return load_panel(ctx, entry), dataset_facts(ctx.pack, ctx.run_dir, entry.dataset)

    @staticmethod
    def _twice(ctx: MethodContext, entry: PlanEntry, params: DidParameters) -> tuple[Followed, Facts]:
        """Units with one measure before entry and one after, as a panel of two periods."""
        data = ctx.pack.datasets[entry.dataset]
        late = sorted(set(params.earlier.values()) & set(data.measured_after))
        if late:
            raise MethodError(f"the measure before entry is declared as measured after it: {late}")
        needed = [
            i for i in (str(entry.primary_outcome), *entry.secondary_outcomes) if i not in params.earlier
        ]
        if needed:
            raise MethodError(f"`earlier` names no measure before entry for {needed}")
        period = data.one("entry_period")
        covariates = [c for c in params.covariates if c != period]
        sample = common.load_sample(
            ctx, entry, list(dict.fromkeys([*covariates, *params.earlier.values()])), allow_pool=True
        )
        frame, treated = sample.frame, sample.frame["_t"].to_numpy(dtype=float)
        if period:  # compared within the entry period: a category, not a trend
            frame[period] = frame[period].map(lambda v: f"{v:g}" if isinstance(v, float) else str(v))
        outcomes = {}
        for indicator, _ in sample.outcomes:
            pair = frame[[params.earlier[indicator.id], indicator.variable]]
            values = pair.astype(float).to_numpy(dtype=float).copy()
            values[np.isnan(values).any(axis=1)] = np.nan
            outcomes[indicator.variable] = values
        cluster = data.one("cluster")
        first = common.period_of_units(ctx, frame, entry.dataset)
        followed = Followed(
            frame,
            outcomes,
            {},
            np.where(treated == 1, 1.0, np.inf),
            codes_of(frame[cluster].astype(str)) if cluster else None,
            ["before", " to ".join(v for v in first.values() if v)],
            0,
        )
        known = ~np.isnan(outcomes[sample.outcomes[0][0].variable]).any(axis=1)
        facts = replace(
            dataset_facts(ctx.pack, ctx.run_dir, entry.dataset),
            comparison_units=True,
            n_treated=int((known & (treated == 1)).sum()),
            n_comparison=int((known & (treated == 0)).sum()),
            outcome_before=True,
            outcome_after=True,
            pre_periods=1,
            post_periods=1,
            entry_dates=1,
        )
        return followed, facts

    def _estimate(
        self,
        ctx: MethodContext,
        entry: PlanEntry,
        params: DidParameters,
        followed: Followed,
        outcome: Any,
        role: Any,
        group: common.Text | None,
        group_id: str,
    ) -> list[Result]:
        table, unit = scaled(followed.outcomes[outcome.variable].copy(), outcome)
        entered = ~np.isinf(followed.entry)
        if not entered.any():
            common.withheld(ctx, "no treated unit")
            return []
        start = int(followed.entry[entered].min())
        waits = len(followed.labels) > 2 and not params.no_anticipation
        reference = reference_period(ctx, entry.dataset, followed, start) if waits else 1
        if reference > 1:  # between announcement and start: neither before nor after
            table[:, start - reference + 1 : start] = np.nan
        before, after = table[:, : start - reference + 1], table[:, start:]
        used = (~np.isnan(before)).any(axis=1) & (~np.isnan(after)).any(axis=1)
        n_t, n_c = int((used & entered).sum()), int((used & ~entered).sum())
        if min(n_t, n_c) < (2 if followed.places else common.MIN_ARM):
            common.withheld(ctx, "fewer than the minimum number of units in a group")
            return []
        table, start_of = table[used], followed.entry[used]
        clusters = (
            codes_of(followed.cluster[used])
            if followed.cluster is not None
            else np.arange(int(used.sum()), dtype=np.int64)
        )
        total, treated_clusters = len(np.unique(clusters)), len(np.unique(clusters[start_of == start]))
        smaller = min(treated_clusters, total - treated_clusters)
        if smaller < 2:
            common.withheld(ctx, "fewer than two clusters in a group")
            return []
        rows = Long.of(table, start_of, clusters)
        fit = two_way(
            rows.y, (rows.period >= rows.entry).astype(float)[:, None], rows.unit, rows.period, rows.cluster
        )
        few = total < MIN_CLUSTERS or treated_clusters < MIN_TREATED_CLUSTERS
        note: common.Text | None = None
        if total < FEWEST_CLUSTERS or smaller < FEW_IN_A_GROUP:
            effect, note = self._redrawn(ctx, entry, params, table, start_of, clusters), REDRAWN
        elif few:
            effect = wild_bootstrap(fit, seed=ctx.seed, alpha=entry.alpha, draws=params.draws)
        else:
            effect = fit.effect(np.ones(1), entry.alpha)

        least = 1 if followed.places else ctx.min_cell
        by_period = group_time(table, start_of, clusters, reference=reference, min_units=least)
        redraw = note is not None or (few and followed.places)
        checks, remark = trends_before(
            ctx,
            by_period,
            reference,
            self._trend_redrawn(ctx, table[:, : start - reference + 1], start_of, clusters)
            if redraw
            else None,
        )
        columns = int((~np.isnan(table[:, :start])).any(axis=0).sum())
        checks.append(common.check(ctx, "periods_before", columns, lambda v, m: v >= m))
        robustness: dict[str, Any] = {}
        if len(followed.labels) > 2:
            robustness["event_study"] = event_study(by_period, reference, entry.alpha)
        references: list[tuple[common.Text, float]] = [
            (
                {
                    "en": "difference between the groups after entry only",
                    "fr": "écart entre les groupes après l'entrée seulement",
                },
                self._after_only(table, start_of, start),
            )
        ]
        straight = without_trend(by_period, reference)
        if straight is not None:
            references.append(
                (
                    {
                        "en": "estimate less a straight line through the earlier periods",
                        "fr": "estimation moins une droite passant par les périodes antérieures",
                    },
                    straight,
                )
            )
        label: common.Text = {"en": "difference in differences", "fr": "différence de différences"}
        if params.covariates:
            found = self._with_covariates(
                ctx,
                entry,
                params,
                followed.units[used],
                table,
                start_of,
                start,
                None if followed.cluster is None else clusters,
            )
            if found is None:
                return []
            plain = effect.value
            effect, more, balance, n_t, n_c = found
            half = (effect.high - effect.low) / 2
            checks += [
                *more,
                common.check(ctx, "estimators_agree", abs(plain - effect.value) / half, lambda v, m: v <= m),
            ]
            robustness["balance"] = balance
            references.append(
                (
                    {
                        "en": "difference in differences without the characteristics",
                        "fr": "différence de différences sans les caractéristiques",
                    },
                    plain,
                )
            )
            label = {
                "en": "difference in differences (doubly robust)",
                "fr": "différence de différences (doublement robuste)",
            }
        return [
            Result(
                outcome,
                role,
                effect,
                n_t,
                n_c,
                checks,
                {
                    "en": "the treated places, each counting the same",
                    "fr": "les lieux traités, chacun comptant autant",
                }
                if followed.places
                else {
                    "en": "the units that entered and are recorded before and after",
                    "fr": "les unités entrées et enregistrées avant et après",
                },
                self._period(followed.labels, start),
                unit,
                dict(self.spec.estimand or {}),
                "ATT",
                label,
                group,
                group_id,
                robustness=robustness,
                remark=remark,
                note=note,
                references=references,
                counted="places" if followed.places else "units",
            )
        ]

    @staticmethod
    def _trend_redrawn(ctx: MethodContext, before: Array, start_of: Array, clusters: Codes) -> float | None:
        seen = np.flatnonzero(~np.isnan(before).all(axis=0))
        whole = ~np.isnan(before[:, seen]).any(axis=1)
        treated = np.isfinite(start_of[whole]).astype(float)
        if len(seen) < 2 or not 0 < treated.sum() < len(treated):
            return None
        codes = codes_of(clusters[whole])
        return pre_trend_redrawn(before[whole][:, seen], treated, codes, len(seen) - 1, seed=ctx.seed)

    @staticmethod
    def _redrawn(
        ctx: MethodContext,
        entry: PlanEntry,
        params: DidParameters,
        table: Array,
        start_of: Array,
        clusters: Codes,
    ) -> Effect:
        """Change of each unit, with the treated clusters drawn again among all of them."""
        observed = np.flatnonzero(~np.isnan(table).all(axis=0))
        whole = ~np.isnan(table[:, observed]).any(axis=1)
        start = start_of[np.isfinite(start_of)].min()
        if not whole.all():
            ctx.journal.log(
                "impact",
                ctx.spec.id,
                "incomplete_series",
                "rows without every period left out of the randomisation test",
                {"rows_dropped": int((~whole).sum()), "rows_kept": int(whole.sum())},
            )
        after, before = observed[observed >= start], observed[observed < start]
        change = table[whole][:, after].mean(axis=1) - table[whole][:, before].mean(axis=1)
        treated = np.isfinite(start_of[whole]).astype(float)
        size = len(change)
        return randomisation_test(
            change,
            treated,
            np.ones((size, 1)),
            clusters[whole].astype(float),
            np.zeros(size),
            seed=ctx.seed,
            draws=min(params.draws, 4999),
            alpha=entry.alpha,
        )

    @staticmethod
    def _period(labels: list[str], start: int) -> dict[str, str]:
        if len(labels) == 2:  # two measures: the entry periods, already in words
            first, _, last = labels[1].partition(" to ")
            return {"from": first, "to": last}
        return {"from": labels[start], "to": labels[-1]}

    @staticmethod
    def _after_only(table: Array, entry: Array, start: int) -> float:
        level = np.nanmean(table[:, start:], axis=1)
        return float(level[entry == start].mean() - level[entry != start].mean())

    @staticmethod
    def _with_covariates(
        ctx: MethodContext,
        entry: PlanEntry,
        params: DidParameters,
        units: Any,
        table: Array,
        start_of: Array,
        start: int,
        clusters: Codes | None,
    ) -> Any:
        """Doubly robust estimate on the change of each unit, inside common support."""
        observed = ~np.isnan(table).all(axis=0)
        whole = (
            ~np.isnan(table[:, observed]).any(axis=1)
            & units[params.covariates].notna().all(axis=1).to_numpy()
        )
        periods = np.arange(table.shape[1])
        before, after = observed & (periods < start), observed & (periods >= start)
        change = table[whole][:, after].mean(axis=1) - table[whole][:, before].mean(axis=1)
        t, frame = (start_of[whole] == start).astype(float), units[whole]
        if min(t.sum(), (1 - t).sum()) < common.MIN_ARM:
            common.withheld(ctx, "fewer than the minimum number of units with every period")
            return None
        try:
            found = adjusted(
                change,
                t,
                frame,
                params.covariates,
                min_cell=ctx.min_cell,
                trim=params.trim,
                clusters=None if clusters is None else clusters[whole].astype(float),
                alpha=entry.alpha,
            )
        except OverlapError as exc:
            raise MethodError(str(exc)) from exc
        if found is None:
            common.withheld(ctx, "fewer than the minimum number of units have comparable units")
            return None
        kept, p = found.kept, found.probability
        weights = (1 - t[kept]) * p / (1 - p)
        before_rows = balance_rows(frame[kept], t[kept], params.covariates, None)
        after_rows = balance_rows(frame[kept], t[kept], params.covariates, weights)
        balance = [
            {"variable": name, "before": round(b, 3), "after": round(a, 3)}
            for (name, b), (_, a) in zip(before_rows, after_rows, strict=True)
        ]
        checks = [
            common.check(ctx, "balance", max(abs(a) for _, a in after_rows), lambda v, m: v <= m),
            common.check(ctx, "support", found.support, lambda v, m: v >= m),
        ]
        return (found.effects["doubly_robust"], checks, balance, int(t[kept].sum()), int((1 - t[kept]).sum()))
