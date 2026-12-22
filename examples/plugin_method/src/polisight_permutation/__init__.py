"""Example of a PoliSight plug-in: the randomisation test of a trial (Fisher, 1935).

If the policy changed nothing, any other draw of the same number of units would have been as likely as the
one that was made. The method draws again, many times, and asks how often chance alone gives a difference as
large as the one observed. The interval holds every effect that such a test does not reject.

The declaration (`spec`) comes first: PoliSight reads it without running anything. `run` receives a context
that serves the declared data, and gives back findings.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from polisight.findings.model import AssumptionRef, Diagnostic, Estimand, ImpactBlock, Uncertainty
from polisight.methods.context import MethodContext, MethodError
from polisight.methods.spec import Assumption, DiagnosticSpec, MethodResult, MethodSpec, Requirement
from polisight.validation.filters import filters_from_diagnostics

DESIGN = {"en": "a randomisation test", "fr": "un test de randomisation"}
LIMIT = {
    "id": "permutation-same-effect", "family": "method",
    "limit": "The interval supposes that the effect is the same for every unit.",
    "limit_fr": "L'intervalle suppose que l'effet est le même pour chaque unité.",
}


class Parameters(BaseModel):
    """What an entry of the analysis plan may set. An unknown parameter is refused."""

    model_config = ConfigDict(extra="forbid")
    draws: int = Field(default=2000, ge=500, le=20000)


class Permutation:
    spec = MethodSpec(
        id="permutation.trial", version="1.0.0", family="impact",
        title={"en": "Randomisation test", "fr": "Test de randomisation"},
        answers=frozenset({"effect_on_outcome"}),
        requires=(Requirement(shape="unit_cross_section", roles=frozenset({"treatment", "outcome"}),
                              optional_roles=frozenset({"stratum"})),),
        finding_kinds=frozenset({"impact_estimate"}), needs_locked_plan=True,
        assignment=frozenset({"randomised"}),
        estimand={"en": "average effect of being assigned, in the randomised population",
                  "fr": "effet moyen de l'affectation, dans la population tirée au sort"},
        assumptions=(
            Assumption("random_assignment", {
                "en": "Units were drawn at random one by one, with the same chance for each.",
                "fr": "Les unités ont été tirées au sort une par une, avec la même chance."}, "no"),
            Assumption("no_attrition", {
                "en": "Missing outcomes are unrelated to assignment.",
                "fr": "Les résultats manquants sont sans lien avec l'affectation."},
                "partly", ("attrition",)),
        ),
        diagnostics=(
            DiagnosticSpec("attrition", {
                "en": "difference between groups in the share of missing outcomes, in points",
                "fr": "écart entre groupes de la part de résultats manquants, en points"},
                {"max": 10.0}, "not_credible", "statistical"),
        ),
        limits=(LIMIT["id"],), parameters=Parameters)

    def run(self, ctx: MethodContext, params: BaseModel) -> MethodResult:
        assert isinstance(params, Parameters)
        entry = ctx.entry
        if entry is None or entry.primary_outcome is None:
            raise MethodError(f"{self.spec.id} runs for an entry of the plan that names an outcome")
        indicator = ctx.pack.evaluation.indicator(entry.primary_outcome)
        data = ctx.pack.datasets[entry.dataset]
        treatment, stratum = str(data.one("treatment")), data.one("stratum")
        # The context serves the roles that the spec declares, and nothing else.
        table = ctx.dataset(entry.dataset, ["treatment", "outcome", *(["stratum"] if stratum else [])])
        strata = table[stratum].astype(str).to_numpy() if stratum else np.full(len(table), "")
        assigned = table[treatment].to_numpy(dtype=float)
        outcome = table[indicator.variable].to_numpy(dtype=float)
        missing = np.isnan(outcome)
        gap = 100 * abs(missing[assigned == 1].mean() - missing[assigned == 0].mean())
        y, t = outcome[~missing], assigned[~missing]
        if min(t.sum(), (1 - t).sum()) < 30:
            raise MethodError(f"{self.spec.id} needs 30 units in each group")
        estimate, low, high, p_value = randomisation_interval(
            y, t, strata[~missing], params.draws, entry.alpha, ctx.seed)

        check = self.spec.diagnostics[0]
        diagnostics = [Diagnostic(id=check.id, label=dict(check.text), value=round(gap, 3),
                                  threshold=dict(check.threshold), on_fail=check.on_fail,
                                  verdict="pass" if gap <= check.threshold["max"] else "fail")]
        stats = ctx.findings.stats()  # every figure goes through the minimum cell rule here
        n, treated = len(y), int(t.sum())
        effect = stats.add("effect", estimate, unit=indicator.unit, denominator_n=n)
        bounds = [stats.add(name, value, unit=indicator.unit, denominator_n=n)
                  for name, value in (("interval_low", low), ("interval_high", high))]
        p = stats.add("p_value", p_value, denominator_n=n)
        stats.add("treated_units", treated, denominator_n=treated, digits=0)
        stats.add("comparison_units", n - treated, denominator_n=n - treated, digits=0)
        detected = not low <= 0 <= high
        population = {"en": "the units drawn at random", "fr": "les unités tirées au sort"}
        label = indicator.label or {"en": indicator.variable}
        block = ImpactBlock(
            estimand=Estimand(name=self.spec.id, text=dict(self.spec.estimand or {}), population=population,
                              period={}, outcome=indicator.id, unit_of_effect=indicator.unit),
            design={"id": self.spec.id, "label": DESIGN}, estimate=effect.id,
            uncertainty=Uncertainty(interval=[b.id for b in bounds], level=1 - entry.alpha, p_value=p.id,
                                    inference={"method": f"randomisation test, {params.draws} draws"}),
            assumptions=[AssumptionRef(id=a.id, label=dict(a.text), testable=a.testable,
                                       probed_by=list(a.probed_by)) for a in self.spec.assumptions],
            diagnostics=diagnostics, detected=detected)
        en = (f"Estimated effect on \"{label['en']}\", for {population['en']}, by {DESIGN['en']}: "
              f"{estimate:.3f} (interval {low:.3f} to {high:.3f})."
              + ("" if detected else " No effect was detected."))
        fr = (f"Effet estimé sur « {label.get('fr', label['en'])} », pour {population['fr']}, par "
              f"{DESIGN['fr']} : {estimate:.3f} (intervalle {low:.3f} à {high:.3f})."
              + ("" if detected else " Aucun effet n'a été détecté."))
        ctx.findings.add(
            "impact_estimate", en, fr, stats,
            filters_from_diagnostics(diagnostics, {d.id: d.filter for d in self.spec.diagnostics},
                                     robustness_evidence=["the test supposes no distribution"]),
            questions=[entry.question], impact=block, limits=[LIMIT["id"]], role="primary")
        return MethodResult(findings=ctx.findings.findings, limits=[LIMIT])


def randomisation_interval(y: Any, t: Any, strata: Any, draws: int, alpha: float, seed: int,
                           ) -> tuple[float, float, float, float]:
    """Difference in means, the effects that the test does not reject, and the p-value of no effect.
    Units are drawn again within their stratum, as the lottery did."""
    rng = np.random.default_rng(seed)
    groups = [np.flatnonzero(strata == name) for name in np.unique(strata)]

    def redrawn() -> Any:
        order = np.arange(len(y))
        for group in groups:
            order[group] = rng.permutation(group)
        return order

    share_t, share_c = t / t.sum(), (1 - t) / (1 - t).sum()
    observed = float(y @ (share_t - share_c))
    # The outcomes stay in place and the draw is made again.
    weights = np.array([(share_t - share_c)[redrawn()] for _ in range(draws)])
    of_outcome, of_treatment = weights @ y, weights @ t

    def p_value(effect: float) -> float:
        drawn = np.abs(of_outcome - effect * of_treatment)  # outcomes with the supposed effect taken out
        return float((1 + (drawn >= abs(observed - effect) - 1e-12).sum()) / (draws + 1))

    def bound(direction: int) -> float:
        inside, outside = observed, observed + direction * 10 * float(np.std(of_outcome) + 1e-9)
        for _ in range(40):
            middle = (inside + outside) / 2
            inside, outside = (middle, outside) if p_value(middle) >= alpha else (inside, middle)
        return inside

    return observed, bound(-1), bound(1), p_value(0.0)
