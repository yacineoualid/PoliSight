"""What the impact designs share: the sample, and the finding that states an effect."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from scipy.stats import chi2
from statsmodels.stats.multitest import multipletests

from polisight.advisor.facts import Facts
from polisight.advisor.mde import multiplier
from polisight.advisor.table import DESIGNS, judge
from polisight.advisor.thresholds import Thresholds
from polisight.core.evaluation import Indicator
from polisight.core.pack import Pack
from polisight.evaluation.plan import PlanEntry
from polisight.findings.model import AssumptionRef, Diagnostic, Estimand, ImpactBlock, Uncertainty
from polisight.impact.weighting import Effect
from polisight.methods.context import STUDY_ID, MethodContext, MethodError
from polisight.validation.filters import filters_from_diagnostics

Array = NDArray[np.float64]
Text = dict[str, str]
MIN_ARM = 30  # units in each group behind any estimate (docs/SPEC_PHASE2.md, section 5.2)
MAX_LEVELS = 10
# Stated only with the estimates that need them.
SPECIAL_ASSUMPTIONS = ("only_through_treatment", "comparison_unaffected")
BEFORE_ROLES = ("covariate", "equity_dimension", "running_variable", "entry_period", "stratum")


# What stands behind an estimate: the names of the two counts. The minimum cell protects units;
# places of an aggregate and periods of a series are counted as they are (docs/SPEC_PHASE2.md, 3.6).
COUNTS = {
    "units": ("treated_units", "comparison_units"),
    "places": ("treated_places", "comparison_places"),
    "periods": ("periods_after", "periods_before"),
}


def bounded(value: float) -> float | None:
    """A limit that does not exist (an interval open on one side) is stored as missing."""
    return value if np.isfinite(value) else None


def fmt(value: float) -> str:
    if not np.isfinite(value):
        return "∞" if value > 0 else "−∞"
    return f"{value:.3f}".rstrip("0").rstrip(".") if abs(value) >= 0.0005 else "0"


@dataclass
class Result:
    """One estimate before it becomes a finding."""

    outcome: Indicator
    role: Literal["primary", "secondary", "subgroup"]
    effect: Effect
    n_treated: int
    n_comparison: int
    diagnostics: list[Diagnostic]
    population: Text
    period: dict[str, str]
    unit: str
    estimand: Text
    estimand_name: str
    design_label: Text
    group: Text | None = None  # subgroup, in words
    group_id: str = ""
    robustness: dict[str, Any] = field(default_factory=dict)
    sensitivity: dict[str, Any] = field(default_factory=dict)
    figures: list[tuple[str, float, str]] = field(default_factory=list)  # further statistics
    adjusted: float | None = None
    heterogeneity: float | None = None
    extra_assumptions: tuple[str, ...] = ()  # assumptions only this estimate needs
    remark: Text | None = None  # added to the statement
    note: Text | None = None  # how the interval was obtained, when it needs saying
    references: list[tuple[Text, float]] = field(default_factory=list)  # shown for comparison only
    counted: Literal["units", "places", "periods"] = "units"


@dataclass
class Sample:
    frame: pd.DataFrame  # `_t` is 1 for the treated; outcomes and covariates under their names
    outcomes: list[tuple[Indicator, Literal["primary", "secondary"]]]
    pool: bool  # the comparison units come from a declared pool


def planned_entry(ctx: MethodContext) -> PlanEntry:
    if ctx.entry is None:
        raise MethodError(f"{ctx.spec.id} needs to know the question and the outcome: neither the plan "
                          f"nor the pack (`designs`) has an entry for it")
    if ctx.entry.primary_outcome is None:
        raise MethodError(f"{ctx.spec.id}: the plan entry of {ctx.entry.question} names no primary outcome")
    return ctx.entry


def check_covariates(ctx: MethodContext, dataset: str, names: list[str]) -> None:
    """Adjustment variables are measured before entry: anything else would bias the comparison."""
    spec = ctx.pack.datasets[dataset]
    allowed = {v for role in BEFORE_ROLES for v in [*spec.many(role), spec.one(role)] if v}
    allowed |= {v for v in spec.many("outcome") if v not in spec.measured_after}
    stray = sorted(set(names) - allowed)
    if stray:
        raise MethodError(f"adjustment variables must be declared as measured before entry: {stray}")


def load_sample(ctx: MethodContext, entry: PlanEntry, covariates: list[str], *,
                allow_pool: bool, use_treatment: bool = True) -> Sample:
    """The study's units with their outcomes. `_t` is the treatment variable, or 1 for the
    study's units and 0 for a comparison pool; with `use_treatment=False` it is left out."""
    spec = ctx.pack.datasets[entry.dataset]
    roles = [role for role in spec.roles if role in ctx.spec.roles_of(spec.shape)]
    frame = ctx.dataset(entry.dataset, roles)
    primary = ctx.pack.evaluation.indicator(str(entry.primary_outcome))
    outcomes: list[tuple[Indicator, Literal["primary", "secondary"]]] = [(primary, "primary")]
    outcomes += [(ctx.pack.evaluation.indicator(i), "secondary") for i in entry.secondary_outcomes]
    outcomes = [(i, role) for i, role in outcomes if i.dataset == entry.dataset]
    if (primary, "primary") not in outcomes:
        raise MethodError(f"the primary outcome {primary.id} is not in dataset `{entry.dataset}`")
    if any(i.variable not in spec.many("outcome") for i, _ in outcomes):
        raise MethodError("an outcome of the plan has no `outcome` role in the dataset")
    treatment = spec.one("treatment")
    pool = treatment is None and use_treatment
    if treatment is not None and use_treatment:
        known = pd.to_numeric(frame[treatment], errors="coerce")
        frame = frame[known.notna()].assign(_t=(known[known.notna()] > 0).astype(float))
    elif not use_treatment:
        frame = frame.copy()
    elif allow_pool:
        entry_period = spec.one("entry_period")
        wanted = [i.variable for i, _ in outcomes] + covariates
        comparison = ctx.pack.counterfactual.comparison
        source = comparison.entry if comparison is not None else None
        others = ctx.comparison_pool([*wanted, *([source] if entry_period and source else [])])
        if entry_period and source and source != entry_period:
            others = others.rename(columns={source: entry_period})
        frame = pd.concat([frame.assign(_t=1.0), others.assign(_t=0.0)], ignore_index=True)
    else:
        raise MethodError("the dataset has no `treatment` role")
    segments = ctx.run_dir / "store" / "segments.csv"
    if spec.registry and segments.exists():
        frame = frame.merge(pd.read_csv(segments)[[STUDY_ID, "segment"]], on=STUDY_ID, how="left")
    return Sample(frame.reset_index(drop=True), outcomes, pool)


