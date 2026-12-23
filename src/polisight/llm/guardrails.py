"""Guardrails applied to every generated answer (docs/SPEC.md, section 9.4).

In order: schema, citation, figures (existence, then attribution), causal wording,
labelling, equity incidence. Each check returns violations; an item with a violation
is never kept.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from pydantic import ValidationError

from polisight.llm.effects import denied, refusal
from polisight.llm.evidence import MUST_SAY
from polisight.llm.groups import misplaced
from polisight.llm.lint import causal_issues, labelling_issues
from polisight.llm.numbers import Number, as_known, extract, mask_identifiers, matches
from polisight.llm.schema import RecommendationItem, _Item, item_model

SMALL_ENUMERATION = 3   # "two readings", "three horizons": not figures of the study

GENERIC_UNIT_NOUNS = (
    "unit", "units", "case", "cases", "individual", "individuals", "person", "persons", "people",
    "beneficiary", "beneficiaries", "unité", "unités", "cas", "individu", "individus", "personne",
    "personnes", "bénéficiaire", "bénéficiaires", "وحدة", "وحدات", "حالة", "حالات", "مستفيد", "مستفيدين",
)
_TARGETING = re.compile(
    r"\bS\d+\b|\btarget\w*|\bprioriti[sz]\w*|\bpriority\b|\bfocus(?:es|ed|ing)? on\b|\bconcentrat\w+"
    r"|\bdedicated to\b|\breserv\w+|\bcibl\w+|\bpriorit\w+|\bconcentr\w+|\br[ée]serv\w+|\bdestin[ée]\w*"
    r"|استهداف|أولوية|تركيز", re.IGNORECASE)
_UNKNOWN = re.compile(
    r"\bunknown\b|\bnot known\b|\bnot stated\b|\bnot (?:been )?assessed\b|\bto be assessed\b"
    r"|\bcannot be (?:assessed|stated|known)\b|\bnone expected\b"
    r"|\binconnu\w*|\bnon connu\w*|\bà [ée]valuer\b|\bnon [ée]valu[ée]\w*|\bnon renseign[ée]\w*"
    r"|\baucune attendue\b|غير معروف", re.IGNORECASE)


@dataclass(frozen=True)
class Violation:
    check: str      # schema | citation | figure_existence | figure_attribution | small_count
                    # | causal | labelling | rights | equity
    message: str
    item: int | None = None


@dataclass
class Rules:
    """What the checks need from the evidence pack and from the study pack."""

    finding_ids: set[str]
    limit_ids: set[str]
    unsupported: set[str]                    # findings that cannot support a recommendation
    segments: set[str]
    index: list[dict[str, Any]]
    years: set[int]
    min_cell: int
    policy_terms: tuple[str, ...] = ()
    unit_nouns: tuple[str, ...] = ()
    task: str = "narration"
    effects: dict[str, dict[str, Any]] = field(default_factory=dict)   # impact findings of the evidence
    must_say: dict[str, str] = field(default_factory=dict)   # finding -> phrase its claims have to hold
    statements: dict[str, str] = field(default_factory=dict)   # finding -> the sentence of PoliSight on it
    _unit: re.Pattern[str] | None = field(default=None, repr=False)

    @classmethod
    def from_pack(cls, evidence: dict[str, Any], policy_terms: Sequence[str] = (),
                  unit_nouns: Sequence[str] = ()) -> Rules:
        return cls(
            finding_ids={f["id"] for f in evidence["findings"]},
            limit_ids={limit["id"] for limit in evidence["limits"]},
            unsupported={f["id"] for f in evidence["findings"]
                         if f["kind"] == "method_artefact"
                         or f["status"] in {"artefact", "rejected", "not_credible"}
                         or f.get("effect", {}).get("plan", "prespecified") != "prespecified"
                         or f.get("must_say") == "scenario"},
            must_say={f["id"]: f["must_say"] for f in evidence["findings"] if f.get("must_say")},
            effects={f["id"]: f["effect"] for f in evidence["findings"] if "effect" in f},
            statements={f["id"]: str(f.get("statement", "")) for f in evidence["findings"]},
            segments=set(evidence.get("segments", [])),
            index=evidence["numeric_index"], years=set(evidence.get("years", [])),
            min_cell=int(evidence["rules"]["min_cell"]), policy_terms=tuple(policy_terms),
            unit_nouns=tuple(unit_nouns), task=evidence["task"])

    def unit_pattern(self) -> re.Pattern[str]:
        if self._unit is None:
            nouns = sorted({*GENERIC_UNIT_NOUNS, *self.unit_nouns}, key=len, reverse=True)
            self._unit = re.compile(r"\s*(?:[^\W\d]+[ -]){0,2}?(?:" + "|".join(map(re.escape, nouns))
                                    + r")(?![\w-])", re.IGNORECASE)
        return self._unit


def parse(raw: str, task: str) -> tuple[list[_Item], list[Violation]]:
    """Check 1: the answer is JSON and every item validates against the schema of the task."""
    text = as_known(raw.strip())
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL)
    if fenced:
        text = fenced.group(1)
    elif not text.startswith("{") and "{" in text and "}" in text:
        # Some servers let a sentence through before the object.
        text = text[text.index("{"):text.rindex("}") + 1]
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        return [], [Violation("schema", f"the answer is not valid JSON ({exc.msg})")]
    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        return [], [Violation("schema", "the answer must be an object with a list `items`")]
    model = item_model(task)
    items, violations = [], []
    for position, entry in enumerate(data["items"]):
        try:
            items.append(model.model_validate(entry))
        except ValidationError as exc:
            where = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:4])
            violations.append(Violation("schema", f"item {position}: {where}", position))
    return items, violations


def _verify(number: Number, entries: list[dict[str, Any]]) -> bool:
    if number.percent:
        # A percentage is verified against percentages (or against the wording of a statement),
        # never against a count that happens to have the same value.
        entries = [e for e in entries if e.get("unit") == "%" or str(e["ref"]).endswith("#text")]
    return any(all(any(matches(value, decimals, float(e["value"])) for e in entries)
                   for value, decimals in reading) for reading in number.readings)


def figure_violations(text: str, cites: Sequence[str], rules: Rules) -> list[Violation]:
    """Checks 3 and 4: every number exists in the evidence and belongs to a cited finding."""
    cited = [e for e in rules.index if e["finding"] is None or e["finding"] in cites]
    clean = mask_identifiers(text)
    out = []
    for number in extract(text):
        integer = number.is_integer and float(number.value).is_integer()
        value = int(number.value) if integer else None
        if value is not None and not number.percent and 0 < value < rules.min_cell \
                and rules.unit_pattern().match(clean, number.end):
            out.append(Violation("small_count", f"`{number.raw}`: a count of units below the minimum "
                                                f"cell of {rules.min_cell} is never stated"))
            continue
        if value is not None and value in rules.years and not number.percent:
            continue
        if value is not None and value <= SMALL_ENUMERATION and not number.percent:
            continue
        if _verify(number, cited):
            continue
        if _verify(number, rules.index):
            owners = sorted({str(e["finding"]) for e in rules.index if e["finding"]
                             and _verify(number, [e])})
            out.append(Violation("figure_attribution",
                                 f"`{number.raw}` exists in the evidence under {', '.join(owners[:4])}, "
                                 "which this text does not cite"))
        else:
            out.append(Violation("figure_existence", f"`{number.raw}` is not a figure of the evidence"))
    return out


def check_item(item: _Item, rules: Rules, position: int | None = None, *,
               mentioned: bool = False) -> list[Violation]:
    """Checks 2 to 7 on one validated item. `mentioned`: PoliSight writes after each claim what has to be
    read with the result that it cites (`readings/rules.py`)."""
    found: list[Violation] = []
    citeable = rules.finding_ids | (rules.limit_ids if rules.task == "limits" else set())
    refs = {e["ref"]: e["finding"] for e in rules.index}

    for claim in item.claims_list():                                            # 2. citation
        if not claim.cites:
            found.append(Violation("citation", "a claim cites no finding"))
        unknown = [c for c in claim.cites if c not in citeable]
        if unknown:
            found.append(Violation("citation", f"cited but absent from the evidence: {unknown}"))
        for ref in claim.figures:
            if ref not in refs:
                found.append(Violation("figure_existence", f"`{ref}` is not a statistic of the evidence"))
            elif refs[ref] is not None and refs[ref] not in claim.cites:
                found.append(Violation("figure_attribution",
                                       f"`{ref}` belongs to {refs[ref]}, which the claim does not cite"))
    limit_id = getattr(item, "limit_id", None)
    if limit_id is not None and limit_id not in rules.limit_ids:
        found.append(Violation("citation", f"`{limit_id}` is not a limit of the register"))
    segment = getattr(item, "segment", None)
    if segment is not None and segment not in rules.segments:
        found.append(Violation("citation", f"`{segment}` is not a segment of the evidence"))
    if isinstance(item, RecommendationItem):
        rests = item.recommendation.rests_on
        missing = [r for r in rests if r not in rules.finding_ids]
        if missing:
            found.append(Violation("citation", f"rests on findings absent from the evidence: {missing}"))
        artefacts = [r for r in rests if r in rules.unsupported]
        if artefacts:
            found.append(Violation("citation", f"a method artefact, a result that is not credible, an "
                                               f"exploratory effect or a scenario cannot support a "
                                               f"recommendation: {artefacts}"))

    for claim in [] if mentioned else item.claims_list():
        for phrase in sorted({rules.must_say[c] for c in claim.cites if c in rules.must_say}):
            if not any(words in claim.text.lower() for words in MUST_SAY[phrase]):
                found.append(Violation("condition", f"the claim cites a {MUST_SAY[phrase][0]} and does not "
                                                    f"say so"))

    for text, cites in item.units():                                            # 3-6
        found.extend(figure_violations(text, cites, rules))
        found.extend(Violation(
            "figure_attribution", f"`{number.raw}` is the figure of {owner}, not of {group}")
            for number, group, owner in misplaced(text, cites, rules.index, rules.statements))
        absent = denied(text)
        if absent:
            found.append(Violation("causal", absent))
        causal = causal_issues(text, rules.policy_terms)
        if causal and rules.effects:
            figures = [ref for claim in item.claims_list() if claim.text == text for ref in claim.figures]
            why = refusal(text, cites, figures, rules.effects, mentioned=mentioned)
            causal = [] if why is None else [replace(i, detail=why) for i in causal]
        found.extend(Violation(i.rule, f"{i.detail}: \"{i.excerpt}\"")
                     for i in causal + labelling_issues(text))

    if isinstance(item, RecommendationItem):                                    # 7. equity
        body = " ".join([item.title, *[c.text for c in item.claims]])
        incidence = item.recommendation.equity_incidence
        if _TARGETING.search(body):
            numbers = [n for n in extract(incidence)
                       if not (n.is_integer and n.value <= SMALL_ENUMERATION and not n.percent)]
            cited = [e for e in rules.index if e["finding"] in item.cited()]
            if not (_UNKNOWN.search(incidence) or (numbers and all(_verify(n, cited) for n in numbers))):
                found.append(Violation(
                    "equity", "the recommendation targets a group: `equity_incidence` must quote a "
                              "figure of a cited finding, or say that the incidence is unknown"))
    return [Violation(v.check, v.message, position) for v in found]


def check_answer(raw: str, rules: Rules) -> tuple[list[_Item], list[list[Violation]], list[Violation]]:
    """All guardrails on one answer: items, violations of each item, violations of the answer."""
    items, schema = parse(raw, rules.task)
    return items, [check_item(item, rules, i) for i, item in enumerate(items)], schema
