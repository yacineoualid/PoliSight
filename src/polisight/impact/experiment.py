"""Randomised experiment (docs/SPEC_PHASE2.md, section 9.2)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
import pandas as pd
import statsmodels.api as sm
from pydantic import BaseModel, ConfigDict

from polisight.advisor.facts import dataset_facts
from polisight.impact import common
from polisight.impact.common import Array, Result
from polisight.impact.randomisation import randomisation_test
from polisight.impact.weighting import Effect, standardised_gap
from polisight.methods.context import MethodContext
from polisight.methods.spec import Assumption, DiagnosticSpec, MethodResult, MethodSpec, Requirement

MIN_CLUSTERS, MIN_TREATED_CLUSTERS = 30, 10  # under either: randomisation inference
MAX_CHECKED = 20000  # units above which the randomisation check of the p-value is skipped


class ExperimentParameters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    covariates: list[str] = []
    draws: int = 1999


def _fit(y: Array, t: Array, x: Array, strata: Array, clusters: Array | None, alpha: float) -> Effect:
    """Difference in means given strata, with covariates centred and interacted with assignment."""
    centred = x[:, 1:] - x[:, 1:].mean(axis=0)
    levels = np.unique(strata)[1:]
    dummies = np.column_stack([np.ones(len(y)), *[(strata == s).astype(float) for s in levels]])
    design = np.column_stack([t, dummies, centred, centred * t[:, None]])
    model = sm.OLS(y, design)
    if clusters is None:
        fit, how = model.fit(cov_type="HC2"), "heteroskedasticity-robust standard errors (HC2)"
    else:
        codes = np.unique(clusters, return_inverse=True)[1]
        fit = model.fit(cov_type="cluster", cov_kwds={"groups": codes}, use_t=True)
        how = "cluster-robust standard errors"
    low, high = fit.conf_int(alpha)[0]
    return Effect(float(fit.params[0]), float(fit.bse[0]), float(low), float(high),
                  float(fit.pvalues[0]), how)


class Experiment:
    spec = MethodSpec(
        id="impact.experiment", version="1.0.0", family="impact",
        title={"en": "Randomised experiment", "fr": "Expérience randomisée"},
        answers=frozenset({"effect_on_outcome", "effect_heterogeneity"}),
        requires=(Requirement(
            shape="unit_cross_section", roles=frozenset({"treatment", "outcome"}),
            optional_roles=frozenset({"treatment_received", "covariate", "equity_dimension", "entry_period",
                                      "cluster", "stratum"})),),
        finding_kinds=frozenset({"impact_estimate", "impact_subgroup"}), needs_locked_plan=True,
        assignment=frozenset({"randomised"}),
        estimand={"en": "average effect of being assigned, in the randomised population",
                  "fr": "effet moyen de l'affectation, dans la population tirée au sort"},
        assumptions=(
            Assumption("random_assignment", {
                "en": "Assignment was drawn at random, as the intake states.",
                "fr": "L'affectation a été tirée au sort, comme l'indique la fiche."},
                "partly", ("balance",)),
            Assumption("no_interference", {
                "en": "The outcome of a unit does not depend on the assignment of others.",
                "fr": "Le résultat d'une unité ne dépend pas de l'affectation des autres."}, "no"),
            Assumption("attrition", {
                "en": "Missing outcomes are unrelated to assignment.",
                "fr": "Les résultats manquants sont sans lien avec l'affectation."}, "partly",
                ("attrition", "attrition_notice")),
            Assumption("only_through_treatment", {
                "en": "Being assigned changes the outcome only through the treatment received.",
                "fr": "L'affectation n'agit sur le résultat que par le traitement reçu."}, "no"),
        ),
        diagnostics=(
            DiagnosticSpec("attrition", {
                "en": "difference between groups in the share of missing outcomes, in points",
                "fr": "écart entre groupes de la part de résultats manquants, en points"},
                {"max": 10.0}, "not_credible", "statistical"),
            DiagnosticSpec("attrition_notice", {
                "en": "same difference, notice level", "fr": "même écart, niveau d'avertissement"},
                {"max": 5.0}, "warning", "statistical"),
            DiagnosticSpec("balance", {
                "en": "largest standardised difference of a recorded characteristic between groups",
                "fr": "plus grand écart standardisé d'une caractéristique enregistrée entre groupes"},
                {"max": 0.25}, "warning", "statistical"),
            DiagnosticSpec("randomisation_check", {
                "en": "difference between the p-value and that of a randomisation test",
                "fr": "écart entre la valeur p et celle d'un test de randomisation"},
                {"max": 0.05}, "warning", "robustness"),
            DiagnosticSpec("first_stage", {
                "en": "strength of the link between assignment and treatment received (F statistic)",
                "fr": "force du lien entre affectation et traitement reçu (statistique F)"},
                {"min": 10.0}, "not_credible", "statistical"),
        ),
        limits=("L-effect-assumptions", "L-effect-missing-outcome"), parameters=ExperimentParameters)

    def run(self, ctx: MethodContext, params: BaseModel) -> MethodResult:
        assert isinstance(params, ExperimentParameters)
        entry = common.planned_entry(ctx)
        common.check_covariates(ctx, entry.dataset, params.covariates)
        data = ctx.pack.datasets[entry.dataset]
        common.require_feasible(ctx, self.spec.id, replace(
            dataset_facts(ctx.pack, ctx.run_dir, entry.dataset), outcome_after=True))
        sample = common.load_sample(ctx, entry, params.covariates, allow_pool=False)
        groups = common.subgroups(ctx, sample, entry.subgroups, params.covariates)
        results: list[Result] = []
        missing = False
        for outcome, role in sample.outcomes:
            found = self._estimate(ctx, sample.frame, outcome, role, params, data, None, "")
            results += found
            y, _ = common.outcome_values(sample.frame, outcome)
            missing |= bool(np.isnan(y).any())
            if role == "primary":
                for name, level, mask, _ in groups:
                    results += self._estimate(ctx, sample.frame[mask], outcome, "subgroup", params, data,
                                              {"en": f"{name}: {level}", "fr": f"{name} : {level}"},
                                              f"{name}={level}")
        common.adjust(results, entry.multiplicity, entry.alpha)
        common.test_difference(results)
        ids = ["L-effect-assumptions", *(["L-effect-missing-outcome"] if missing else [])]
        common.emit(ctx, entry, results, ids)
        return MethodResult(findings=ctx.findings.findings, limits=common.limits_of(ids))

    def _estimate(self, ctx: MethodContext, frame: pd.DataFrame, outcome: Any, role: Any,
                  params: ExperimentParameters, data: Any, group: common.Text | None, group_id: str
                  ) -> list[Result]:
        entry = common.planned_entry(ctx)
        values, unit = common.outcome_values(frame, outcome)
        missing = np.isnan(values)
        assigned = frame["_t"].to_numpy(dtype=float)
        gap = 100 * abs(missing[assigned == 1].mean() - missing[assigned == 0].mean())
        keep = ~missing & frame[params.covariates].notna().all(axis=1).to_numpy()
        used, y, t = frame[keep], values[keep], assigned[keep]
        n_t, n_c = int(t.sum()), int((1 - t).sum())
        if min(n_t, n_c) < common.MIN_ARM:
            ctx.journal.log("impact", self.spec.id, "withheld",
                            f"estimate withheld: fewer than {common.MIN_ARM} units in a group")
            return []
        x, _ = common.design_matrix(used, params.covariates)
        stratum, cluster = data.one("stratum"), data.one("cluster")
        strata = pd.factorize(used[stratum].astype(str), sort=True)[0].astype(float) if stratum \
            else np.zeros(len(y))
        by_cluster = ctx.pack.policy.assignment.randomisation is not None \
            and ctx.pack.policy.assignment.randomisation.level == "cluster" and cluster is not None
        clusters = pd.factorize(used[cluster])[0].astype(float) if by_cluster else None
        units = clusters if clusters is not None else np.arange(len(y), dtype=float)
        few = False
        if clusters is not None:
            treated = len(np.unique(clusters[t == 1]))
            few = len(np.unique(clusters)) < MIN_CLUSTERS or treated < MIN_TREATED_CLUSTERS
        dummies = [(strata == s).astype(float)[:, None] for s in np.unique(strata)[1:]]
        z = np.column_stack([x, *dummies])
        balance: list[dict[str, Any]] = [{"variable": name, "before": None, "after": round(worst, 3)}
                   for name, worst in balance_rows(used, t, params.covariates, None)]
        diagnostics = [
            common.check(ctx, "attrition", gap, lambda v, m: v <= m),
            common.check(ctx, "attrition_notice", gap, lambda v, m: v <= m)]
        if balance:
            diagnostics.append(common.check(ctx, "balance", max(abs(b["after"]) for b in balance),
                                            lambda v, m: v <= m))
        redrawn = randomisation_test(y, t, z, units, strata, seed=ctx.seed, draws=params.draws,
                                     alpha=entry.alpha) if few or len(y) <= MAX_CHECKED else None
        if few and redrawn is not None:
            effect = redrawn
        else:
            effect = _fit(y, t, x, strata, clusters, entry.alpha)
            if redrawn is not None:
                diagnostics.append(common.check(ctx, "randomisation_check",
                                                abs(effect.p_value - redrawn.p_value), lambda v, m: v <= m))
        population = {"en": "the randomised units whose outcome is recorded",
                      "fr": "les unités tirées au sort dont le résultat est enregistré"}
        period = common.period_of_units(ctx, used, entry.dataset)
        base = Result(outcome, role, effect, n_t, n_c, diagnostics, population, period, unit,
                      dict(self.spec.estimand or {}), "ITT",
                      {"en": "a randomised experiment (effect of being assigned)",
                       "fr": "une expérience randomisée (effet de l'affectation)"},
                      group, group_id, robustness={"balance": balance} if balance else {})
        out = [base]
        received = data.one("treatment_received")
        if received and role == "primary" and not few:
            d = (pd.to_numeric(used[received], errors="coerce").fillna(0) > 0).to_numpy(dtype=float)
            if not np.array_equal(d, t):
                out.append(self._received(ctx, base, y, t, d, x, strata, clusters))
        return out

    def _received(self, ctx: MethodContext, base: Result, y: Array, t: Array, d: Array, x: Array,
                  strata: Array, clusters: Array | None) -> Result:
        """Effect of treatment received, for units whose treatment follows the draw."""
        alpha = common.planned_entry(ctx).alpha
        first = _fit(d, t, x, strata, clusters, alpha)
        strength = (first.value / (first.se or 1.0)) ** 2
        ratio = base.effect.value / first.value
        # Delta method: the assignment effect on (outcome - ratio x received) has the needed variance.
        rest = _fit(y - ratio * d, t, x, strata, clusters, alpha)
        effect = Effect.normal(ratio, float(rest.se or 0.0) / abs(first.value), alpha, base.effect.inference)
        checks = [c for c in base.diagnostics if c.id != "randomisation_check"]
        checks.append(common.check(ctx, "first_stage", strength, lambda v, m: v >= m))
        return replace(
            base, role="secondary", effect=effect, diagnostics=checks, estimand_name="CACE",
            estimand={"en": "average effect of treatment received, for units whose treatment follows the "
                            "draw",
                      "fr": "effet moyen du traitement reçu, pour les unités dont le traitement suit le "
                            "tirage"},
            population={"en": "the units whose treatment follows the draw",
                        "fr": "les unités dont le traitement suit le tirage"},
            design_label={"en": "a randomised experiment (effect of treatment received)",
                          "fr": "une expérience randomisée (effet du traitement reçu)"},
            extra_assumptions=("only_through_treatment",),
            figures=[("share_following_the_draw", 100 * first.value, "%")])


def balance_rows(frame: pd.DataFrame, t: Array, covariates: list[str], weights: Array | None
                 ) -> list[tuple[str, float]]:
    """Largest standardised difference of each covariate (over its levels when categorical)."""
    rows = []
    for name in covariates:
        values = frame[name]
        if pd.api.types.is_numeric_dtype(values):
            columns = [values.to_numpy(dtype=float)]
        else:
            text = values.astype(str)
            columns = [(text == level).to_numpy(dtype=float) for level in sorted(text.unique())]
        gaps = [standardised_gap(c[t == 1], c[t == 0], None if weights is None else weights[t == 0])
                for c in columns]
        rows.append((name, max(gaps, key=abs)))
    return rows