def require_feasible(ctx: MethodContext, design_id: str, facts: Facts) -> None:
    """A design that the advisor's table finds not feasible is not run."""
    design = next(d for d in DESIGNS if d.id == design_id)
    limits = Thresholds.model_validate(ctx.pack.advisor.get("thresholds", {}))
    found = judge(design, facts, limits)
    if found.verdict == "N":
        raise MethodError(f"{design_id} is not feasible (row {found.row}): {found.reason['en']}")


def unit_of_effect(outcome: Indicator) -> str:
    """A difference between two percentages is in percentage points."""
    return "percentage points" if outcome.unit == "%" else outcome.unit


def outcome_values(frame: pd.DataFrame, outcome: Indicator) -> tuple[Array, str]:
    """Values of an outcome and the unit of its effect. A 0/1 outcome is read in percentage points."""
    values = pd.to_numeric(frame[outcome.variable], errors="coerce")
    if set(values.dropna().unique()) <= {0, 1}:
        return (values * 100).to_numpy(dtype=float), "percentage points"
    return values.to_numpy(dtype=float), unit_of_effect(outcome)


def design_matrix(frame: pd.DataFrame, covariates: list[str]) -> tuple[Array, dict[str, list[int]]]:
    """Constant and covariates: numeric ones standardised, the others as indicators."""
    columns: list[Array] = [np.ones(len(frame))]
    where: dict[str, list[int]] = {}
    for name in covariates:
        values = frame[name]
        numeric = pd.api.types.is_numeric_dtype(values)
        parts: list[Array] = []
        if numeric:
            v = values.to_numpy(dtype=float)
            if v.std() > 0:
                parts = [(v - v.mean()) / v.std()]
        else:
            levels = values.astype(str).value_counts()
            parts = [(values.astype(str) == level).to_numpy(dtype=float)
                     for level in sorted(levels.index[1:])]
        where[name] = list(range(len(columns), len(columns) + len(parts)))
        columns += parts
    return np.column_stack(columns), where


