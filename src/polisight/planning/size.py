"""How many units, and how small an effect could be seen, before there are any data.

The figures are those that the evaluator entered. Those of the advisor for data (`advisor/mde.py`) use the
same functions; `pytest -m planning` checks both against simulated studies.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from itertools import product
from typing import Any

from polisight.advisor.drift import from_correlations, standard_error
from polisight.advisor.mde import BOUNDARY_FACTOR, design_effect, multiplier, two_groups
from polisight.advisor.thresholds import Thresholds
from polisight.core.policy import PolicySpec
from polisight.planning.declared import Expected, Size
from polisight.prep.datasets import period_of

Text = dict[str, str]


def _t(en: str, fr: str) -> Text:
    return {"en": en, "fr": fr}


# What stands in the way of a figure. A figure that rests on nothing would be worse than none.
MISSING: dict[str, Text] = {
    "units": _t("Say how many units are expected inside and outside the policy.",
                "Indiquez combien d'unités sont attendues dans la politique et hors d'elle."),
    "level": _t("Say what share is expected without the policy.",
                "Indiquez quelle part est attendue sans la politique."),
    "spread": _t("Say how much the outcome differs from one unit to another (standard deviation).",
                 "Indiquez de combien le résultat diffère d'une unité à l'autre (écart-type)."),
    "take_up": _t("Not everybody takes part: say what share is expected to.",
                  "Tout le monde ne participe pas : indiquez quelle part est attendue."),
    "alike_in_group": _t("Whole groups enter the policy: say how alike two units of the same group are.",
                         "Des groupes entiers entrent dans la politique : indiquez à quel point deux unités "
                         "d'un même groupe se ressemblent."),
    "groups": _t("The policy enters place by place, not unit by unit: say how many groups (places, offices, "
                 "schools) are expected inside and outside. Their number decides, more than that of the "
                 "units.",
                 "La politique entre lieu par lieu, non unité par unité : indiquez combien de groupes "
                 "(lieux, "
                 "bureaux, écoles) sont attendus dans la politique et hors d'elle. Leur nombre décide, plus "
                 "que "
                 "celui des unités."),
    "alike_next": _t("Say how alike a unit is from one period to the next. Without it, the figure could be "
                     "far too optimistic.",
                     "Indiquez à quel point une unité se ressemble d'une période à la suivante. Sans cela, "
                     "le chiffre pourrait être bien trop optimiste."),
    "alike_far": _t("Say how alike a unit is over many periods. An outcome that drifts makes a longer study "
                    "less precise than the usual formula says.",
                    "Indiquez à quel point une unité se ressemble après de nombreuses périodes. Un résultat "
                    "qui dérive rend une étude longue moins précise que ne le dit la formule habituelle."),
    "order": _t("Two periods far apart cannot be more alike than two that follow each other.",
                "Deux périodes éloignées ne peuvent pas se ressembler plus que deux périodes voisines."),
    "periods": _t("Say how many periods are expected before the first entry and after it.",
                  "Indiquez combien de périodes sont attendues avant la première entrée et après elle."),
    "near": _t("Say how many units are expected close to the threshold, on the side that has fewer.",
               "Indiquez combien d'unités sont attendues près du seuil, du côté où il y en a le moins."),
}
SERIES = {
    "impact.its": _t(
        "No figure without an earlier series: the noise around its trend decides. The table asks for at "
        "least {before} periods before the start and {after} after. With the series, create a study with "
        "data: it gives the figure.",
        "Pas de chiffre sans une série antérieure : c'est le bruit autour de sa tendance qui décide. La "
        "table demande au moins {before} périodes avant le début et {after} après. Avec la série, créez une "
        "étude avec données : elle donne le chiffre."),
    "impact.synthetic_control": _t(
        "No figure without earlier series: it depends on how well other places reproduce the ones covered. "
        "The table asks for at least {places} places that are not covered and {periods} periods before the "
        "start. With these series, create a study with data: it gives the figure.",
        "Pas de chiffre sans séries antérieures : tout dépend de la façon dont d'autres lieux reproduisent "
        "les lieux couverts. La table demande au moins {places} lieux non couverts et {periods} périodes "
        "avant le début. Avec ces séries, créez une étude avec données : elle donne le chiffre.")}
NOTES: dict[str, Text] = {
    "best_case": _t("A best case: units that find no match are lost, and nobody knows how many before the "
                    "data.",
                    "Un cas favorable : les unités qui ne trouvent pas de semblable sont perdues, et nul ne "
                    "sait combien avant les données."),
    "no_loss": _t("Nobody is expected to be lost before the outcome is measured: no figure was entered.",
                  "Aucune perte n'est prévue avant la mesure du résultat : aucun chiffre n'a été saisi."),
    "waves": _t("Waves of the same size, one period apart.", "Des vagues de même taille, à une période "
                "d'écart."),
    "participants": _t("The effect is that on the units that take part.",
                       "L'effet est celui sur les unités qui participent."),
    "few_groups": _t("With so few groups, the real figure is larger.",
                     "Avec si peu de groupes, le chiffre réel est plus grand."),
}
WITH_FIGURE = ("impact.experiment", "impact.rd", "impact.staggered", "impact.did", "impact.matching")
FEW = 10


@dataclass(frozen=True)
class _Asked:
    """A figure of the evaluator, under the name of what it feeds."""

    name: str
    points: list[float]


def _grid(asked: list[_Asked]) -> Iterator[dict[str, float]]:
    for values in product(*(a.points for a in asked)):
        yield dict(zip((a.name for a in asked), values, strict=True))


def _spread(size: Size) -> _Asked | None:
    """Standard deviation of the outcome. That of a share follows from the share."""
    if size.kind == "mean":
        return _Asked("sd", size.spread.points()) if size.spread else None
    if size.level is None:
        return None
    low, high = size.level.ends()
    points = [*size.level.points(), *([0.5] if low < 0.5 < high else [])]   # a share varies most at one half
    return _Asked("sd", [math.sqrt(p * (1 - p)) for p in points])


def _enters_by_place(file: Expected, policy: PolicySpec) -> bool:
    """Whether the policy reaches whole places while the file has a row by unit."""
    assignment = policy.assignment
    by_place = assignment.mechanism == "place_based" or (
        assignment.mechanism == "phased_rollout" and assignment.rollout is not None
        and assignment.rollout.level == "place")
    return by_place and file.shape != "place_panel"


def _by_group(design: str, file: Expected, policy: PolicySpec) -> bool:
    """Whether whole groups enter: what differs between groups then counts, and not the number of units."""
    drawn = policy.assignment.randomisation
    if design == "impact.experiment" and drawn is not None:
        return drawn.level == "cluster"
    return file.shape != "place_panel" and file.groups_inside is not None


def _reference(file: Expected, policy: PolicySpec) -> int:
    """How far before the entry the last usable period is: further when the policy was announced earlier."""
    timing = policy.timing
    if not (file.frequency and timing.announced and timing.start and timing.announced < timing.start):
        return 1
    start, announced = (period_of(day, file.frequency).ordinal for day in (timing.start, timing.announced))
    return 1 + max(int(start - announced), 0)


def _waves(units: int, file: Expected) -> list[tuple[int, int]]:
    assert file.before is not None
    share, rest = divmod(units, file.waves)
    return [(share + (i < rest), file.before + i) for i in range(file.waves)]


Effect = Callable[[dict[str, float]], float]


def _over_time(size: Size, file: Expected, policy: PolicySpec, inside: int, outside: int, z: float,
               asked: list[_Asked]) -> tuple[Effect | None, str]:
    if size.alike_next is None:
        return None, "alike_next"
    asked.append(_Asked("next", size.alike_next.points()))
    if file.shape in ("register", "survey"):            # one record before, one after
        def twice(x: dict[str, float]) -> float:
            kept = 1 - x.get("loss", 0)
            units = (1 / inside + 1 / outside) / kept
            return z * x["sd"] * math.sqrt(2 * (1 - x["next"]) * units * x["deff"])
        return twice, ""
    if not file.before or not file.after:
        return None, "periods"
    if size.alike_far is None:
        return None, "alike_far"
    if size.alike_far.ends()[0] > size.alike_next.ends()[1]:
        return None, "order"
    asked.append(_Asked("far", size.alike_far.points()))
    reference, periods, cohorts = _reference(file, policy), file.before + file.after, _waves(inside, file)

    def followed(x: dict[str, float]) -> float:
        if x["far"] > x["next"]:
            return float("nan")
        drift = from_correlations(x["sd"], min(x["next"], 0.999), min(x["far"], x["next"], 0.998))
        se = standard_error(cohorts, outside, periods, drift, reference=reference, design_effect=x["deff"])
        return z * se / math.sqrt(1 - x.get("loss", 0))
    return followed, ""


def _effect(design: str, size: Size, file: Expected, policy: PolicySpec, limits: Thresholds
            ) -> tuple[Effect | None, str, list[_Asked], list[str]]:
    """The smallest detectable effect as a function of the figures entered; or what is missing."""
    spread, notes = _spread(size), []
    if spread is None:
        return None, "level" if size.kind == "share" else "spread", [], []
    asked, z = [spread], multiplier(limits.alpha, limits.power)
    if size.loss is not None:
        asked.append(_Asked("loss", size.loss.points()))
    else:
        notes.append("no_loss")
    if design == "impact.rd":
        near, threshold = file.near or 0, policy.assignment.threshold
        if near < 2:
            return None, "near", [], []
        partial = threshold is not None and threshold.compliance == "partial"
        if partial and size.take_up is None:
            return None, "take_up", [], []
        if partial and size.take_up is not None:
            asked.append(_Asked("take_up", size.take_up.points()))
            notes.append("participants")
        return (lambda x: z * x["sd"] * math.sqrt(2 * BOUNDARY_FACTOR / (near * (1 - x.get("loss", 0))))
                / x.get("take_up", 1)), "", asked, notes
    inside, outside = file.inside or 0, file.outside or 0
    if min(inside, outside) < 2:
        return None, "units", [], []
    if _enters_by_place(file, policy) and not (file.groups_inside and file.groups_outside):
        return None, "groups", [], []
    if _by_group(design, file, policy):
        groups = (file.groups_inside or 0) + (file.groups_outside or 0)
        if size.alike_in_group is None or not groups:
            return None, "alike_in_group", [], []
        asked.append(_Asked("icc", size.alike_in_group.points()))
        mean_size = (inside + outside) / groups
        if min(file.groups_inside or 0, file.groups_outside or 0) < FEW:
            notes.append("few_groups")

        def of_groups(x: dict[str, float]) -> float:
            return design_effect(mean_size * (1 - x.get("loss", 0)), x["icc"])
    else:
        def of_groups(x: dict[str, float]) -> float:
            return 1.0
    inner: Effect | None
    if design in ("impact.did", "impact.staggered"):
        inner, missing = _over_time(size, file, policy, inside, outside, z, asked)
        if inner is None:
            return None, missing, [], []
        if file.waves > 1:
            notes.append("waves")
    else:
        def inner(x: dict[str, float]) -> float:
            kept = 1 - x.get("loss", 0)
            return x["sd"] * two_groups(inside, outside, alpha=limits.alpha, power=limits.power,
                                        design_effect=x["deff"] / kept)
        if design == "impact.matching":
            notes.append("best_case")
    drawn, compliance = policy.assignment.randomisation, 1.0
    if design == "impact.experiment" and drawn is not None and drawn.compliance == "partial":
        if size.take_up is None:
            return None, "take_up", [], []
        asked.append(_Asked("take_up", size.take_up.points()))
        notes.append("participants")
    chosen = inner
    return (lambda x: chosen({**x, "deff": of_groups(x)}) / x.get("take_up", compliance)), "", asked, notes


def _needed(file: Expected, design: str, ratio: float, by_group: bool) -> dict[str, int]:
    """Units for an effect `ratio` times smaller than what this size detects, in the same proportions."""
    factor = ratio**2
    if design == "impact.rd":
        return {"near": math.ceil((file.near or 0) * factor)}
    names = ("inside", "outside", *(("groups_inside", "groups_outside") if by_group else ()))
    return {name: math.ceil((getattr(file, name) or 0) * factor) for name in names}


def study_size(design: str, size: Size, file: Expected, policy: PolicySpec, limits: Thresholds
               ) -> dict[str, Any]:
    """The smallest effect that a design could detect with the size expected, and the size needed for the
    effect that matters. Both ends are given when a figure was entered as a range."""
    out: dict[str, Any] = {"design": design, "indicator": size.indicator, "file": file.id, "kind": size.kind,
                           "smallest": None, "needed": None, "enough": None, "why": {}, "notes": []}
    if design in SERIES:
        numbers = {"before": limits.min_points_before, "after": limits.min_points_after,
                   "places": limits.min_donors, "periods": limits.min_pre_periods_synthetic}
        return {**out, "why": {lang: text.format(**numbers) for lang, text in SERIES[design].items()}}
    if design not in WITH_FIGURE:
        return out
    effect, missing, asked, notes = _effect(design, size, file, policy, limits)
    if effect is None:
        return {**out, "why": MISSING[missing], "missing": missing}
    found = [value for x in _grid(asked) if not math.isnan(value := effect(x))]
    if not found:
        return {**out, "why": MISSING["periods"], "missing": "periods"}
    scale = 100 if size.kind == "share" else 1              # a share is read in points
    low, high = min(found), max(found)
    out |= {"smallest": {"low": low * scale, "high": high * scale}, "notes": [NOTES[n] for n in notes]}
    if size.matters is not None:
        least, most = (m / scale for m in size.matters.ends())
        grouped = _by_group(design, file, policy)
        out["needed"] = {"low": _needed(file, design, low / most, grouped),
                         "high": _needed(file, design, high / least, grouped)}
        out["enough"] = "yes" if high <= least else "no" if low > most else "depends"
    return out
