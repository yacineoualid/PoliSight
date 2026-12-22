"""Interrupted time series (docs/SPEC_PHASE2.md, sections 9.8 and 22)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict

from polisight.advisor.facts import CYCLE, dataset_facts
from polisight.advisor.thresholds import Thresholds
from polisight.evaluation.plan import PlanEntry
from polisight.impact import common
from polisight.impact.common import Result, fmt
from polisight.impact.longitudinal import NO_ANTICIPATION, Array, load_panel
from polisight.impact.segmented import Design, Index, SeriesFit, fit_series, season_terms
from polisight.methods.context import MethodContext, MethodError
from polisight.methods.spec import Assumption, DiagnosticSpec, MethodResult, MethodSpec, Requirement
from polisight.prep.datasets import DatasetError, period_of, to_periods

UNTREATED = "untreated_places"
OUTLIER = 4.0  # robust standard deviations


class SeriesParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # A covariate of the series that the policy does not reach; on places, `untreated_places`.
    comparison: str | None = None
    comparison_as: Literal["difference", "regressor"] = "difference"
    transition: tuple[str, str] | None = None  # periods of phase-in, left out of both segments
    no_anticipation: bool = False  # keep the periods between announcement and start


@dataclass(frozen=True)
class Series:
    ordinal: Index
    outcomes: dict[str, Array]
    comparison: dict[str, Array]  # by outcome
    frequency: str
    label: Any  # ordinal -> text


class InterruptedSeries:
    spec = MethodSpec(
        id="impact.its",
        version="1.0.0",
        family="impact",
        title={"en": "Interrupted time series", "fr": "Série chronologique interrompue"},
        answers=frozenset({"effect_on_outcome", "persistence"}),
        requires=(
            Requirement(
                shape="time_series",
                roles=frozenset({"period", "outcome"}),
                optional_roles=frozenset({"covariate"}),
            ),
            Requirement(
                shape="place_panel",
                roles=frozenset({"place_id", "period", "outcome", "treatment_start"}),
                optional_roles=frozenset({"treatment", "covariate", "population"}),
            ),
        ),
        finding_kinds=frozenset({"impact_estimate"}),
        needs_locked_plan=True,
        assignment=frozenset({"universal", "place_based", "undeclared"}),
        estimand={
            "en": "average difference between the observed series and its projection from the earlier "
            "trend, over "
            "the periods after the start",
            "fr": "écart moyen entre la série observée et sa projection selon la tendance antérieure, sur "
            "les "
            "périodes après le début",
        },
        assumptions=(
            Assumption(
                "trend_continues",
                {
                    "en": "Without the policy, the earlier level, trend and seasons would have continued.",
                    "fr": "Sans le dispositif, le niveau, la tendance et les saisons antérieurs se seraient "
                    "poursuivis.",
                },
                "partly",
                ("placebo_break",),
            ),
            Assumption(
                "nothing_else",
                {
                    "en": "Nothing else changed the outcome at the same date.",
                    "fr": "Rien d'autre n'a modifié le résultat à la même date.",
                },
                "no",
            ),
            Assumption(
                "same_measure",
                {
                    "en": "The outcome is measured in the same way over the whole series.",
                    "fr": "Le résultat est mesuré de la même façon sur toute la série.",
                },
                "no",
            ),
            Assumption("no_anticipation", NO_ANTICIPATION, "no"),
            Assumption(
                "comparison_unaffected",
                {
                    "en": "The policy did not change the comparison series, which meets the same outside "
                    "shocks.",
                    "fr": "Le dispositif n'a pas modifié la série de comparaison, qui subit les mêmes chocs "
                    "extérieurs.",
                },
                "no",
            ),
        ),
        diagnostics=(
            DiagnosticSpec(
                "placebo_break",
                {
                    "en": "test of a break in the middle of the earlier window, when there was none "
                    "(p-value)",
                    "fr": "test d'une rupture au milieu de la fenêtre antérieure, où il n'y en avait pas "
                    "(valeur p)",
                },
                {"min": 0.05},
                "not_credible",
                "statistical",
            ),
            DiagnosticSpec(
                "left_over",
                {
                    "en": "test of dependence that the model does not capture (p-value)",
                    "fr": "test d'une dépendance que le modèle ne capte pas (valeur p)",
                },
                {"min": 0.05},
                "warning",
                "statistical",
            ),
            DiagnosticSpec(
                "outliers",
                {
                    "en": "periods far from the model, kept in the estimate",
                    "fr": "périodes éloignées du modèle, conservées dans l'estimation",
                },
                {"max": 0.0},
                "warning",
                "robustness",
            ),
        ),
        limits=("L-effect-assumptions", "L-its-no-comparison", "L-its-season"),
        parameters=SeriesParameters,
    )

    def run(self, ctx: MethodContext, params: BaseModel) -> MethodResult:
        assert isinstance(params, SeriesParameters)
        entry = common.planned_entry(ctx)
        if entry.subgroups:
            raise MethodError("one series has no subgroups")
        common.require_feasible(ctx, self.spec.id, dataset_facts(ctx.pack, ctx.run_dir, entry.dataset))
        series = self._load(ctx, entry, params)
        outcomes: list[tuple[Any, Any]] = [
            (ctx.pack.evaluation.indicator(str(entry.primary_outcome)), "primary"),
            *((ctx.pack.evaluation.indicator(i), "secondary") for i in entry.secondary_outcomes),
        ]
        results: list[Result] = []
        limits, seasons = common.limits_of(["L-effect-assumptions"]), True
        for outcome, role in outcomes:
            if outcome.variable not in series.outcomes:
                raise MethodError(f"outcome {outcome.id} is not in dataset `{entry.dataset}`")
            found, modelled = self._estimate(ctx, entry, params, series, outcome, role)
            results += found
            seasons &= modelled
        if params.comparison is None:
            limits += common.limits_of(["L-its-no-comparison"])
        if not seasons:
            limits += common.limits_of(["L-its-season"])
        limits += self._events(ctx, series)
        common.adjust(results, entry.multiplicity, entry.alpha)
        common.emit(ctx, entry, results, [limit["id"] for limit in limits])
        return MethodResult(findings=ctx.findings.findings, limits=limits)

    @staticmethod
    def _events(ctx: MethodContext, series: Series) -> list[dict[str, Any]]:
        """Every declared event inside the window, by date and text: the design cannot separate it."""
        first, last = int(series.ordinal.min()), int(series.ordinal.max())
        out = []
        for i, event in enumerate(ctx.pack.policy.concurrent_events, start=1):
            if first <= period_of(event.date, series.frequency).ordinal <= last:
                en = event.text.get("en") or next(iter(event.text.values()), "")
                fr = event.text.get("fr") or en
                out.append(
                    {
                        "id": f"L-event-{i}",
                        "raised_by": "impact design",
                        "family": "method",
                        "limit": f"{event.date.isoformat()}: {en} The series cannot separate this event "
                        f"from the "
                        f"policy.",
                        "limit_fr": f"{event.date.isoformat()} : {fr} La série ne permet pas de séparer cet "
                        f"événement du dispositif.",
                    }
                )
        return out

    @staticmethod
    def _load(ctx: MethodContext, entry: PlanEntry, params: SeriesParameters) -> Series:
        spec = ctx.pack.datasets[entry.dataset]
        assert spec.period is not None
        frequency, names = spec.period.frequency, spec.many("outcome")
        comparison: dict[str, Array] = {}
        if spec.shape == "place_panel":
            if params.comparison not in (None, UNTREATED):
                raise MethodError(f"on places, the comparison series is `{UNTREATED}`")
            followed = load_panel(ctx, entry)
            entered = np.isfinite(followed.entry)
            outcomes = {}
            for name in names:
                table = followed.outcomes[name]
                seen = ~np.isnan(table).all(axis=0)
                whole = ~np.isnan(table[:, seen]).any(axis=1)
                if not (whole & entered).any():
                    raise MethodError("no treated place has a complete series")
                outcomes[name] = table[whole & entered].mean(axis=0)
                if params.comparison:
                    if not (whole & ~entered).any():
                        raise MethodError("no untreated place has a complete series")
                    comparison[name] = table[whole & ~entered].mean(axis=0)
            ordinal = followed.first + np.arange(len(followed.labels), dtype=np.int64)
        else:
            if params.comparison is not None and params.comparison not in spec.many("covariate"):
                raise MethodError(f"`{params.comparison}` is not a covariate of dataset `{entry.dataset}`")
            table_of = ctx.dataset(
                entry.dataset, [r for r in spec.roles if r in ("period", "outcome", "covariate")]
            )
            when = to_periods(table_of[str(spec.one("period"))], frequency).map(lambda p: p.ordinal)
            table_of = table_of.iloc[np.argsort(when.to_numpy(dtype=np.int64), kind="stable")]
            ordinal = np.sort(when.to_numpy(dtype=np.int64))
            values = {
                name: pd.to_numeric(table_of[name], errors="coerce").to_numpy(dtype=float)
                for name in [*names, *([params.comparison] if params.comparison else [])]
            }
            outcomes = {name: values[name] for name in names}
            if params.comparison:
                comparison = dict.fromkeys(names, values[params.comparison])
        start = ctx.pack.policy.timing.start
        assert start is not None
        freq = period_of(start, frequency).freq
        return Series(
            ordinal, outcomes, comparison, frequency, lambda k: str(pd.Period(ordinal=int(k), freq=freq))
        )

    def _estimate(
        self,
        ctx: MethodContext,
        entry: PlanEntry,
        params: SeriesParameters,
        series: Series,
        outcome: Any,
        role: Any,
    ) -> tuple[list[Result], bool]:
        """The result, and whether the seasons of the outcome could be modelled."""
        timing = ctx.pack.policy.timing
        assert timing.start is not None
        start = int(period_of(timing.start, series.frequency).ordinal)
        y, other = series.outcomes[outcome.variable], series.comparison.get(outcome.variable)
        known = ~np.isnan(y) if other is None else ~np.isnan(y) & ~np.isnan(other)
        out = np.zeros(len(y), dtype=bool)
        if timing.announced and timing.announced < timing.start and not params.no_anticipation:
            out |= (series.ordinal >= period_of(timing.announced, series.frequency).ordinal) & (
                series.ordinal < start
            )
        if params.transition:
            try:
                ends = to_periods(pd.Series(list(params.transition)), series.frequency)
            except DatasetError as exc:
                raise MethodError(f"`transition` is not a pair of periods: {exc}") from exc
            out |= (series.ordinal >= ends.iloc[0].ordinal) & (series.ordinal <= ends.iloc[1].ordinal)
        used = known & ~out
        when, y_used = series.ordinal[used], y[used]
        n_before, n_after = int((when < start).sum()), int((when >= start).sum())
        limits = Thresholds.model_validate(ctx.pack.advisor.get("thresholds", {}))
        cycle = CYCLE.get(series.frequency)
        modelled = cycle is None or n_before >= limits.min_cycles_before * cycle
        if n_before < limits.min_points_before or n_after < limits.min_points_after:
            common.withheld(ctx, "too few points before or after the start")
            return [], modelled
        extra = season_terms(when, series.frequency) if modelled else np.zeros((len(when), 0))
        target = y_used
        if other is not None and params.comparison_as == "difference":
            target = y_used - other[used]
        elif other is not None:
            extra = np.column_stack([extra, (other[used] - other[used].mean()) / (other[used].std() or 1.0)])
        if len(when) - extra.shape[1] - 4 < 3 or n_before - extra.shape[1] - 2 < 3:
            common.withheld(ctx, "too few points for the number of terms of the model")
            return [], modelled
        design = Design.build(when, start, extra)
        fit = fit_series(target, design.x, when)
        effect = fit.effect(design.average_effect(), entry.alpha)
        level = fit.effect(design.level_change(), entry.alpha)
        slope = fit.effect(design.slope_change(), entry.alpha)
        unit = common.unit_of_effect(outcome)
        mean = fit.weight @ fit.beta
        projected = y_used - (target - np.delete(design.x, [2, 3], axis=1) @ np.delete(mean, [2, 3]))
        at = dict(zip(when.tolist(), projected.tolist(), strict=True))
        points = [
            {
                "period": series.label(k),
                "observed": round(float(v), 3),
                "comparison": round(at[int(k)], 3) if int(k) in at else None,
                "difference": round(float(v) - at[int(k)], 3) if int(k) in at else None,
                "used": "left_out" if int(k) not in at else "before" if k < start else "after",
            }
            for k, v, seen in zip(series.ordinal, y, known, strict=True)
            if seen
        ]
        ordinary = float(np.linalg.lstsq(design.x, target, rcond=None)[0] @ design.average_effect())
        references: list[tuple[common.Text, float]] = [
            (
                {
                    "en": "ordinary least squares, errors taken as independent",
                    "fr": "moindres carrés ordinaires, erreurs supposées indépendantes",
                },
                ordinary,
            )
        ]
        if other is not None:
            alone = Design.build(
                when, start, season_terms(when, series.frequency) if modelled else np.zeros((len(when), 0))
            )
            single = fit_series(y_used, alone.x, when)
            references.append(
                (
                    {
                        "en": "same model without the comparison series",
                        "fr": "même modèle sans la série de comparaison",
                    },
                    float(single.weight @ (single.beta @ alone.average_effect())),
                )
            )
        label: common.Text = {"en": "an interrupted time series", "fr": "une série chronologique interrompue"}
        if other is not None:
            label = {
                "en": "an interrupted time series with a comparison series",
                "fr": "une série chronologique interrompue avec série de comparaison",
            }
        per = {
            "year": ("year", "an"),
            "quarter": ("quarter", "trimestre"),
            "month": ("month", "mois"),
            "week": ("week", "semaine"),
            "day": ("day", "jour"),
        }[series.frequency]
        after = when[when >= start]
        return [
            Result(
                outcome,
                role,
                effect,
                n_after,
                n_before,
                self._checks(ctx, entry, target, design, fit, start),
                {"en": "the population that the series covers", "fr": "la population que couvre la série"},
                {"from": series.label(after[0]), "to": series.label(after[-1])},
                unit,
                dict(self.spec.estimand or {}),
                "projection_gap",
                label,
                robustness={"series": {"kind": "projection", "start": series.label(start), "points": points}},
                counted="periods",
                figures=[
                    ("level_change", level.value, unit),
                    ("level_change_low", level.low, unit),
                    ("level_change_high", level.high, unit),
                    ("slope_change", slope.value, unit),
                    ("slope_change_low", slope.low, unit),
                    ("slope_change_high", slope.high, unit),
                    ("cumulated_difference", effect.value * n_after, unit),
                ],
                extra_assumptions=("comparison_unaffected",) if other is not None else (),
                remark={
                    "en": f"At the start the level changes by {fmt(level.value)}, then the trend by "
                    f"{fmt(slope.value)} per {per[0]}. Anything else that changed at that date is counted "
                    f"with the policy.",
                    "fr": f"Au début, le niveau change de {fmt(level.value)}, puis la tendance de "
                    f"{fmt(slope.value)} par {per[1]}. Tout autre changement à cette date est compté avec "
                    f"le dispositif.",
                },
                note={
                    "en": "Neighbouring periods resemble each other, to an extent that a short series does "
                    "not "
                    "reveal: the interval averages over the plausible extents.",
                    "fr": "Des périodes voisines se ressemblent, dans une mesure qu'une série courte ne "
                    "révèle "
                    "pas : l'intervalle fait la moyenne sur les mesures plausibles.",
                },
                references=references,
            )
        ], modelled

    @staticmethod
    def _checks(
        ctx: MethodContext, entry: PlanEntry, target: Array, design: Design, fit: SeriesFit, start: int
    ) -> list[Any]:
        earlier = design.ordinal < start
        when, extra = design.ordinal[earlier], design.x[earlier][:, 4:]
        middle = int(when[len(when) // 2])
        # The smaller p-value of two questions, doubled: a different level, or a different trend.
        moved = Design.build(when, middle, extra[:, extra.std(axis=0) > 0])
        checks = []
        if len(when) - moved.x.shape[1] >= 3:
            placebo = fit_series(target[earlier], moved.x, when)
            p = min(
                1.0,
                2
                * min(
                    placebo.effect(c, entry.alpha).p_value
                    for c in (moved.average_effect(), moved.slope_change())
                ),
            )
            checks.append(common.check(ctx, "placebo_break", p, lambda v, m: v >= m))
        else:
            checks.append(common.skipped(ctx, "placebo_break"))
        cycle = CYCLE.get(str(ctx.pack.datasets[entry.dataset].period.frequency))  # type: ignore[union-attr]
        checks.append(
            common.check(
                ctx, "left_over", fit.left_over(min(cycle or 4, 24), seed=ctx.seed), lambda v, m: v >= m
            )
        )
        distance = np.abs(fit.white - np.median(fit.white))
        spread = 1.4826 * float(np.median(distance))
        far = int((distance > OUTLIER * spread).sum()) if spread > 0 else 0
        checks.append(common.check(ctx, "outliers", far, lambda v, m: v <= m))
        return checks