def _pre_treatment_segments(pack: Pack) -> str | None:
    """Why segments may not split an effect, or None when they may."""
    space = pack.spaces.get(pack.analysis.segmentation.space or next(iter(pack.spaces), ""))
    if space is None:
        return "the study has no segmentation"
    r = pack.representation
    used = [v for v in [*r.log1p_then_robust, *r.robust, *r.binary, *r.one_hot] if v not in space.exclude]
    used += space.add_robust
    measured = {d.variable: d.measured for d in pack.dictionary}
    late = sorted(v for v in used if measured.get(v) != "before")
    if late:
        return (f"segments are built on variables that are not declared as measured before entry ({late}): "
                f"splitting an effect by them would bias it")
    return None


def subgroups(ctx: MethodContext, sample: Sample, names: list[str], covariates: list[str]
              ) -> list[tuple[str, str, pd.Series, bool]]:
    """(variable, level, mask, independent) of every declared subgroup.

    Segments of participants cannot be assigned to units of a comparison pool: each segment is
    then compared with the whole pool, and the comparisons are not independent.
    """
    out = []
    for name in names:
        if name == "segment":
            reason = _pre_treatment_segments(ctx.pack)
            if reason is None and "segment" not in sample.frame:
                reason = "the exploratory analysis has not been run: there are no segments"
            if reason:
                raise MethodError(f"effects by segment are refused: {reason}")
        elif name not in covariates and name not in sample.frame:
            raise MethodError(f"subgroup variable `{name}` is not available for both groups")
        else:
            check_covariates(ctx, ctx.entry.dataset if ctx.entry else "", [name])
        values = sample.frame[name]
        if sample.pool and name != "segment" and values[sample.frame["_t"] == 0].isna().all():
            raise MethodError(f"subgroup variable `{name}` is not recorded in the comparison pool")
        levels = sorted(values.dropna().astype(str).unique())
        if len(levels) > MAX_LEVELS:
            raise MethodError(f"subgroup variable `{name}` has more than {MAX_LEVELS} values")
        shared = name == "segment" and sample.pool
        for level in levels:
            mask = values.astype(str) == level
            if shared:
                mask |= sample.frame["_t"] == 0
            out.append((name, level, mask, not shared))
    return out


def period_of_units(ctx: MethodContext, frame: pd.DataFrame, dataset: str) -> dict[str, str]:
    """Entry periods of the treated units behind an estimate, else the start of the policy."""
    variable = ctx.pack.datasets[dataset].one("entry_period")
    if variable and variable in frame:
        years = pd.to_numeric(frame.loc[frame["_t"] == 1, variable], errors="coerce").dropna()
        if len(years):
            return {"from": f"{years.min():g}", "to": f"{years.max():g}"}
    start = ctx.pack.policy.timing.start
    return {"from": str(start.year) if start else "undeclared", "to": ""}


def skipped(ctx: MethodContext, id: str) -> Diagnostic:
    """A diagnostic that the data do not allow to compute."""
    spec = next(d for d in ctx.spec.diagnostics if d.id == id)
    return Diagnostic(id=id, label=dict(spec.text), value=None, threshold=dict(spec.threshold),
                      verdict="not_applicable", on_fail=spec.on_fail)


def withheld(ctx: MethodContext, why: str) -> None:
    ctx.journal.log("impact", ctx.spec.id, "withheld", f"estimate withheld: {why}")


def check(ctx: MethodContext, id: str, value: float, ok: Callable[[float, float], bool]) -> Diagnostic:
    """A diagnostic with the wording and the threshold that the method declared."""
    spec = next(d for d in ctx.spec.diagnostics if d.id == id)
    limit = next(iter(spec.threshold.values()))
    return Diagnostic(id=id, label=dict(spec.text), value=round(float(value), 4),
                      threshold=dict(spec.threshold), verdict="pass" if ok(value, limit) else "fail",
                      on_fail=spec.on_fail)


def adjust(results: list[Result], method: str, alpha: float) -> None:
    """Correct the p-values of secondary outcomes and declared subgroups within one question."""
    several = [r for r in results if r.role != "primary"]
    if several and method != "none":
        name = {"holm": "holm", "bh": "fdr_bh"}[method]
        corrected = multipletests([r.effect.p_value for r in several], alpha=alpha, method=name)[1]
        for result, p in zip(several, corrected, strict=True):
            result.adjusted = float(p)


