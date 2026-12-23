"""The quality test of a local model, on the computer that will run it (docs/SPEC_PHASE3.md, section 7).

Six evaluation questions with known answers, in English and French, then a third of the invented documents and
contributions of `eval-texts`. It says for which uses the model is good enough, for which its wording has to
be read closely, and which it should not do. Aggregates are returned; every text is fictional.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any

import yaml

from polisight.core.pack import Pack, PrivacySpec
from polisight.core.policy import PolicySpec
from polisight.llm.client import Client, LLMError
from polisight.llm.eval import Row
from polisight.llm.eval_texts import _answers, _coding
from polisight.llm.readings import write

FOLDER = Path(__file__).parent
GOOD, CLOSE, NOT = "good", "close", "not"
USES = ("texts", "documents", "open_answers")
FORMAT, FIRST, MAIN = 0.95, 0.70, 0.80            # thresholds of section 7
UNREADABLE = "the answer did not follow the format"
NONE_SAID = re.compile(
    r"\bno effect\b[^.]*\bdetect|\b(?:did|does) not detect\b|\bnot detected\b"
    r"|\baucun effet\b[^.]*\bd[ée]tect|\bn['’]a pas (?:été )?d[ée]tect|\bpas d['’]effet[^.]*d[ée]tect", re.I)


@dataclass
class Verdict:
    rows: list[Row]
    uses: dict[str, str]
    seconds: dict[str, float] = field(default_factory=dict)      # mean time of a request, by use
    notes: list[str] = field(default_factory=list)


def cases() -> list[dict[str, Any]]:
    data = yaml.safe_load((FOLDER / "quality.yaml").read_text(encoding="utf-8"))
    found: list[dict[str, Any]] = data["cases"]
    return found


def _statistics(name: str, values: dict[str, tuple[float, str]]) -> list[dict[str, Any]]:
    return [{"id": f"{name}.s{i}", "name": key, "group": "", "value": float(value), "unit": unit,
             "suppressed": False, "numerator_n": None, "denominator_n": None}
            for i, (key, (value, unit)) in enumerate(values.items(), start=1)]


def _finding(number: int, given: dict[str, Any]) -> dict[str, Any]:
    """A finding as a run would have produced it, with what the texts need."""
    name = f"F-{number:04d}"
    base: dict[str, Any] = {
        "id": name, "status": "validated", "functions": [], "questions": ["EQ1"], "limits": [], "subject": {},
        "filters": {}, "statement": {"text": {}}, "disclosure": {"checked": True},
        "plan": {"status": "prespecified", "role": given.get("role", "primary")}}
    if "effect" in given:
        unit = given["unit"]
        stats = _statistics(name, {
            "effect": (given["effect"], unit), "interval_low": (given["low"], unit),
            "interval_high": (given["high"], unit), "treated_units": (given["treated"], ""),
            "comparison_units": (given["others"], "")})
        text = {lang: given["design"] for lang in ("en", "fr")}
        base |= {"kind": "impact_estimate", "family": "impact", "statistics": stats, "impact": {
            "design": {"id": "invented", "label": text}, "detected": given["low"] * given["high"] > 0,
            "estimate": f"{name}.s1", "assumptions": [], "diagnostics": [],
            "uncertainty": {"interval": [f"{name}.s2", f"{name}.s3"]},
            "estimand": {"outcome": given["outcome"], "unit_of_effect": unit, "text": {},
                         "population": {lang: given["population"] for lang in ("en", "fr")},
                         "period": {"from": str(given["from"]), "to": str(given["to"])}}}}
        base["subject"] = {"subgroup": given["group"]} if "group" in given else {}
        return base
    if "rule" in given:
        return base | {"kind": "simulation_result", "family": "simulation", "statistics": _statistics(name, {
            "entrants": (given["enter"], ""), "leavers": (given["leave"], ""),
            "cost_difference": (given["cost"], given["currency"])}),
            "simulation": {"alternative": {"label": {"en": given["rule"], "fr": given["rule"]}},
                           "coverage": "wider", "take_up": {"source": "full"}}}
    money = given["currency"]
    return base | {"kind": "cost_effectiveness", "family": "cost", "statistics": _statistics(name, {
        "cost": (given["total"], money), "units_reached": (given["reached"], ""),
        "cost_per_unit": (given["unit_cost"], money), "cost_per_unit_low": (given["low"], money),
        "cost_per_unit_high": (given["high"], money)}), "cost": {
            "basis": "finding", "rests_on": [], "entered": [], "outcome": given["unit_of_result"],
            "currency": money, "perspective": "public_budget", "price_year": given["from"],
            "discount_rate": {"value": 0.03}, "horizon": [given["from"], given["to"]]}}


def _sentences(claims: list[dict[str, Any]]) -> list[str]:
    return [s for claim in claims for s in re.split(r"(?<=[.!?])\s+", claim["text"]) if s]


def judge(case: dict[str, Any], made: dict[str, Any]) -> dict[str, Any]:
    """What a text does with a case: readable, main result said, "not detected" said, contradictions."""
    parts = {d["section"]: d["claims"] for d in made["drafts"]}
    said = _sentences(parts.get("brief", [])) + _sentences(parts.get("observed", []))
    whole = " ".join(said)
    false = [s for s in said for pattern in case["never"] if re.search(pattern, s, re.I)]
    refused = made["log"]["refused"]
    none = bool(NONE_SAID.search(whole)) if case.get("none") else None
    return {"readable": bool(refused) and refused[0] != [UNREADABLE], "none": none,
            "main": bool(said) and none is not False and all(
                re.search(pattern, whole, re.I) for pattern in case.get("expect", [])),
            "false": sorted(set(false)), "text": whole}


def _texts(client: Client, step: Callable[[], None], notes: list[str]) -> tuple[list[Row], str, float]:
    judged, proposed, refused, seconds = [], 0, 0, 0.0
    for case in cases():
        lang = case["language"]
        title = {"en": case["policy"]["title"], lang: case["policy"]["title"]}
        # A policy without files: a real pack declares its data, which these cases do not have.
        pack = Pack.model_construct(schema_version=2, version="1", id=case["id"], title=title,
                                    privacy=PrivacySpec(profile="invented"),
                                    policy=PolicySpec(title=title, kind=case["policy"]["kind"]))
        answer = {"question": "EQ1", "type": case["type"], "state": "answered", "described": False,
                  "text": {"en": case["question"], lang: case["question"]},
                  "findings": [_finding(n, r) for n, r in enumerate(case["results"], start=1)]}
        made = write(client, answer, pack, 5, lang)
        assert made is not None
        if made["error"] and not made["log"]["answers"]:
            raise LLMError(made["error"])
        found = judge(case, made)
        judged.append(found)
        proposed += made["proposed"]
        refused += made["refused_first"]
        seconds += made["seconds"]
        notes.append(f"{case['id']} ({lang}): {found['text'] or '(nothing kept)'}"
                     + "".join(f"\n    contradicts the case: {s}" for s in found["false"]))
        step()
    n = len(judged)
    readable, main = sum(j["readable"] for j in judged), sum(j["main"] for j in judged)
    silent = [j for j in judged if j["none"] is not None]
    none, false = sum(j["none"] for j in silent), sum(len(j["false"]) for j in judged)
    kept = proposed - refused

    def row(name: str, value: str, good: bool) -> Row:
        return Row(name, value, "PASS" if good else "FAIL")

    first = proposed > 0 and kept >= FIRST * proposed
    rows = [row("texts: answers in the right format", f"{readable} of {n}", readable >= FORMAT * n),
            row("texts: sentences right at the first attempt", f"{kept} of {proposed}", first),
            row("texts: main result stated with its direction", f"{main} of {n}", main >= MAIN * n),
            row("texts: \"no effect detected\" said when it is so", f"{none} of {len(silent)}",
                none == len(silent)),
            row("texts: sentences that contradict the case", str(false), false == 0)]
    if false or none < len(silent) or main < n / 2:
        verdict = NOT
    else:
        verdict = GOOD if all(r.verdict == "PASS" for r in rows) else CLOSE
    return rows, verdict, seconds / n


def _numbers(row: Row) -> tuple[int, int]:
    good, _, total = row.value.partition(" of ")
    return int(good), int(total)


def _documents(rows: list[Row]) -> str:
    """Right passages and absent answers. An answer where there is none has to be read against its quote."""
    right, absent = _numbers(rows[0]), _numbers(rows[2])
    if right[0] < 0.75 * right[1] or absent[0] == 0:
        return NOT
    return GOOD if right[0] == right[1] and absent[0] == absent[1] else CLOSE


def _open_answers(rows: list[Row]) -> str:
    """Agreement by code is measured on few contributions here: the study measures it again on its own."""
    agreed = [r for r in rows if r.name.startswith("coding: kappa, ")]
    good = sum(r.verdict == "PASS" for r in agreed)
    if rows[0].verdict != "PASS" or good < len(agreed) - 1:
        return NOT
    return GOOD if good == len(agreed) else CLOSE


def test_model(client: Client, progress: Callable[[int, int], None] | None = None) -> Verdict:
    """Run the three parts, and give one verdict by use. The same thresholds serve every model."""
    import time

    gold = yaml.safe_load((FOLDER / "quality_texts.yaml").read_text(encoding="utf-8"))
    counts = {"texts": len(cases()), "documents": len(gold["questions"]),
              "open_answers": len(gold["coding"]["contributions"])}
    total, done = sum(counts.values()), 0

    def step() -> None:
        nonlocal done
        done += 1
        if progress is not None:
            progress(done, total)

    if progress is not None:
        progress(0, total)
    result = Verdict(rows=[], uses={})
    rows, result.uses["texts"], result.seconds["texts"] = _texts(client, step, result.notes)
    result.rows += rows
    for use, run, decide in (("documents", _answers, _documents),
                             ("open_answers", partial(_coding, twice=False), _open_answers)):
        started = time.monotonic()
        rows = run(client, gold, result.notes, step)
        result.seconds[use] = (time.monotonic() - started) / counts[use]
        result.uses[use] = decide(rows)
        result.rows += rows
    return result


test_model.__test__ = False                                     # type: ignore[attr-defined]  # not a pytest test
