"""Who would enter, who would leave and what it would cost under another rule.

The simulation is static: it applies each rule to the units recorded and changes nothing in what
they do. Unit-level results stay in memory; counts and shares are written, under the minimum cell.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from pydantic import BaseModel, ConfigDict, Field, model_validator

from polisight.advisor.facts import dataset_facts
from polisight.core.economics import Uncertain
from polisight.core.rules import Amount, Decision, Eligibility, Rule, RuleError, amounts, describe, evaluate
from polisight.findings.model import SimulationBlock
from polisight.impact.common import check, require_feasible
from polisight.methods.context import STUDY_ID, MethodContext, MethodError
from polisight.methods.spec import DiagnosticSpec, MethodResult, MethodSpec, Requirement
from polisight.validation.filters import filters_from_diagnostics

Array = NDArray[np.float64]
Mask = NDArray[np.bool_]
Text = dict[str, str]
MIN_GROUP = 30  # entitled units behind an observed take-up; smaller groups use the overall one
STATIC: Text = {
    "en": "Static simulation: no change in behaviour is modelled (take-up, sorting around the threshold, "
    "prices).",
    "fr": "Simulation statique : aucun changement de comportement n'est modélisé (recours, tri autour du "
    "seuil, "
    "prix).",
}


class _Parameters(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Alternative(_Parameters):
    id: str = Field(pattern=r"^[a-z0-9_]{1,40}$")
    label: Text
    rule: Rule
    amount: Amount | None = None  # none: the amount in force


class TakeUp(_Parameters):
    """Share of the entitled units that take part."""

    source: Literal["observed", "assumed", "full"] = "observed"
    by: str | None = None  # observed: a separate share for each value of this variable
    rate: Uncertain | None = None  # assumed
    origin: str = ""  # assumed: where the figure comes from

    @model_validator(mode="after")
    def _complete(self) -> TakeUp:
        if (self.source == "assumed") != (self.rate is not None):
            raise ValueError("an assumed take-up gives its `rate`, and only it does")
        if self.rate is not None and not self.origin.strip():
            raise ValueError("an assumed take-up says where it comes from (`origin`)")
        if self.by and self.source != "observed":
            raise ValueError("`by` belongs to an observed take-up")
        return self


class SimulationParameters(_Parameters):
    alternatives: list[Alternative] = Field(min_length=1, max_length=10)
    take_up: TakeUp = TakeUp()
    draws: int = 10000

    @model_validator(mode="after")
    def _distinct(self) -> SimulationParameters:
        if len({a.id for a in self.alternatives}) != len(self.alternatives):
            raise ValueError("each alternative has its own identifier")
        return self


@dataclass(frozen=True)
class Recorded:
    """The units of the data, and what is known of them."""

    frame: pd.DataFrame
    weight: Array  # 1 each in a register; the survey weight in a survey
    survey: bool
    taking_part: Mask | None  # recorded participation
    cluster: NDArray[Any]
    stratum: NDArray[Any]
    dimensions: list[str]

    def total(self, values: Array) -> tuple[float, float]:
        """Weighted total, and its sampling error: zero in a register, where every unit is counted.
        In a survey, variation between clusters within strata."""
        weighted = self.weight * values
        if not self.survey:
            return float(weighted.sum()), 0.0
        parts = pd.Series(weighted).groupby([self.stratum, self.cluster]).sum()
        variance = 0.0
        for _, within in parts.groupby(level=0):
            n = len(within)
            if n > 1:
                variance += n / (n - 1) * float(((within - within.mean()) ** 2).sum())
        return float(weighted.sum()), float(np.sqrt(variance))


@dataclass(frozen=True)
class Shares:
    """Take-up of each unit if it is entitled, with what is needed to say how uncertain it is."""

    of_unit: Array
    group: NDArray[np.int64]
    rate: Array  # by group
    behind: Array  # entitled units observed, by group; infinite when the share is not estimated
    draws: Array | None  # an assumed share, drawn
    central: float


class RuleChange:
    spec = MethodSpec(
        id="simulation.rule_change",
        version="1.0.0",
        family="simulation",
        title={"en": "What-if simulation of a rule change", "fr": "Simulation d'un changement de règle"},
        answers=frozenset({"rule_change", "targeting"}),
        requires=(
            Requirement(
                shape="unit_cross_section",
                optional_roles=frozenset(
                    {
                        "covariate",
                        "equity_dimension",
                        "running_variable",
                        "treatment",
                        "entry_period",
                        "cluster",
                        "stratum",
                    }
                ),
            ),
            Requirement(
                shape="survey",
                roles=frozenset({"unit_id", "weight"}),
                optional_roles=frozenset(
                    {
                        "covariate",
                        "equity_dimension",
                        "running_variable",
                        "treatment",
                        "entry_period",
                        "cluster",
                        "stratum",
                    }
                ),
            ),
        ),
        finding_kinds=frozenset({"simulation_result"}),
        needs_locked_plan=True,
        diagnostics=(
            DiagnosticSpec(
                "rule_matches",
                {
                    "en": "share of recorded participants that the declared current rule finds entitled, in "
                    "%",
                    "fr": "part des participants enregistrés que la règle en vigueur déclarée juge "
                    "éligibles, en %",
                },
                {"min": 90.0},
                "warning",
                "statistical",
            ),
            DiagnosticSpec(
                "rule_matches_least",
                {"en": "same share, least level", "fr": "même part, niveau minimal"},
                {"min": 50.0},
                "not_credible",
                "statistical",
            ),
            DiagnosticSpec(
                "undecided",
                {
                    "en": "share of units whose data do not tell whether they are entitled, in %",
                    "fr": "part des unités dont les données ne disent pas si elles sont éligibles, en %",
                },
                {"max": 5.0},
                "warning",
                "statistical",
            ),
            DiagnosticSpec(
                "undecided_most",
                {"en": "same share, highest level", "fr": "même part, niveau maximal"},
                {"max": 20.0},
                "not_credible",
                "statistical",
            ),
        ),
        limits=("L-sim-static", "L-sim-population"),
        parameters=SimulationParameters,
    )

    def run(self, ctx: MethodContext, params: BaseModel) -> MethodResult:
        assert isinstance(params, SimulationParameters)
        entry = ctx.entry
        if entry is None:
            raise MethodError("simulation.rule_change needs a plan entry with the alternative rules")
        applies = ctx.pack.policy.applies_to
        current = applies.eligibility if applies else Eligibility()
        if current.rule is None:
            raise MethodError("the pack declares no current rule (`policy.applies_to.eligibility.rule`)")
        needed = [*current.variables()]
        for option in params.alternatives:
            needed += Eligibility(rule=option.rule, amount=option.amount).variables()
        data = self._load(ctx, entry.dataset, list(dict.fromkeys(needed)), params.take_up.by)
        require_feasible(ctx, self.spec.id, dataset_facts(ctx.pack, ctx.run_dir, entry.dataset))
        try:
            now = evaluate(current.rule, data.frame)
            tables = []
            for option in params.alternatives:
                tables.append(self._simulate(ctx, params, data, current, now, option))
        except RuleError as exc:
            raise MethodError(str(exc)) from exc
        rows = pd.concat(tables, ignore_index=True)
        rows.to_csv(ctx.directory / f"composition_{entry.question.lower()}.csv", index=False)
        return MethodResult(
            findings=ctx.findings.findings, limits=[{"raised_by": "simulation", **limit} for limit in LIMITS]
        )

    # ------------------------------------------------------------------ data

    def _load(self, ctx: MethodContext, dataset: str, needed: list[str], by: str | None) -> Recorded:
        spec = ctx.pack.datasets[dataset]
        late = {*spec.many("outcome"), *spec.measured_after}
        stray = sorted(set(needed) & late)
        if stray:
            raise MethodError(f"a rule cannot use what is measured after entry: {stray}")
        absent = sorted({*needed, *([by] if by else [])} - set(spec.variables()))
        if absent:
            raise MethodError(
                f"variables without a role in dataset `{dataset}`: {absent}. Declare them as "
                f"covariates, or as what they are"
            )
        roles = [role for role in spec.roles if role in self.spec.roles_of(spec.shape)]
        frame = ctx.dataset(dataset, roles).reset_index(drop=True)
        dimensions = spec.many("equity_dimension")
        segments = ctx.run_dir / "store" / "segments.csv"
        if spec.registry and segments.exists():
            frame = frame.merge(pd.read_csv(segments)[[STUDY_ID, "segment"]], on=STUDY_ID, how="left")
            dimensions = [*dimensions, "segment"]
        treatment, survey = spec.one("treatment"), spec.shape == "survey"
        size = len(frame)
        weight = frame[str(spec.one("weight"))].to_numpy(dtype=float) if survey else np.ones(size)
        labels = {
            role: frame[str(spec.one(role))].astype(str).to_numpy() if spec.one(role) else None
            for role in ("cluster", "stratum")
        }
        return Recorded(
            frame,
            weight,
            survey,
            None
            if treatment is None
            else (pd.to_numeric(frame[treatment], errors="coerce").fillna(0) > 0).to_numpy(),
            np.arange(size) if labels["cluster"] is None else labels["cluster"],
            np.zeros(size, dtype=int) if labels["stratum"] is None else labels["stratum"],
            dimensions,
        )

    @staticmethod
    def _take_up(
        params: SimulationParameters,
        data: Recorded,
        now: Decision,
        only_participants: bool,
        rng: np.random.Generator,
    ) -> Shares:
        size = len(data.frame)
        nobody = np.zeros(size, dtype=np.int64)
        chosen = params.take_up
        if chosen.rate is not None:
            drawn = np.clip(chosen.rate.draw(rng, params.draws), 0, 1)
            central = chosen.rate.central
            return Shares(
                np.full(size, central), nobody, np.array([central]), np.array([np.inf]), drawn, central
            )
        if chosen.source == "full" or only_participants or data.taking_part is None:
            if chosen.source == "observed" and data.taking_part is None:
                raise MethodError(
                    "the data record no participation: declare an assumed take-up, or a full one"
                )
            return Shares(np.ones(size), nobody, np.ones(1), np.array([np.inf]), None, 1.0)
        entitled, taking = now.yes, data.taking_part
        overall = (
            float(np.average(taking[entitled], weights=data.weight[entitled])) if entitled.any() else 0.0
        )
        if chosen.by is None:
            rate, behind = np.array([overall]), np.array([float(entitled.sum())])
            return Shares(np.full(size, overall), nobody, rate, behind, None, overall)
        codes, levels = pd.factorize(data.frame[chosen.by].astype(str), sort=True)
        rates, counts = [], []
        for k in range(len(levels)):
            mine = entitled & (codes == k)
            enough = int(mine.sum()) >= MIN_GROUP
            rates.append(float(np.average(taking[mine], weights=data.weight[mine])) if enough else overall)
            counts.append(float(mine.sum() if enough else entitled.sum()))
        rate = np.array(rates)
        return Shares(rate[codes], codes.astype(np.int64), rate, np.array(counts), None, overall)

    # ------------------------------------------------------------------ one alternative

    def _simulate(
        self,
        ctx: MethodContext,
        params: SimulationParameters,
        data: Recorded,
        current: Eligibility,
        now: Decision,
        option: Alternative,
    ) -> pd.DataFrame:
        assert current.rule is not None
        then = evaluate(option.rule, data.frame)
        known = ~now.unknown & ~then.unknown
        enter, leave, stay = known & now.no & then.yes, known & now.yes & then.no, known & now.yes & then.yes
        # Whom the data cover decides what can be said: with participants only, nobody can enter.
        others = known & ~now.yes
        if data.taking_part is not None:
            others = others | (known & ~data.taking_part)
        wider = bool(others.sum() >= ctx.min_cell)
        shares = self._take_up(params, data, now, not wider, np.random.default_rng(ctx.seed))
        recorded, undecided = len(data.frame), int((~known).sum())
        checks = []
        if data.taking_part is not None and data.taking_part.any():
            matched = 100 * float(now.yes[data.taking_part].mean())
            checks = [
                check(ctx, name, matched, lambda v, m: v >= m)
                for name in ("rule_matches", "rule_matches_least")
            ]
        checks += [
            check(ctx, name, 100 * undecided / recorded, lambda v, m: v <= m)
            for name in ("undecided", "undecided_most")
        ]

        stats = ctx.findings.stats()
        moved = [int(enter.sum()) if wider else 0, int(leave.sum())]
        # A small group that enters or leaves could be found again from any total that includes it.
        small = next((n for n in moved if 0 < n < ctx.min_cell), None)
        stats.add("units_recorded", recorded, denominator_n=recorded)
        stats.add("units_undecided", undecided, numerator_n=undecided, denominator_n=recorded)

        def count(name: str, mask: Mask, reveals: bool = False) -> Any:
            total, error = data.total(mask.astype(float))
            n = int(mask.sum())
            item = stats.add(
                name, total, numerator_n=small if reveals and small else n, denominator_n=recorded
            )
            if data.survey and not item.suppressed:
                stats.add(f"{name}_low", max(0.0, total - 1.959964 * error))
                stats.add(f"{name}_high", total + 1.959964 * error)
            return item

        shown = {"now": count("entitled_now", known & now.yes)}
        if wider:
            shown["then"] = count("entitled_then", known & then.yes, reveals=True)
            shown["enter"] = count("entrants", enter)
        shown["leave"] = count("leavers", leave)
        shown["stay"] = count("unchanged", stay, reveals=True)
        currency = ctx.pack.policy.costs.currency if ctx.pack.policy.costs else ""
        money = None
        if current.amount is not None:
            money = self._cost(
                stats,
                data,
                current.amount,
                option.amount or current.amount,
                known & now.yes,
                known & then.yes if wider else stay,
                shares,
                currency,
                small,
            )
            stats.add(
                "take_up",
                100 * shares.central,
                unit="%",
                denominator_n=int((known & now.yes).sum()) if shares.draws is None else None,
            )
        rules = {lang: describe(current.rule, lang) for lang in ("en", "fr")}
        label = {lang: option.label.get(lang) or option.label.get("en", option.id) for lang in ("en", "fr")}
        other = {lang: describe(option.rule, lang) for lang in ("en", "fr")}
        block = SimulationBlock(
            alternative={"id": option.id, "label": label, "rule": other},
            current=rules,
            coverage="wider" if wider else "beneficiaries",
            population={
                "en": "the units recorded, taking part or not" if wider else "current participants only",
                "fr": "les unités enregistrées, participantes ou non"
                if wider
                else "les participants actuels seulement",
            },
            take_up={
                "source": params.take_up.source if wider else "full",
                "value": round(shares.central, 4),
                "origin": params.take_up.origin,
                "by": params.take_up.by,
            },
            diagnostics=checks,
            assumptions=self._assumptions(params, wider, money is not None),
        )
        feeds: dict[str, str] = {d.id: d.filter for d in self.spec.diagnostics}
        filters = filters_from_diagnostics(
            checks,
            feeds,
            statistical_evidence=["every variable of both rules is recorded"],
            robustness_evidence=[
                "the range of the cost reflects the uncertainty of the take-up"
                + (" and the sampling error" if data.survey else "")
            ]
            if money
            else ["counts under each rule, without an uncertain input"],
            interpretability_evidence=["static: no behavioural response, said in the statement"],
        )
        failed = [d for d in checks if d.verdict == "fail" and d.on_fail == "not_credible"]
        sentence = {
            lang: self._statement(lang, label, other, shown, wider, money, currency, failed, data.survey)
            for lang in ("en", "fr")
        }
        ctx.findings.add(
            "simulation_result",
            sentence["en"],
            sentence["fr"],
            stats,
            filters,
            questions=[ctx.entry.question] if ctx.entry else [],
            simulation=block,
            subject={"alternative": option.id},
            limits=[limit["id"] for limit in LIMITS],
            role="primary",
            reason="; ".join(d.id for d in failed),
        )
        groups = {"entitled_now": known & now.yes, "leavers": leave, **({"entrants": enter} if wider else {})}
        return self._composition(data, option.id, groups)

    @staticmethod
    def _cost(
        stats: Any,
        data: Recorded,
        paid_now: Amount,
        paid_then: Amount,
        now: Mask,
        then: Mask,
        shares: Shares,
        currency: str,
        small: int | None,
    ) -> dict[str, Any]:
        """Cost under each rule and the difference, with a range that reflects what is uncertain."""
        before = np.where(now, amounts(paid_now, data.frame), 0.0)
        after = np.where(then, amounts(paid_then, data.frame), 0.0)
        if np.isnan(before).any() or np.isnan(after).any():
            raise MethodError("the amount depends on a variable that is missing for some entitled units")
        out: dict[str, Any] = {}
        for name, values in (("cost_now", before), ("cost_then", after), ("cost_difference", after - before)):
            total, sampling = data.total(values * shares.of_unit)
            if shares.draws is not None:
                full = data.total(values)[0]
                low, high = np.quantile(full * shares.draws, [0.025, 0.975])
                low, high = low - 1.959964 * sampling, high + 1.959964 * sampling
            else:
                by_group = np.bincount(shares.group, weights=data.weight * values, minlength=len(shares.rate))
                variance = float((by_group**2 * shares.rate * (1 - shares.rate) / shares.behind).sum())
                spread = 1.959964 * float(np.sqrt(variance + sampling**2))
                low, high = total - spread, total + spread
            reveals = small if name != "cost_now" else None
            items = [
                stats.add(n, v, unit=currency, digits=0, numerator_n=reveals)
                for n, v in ((name, total), (f"{name}_low", low), (f"{name}_high", high))
            ]
            out[name] = [None if item.suppressed else item.value for item in items]
        return out

    @staticmethod
    def _composition(data: Recorded, option: str, groups: dict[str, Mask]) -> pd.DataFrame:
        rows = []
        for group, mask in groups.items():
            for variable in data.dimensions:
                values = data.frame[variable].astype("string").fillna("not recorded")
                for category in sorted(values.unique()):
                    cell = mask & (values == category).to_numpy(dtype=bool)
                    n, total = int(mask.sum()), float((data.weight * mask).sum())
                    rows.append(
                        {
                            "alternative": option,
                            "group": group,
                            "variable": variable,
                            "category": category,
                            "n": n,
                            "cell_n": int(cell.sum()),
                            "share_pct": 100 * float((data.weight * cell).sum()) / total if total else 0.0,
                        }
                    )
        return pd.DataFrame(
            rows, columns=["alternative", "group", "variable", "category", "n", "cell_n", "share_pct"]
        )

    # ------------------------------------------------------------------ words

    @staticmethod
    def _assumptions(params: SimulationParameters, wider: bool, costed: bool) -> list[Text]:
        out: list[Text] = [
            {
                "en": "Units do not change what they do, declare or earn because the rule changes.",
                "fr": "Les unités ne changent ni leurs actes, ni leurs déclarations, ni leurs revenus parce "
                "que la "
                "règle change.",
            },
            {
                "en": "The variables of the rules are recorded as the administration would read them.",
                "fr": "Les variables des règles sont enregistrées telles que l'administration les lirait.",
            },
        ]
        if costed and wider and params.take_up.source == "observed":
            out.append(
                {
                    "en": "Units that would enter take part as often as those entitled now.",
                    "fr": "Les unités qui entreraient participent aussi souvent que celles qui ont droit "
                    "aujourd'hui.",
                }
            )
        if costed and params.take_up.source == "assumed":
            out.append(
                {
                    "en": f"The take-up is an entered assumption ({params.take_up.origin}).",
                    "fr": f"Le taux de recours est une hypothèse saisie ({params.take_up.origin}).",
                }
            )
        if costed:
            out.append(
                {
                    "en": "Only what the rule grants is counted: neither administration nor payments outside "
                    "the rule.",
                    "fr": "Seul ce que la règle accorde est compté : ni la gestion, ni les versements hors "
                    "règle.",
                }
            )
        return out

    @staticmethod
    def _statement(
        lang: str,
        label: Text,
        rule: Text,
        shown: dict[str, Any],
        wider: bool,
        money: dict[str, Any] | None,
        currency: str,
        failed: list[Any],
        survey: bool,
    ) -> str:
        fr = lang == "fr"

        def number(value: float) -> str:
            text = f"{value:,.0f}"
            return text.replace(",", " ") if fr else text

        def said(key: str) -> str:
            item = shown[key]
            if item.suppressed:
                return "un nombre non divulgué" if fr else "a number that is withheld"
            return number(float(item.value))

        about = ("environ " if fr else "about ") if survey else ""
        if fr:
            text = (
                f"Avec « {label['fr']} » ({rule['fr']}) : {about}{said('now')} unités ont droit aujourd'hui"
            )
            text += (
                (
                    f", {said('then')} auraient droit ; {said('enter')} entreraient et {said('leave')} "
                    f"sortiraient."
                )
                if wider
                else f" ; {said('leave')} sortiraient."
            )
        else:
            text = f'With "{label["en"]}" ({rule["en"]}): {about}{said("now")} units are entitled now'
            text += (
                (
                    f" and {said('then')} would be; {said('enter')} would enter and {said('leave')} would "
                    f"leave."
                )
                if wider
                else f"; {said('leave')} would leave."
            )
        if not wider:
            text += (
                " Qui entrerait est sans réponse : il faut une population plus large que les bénéficiaires "
                "actuels."
                if fr
                else " Who would enter cannot be answered: it needs a population wider than current "
                "beneficiaries."
            )
        if money is not None:
            change = money["cost_difference"]
            if None in change:
                text += (
                    " Le coût n'est pas donné : il révélerait un petit groupe."
                    if fr
                    else " The cost is not given: it would reveal a small group."
                )
            else:
                sign = "+" if change[0] > 0 else ""
                values = tuple(number(v) for v in (money["cost_now"][0], money["cost_then"][0], *change))
                text += (
                    f" Le coût passerait de {values[0]} à {values[1]} {currency} ({sign}{values[2]} ; "
                    f"intervalle {values[3]} à {values[4]})."
                    if fr
                    else f" The cost would go from {values[0]} to {values[1]} {currency} ({sign}{values[2]}; "
                    f"range {values[3]} to {values[4]})."
                )
        text += " " + STATIC[lang]
        if failed:
            names = (
                " ; ".join(d.label.get(lang, d.id) for d in failed)
                if fr
                else "; ".join(d.label.get(lang, d.id) for d in failed)
            )
            text += (
                f" Non crédible, diagnostics non satisfaits : {names}."
                if fr
                else (f" Not credible, diagnostics that fail: {names}.")
            )
        return text


LIMITS: list[dict[str, str]] = [
    {
        "id": "L-sim-static",
        "family": "method",
        "limit": "The simulation applies a rule to units that change nothing in what they do. A real change "
        "may "
        "alter take-up, declared incomes or prices.",
        "limit_fr": "La simulation applique une règle à des unités qui ne changent rien à ce qu'elles font. "
        "Un "
        "changement réel peut modifier le recours, les revenus déclarés ou les prix.",
    },
    {
        "id": "L-sim-population",
        "family": "scope",
        "limit": "The simulation speaks of the units recorded in the data, not of those who never applied "
        "or were "
        "never surveyed.",
        "limit_fr": "La simulation porte sur les unités enregistrées dans les données, non sur celles qui "
        "n'ont "
        "jamais demandé ou jamais été interrogées.",
    },
]