def test_difference(results: list[Result]) -> None:
    """Do independent subgroups of one variable differ? Cochran's Q on their estimates."""
    for name in {r.group_id.split("=")[0] for r in results if r.group_id}:
        group = [r for r in results if r.group_id.split("=")[0] == name and r.effect.se]
        if len(group) < 2:
            continue
        value = np.array([r.effect.value for r in group])
        weight = 1 / np.array([float(r.effect.se or 1) for r in group]) ** 2
        q = float((weight * (value - np.average(value, weights=weight)) ** 2).sum())
        for r in group:
            r.heterogeneity = float(chi2.sf(q, len(group) - 1))


def statement(result: Result, detectable: float, label: Text, failed: list[Diagnostic], detected: bool,
              lang: str) -> str:
    points = {"en": "percentage points", "fr": "points de pourcentage"}
    words = points if result.unit == points["en"] else result.outcome.unit_label
    e, name = result.effect, words.get(lang, result.unit)
    unit = f" {name}" if name else ""
    figures = (fmt(e.value) + unit, fmt(e.low), fmt(e.high))
    design = result.design_label[lang]
    group = f" ({result.group[lang]})" if result.group else ""
    who = result.population[lang]
    if lang == "fr":
        text = (f"Effet estimé sur « {label['fr']} »{group}, pour {who}, par {design} : {fmt(e.value)}{unit} "
                f"(intervalle à 95 % : {figures[1]} à {figures[2]}).")
        if e.low <= 0 <= e.high:
            text += " Aucun effet n'a été détecté" + (
                "." if bounded(detectable) is None else
                f" ; un effet d'au moins {fmt(detectable)}{unit} aurait probablement été détecté.")
        elif not detected:
            text += (f" Après correction pour tests multiples, aucun effet n'a été détecté (valeur p "
                     f"corrigée : {result.adjusted:.3f}).")
        if result.remark:
            text += " " + result.remark["fr"]
        if failed:
            text += (" Non crédible, diagnostics non satisfaits : "
                     + " ; ".join(d.label.get("fr", d.id) for d in failed) + ".")
        return text
    text = (f"Estimated effect on \"{label['en']}\"{group}, for {who}, by {design}: {figures[0]} "
            f"(95 % interval {figures[1]} to {figures[2]}).")
    if e.low <= 0 <= e.high:
        text += " No effect was detected" + (
            "." if bounded(detectable) is None else f"; an effect of at least {fmt(detectable)}{unit} would "
            "likely have been detected.")
    elif not detected:
        text += (f" After correction for multiple tests, no effect was detected (corrected p-value "
                 f"{result.adjusted:.3f}).")
    if result.remark:
        text += " " + result.remark["en"]
    if failed:
        text += (" Not credible, diagnostics that fail: "
                 + "; ".join(d.label.get("en", d.id) for d in failed) + ".")
    return text


