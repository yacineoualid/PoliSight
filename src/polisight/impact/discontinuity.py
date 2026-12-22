"""Regression discontinuity, sharp and fuzzy (docs/SPEC_PHASE2.md, section 9.6).

The point estimate is the jump of two local linear fits; the interval is the robust
bias-corrected one and is centred on another value, which the output says. When the score
takes few values near the cut-off, local randomisation in a window replaces the fits.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field
from statsmodels.stats.multitest import multipletests

from polisight.advisor.facts import dataset_facts
from polisight.advisor.thresholds import Thresholds
from polisight.evaluation.plan import PlanEntry
from polisight.impact import common
from polisight.impact.common import Array, Result
from polisight.impact.local_linear import adjacent_counts_test, bandwidth, density_test, fuzzy, jump
from polisight.impact.randomisation import randomisation_test
from polisight.impact.weighting import Effect
from polisight.methods.context import MethodContext, MethodError
from polisight.methods.spec import Assumption, DiagnosticSpec, MethodResult, MethodSpec, Requirement

ROBUST = "robust bias-corrected interval, local quadratic at the same bandwidth"
Mask = NDArray[np.bool_]


def _within(window: Mask, known: Mask) -> Mask:
    """The units of a window whose characteristic is known, as a mask on every unit."""
    out = window.copy()
    out[np.flatnonzero(window)[~known]] = False
    return out


class DiscontinuityParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    covariates: list[str] = []  # checked for continuity at the cut-off; never adjusted for
    donut: float = Field(default=0.0, ge=0)  # units closer than this to the cut-off are left out
    draws: int = 1999
    values_each_side: int | None = Field(default=None, ge=1)  # score with few values: width of the window


@dataclass(frozen=True)
class Score:
    s: Array  # distance from the cut-off, positive on the side that is entitled
    entitled: Array
    received: Array | None  # treatment received, when it does not follow the rule exactly
    discrete: bool


class Discontinuity:
    spec = MethodSpec(
        id="impact.rd",
        version="1.0.0",
        family="impact",
        title={"en": "Regression discontinuity", "fr": "Régression sur discontinuité"},
        answers=frozenset({"effect_on_outcome", "effect_heterogeneity"}),
        requires=(
            Requirement(
                shape="unit_cross_section",
                roles=frozenset({"running_variable", "outcome"}),
                optional_roles=frozenset(
                    {"treatment", "covariate", "equity_dimension", "entry_period", "cluster"}
                ),
            ),
        ),
        finding_kinds=frozenset({"impact_estimate", "impact_subgroup"}),
        needs_locked_plan=True,
        assignment=frozenset({"threshold"}),
        estimand={
            "en": "effect at the cut-off, for units close to it",
            "fr": "effet au seuil, pour les unités qui en sont proches",
        },
        assumptions=(
            Assumption(
                "no_manipulation",
                {
                    "en": "Units could not choose precisely on which side of the cut-off they fall.",
                    "fr": "Les unités ne pouvaient pas choisir précisément de quel côté du seuil elles "
                    "tombent.",
                },
                "partly",
                ("density", "continuity"),
            ),
            Assumption(
                "continuity",
                {"en": "Nothing else changes at the cut-off.", "fr": "Rien d'autre ne change au seuil."},
                "partly",
                ("continuity",),
            ),
            Assumption(
                "only_through_treatment",
                {
                    "en": "Being entitled changes the outcome only through the treatment received.",
                    "fr": "Le droit n'agit sur le résultat que par le traitement reçu.",
                },
                "no",
            ),
        ),
        diagnostics=(
            DiagnosticSpec(
                "density",
                {
                    "en": "test that units do not bunch on one side of the cut-off (p-value)",
                    "fr": "test que les unités ne s'accumulent pas d'un côté du seuil (valeur p)",
                },
                {"min": 0.05},
                "not_credible",
                "statistical",
            ),
            DiagnosticSpec(
                "continuity",
                {
                    "en": "test that recorded characteristics do not jump at the cut-off (smallest "
                    "corrected p-value)",
                    "fr": "test que les caractéristiques enregistrées ne sautent pas au seuil (plus petite "
                    "valeur p "
                    "corrigée)",
                },
                {"min": 0.05},
                "not_credible",
                "statistical",
            ),
            DiagnosticSpec(
                "first_stage",
                {
                    "en": "strength of the jump in treatment at the cut-off (F statistic)",
                    "fr": "force du saut de traitement au seuil (statistique F)",
                },
                {"min": 10.0},
                "not_credible",
                "statistical",
            ),
            DiagnosticSpec(
                "bandwidth",
                {
                    "en": "estimates outside the interval when the bandwidth is 0.75 or 1.5 times as wide",
                    "fr": "estimations hors de l'intervalle quand la fenêtre est 0,75 ou 1,5 fois plus large",
                },
                {"max": 0.0},
                "not_credible",
                "robustness",
            ),
            DiagnosticSpec(
                "bandwidth_far",
                {
                    "en": "estimates outside the interval when the bandwidth is 0.5 or 2 times as wide",
                    "fr": "estimations hors de l'intervalle quand la fenêtre est 0,5 ou 2 fois plus large",
                },
                {"max": 0.0},
                "warning",
                "robustness",
            ),
            DiagnosticSpec(
                "placebo",
                {
                    "en": "test at false cut-offs, one on each side (smallest corrected p-value)",
                    "fr": "test à de faux seuils, un de chaque côté (plus petite valeur p corrigée)",
                },
                {"min": 0.05},
                "warning",
                "robustness",
            ),
        ),
        limits=("L-effect-assumptions", "L-effect-missing-outcome", "L-effect-local"),
        parameters=DiscontinuityParameters,
    )

    def run(self, ctx: MethodContext, params: BaseModel) -> MethodResult:
        assert isinstance(params, DiscontinuityParameters)
        entry = common.planned_entry(ctx)
        common.require_feasible(ctx, self.spec.id, dataset_facts(ctx.pack, ctx.run_dir, entry.dataset))
        common.check_covariates(ctx, entry.dataset, params.covariates)
        running = str(ctx.pack.datasets[entry.dataset].one("running_variable"))
        if running in params.covariates:
            raise MethodError("the score itself is not a characteristic to check at its own cut-off")
        sample = common.load_sample(ctx, entry, params.covariates, allow_pool=False, use_treatment=False)
        frame = sample.frame
        score = self._score(ctx, entry, frame)
        frame["_t"] = score.entitled
        near = np.abs(score.s) >= params.donut
        groups = common.subgroups(ctx, sample, entry.subgroups, params.covariates)
        results: list[Result] = []
        for outcome, role in sample.outcomes:
            results += self._estimate(ctx, entry, params, frame, score, near, outcome, role, None, "")
            if role == "primary":
                for name, level, mask, _ in groups:
                    kept = params.model_copy(
                        update={"covariates": [c for c in params.covariates if c != name]}
                    )
                    results += self._estimate(
                        ctx,
                        entry,
                        kept,
                        frame,
                        score,
                        near & mask.to_numpy(),
                        outcome,
                        "subgroup",
                        {"en": f"{name}: {level}", "fr": f"{name} : {level}"},
                        f"{name}={level}",
                    )
        common.adjust(results, entry.multiplicity, entry.alpha)
        common.test_difference(results)
        missing = any(frame[i.variable].isna().any() for i, _ in sample.outcomes)
        ids = ["L-effect-assumptions", "L-effect-local", *(["L-effect-missing-outcome"] if missing else [])]
        common.emit(ctx, entry, results, ids)
        return MethodResult(findings=ctx.findings.findings, limits=common.limits_of(ids))

    @staticmethod
    def _score(ctx: MethodContext, entry: PlanEntry, frame: pd.DataFrame) -> Score:
        """Score measured from the cut-off, and whether treatment follows the rule."""
        data = ctx.pack.datasets[entry.dataset]
        rule = ctx.pack.policy.assignment.threshold
        assert rule is not None  # the advisor's table requires it
        values = pd.to_numeric(frame[str(data.one("running_variable"))], errors="coerce").to_numpy(
            dtype=float
        )
        distance = values - rule.cutoff if rule.side == "above" else rule.cutoff - values
        if not rule.cutoff_included:  # exactly at the cut-off is on the other side
            distance = np.where(distance == 0, -np.finfo(float).tiny, distance)
        entitled = (distance >= 0).astype(float)
        treatment = data.one("treatment")
        received = None
        if treatment is not None:
            got = (pd.to_numeric(frame[treatment], errors="coerce").fillna(0) > 0).to_numpy(dtype=float)
            against = float((got != entitled)[~np.isnan(distance)].mean())
            if rule.compliance == "partial":
                received = got
            elif against > 0:
                raise MethodError(
                    f"the intake declares that treatment follows the rule, and it does not for "
                    f"{100 * against:.1f} % of the units: declare `compliance: partial`"
                )
        limits = Thresholds.model_validate(ctx.pack.advisor.get("thresholds", {}))
        facts = dataset_facts(ctx.pack, ctx.run_dir, entry.dataset)
        return Score(distance, entitled, received, facts.running_values_each_side < limits.min_running_values)

    def _estimate(
        self,
        ctx: MethodContext,
        entry: PlanEntry,
        params: DiscontinuityParameters,
        frame: pd.DataFrame,
        score: Score,
        mask: Mask,
        outcome: Any,
        role: Any,
        group: common.Text | None,
        group_id: str,
    ) -> list[Result]:
        values, unit = common.outcome_values(frame, outcome)
        keep = mask & ~np.isnan(values) & ~np.isnan(score.s)
        s, y = score.s[keep], values[keep]
        d = None if score.received is None else score.received[keep]
        used = frame[keep]
        if min((s >= 0).sum(), (s < 0).sum()) < common.MIN_ARM:
            common.withheld(ctx, "fewer than the minimum number of units on a side")
            return []
        work = self._in_window if score.discrete else self._local_linear
        found = work(ctx, entry, params, used, s, y, d)
        if found is None:
            return []
        effect, n_t, n_c, checks, robustness, figures, population, note, label = found
        checks = [self._density(ctx, s, score.discrete), *checks]
        robustness["plot"] = self._plot(ctx, entry, s, y, robustness.pop("window"))
        estimand = dict(self.spec.estimand or {})
        if d is not None:
            estimand = {
                "en": "effect of treatment received at the cut-off, for units whose treatment follows "
                "the rule",
                "fr": "effet du traitement reçu au seuil, pour les unités dont le traitement suit la règle",
            }
        return [
            Result(
                outcome,
                role,
                effect,
                n_t,
                n_c,
                checks,
                population,
                common.period_of_units(ctx, used, entry.dataset),
                unit,
                estimand,
                "LATE" if d is not None else "ATE at the cut-off",
                label,
                group,
                group_id,
                robustness=robustness,
                figures=figures,
                note=note,
                extra_assumptions=("only_through_treatment",) if d is not None else (),
            )
        ]

    # ------------------------------------------------------------ local linear fits

    def _local_linear(
        self,
        ctx: MethodContext,
        entry: PlanEntry,
        params: DiscontinuityParameters,
        used: pd.DataFrame,
        s: Array,
        y: Array,
        d: Array | None,
    ) -> Any:
        cluster = ctx.pack.datasets[entry.dataset].one("cluster")
        clusters = pd.factorize(used[cluster])[0].astype(np.int64) if cluster else None
        h = bandwidth(s, y)

        def at(width: float, where: Mask | None = None, shift: float = 0.0) -> Any:
            m = np.ones(len(s), dtype=bool) if where is None else where
            g = None if clusters is None else clusters[m]
            if d is None or where is not None:  # a false cut-off changes no treatment
                return jump(s[m] - shift, y[m], width, g), None
            return fuzzy(s[m], y[m], d[m], width, g)

        main, first = at(h)
        n_t, n_c = main.n_right, main.n_left
        if min(n_t, n_c) < common.MIN_ARM:
            common.withheld(ctx, "fewer than the minimum number of units inside the bandwidth on a side")
            return None
        effect = main.effect(entry.alpha, ROBUST)
        checks = []
        if first is not None:
            checks.append(
                common.check(
                    ctx,
                    "first_stage",
                    (first.corrected / first.se) ** 2 if first.se else 1e6,
                    lambda v, m: v >= m,
                )
            )
        checks.append(self._continuity(ctx, used, params.covariates, lambda c, m: self._jump_p(s[m], c)))
        widths = {q: at(q * h)[0].value for q in (0.5, 0.75, 1.5, 2.0)}
        outside = {q: not effect.low <= v <= effect.high for q, v in widths.items()}
        checks += [
            common.check(ctx, "bandwidth", outside[0.75] + outside[1.5], lambda v, m: v <= m),
            common.check(ctx, "bandwidth_far", outside[0.5] + outside[2.0], lambda v, m: v <= m),
        ]
        false = []
        for side in (s >= 0, s < 0):
            middle = float(np.median(s[side]))
            above = int((s[side] >= middle).sum())
            if min(above, int(side.sum()) - above) >= common.MIN_ARM and len(np.unique(s[side])) > 20:
                false.append(self._jump_p(s[side] - middle, y[side]))
        checks.append(
            common.check(ctx, "placebo", min(1.0, 2 * min(false)), lambda v, m: v >= m)
            if false
            else common.skipped(ctx, "placebo")
        )
        figures = [("bandwidth", h, ""), *((f"estimate_bandwidth_x{q:g}", v, "") for q, v in widths.items())]
        if first is not None:
            figures += [
                ("jump_in_treatment", 100 * first.value, "%"),
                ("effect_of_being_entitled", jump(s, y, h).value, ""),
            ]
        population: common.Text = {"en": "units close to the cut-off", "fr": "les unités proches du seuil"}
        note: common.Text = {
            "en": "The interval corrects the bias of the fit and is centred on the corrected value "
            f"({common.fmt(main.corrected)}), not on the estimate shown.",
            "fr": "L'intervalle corrige le biais de l'ajustement et est centré sur la valeur corrigée "
            f"({common.fmt(main.corrected)}), non sur l'estimation affichée.",
        }
        label: common.Text = {
            "en": "a regression discontinuity design",
            "fr": "une régression sur discontinuité",
        }
        return effect, n_t, n_c, checks, {"window": h}, figures, population, note, label

    @staticmethod
    def _jump_p(s: Array, y: Array) -> float:
        return jump(s, y, bandwidth(s, y)).effect(0.05, "").p_value if y.std() > 0 else 1.0

    def _continuity(self, ctx: MethodContext, used: pd.DataFrame, names: list[str], test: Any) -> Any:
        """Smallest corrected p-value over the characteristics (each level when categorical)."""
        found = []
        for name in names:
            values = used[name]
            known = values.notna().to_numpy()
            if pd.api.types.is_numeric_dtype(values):
                found.append(test(values.to_numpy(dtype=float)[known], known))
            else:
                text = values.astype(str).to_numpy()
                for level in np.unique(text[known])[1:]:
                    found.append(test((text[known] == level).astype(float), known))
        if not found:
            return common.skipped(ctx, "continuity")
        return common.check(
            ctx, "continuity", float(multipletests(found, method="holm")[1].min()), lambda v, m: v >= m
        )

    @staticmethod
    def _density(ctx: MethodContext, s: Array, discrete: bool) -> Any:
        p = adjacent_counts_test(s) if discrete else density_test(s)[1]
        if np.isnan(p):
            return common.skipped(ctx, "density")
        return common.check(ctx, "density", p, lambda v, m: v >= m)

    # ----------------------------------------------- few values: local randomisation

    def _in_window(
        self,
        ctx: MethodContext,
        entry: PlanEntry,
        params: DiscontinuityParameters,
        used: pd.DataFrame,
        s: Array,
        y: Array,
        d: Array | None,
    ) -> Any:
        """Inside a window around the cut-off, the side is treated as if it had been drawn.

        The window is the narrowest that holds enough units, unless the plan gives its width. A
        slope of the outcome inside it is read as an effect, so it is never widened to gain power.
        """
        if ctx.pack.datasets[entry.dataset].one("cluster"):
            common.withheld(ctx, "the score takes few values and units are clustered: no valid interval")
            return None
        right, left = np.unique(s[s >= 0]), np.unique(-s[s < 0])

        def around(k: int) -> Mask:
            return np.asarray((s >= -left[k - 1]) & (s <= right[k - 1]))

        most = min(len(right), len(left))
        widths = [params.values_each_side] if params.values_each_side else range(1, most + 1)
        chosen = next((k for k in widths if k <= most and min(
            (around(k) & (s >= 0)).sum(), (around(k) & (s < 0)).sum()) >= common.MIN_ARM), None)
        if chosen is None:
            common.withheld(ctx, "fewer than the minimum number of units in the window")
            return None

        def test(v: Array, m: Mask, dose: Array | None = None, draws: int = 999) -> Effect:
            t = (s[m] >= 0).astype(float)
            return randomisation_test(
                v,
                t,
                np.ones((len(v), 1)),
                np.arange(len(v), dtype=float),
                np.zeros(len(v)),
                seed=ctx.seed,
                draws=draws,
                alpha=entry.alpha,
                received=dose,
            )

        m = around(chosen)
        effect = test(y[m], m, None if d is None else d[m], params.draws)
        t = s[m] >= 0
        checks = []
        if d is not None:
            share = (float(d[m][t].mean()), float(d[m][~t].mean()))
            spread = d[m][t].var() / t.sum() + d[m][~t].var() / (~t).sum()
            checks.append(
                common.check(
                    ctx, "first_stage", (share[0] - share[1]) ** 2 / max(spread, 1e-12), lambda v, k: v >= k
                )
            )
        checks.append(
            self._continuity(
                ctx, used[m], params.covariates, lambda c, known: test(c, _within(m, known)).p_value
            )
        )
        checks.append(common.skipped(ctx, "bandwidth"))
        if chosen < most:                   # a wider window leans more on the assumption: a notice only
            wider = around(chosen + 1)
            value = test(y[wider], wider, None if d is None else d[wider]).value
            checks.append(common.check(ctx, "bandwidth_far", float(not effect.low <= value <= effect.high),
                                       lambda v, k: v <= k))
        else:
            checks.append(common.skipped(ctx, "bandwidth_far"))
        checks.append(self._slope(ctx, s, y, chosen))
        width = float(np.abs(s[m]).max())
        figures = [("window", width, "")]
        population: common.Text = {
            "en": f"units within {common.fmt(width)} of the cut-off, on the scale of the score",
            "fr": f"les unités à moins de {common.fmt(width)} du seuil, à l'échelle du score",
        }
        note: common.Text = {
            "en": "The score takes few values: units in a window around the cut-off are compared as if their "
            "side had been drawn by lot. A trend of the outcome along the score inside the window is counted "
            "as effect.",
            "fr": "Le score prend peu de valeurs : les unités d'une fenêtre autour du seuil sont comparées "
            "comme si leur côté avait été tiré au sort. Une tendance du résultat le long du score dans la "
            "fenêtre est comptée comme effet.",
        }
        label: common.Text = {
            "en": "a regression discontinuity design (local randomisation)",
            "fr": "une régression sur discontinuité (randomisation locale)",
        }
        return (
            effect,
            int(t.sum()),
            int((~t).sum()),
            checks,
            {"window": width},
            figures,
            population,
            note,
            label,
        )

    @staticmethod
    def _slope(ctx: MethodContext, s: Array, y: Array, width: int) -> Any:
        """False cut-offs, one on each side: do the values next to the window differ from it?"""
        found = []
        for side in (s >= 0, s < 0):
            away = np.unique(np.abs(s[side]))
            rank = np.searchsorted(away, np.abs(s))
            near, next_to = side & (rank < width), side & (rank >= width) & (rank < 2 * width)
            if len(away) >= 2 * width and min(near.sum(), next_to.sum()) >= common.MIN_ARM:
                both = near | next_to
                n = int(both.sum())
                found.append(randomisation_test(y[both], near[both].astype(float), np.ones((n, 1)),
                                                np.arange(n, dtype=float), np.zeros(n), seed=ctx.seed,
                                                draws=999).p_value)
        if not found:
            return common.skipped(ctx, "placebo")
        return common.check(ctx, "placebo", min(1.0, len(found) * min(found)), lambda v, m: v >= m)

    # ---------------------------------------------------------------------- plot

    @staticmethod
    def _plot(ctx: MethodContext, entry: PlanEntry, s: Array, y: Array, window: float) -> dict[str, Any]:
        """Means of the outcome in bins of the score. Every bin holds at least the minimum cell."""
        rule = ctx.pack.policy.assignment.threshold
        assert rule is not None
        sign = 1.0 if rule.side == "above" else -1.0
        smallest = max(2 * ctx.min_cell, 10)
        points = []
        for entitled, side in ((True, s >= 0), (False, s < 0)):
            inside = side & (np.abs(s) <= 2 * window)
            order = np.argsort(s[inside], kind="stable")
            bins = max(1, min(12, int(inside.sum()) // smallest))
            for part in np.array_split(order, bins):
                if len(part) >= ctx.min_cell:
                    points.append(
                        {
                            "score": round(rule.cutoff + sign * float(s[inside][part].mean()), 3),
                            "mean": round(float(y[inside][part].mean()), 3),
                            "units": len(part),
                            "entitled": entitled,
                        }
                    )
        return {
            "cutoff": rule.cutoff,
            "points": sorted(points, key=lambda p: float(p["score"])),
            "score": str(ctx.pack.datasets[entry.dataset].one("running_variable")),
        }
