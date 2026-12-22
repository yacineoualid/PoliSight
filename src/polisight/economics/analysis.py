"""Cost-effectiveness and cost-benefit (docs/SPEC_PHASE2.md, sections 10.4, 10.5 and 23).

The effect comes from an impact finding that a reviewer has accepted, or from an entered
assumption; in the second case the result is a scenario and says so. No rate, price, value or
threshold is built in: each is declared in the pack with its source, and repeated with the result.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator

from polisight.core.economics import Source, ValuedOutcome
from polisight.core.evaluation import Indicator
from polisight.core.rules import amounts
from polisight.economics.costs import CostTable, cost_table
from polisight.economics.effects import EffectSource, UnitEffect, unit_effect
from polisight.evaluation.plan import PlanEntry
from polisight.findings.model import CostBlock, Diagnostic
from polisight.impact.common import check
from polisight.methods.context import MethodContext, MethodError
from polisight.methods.spec import DiagnosticSpec, MethodResult, MethodSpec, Requirement
from polisight.prep.datasets import period_of, to_periods
from polisight.validation.filters import filters_from_diagnostics

Array = NDArray[np.float64]
Mask = NDArray[np.bool_]
Text = dict[str, str]
LANGS = ("en", "fr")
SHAPES = ("unit_cross_section", "unit_panel", "place_panel", "time_series", "survey")
READ = frozenset({"treatment", "treatment_start", "entry_period", "unit_id", "place_id", "period"})
RULE = frozenset({"covariate", "running_variable"})  # what an amount may depend on


class _Parameters(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Persistence(_Parameters):
    """What remains of the effect after the year in which a unit is reached."""

    years: int = Field(ge=1, le=60)
    share: float = Field(gt=0, le=1)  # of the effect of the year before, kept each year
    origin: str = Field(min_length=1)


class CostParameters(_Parameters):
    effect: EffectSource
    # Units that receive the policy, by year; `recorded` counts them in the dataset of the plan.
    reached: dict[int, float] | Literal["recorded"] = "recorded"
    reached_origin: str = ""  # where entered figures come from
    horizon: tuple[int, int] | None = None  # first and last year; the years that have a cost when not given
    perspective: Literal["public_budget", "society"] = "public_budget"
    persistence: Persistence | None = None
    discount_outcomes: bool = True
    draws: int = Field(default=10000, ge=1000, le=200000)

    @model_validator(mode="after")
    def _sourced(self) -> CostParameters:
        if isinstance(self.reached, dict):
            if not self.reached_origin.strip():
                raise ValueError(
                    "entered numbers of units reached say where they come from (`reached_origin`)"
                )
            if not self.reached or min(self.reached.values()) < 0:
                raise ValueError("units reached are not negative")
        if self.horizon is not None and self.horizon[0] > self.horizon[1]:
            raise ValueError("the horizon ends before it starts")
        return self


@dataclass(frozen=True)
class Analysis:
    """Everything both methods share, before a statement is made."""

    indicator: Indicator
    valued: ValuedOutcome
    effect: UnitEffect
    costs: CostTable
    years: list[int]
    base: int
    rate: float
    reached: Array  # by year
    active: Array  # by year: units under an effect, reached that year or still holding one
    weight: float  # discounted unit-years under an effect
    sign: float  # 1 when more of the outcome is better, -1 when less is
    cost: float
    cost_draws: Array
    gain: float  # units of outcome gained, discounted
    gain_draws: Array
    detected: bool  # the effect of a finding or an assumption excludes zero
    favourable: bool

    @property
    def usable(self) -> bool:
        return self.detected and self.favourable and self.gain > 0


def _requirements() -> tuple[Requirement, ...]:
    return tuple(
        Requirement(shape=shape, roles=frozenset({"outcome"}), optional_roles=READ | RULE) for shape in SHAPES
    )


DIAGNOSTICS = (
    DiagnosticSpec(
        "unsourced",
        {"en": "figures entered without a source", "fr": "chiffres saisis sans source"},
        {"max": 0.0},
        "not_credible",
        "statistical",
    ),
    DiagnosticSpec(
        "uncosted_years",
        {
            "en": "years in which units are reached and no cost is declared",
            "fr": "années où des unités sont atteintes sans coût déclaré",
        },
        {"max": 0.0},
        "not_credible",
        "statistical",
    ),
    DiagnosticSpec(
        "years_beyond_effect",
        {
            "en": "years of the horizon outside the period in which the effect was measured",
            "fr": "années de l'horizon hors de la période où l'effet a été mesuré",
        },
        {"max": 0.0},
        "warning",
        "statistical",
    ),
    DiagnosticSpec(
        "cost_matches",
        {
            "en": "factor between the declared cost and what the rule grants to the units reached",
            "fr": "facteur entre le coût déclaré et ce que la règle accorde aux unités atteintes",
        },
        {"max": 1.25},
        "warning",
        "statistical",
    ),
    DiagnosticSpec(
        "cost_matches_least",
        {"en": "same factor, highest level", "fr": "même facteur, niveau maximal"},
        {"max": 2.0},
        "not_credible",
        "statistical",
    ),
    DiagnosticSpec(
        "conclusion_holds",
        {
            "en": "share of the draws in which the conclusion is the same, in %",
            "fr": "part des tirages où la conclusion est la même, en %",
        },
        {"min": 80.0},
        "warning",
        "robustness",
    ),
)


class _CostMethod:
    """Shared by the two methods: reading, counting, discounting and drawing."""

    spec: MethodSpec

    def run(self, ctx: MethodContext, params: BaseModel) -> MethodResult:
        assert isinstance(params, CostParameters)
        entry = ctx.entry
        if entry is None or entry.primary_outcome is None:
            raise MethodError(f"{self.spec.id} needs a plan entry that names the outcome")
        found = self._analyse(ctx, entry, params)
        self._emit(ctx, entry, params, found)
        return MethodResult(findings=ctx.findings.findings, limits=LIMITS)

    def _emit(self, ctx: MethodContext, entry: PlanEntry, params: CostParameters, found: Analysis) -> None:
        raise NotImplementedError

    def _analyse(self, ctx: MethodContext, entry: PlanEntry, params: CostParameters) -> Analysis:
        pack, economics = ctx.pack, ctx.pack.economics
        costs = pack.policy.costs
        if costs is None or not costs.items:
            raise MethodError("the pack declares no cost (`policy.costs`)")
        if economics.discount_rate is None:
            raise MethodError(
                "the pack declares no discount rate (`economics.discount_rate`): the engine has none "
                "of its own"
            )
        indicator = pack.evaluation.indicator(str(entry.primary_outcome))
        valued = economics.of(indicator.id)
        if valued is None:
            raise MethodError(
                f"the pack does not say in words what one unit of {indicator.id} is (`economics.outcomes`)"
            )
        effect = unit_effect(ctx.run_dir, params.effect, indicator)
        with_cost = sorted({year for item in costs.items for year in item.by_year})
        first, last = params.horizon or (with_cost[0], with_cost[-1])
        years = list(range(first, last + 1))
        base, rate = economics.base_year or years[0], economics.discount_rate.value
        table = cost_table(costs, economics, years, base, rate, params.perspective)
        counted = self._reached(ctx, entry.dataset) if params.reached == "recorded" else params.reached
        reached = np.array([float(counted.get(year, 0.0)) for year in years])
        if not reached.any():
            raise MethodError("no unit is reached in the years of the horizon")
        active = reached.copy()
        kept = params.persistence
        for later in range(1, (kept.years if kept else 0) + 1):
            assert kept is not None
            active[later:] += reached[: max(len(years) - later, 0)] * kept.share**later
        weight = float(active @ (table.factor if params.discount_outcomes else np.ones(len(years))))
        sign = -1.0 if indicator.direction == "decrease" else 1.0
        rng = np.random.default_rng(ctx.seed)
        cost_draws, effect_draws = table.draw(rng, params.draws), effect.draw(rng, params.draws)
        return Analysis(
            indicator,
            valued,
            effect,
            table,
            years,
            base,
            rate,
            reached,
            active,
            weight,
            sign,
            float(table.discounted.sum()),
            cost_draws,
            sign * effect.value * weight,
            sign * effect_draws * weight,
            effect.detected,
            sign * effect.value > 0,
        )

    @staticmethod
    def _reached(ctx: MethodContext, dataset: str) -> dict[int, float]:
        """Units that receive the policy, by year, as the dataset records them."""
        spec = ctx.pack.datasets[dataset]
        frame = ctx.dataset(dataset, [role for role in spec.roles if role in READ])
        treatment, start = spec.one("treatment"), spec.one("treatment_start")
        if spec.shape in ("unit_cross_section", "survey"):
            entry = spec.one("entry_period")
            if treatment is None or entry is None:
                raise MethodError(
                    "units reached cannot be counted: the dataset needs the roles `treatment` and "
                    "`entry_period`. Enter them in the plan (`reached`)"
                )
            taking = frame[pd.to_numeric(frame[treatment], errors="coerce").fillna(0) > 0]
            years = pd.to_numeric(taking[entry], errors="coerce").dropna().astype(int)
            return {int(year): float(n) for year, n in years.value_counts().items()}
        assert spec.period is not None
        when = to_periods(frame[str(spec.one("period"))], spec.period.frequency)
        year = when.map(lambda p: int(p.year))
        if spec.shape == "time_series":
            begins = ctx.pack.policy.timing.start
            if begins is None:
                raise MethodError("the start of the policy is not declared")
            after = when.map(lambda p: p >= period_of(begins, spec.period.frequency))
            return dict.fromkeys(sorted(set(year[after])), 1.0)
        unit = str(spec.one("unit_id") or spec.one("place_id"))
        if start:
            known = frame[start].notna()
            began = pd.Series(np.inf, index=frame.index)
            began[known] = to_periods(frame.loc[known, start], spec.period.frequency).map(lambda p: p.ordinal)
            on = when.map(lambda p: p.ordinal) >= began
        elif treatment:
            on = pd.to_numeric(frame[treatment], errors="coerce").fillna(0) > 0
        else:
            raise MethodError("the panel does not say which units are treated")
        return {int(y): float(n) for y, n in frame[unit][on].groupby(year[on]).nunique().items()}

    # ------------------------------------------------------------------ what both statements need

    def _checks(
        self, ctx: MethodContext, params: CostParameters, found: Analysis, conclusion: Mask | None
    ) -> list[Diagnostic]:
        at_most, at_least = (lambda v, m: v <= m), (lambda v, m: v >= m)
        unsourced = sum(not str(item.source.get("text", "")).strip() for item in found.costs.items)
        uncosted = int(((found.reached > 0) & (found.costs.stated.sum(axis=0) <= 0)).sum())
        beyond = 0
        if found.effect.finding is not None:
            period = found.effect.finding["impact"]["estimand"]["period"]
            ends = [
                int(str(v)[:4])
                for v in (period.get("from"), period.get("to") or period.get("from"))
                if v and str(v)[:4].isdigit()
            ]
            if ends:
                beyond = sum(not min(ends) <= year <= max(ends) for year in found.years)
        checks = [
            check(ctx, "unsourced", unsourced, at_most),
            check(ctx, "uncosted_years", uncosted, at_most),
            check(ctx, "years_beyond_effect", beyond, at_most),
        ]
        factor = self._cost_factor(ctx, found)
        if factor is not None:
            checks += [check(ctx, name, factor, at_most) for name in ("cost_matches", "cost_matches_least")]
        if conclusion is not None:
            share = 100 * float(conclusion.mean())
            checks.append(check(ctx, "conclusion_holds", max(share, 100 - share), at_least))
        return checks

    @staticmethod
    def _cost_factor(ctx: MethodContext, found: Analysis) -> float | None:
        """How far the declared budget is from what the rule grants. A large factor means that the costs
        and the units reached do not describe the same policy: the data are a part of it, for instance."""
        applies = ctx.pack.policy.applies_to
        amount = applies.eligibility.amount if applies else None
        spec = ctx.pack.datasets[ctx.entry.dataset if ctx.entry else ""]
        taking = spec.one("treatment")
        if amount is None or taking is None or (amount.of and amount.of not in spec.variables()):
            return None
        frame = ctx.dataset(
            ctx.entry.dataset if ctx.entry else "", [r for r in spec.roles if r in READ | RULE]
        )
        granted = amounts(amount, frame[pd.to_numeric(frame[taking], errors="coerce").fillna(0) > 0])
        budget = sum(
            row.sum()
            for item, row in zip(found.costs.items, found.costs.stated, strict=True)
            if item.kind == "budget"
        )
        expected = float(np.nanmean(granted)) * float(found.reached.sum()) if len(granted) else 0.0
        if budget <= 0 or expected <= 0:
            return None
        return float(max(budget / expected, expected / budget))

    def _block(
        self,
        ctx: MethodContext,
        params: CostParameters,
        found: Analysis,
        checks: list[Diagnostic],
        entered: list[dict[str, Any]],
    ) -> CostBlock:
        costs, economics = ctx.pack.policy.costs, ctx.pack.economics
        assert costs is not None and economics.discount_rate is not None
        finding, effect = found.effect.finding, found.effect
        hidden = (
            ctx.min_cell
            if params.reached == "recorded"
            and ctx.pack.datasets[ctx.entry.dataset if ctx.entry else ""].disclosure == "unit_records"
            else 0
        )
        years = [
            {
                "year": year,
                "stated": round(float(found.costs.stated[:, i].sum()), 2),
                "constant": round(float(found.costs.constant[:, i].sum()), 2),
                "discounted": round(float(found.costs.constant[:, i].sum() * found.costs.factor[i]), 2),
                "reached": None if 0 < found.reached[i] < hidden else round(float(found.reached[i]), 2),
            }
            for i, year in enumerate(found.years)
        ]
        rate = economics.discount_rate
        figures = [_entry("discount rate", "taux d'actualisation", rate.value, rate.source)]
        if any(item.prices == "current" for item in found.costs.items) and economics.deflator:
            figures.append(_entry("price index", "indice des prix", None, economics.deflator.publication))
        for item in found.costs.items:
            figures.append(
                _entry(
                    item.label.get("en", item.id),
                    item.label.get("fr") or item.label.get("en", item.id),
                    None,
                    Source(text=str(item.source.get("text", ""))),
                )
            )
        if isinstance(params.reached, dict):
            figures.append(
                _entry("units reached", "unités atteintes", None, Source(text=params.reached_origin))
            )
        if effect.assumed is not None:
            figures.append(
                _entry(
                    "effect per unit reached",
                    "effet par unité atteinte",
                    effect.value,
                    Source(text=params.effect.origin),
                )
            )
        if params.persistence is not None:
            figures.append(
                _entry(
                    f"share of the effect kept each year, for {params.persistence.years} years",
                    f"part de l'effet conservée chaque année, pendant {params.persistence.years} ans",
                    params.persistence.share,
                    Source(text=params.persistence.origin),
                )
            )
        return CostBlock(
            basis="finding" if finding is not None else "assumption",
            rests_on=[finding["id"]] if finding is not None else [],
            effect={
                "value": round(effect.value, 6),
                "low": round(effect.low, 6),
                "high": round(effect.high, 6),
                "unit": found.valued.unit,
                "origin": params.effect.origin or finding_design(finding),
            },
            outcome=found.indicator.id,
            perspective=params.perspective,
            currency=costs.currency,
            price_year=costs.price_year,
            base_year=found.base,
            discount_rate={"value": rate.value, "source": rate.source.text},
            horizon=[found.years[0], found.years[-1]],
            years=years,
            entered=[*figures, *entered],
            assumptions=self._assumptions(params, found),
            not_valued=[],
            diagnostics=checks,
        )

    @staticmethod
    def _assumptions(params: CostParameters, found: Analysis) -> list[Text]:
        out: list[Text] = []
        finding = found.effect.finding
        if finding is not None:
            who = finding["impact"]["estimand"]["population"]
            out.append(
                {
                    "en": f"The effect, estimated for {who['en']}, holds for every unit reached.",
                    "fr": f"L'effet, estimé pour {who.get('fr', who['en'])}, vaut pour toutes les unités "
                    f"atteintes.",
                }
            )
            if (finding.get("plan") or {}).get("status") != "prespecified":
                out.append(
                    {
                        "en": "The effect was estimated outside the locked plan.",
                        "fr": "L'effet a été estimé hors du plan verrouillé.",
                    }
                )
        out.append(
            {
                "en": "The declared costs are those that the policy adds, and all of them.",
                "fr": "Les coûts déclarés sont ceux que le dispositif ajoute, et tous ceux-là.",
            }
        )
        out.append(
            {
                "en": "Nothing remains of the effect after the year in which a unit is reached.",
                "fr": "Il ne reste rien de l'effet après l'année où une unité est atteinte.",
            }
            if params.persistence is None
            else {
                "en": "Part of the effect remains in the following years, as entered.",
                "fr": "Une partie de l'effet demeure les années suivantes, telle que saisie.",
            }
        )
        out.append(
            {
                "en": "Outcomes are discounted like costs.",
                "fr": "Les résultats sont actualisés comme les coûts.",
            }
            if params.discount_outcomes
            else {"en": "Outcomes are not discounted.", "fr": "Les résultats ne sont pas actualisés."}
        )
        return out

    @staticmethod
    def _frame(params: CostParameters, found: Analysis, currency: str, price_year: int) -> Text:
        """First words of a statement: period, perspective, prices, discounting."""
        years = f"{found.years[0]}-{found.years[-1]}" if len(found.years) > 1 else str(found.years[0])
        rate = f"{100 * found.rate:g} %"
        who = {"public_budget": ("public budget", "budget public"), "society": ("society", "société")}[
            params.perspective
        ]
        return {
            "en": f"{years}, perspective: {who[0]}, {currency} of {price_year}, discounted at {rate} to "
            f"{found.base}",
            "fr": f"{years}, point de vue : {who[1]}, {currency} de {price_year}, actualisation à {rate} en "
            f"{found.base}",
        }

    def _finish(
        self,
        ctx: MethodContext,
        entry: PlanEntry,
        params: CostParameters,
        found: Analysis,
        stats: Any,
        checks: list[Diagnostic],
        entered: list[dict[str, Any]],
        words: Text,
        not_valued: list[Text],
    ) -> None:
        block = self._block(ctx, params, found, checks, entered)
        block = block.model_copy(update={"not_valued": not_valued})
        failed = [d for d in checks if d.verdict == "fail" and d.on_fail == "not_credible"]
        text = dict(words)
        if found.effect.finding is None:
            origin = params.effect.origin
            text = {
                "en": f"Scenario, not a finding of this evaluation: the effect is an entered assumption "
                f"({origin}). {text['en']}",
                "fr": f"Scénario, et non un constat de cette évaluation : l'effet est une hypothèse saisie "
                f"({origin}). {text['fr']}",
            }
        else:
            name = found.effect.finding["id"]
            text = {
                "en": f"{text['en']} The effect is that of {name}.",
                "fr": f"{text['fr']} L'effet est celui de {name}.",
            }
        if failed:
            text["en"] += (
                " Not credible, diagnostics that fail: "
                + "; ".join(d.label.get("en", d.id) for d in failed)
                + "."
            )
            text["fr"] += (
                " Non crédible, diagnostics non satisfaits : "
                + " ; ".join(d.label.get("fr", d.id) for d in failed)
                + "."
            )
        feeds: dict[str, str] = {d.id: d.filter for d in self.spec.diagnostics}
        filters = filters_from_diagnostics(
            checks,
            feeds,
            statistical_evidence=[
                "the effect comes from an accepted impact finding"
                if found.effect.finding is not None
                else "the effect is a labelled assumption"
            ],
            interpretability_evidence=["price year, discount rate, horizon and perspective are stated"],
        )
        ctx.findings.add(
            "cost_result",
            text["en"],
            text["fr"],
            stats,
            filters,
            questions=[entry.question],
            cost=block,
            subject={"outcome": found.indicator.id},
            limits=[limit["id"] for limit in LIMITS],
            role="primary",
            reason="; ".join(d.id for d in failed),
        )


def finding_design(finding: dict[str, Any] | None) -> str:
    return str(finding["impact"]["design"]["label"]["en"]) if finding else ""


def _entry(en: str, fr: str, value: float | None, source: Source) -> dict[str, Any]:
    return {"what": {"en": en, "fr": fr}, "value": value, "source": source.text}


def shown(value: float, lang: str) -> str:
    """Money and quantities: whole numbers when large, three figures when small."""
    if abs(value) >= 100:
        text = f"{value:,.0f}"
    elif abs(value) >= 1:
        text = f"{value:,.2f}".rstrip("0").rstrip(".")
    else:
        text = f"{value:.3g}"
    return text.replace(",", " ") if lang == "fr" else text


def _per_unit(cost: Array, gain: Array) -> Array:
    """Cost for one unit gained. A draw in which nothing is gained has no finite cost per unit: it
    belongs at the expensive end, not among the negative figures that a plain division would give."""
    out = np.full(len(cost), np.inf)
    np.divide(cost, gain, out=out, where=gain > 0)
    return out


def quantiles(values: Array) -> tuple[float, float]:
    low, high = np.quantile(values, [0.025, 0.975])
    return float(low), float(high)


class CostEffectiveness(_CostMethod):
    spec = MethodSpec(
        id="economics.cost_effectiveness",
        version="1.0.0",
        family="cost",
        title={"en": "Cost-effectiveness", "fr": "Coût-efficacité"},
        answers=frozenset({"value_for_money"}),
        requires=_requirements(),
        finding_kinds=frozenset({"cost_result"}),
        needs_locked_plan=True,
        diagnostics=DIAGNOSTICS,
        limits=("L-cost-entered", "L-cost-transfer"),
        parameters=CostParameters,
    )

    def _emit(self, ctx: MethodContext, entry: PlanEntry, params: CostParameters, found: Analysis) -> None:
        costs = ctx.pack.policy.costs
        assert costs is not None
        currency, stats = costs.currency, ctx.findings.stats()
        words = {lang: found.valued.unit.get(lang) or found.valued.unit["en"] for lang in LANGS}
        frame = self._frame(params, found, currency, costs.price_year)
        _common_statistics(stats, params, found, currency, ctx)
        text = {
            "en": f"Cost-effectiveness ({frame['en']}): {shown(found.cost, 'en')} {currency}",
            "fr": f"Coût-efficacité ({frame['fr']}) : {shown(found.cost, 'fr')} {currency}",
        }
        if found.usable:
            ratio = found.cost / found.gain
            low, high = quantiles(_per_unit(found.cost_draws, found.gain_draws))
            for name, value in (
                ("cost_per_unit", ratio),
                ("cost_per_unit_low", low),
                ("cost_per_unit_high", high),
            ):
                stats.add(name, value, unit=currency)
            text["en"] += (
                f" for {shown(found.gain, 'en')} units of outcome, or {shown(ratio, 'en')} per "
                f"{words['en']} (95 % range {shown(low, 'en')} to {shown(high, 'en')})."
            )
            text["fr"] += (
                f" pour {shown(found.gain, 'fr')} unités de résultat, soit {shown(ratio, 'fr')} par "
                f"{words['fr']} (intervalle à 95 % : {shown(low, 'fr')} à {shown(high, 'fr')})."
            )
        elif not found.detected:
            text["en"] += f". The interval of the effect includes zero: no cost per {words['en']} is given."
            text["fr"] += (
                f". L'intervalle de l'effet contient zéro : aucun coût par {words['fr']} n'est donné."
            )
        else:
            text["en"] += ". The effect goes against the objective: a cost per unit would have no meaning."
            text["fr"] += ". L'effet va contre l'objectif : un coût par unité n'aurait pas de sens."
        entered, conclusion = [], None
        limit = found.valued.threshold
        if limit is not None:
            # Written as a net benefit, so that draws with no gain count as too costly.
            conclusion = limit.value * found.gain_draws - found.cost_draws >= 0
            share = 100 * float(conclusion.mean())
            needed = found.cost / (limit.value * found.weight)
            stats.add("threshold", limit.value, unit=currency)
            stats.add("share_under_threshold", share, unit="%")
            stats.add("break_even_effect", needed, digits=5)
            entered.append(
                _entry(
                    "most that one unit of the outcome is worth paying",
                    "le plus que vaut une unité de résultat",
                    limit.value,
                    limit.source,
                )
            )
            limits_en, limits_fr = shown(limit.value, "en"), shown(limit.value, "fr")
            text["en"] += (
                f" In {share:.0f} % of the draws one unit costs less than the declared threshold of "
                f"{limits_en}; an effect of {shown(needed, 'en')} per unit reached is what it takes."
            )
            text["fr"] += (
                f" Dans {share:.0f} % des tirages, une unité coûte moins que le seuil déclaré de "
                f"{limits_fr} ; il y faut un effet de {shown(needed, 'fr')} par unité atteinte."
            )
        checks = self._checks(ctx, params, found, conclusion)
        self._finish(ctx, entry, params, found, stats, checks, entered, text, [])


class CostBenefit(_CostMethod):
    spec = MethodSpec(
        id="economics.cost_benefit",
        version="1.0.0",
        family="cost",
        title={"en": "Cost-benefit", "fr": "Coûts-avantages"},
        answers=frozenset({"value_for_money"}),
        requires=_requirements(),
        finding_kinds=frozenset({"cost_result"}),
        needs_locked_plan=True,
        diagnostics=DIAGNOSTICS,
        limits=("L-cost-entered", "L-cost-transfer"),
        parameters=CostParameters,
    )

    def _emit(self, ctx: MethodContext, entry: PlanEntry, params: CostParameters, found: Analysis) -> None:
        costs, value = ctx.pack.policy.costs, found.valued.value
        assert costs is not None
        if value is None:
            raise MethodError(f"the pack declares no monetary value for one unit of {found.indicator.id}")
        currency, stats = costs.currency, ctx.findings.stats()
        words = {lang: found.valued.unit.get(lang) or found.valued.unit["en"] for lang in LANGS}
        frame = self._frame(params, found, currency, costs.price_year)
        _common_statistics(stats, params, found, currency, ctx)
        worth = value.amount.draw(np.random.default_rng([ctx.seed, 1]), params.draws)
        benefit = value.amount.central * found.gain
        net, net_draws = benefit - found.cost, worth * found.gain_draws - found.cost_draws
        low, high = quantiles(net_draws)
        share = 100 * float((net_draws > 0).mean())
        needed = found.cost / (value.amount.central * found.weight)
        for name, figure in (
            ("value_of_one_unit", value.amount.central),
            ("benefit", benefit),
            ("net_present_value", net),
            ("net_present_value_low", low),
            ("net_present_value_high", high),
        ):
            stats.add(name, figure, unit=currency)
        stats.add("benefit_cost_ratio", benefit / found.cost)
        stats.add("share_positive", share, unit="%")
        stats.add("break_even_effect", needed, digits=5)
        text = {
            "en": f"Cost-benefit ({frame['en']}): net present value {shown(net, 'en')} {currency} (95 % "
            f"range "
            f"{shown(low, 'en')} to {shown(high, 'en')}), {shown(benefit / found.cost, 'en')} of benefit for "
            f"1 of cost; it is positive in {share:.0f} % of the draws. It is zero with an effect of "
            f"{shown(needed, 'en')} per unit reached",
            "fr": f"Coûts-avantages ({frame['fr']}) : valeur actuelle nette {shown(net, 'fr')} {currency} "
            f"(intervalle à 95 % : {shown(low, 'fr')} à {shown(high, 'fr')}), "
            f"{shown(benefit / found.cost, 'fr')} d'avantage pour 1 de coût ; elle est positive dans "
            f"{share:.0f} % des tirages. Elle est nulle avec un effet de {shown(needed, 'fr')} par unité "
            f"atteinte",
        }
        if found.usable:
            least = found.cost / found.gain
            stats.add("break_even_value", least, unit=currency)
            text["en"] += f", or if one {words['en']} is worth {shown(least, 'en')}."
            text["fr"] += f", ou si une unité ({words['fr']}) vaut {shown(least, 'fr')}."
        else:
            text["en"] += "." if found.detected else ". The interval of the effect includes zero."
            text["fr"] += "." if found.detected else ". L'intervalle de l'effet contient zéro."
        left_out = self._not_valued(ctx, found)
        if left_out:
            text["en"] += " Not valued, and not zero: " + "; ".join(t["en"] for t in left_out) + "."
            text["fr"] += " Non valorisé, et non nul : " + " ; ".join(t["fr"] for t in left_out) + "."
        entered = [
            _entry(
                "money for one unit of the outcome",
                "valeur d'une unité de résultat",
                value.amount.central,
                value.source,
            )
        ]
        checks = self._checks(ctx, params, found, net_draws > 0)
        self._finish(ctx, entry, params, found, stats, checks, entered, text, left_out)

    @staticmethod
    def _not_valued(ctx: MethodContext, found: Analysis) -> list[Text]:
        """Other outcomes of the evaluation, and what the pack lists: never set to zero in silence."""
        pack = ctx.pack
        out = []
        for indicator in pack.evaluation.indicators:
            if indicator.id != found.indicator.id:
                name = indicator.label.get("en", indicator.id)
                out.append({"en": name, "fr": indicator.label.get("fr") or name})
        return out + [
            {"en": t.get("en", ""), "fr": t.get("fr") or t.get("en", "")} for t in pack.economics.not_valued
        ]


def _common_statistics(
    stats: Any, params: CostParameters, found: Analysis, currency: str, ctx: MethodContext
) -> None:
    units = int(found.reached.sum())
    counted = (
        params.reached == "recorded"
        and ctx.pack.datasets[ctx.entry.dataset if ctx.entry else ""].disclosure == "unit_records"
    )
    stats.add("cost", found.cost, unit=currency)
    low, high = quantiles(found.cost_draws)
    if high > low:
        stats.add("cost_low", low, unit=currency)
        stats.add("cost_high", high, unit=currency)
    stats.add("units_reached", units, numerator_n=units if counted else None)
    stats.add("effect_per_unit", found.effect.value, digits=5)
    stats.add("effect_per_unit_low", found.effect.low, digits=5)
    stats.add("effect_per_unit_high", found.effect.high, digits=5)
    stats.add("outcome_gained", found.gain)
    gained = quantiles(found.gain_draws)
    stats.add("outcome_gained_low", gained[0])
    stats.add("outcome_gained_high", gained[1])


LIMITS: list[dict[str, str]] = [
    {
        "id": "L-cost-entered",
        "raised_by": "economics",
        "family": "method",
        "limit": "The result depends on figures that were entered (rate, prices, values, thresholds), each "
        "listed "
        "with its source.",
        "limit_fr": "Le résultat dépend de chiffres saisis (taux, prix, valeurs, seuils), chacun donné avec "
        "sa "
        "source.",
    },
    {
        "id": "L-cost-transfer",
        "raised_by": "economics",
        "family": "scope",
        "limit": "The effect is applied to every unit reached, although it was estimated on some of them.",
        "limit_fr": "L'effet est appliqué à toutes les unités atteintes, bien qu'il ait été estimé sur une "
        "partie "
        "d'entre elles.",
    },
]