def emit(ctx: MethodContext, entry: PlanEntry, results: list[Result], limits: list[str]) -> None:
    """Turn results into findings: every figure a statistic, every statement from a template."""
    feeds: dict[str, str] = {d.id: d.filter for d in ctx.spec.diagnostics}
    for r in results:
        e = r.effect
        stats = ctx.findings.stats()
        group = r.group_id
        units, (first, second) = r.counted == "units", COUNTS[r.counted]
        n = r.n_treated + r.n_comparison if units else None
        estimate = stats.add("effect", e.value, unit=r.unit, group=group, denominator_n=n)
        low = stats.add("interval_low", bounded(e.low), unit=r.unit, group=group)
        high = stats.add("interval_high", bounded(e.high), unit=r.unit, group=group)
        stats.add(first, r.n_treated, group=group, denominator_n=r.n_treated if units else None)
        stats.add(second, r.n_comparison, group=group, denominator_n=r.n_comparison if units else None)
        se = stats.add("standard_error", e.se, unit=r.unit, group=group) if e.se is not None else None
        p = stats.add("p_value", e.p_value, group=group, digits=4)
        adjusted = stats.add("adjusted_p_value", r.adjusted, group=group, digits=4) \
            if r.adjusted is not None else None
        spread = e.se if e.se is not None else (e.high - e.low) / (2 * 1.959964)
        excludes = not e.low <= 0 <= e.high
        detected = excludes and (r.adjusted is None or r.adjusted <= entry.alpha)
        detectable = multiplier(entry.alpha, 0.80) * spread
        smallest = stats.add("detectable_effect", bounded(detectable), unit=r.unit, group=group)
        if r.heterogeneity is not None:
            stats.add("subgroups_differ_p_value", r.heterogeneity, group=group, digits=4)
        for name, value, unit in r.figures:
            stats.add(name, value, unit=unit, group=group)
        references = []
        for i, (words, value) in enumerate(r.references, start=1):
            shown = stats.add(f"reference_{i}", value, unit=r.unit, group=group)
            references.append({"label": words, "estimate": shown.id})
        for d in r.diagnostics:
            stats.add(f"diagnostic_{d.id}", d.value, group=group, digits=4)
        failed = [d for d in r.diagnostics if d.verdict == "fail" and d.on_fail == "not_credible"]
        label = r.outcome.label or {"en": r.outcome.id}
        label = {"en": label.get("en", r.outcome.id), "fr": label.get("fr") or label.get("en", r.outcome.id)}
        filters = filters_from_diagnostics(
            r.diagnostics, feeds,
            statistical_evidence=[
                f"at least {MIN_ARM} units in each group" if units else
                f"{first.replace('_', ' ')}: {r.n_treated}, {second.replace('_', ' ')}: {r.n_comparison}",
                f"inference: {e.inference}"],
            interpretability_evidence=["estimand, population and period are stated",
                                       "the effect is in the unit of the outcome"])
        impact = ImpactBlock(
            estimand=Estimand(name=r.estimand_name, text=r.estimand, population=r.population,
                              period=r.period, outcome=r.outcome.id, unit_of_effect=r.unit),
            design={"id": ctx.spec.id, "label": r.design_label}, estimate=estimate.id,
            uncertainty=Uncertainty(
                interval=[low.id, high.id], level=1 - entry.alpha, standard_error=se.id if se else None,
                inference={"method": e.inference, **({"note": r.note} if r.note else {})}, p_value=p.id,
                adjusted_p_value=adjusted.id if adjusted else None,
                adjustment=entry.multiplicity if adjusted else None),
            assumptions=[AssumptionRef(id=a.id, label=dict(a.text), testable=a.testable,
                                       probed_by=list(a.probed_by)) for a in ctx.spec.assumptions
                         if a.id not in SPECIAL_ASSUMPTIONS or a.id in r.extra_assumptions],
            diagnostics=r.diagnostics, sensitivity=r.sensitivity, reference_estimates=references,
            minimum_detectable_effect=smallest.id,
            detected=detected)
        ctx.findings.add(
            "impact_subgroup" if r.role == "subgroup" else "impact_estimate",
            statement(r, detectable, label, failed, detected, "en"),
            statement(r, detectable, label, failed, detected, "fr"),
            stats, filters, questions=[entry.question], impact=impact, robustness=r.robustness,
            subject={"outcome": r.outcome.id, **({"subgroup": group} if group else {})}, limits=limits,
            role=r.role, reason="; ".join(d.id for d in failed))


LIMITS: dict[str, dict[str, Any]] = {
    "L-its-no-comparison": {
        "family": "method",
        "limit": "The series is compared with its own past only: no comparison series absorbs the shocks "
        "that "
                 "touch everyone.",
        "limit_fr": "La série n'est comparée qu'à son propre passé : aucune série de comparaison n'absorbe "
        "les "
                    "chocs qui touchent tout le monde."},
    "L-its-season": {
        "family": "data",
        "limit": "Fewer than two full seasonal cycles before the start: seasons are not modelled.",
        "limit_fr": "Moins de deux cycles saisonniers complets avant le début : les saisons ne sont pas "
                    "modélisées."},
    "L-effect-local": {
        "family": "scope",
        "limit": "The effect is that of units close to the cut-off; it says nothing of units far from it.",
        "limit_fr": "L'effet est celui des unités proches du seuil ; il ne dit rien de celles qui en sont "
                    "éloignées."},
    "L-effect-assumptions": {
        "family": "method",
        "limit": "An effect holds only under the assumptions stated with it, which the data cannot prove.",
        "limit_fr": "Un effet ne vaut que sous les hypothèses énoncées avec lui, que les données ne peuvent "
                    "pas prouver."},
    "L-effect-missing-outcome": {
        "family": "data",
        "limit": "The outcome is missing for part of the units; the estimate describes those whose outcome "
                 "is recorded.",
        "limit_fr": "Le résultat manque pour une partie des unités ; l'estimation décrit celles dont le "
                    "résultat est enregistré."},
}


def limits_of(ids: list[str]) -> list[dict[str, Any]]:
    return [{"id": i, "raised_by": "impact design", **LIMITS[i]} for i in ids]
