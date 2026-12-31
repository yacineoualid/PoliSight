"""The three sections of a text by question that a local model may word (docs/SPEC_PHASE3.md, section 6).

One short request by question. The model receives the accepted results of that question, with their figures
rounded as they are printed, and the points among which it may choose what to look at next. Each claim is
checked alone: a refused one is asked again once, then left out, and PoliSight's own sentences take the place
of a section that holds none.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from polisight.core.pack import Pack
from polisight.disclosure.export import release_findings
from polisight.llm.client import TABLE_CHARS, AnswerCut, Client, LLMError, room
from polisight.llm.evidence import MUST_SAY, _slim, complete
from polisight.llm.generate import LANGUAGE_NAMES, REPAIR_MARKER, _fill, _log, _template, rules_of
from polisight.llm.guardrails import Rules, Violation, check_item
from polisight.llm.numbers import extract
from polisight.llm.schema import Claim, InsightItem
from polisight.readings import rules as written
from polisight.readings.figures import printed, rounded
from polisight.readings.store import ReadingError, basis, load_texts, save_drafts
from polisight.readings.template import MAX_NEXT, WORDED, Point, Template, points_of, template_of

INSTRUCTIONS = 1100              # tokens: the rules, the question, the points and the policy
ROOM = 3000                      # tokens of results: enough for a question, short enough for a laptop
MOST_FIGURES = 12                # by result; the first ones carry the statement
# Figures given, by nature of the result: those that a reader needs. The others are left out: a light model
# gave the smallest detectable effect as the estimate, and the change of slope of a series as a result.
GIVEN = {
    "impact": ("effect", "treated_units", "comparison_units"),
    "simulation": ("entitled_now", "entitled_then", "entrants", "leavers", "cost_now", "cost_then",
                   "cost_difference"),
    "cost": ("cost", "units_reached", "cost_per_unit", "cost_per_unit_low", "cost_per_unit_high",
             "threshold", "benefit", "net_present_value", "net_present_value_low", "net_present_value_high",
             "benefit_cost_ratio"),
    "qualitative": ("share of contributions",)}
KIND_GIVEN = {"anomaly_profile": ("atypical_cases", "atypical_share")}
# Of a description: what belongs to the method and not to the population.
# Identifiers written in a sentence: they are in `cites`, and PoliSight writes them after the sentence.
_IDENTIFIERS = re.compile(r"\s*[(\[]\s*F-\d+(?:\s*(?:[,;]|and|et)\s*F-\d+)*\s*[)\]]")
TECHNICAL = ("stability_", "borderline", "mean_silhouette", "atypical_cases_at_rate")


def _result(finding: dict[str, Any], pack: Pack, lang: str, whole: bool) -> dict[str, Any]:
    """A result as it is given: statement and figures rounded for a reader, without the technical ones. The
    estimate of an effect that was not detected is kept for a person who edits (`whole`): a model gave it as
    the answer."""
    slim = {**_slim(finding, lang), "statement": written.short(finding, pack, lang)}
    if finding.get("impact"):
        slim |= {"estimand": finding["impact"]["estimand"], "group": written.group_of(finding, lang)}
    if finding.get("cost"):
        slim["horizon"] = finding["cost"]["horizon"]
    given = next((names for block, names in GIVEN.items() if finding.get(block)),
                 KIND_GIVEN.get(finding["kind"]))
    kept = [s for s in slim["statistics"]
            if (s["name"] in given if given else not s["name"].startswith(TECHNICAL))
            and (whole or s["name"] != "effect" or finding["impact"]["detected"])]
    slim["statistics"] = [s if s.get("withheld") else {**s, "value": rounded(float(s["value"]))}
                          for s in kept[:MOST_FIGURES]]
    return slim


# Names of figures that a light model misread: the whole cost given as the cost of one unit.
NAMES = {"cost": "total cost, for every unit reached",
         "cost_per_unit": "cost of one unit of result, as the sentence above says it",
         "cost_per_unit_low": "the same, low", "cost_per_unit_high": "the same, high",
         "threshold": "threshold declared for one unit of result",
         "net_present_value": "net value", "net_present_value_low": "net value, low",
         "net_present_value_high": "net value, high", "benefit_cost_ratio": "gained for 1 spent"}


def _label(s: dict[str, Any], finding: dict[str, Any]) -> str:
    """The name of a figure in words. The group of an effect or of a profile is said once, elsewhere."""
    name, _, measure = s["name"].partition(":")
    group = str(s.get("group") or "")
    if "group" in finding:
        group = ""
    elif finding["kind"] == "segment_profile":
        group = group.partition("|")[2]
        group = "" if measure == "rate_pct" else group
    measure = {"share_pct": "share", "rate_pct": "share", "rate": "share"}.get(measure, measure)
    return ", ".join(x.replace("_", " ") for x in (NAMES.get(name, name), group, measure) if x)


def _lines(finding: dict[str, Any], lang: str) -> list[str]:
    out = [f"RESULT {finding['id']}", finding["statement"]]
    for s in finding["statistics"]:
        if not s.get("withheld"):
            value, unit = s["value"], s.get("unit") or ""
            out.append(f"- {_label(s, finding)}: {printed(value, lang)} {unit}".rstrip())
            if s["name"] == "effect" and value:
                out.append(f"- direction: {'an increase' if value > 0 else 'a decrease'} of "
                           f"{printed(abs(value), lang)} {unit}".rstrip())
    effect = finding.get("effect")
    if effect:
        out.append("- effect detected" if effect["detected"] else "- no effect was detected")
        about = finding["estimand"]
        out += [f"- {name}: {text}" for name, text in (
            ("what it is", written.pick(about.get("text"), lang)),
            ("for whom", written.pick(about.get("population"), lang)),
            ("only for the group", finding["group"]),
            ("period", " to ".join(dict.fromkeys(re.findall(r"\d{4}", " ".join(
                str(v) for v in about.get("period", {}).values())))))) if text]
    if finding.get("horizon"):
        out.append(f"- period counted: {' to '.join(str(y) for y in dict.fromkeys(finding['horizon']))}")
    if finding.get("must_say"):
        out.append(f"- nature: {MUST_SAY[finding['must_say']][0]}")
    return [*out, ""]


def chosen_of(answer: dict[str, Any], may_wait: bool = False) -> list[dict[str, Any]]:
    """Results that a text may rest on. `may_wait`: descriptive ones that no reviewer has decided on yet."""
    if answer["state"] == "answered":
        return written.choose(answer)
    return written.waiting(answer) if may_wait and answer["state"] == "awaiting" else []


def supply(answer: dict[str, Any], pack: Pack, min_cell: int, lang: str, context_tokens: int,
           may_wait: bool = False, *, whole: bool = False) -> tuple[dict[str, Any], str] | None:
    """The results of a question that fit in a short request, as an evidence pack and as text. `whole`: all of
    them, to check what a person wrote."""
    chosen = release_findings(chosen_of(answer, may_wait), min_cell)
    if not chosen:
        return None
    budget = min(room(context_tokens, INSTRUCTIONS, TABLE_CHARS), int(ROOM * TABLE_CHARS))
    kept: list[dict[str, Any]] = []
    lines: list[str] = []
    for finding in chosen:
        slim = _result(finding, pack, lang, whole)
        more = _lines(slim, lang)
        if kept and not whole and sum(map(len, lines)) + sum(map(len, more)) > budget:
            break
        kept.append(slim)
        lines += more
    body = {"study_id": pack.id, "run_id": "", "task": "reading", "part": answer["question"],
            "language": lang, "policy_context": {}, "variables": [], "limits": [],
            "rules": {"min_cell": min_cell, "citation": "required"},
            "disclosure": {"checked": True, "min_cell": min_cell}, "question": answer["question"]}
    evidence = complete(body, kept, {"min_cell": float(min_cell)})
    evidence["numeric_index"] += [entry for finding in kept for entry in _in_words(finding, lang)]
    return evidence, "\n".join(lines).strip()


def _in_words(finding: dict[str, Any], lang: str) -> list[dict[str, Any]]:
    """Numbers that belong to the name of an outcome or to the population: PM10, "the 6 treated places"."""
    about = finding.get("estimand") or {}
    said = " ".join([finding["statement"].split("”")[0].split("»")[0],
                     written.pick(about.get("population"), lang)]) if about else ""
    return [{"ref": f"{finding['id']}#text", "value": float(n), "unit": "", "finding": finding["id"]}
            for n in dict.fromkeys(re.findall(r"\d+", said))]


def answer_format(evidence: dict[str, Any], template: Template, points: list[Point],
                  wanted: tuple[str, ...]) -> dict[str, Any]:
    """Sentences with the results they cite, by identifier. Figures are read in the sentences themselves."""
    findings = [f["id"] for f in evidence["findings"]]
    claim: dict[str, Any] = {
        "type": "object", "additionalProperties": False, "required": ["text", "cites"], "properties": {
            "text": {"type": "string", "minLength": 1},
            "cites": {"type": "array", "minItems": 1, "items": {"type": "string", "enum": findings}}}}
    step = {**claim, "required": ["point", *claim["required"]], "properties": {
        "point": {"type": "string", "enum": [p.id for p in points]}, **claim["properties"]}}
    parts = {"brief": (claim, 1), "observed": (claim, template.max_observed), "next": (step, MAX_NEXT)}
    return {"type": "object", "additionalProperties": False, "required": list(wanted), "properties": {
        name: {"type": "array", "minItems": 1, "maxItems": parts[name][1], "items": parts[name][0]}
        for name in wanted}}


_ONE_UNIT = re.compile(
    r"\b(?:per|each|one|a single|additional|par|chaque|d['’]une?|pour une?|de plus|supplémentaire)\b", re.I)
_ASKS = re.compile(r"\b(?:whether|if|si|s['’]ils?|s['’]elles?)\b[^.;]*\b(?:would|aurai(?:t|ent))\b", re.I)
_NOT_GIVEN = re.compile(r"\b(?:no cost|not|cannot|without|aucun coût|ne|sans)\b", re.I)


# The cost of one more unit of result, given as the cost of one person reached: two different figures.
_ONE_REACHED = re.compile(
    r"\b(?:per|(?:for )?(?:each|every)|par|(?:pour )?chaque)\s+(?:(?:unit|person|unité|personne)\s+"
    r"(?:reached|served|atteinte|touchée|aidée)|beneficiary|bénéficiaire|participante?)\b", re.I)
_ONE_MORE = re.compile(
    r"\b(?:additional|more|extra|further|de plus|en plus|supplémentaires?|additionnel(?:le)?s?)\b", re.I)


def _has(sentence: str, wanted: float) -> bool:
    """Whether the sentence gives this figure, as it is or rounded."""
    return any(abs(value - wanted) <= max(0.005 * abs(wanted), 1e-9)
               for number in extract(sentence) for reading in number.readings for value, _ in reading)


def _cost_of_one(finding: dict[str, Any], text: str) -> str:
    """Why a sentence misreads the cost of one unit of result. Empty: it does not."""
    cost = next((s.get("value") for s in finding["statistics"] if s["name"] == "cost_per_unit"), None)
    if cost is None:
        return ""
    said = str(finding.get("statement", ""))
    for sentence in re.split(r"(?<=[.;!?])\s+", text):
        if not _has(sentence, float(cost)):
            continue
        reached = _ONE_REACHED.search(sentence)
        if reached and reached.group(0).lower() not in said.lower():
            return (f"this is the cost of one unit of result, not the cost \"{reached.group(0)}\". Say it as "
                    f"the result does: \"{said}\"")
        if _ONE_MORE.search(said) and not _ONE_MORE.search(sentence):
            return f"this is the cost of one more unit of result. Say it as the result does: \"{said}\""
    return ""


def check(claim: dict[str, Any], rules: Rules, evidence: dict[str, Any]) -> list[Violation]:
    """Every check of generated text, on the claim as it is displayed: with the mention that follows it."""
    item = InsightItem(claims=[Claim(text=claim["text"], cites=claim["cites"], figures=[])])
    found = check_item(item, rules, mentioned=True)
    if claim.get("point") and _ASKS.search(claim["text"]):
        # "Examine whether they would have done the same without it" asks; it is a point of our own list.
        found = [v for v in found if not (v.check == "causal" and v.message.startswith("counterfactual"))]
    for finding in evidence["findings"]:
        names = {s["name"]: s for s in finding["statistics"]}
        if finding["id"] in claim["cites"] and "horizon" in finding and "cost" in names \
                and not {"cost_per_unit", "net_present_value"} & set(names):
            total = float(names["cost"].get("value") or 0)
            for sentence in re.split(r"(?<=[.;!?])\s+", claim["text"]):
                if _ONE_UNIT.search(sentence) and not _NOT_GIVEN.search(sentence) and any(
                        abs(value - total) < 1 for n in extract(sentence) for reading in n.readings
                        for value, _ in reading):
                    found.append(Violation(
                        "figure_attribution", "this is the total cost, not the cost of one unit of result: "
                                              "no cost of one unit can be given"))
        if finding["id"] in claim["cites"] and (why := _cost_of_one(finding, claim["text"])):
            found.append(Violation("figure_attribution", why))
    return found


def bare(claim: dict[str, Any], rules: Rules) -> dict[str, Any]:
    """A suggestion that passes every check on its own needs no method nor interval after it."""
    item = InsightItem(claims=[Claim(text=claim["text"], cites=claim["cites"], figures=[])])
    return {**claim, "bare": True} if not check_item(item, rules) else claim


def _asked(name: str, template: Template) -> str:
    if name == "next":
        return ("one or two suggestions. Choose the points of the list POINTS that matter most given the "
                "results. For each, give its identifier in `point` and one sentence that says what to look "
                "at or to document for this policy. The points are questions: do not write as a fact what "
                "they ask. Do not say what would work.")
    return f"{template.brief}." if name == "brief" else \
        f"{template.observed}. Each one states a result. Do not repeat `brief`."


def _read(raw: str, wanted: tuple[str, ...], points: set[str]) -> dict[str, list[dict[str, Any]]]:
    """The claims of an answer, by section. What does not follow the format is dropped."""
    text = raw[raw.find("{"):raw.rfind("}") + 1] if "{" in raw and "}" in raw else ""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {}
    out: dict[str, list[dict[str, Any]]] = {}
    for name in wanted:
        listed = data.get(name) if isinstance(data, dict) else None
        for item in listed if isinstance(listed, list) else []:
            said = item.get("text") if isinstance(item, dict) else None
            if not isinstance(said, str) or not said.strip() or not isinstance(item.get("cites"), list) \
                    or (name == "next" and item.get("point") not in points):
                continue
            out.setdefault(name, []).append({
                "text": " ".join(_IDENTIFIERS.sub("", said).split()),
                "cites": [str(c) for c in dict.fromkeys(item["cites"])],
                **({"point": item["point"]} if name == "next" else {})})
    return out


def write(client: Client, answer: dict[str, Any], pack: Pack, min_cell: int, lang: str,
          may_wait: bool = False) -> dict[str, Any] | None:
    """The drafts of one question, with what was asked, answered and refused. None: nothing to write from."""
    template = template_of(answer["type"], pack.readings.templates)
    if not template.worded:
        return None
    supplied = supply(answer, pack, min_cell, lang, client.config.context_tokens, may_wait)
    if supplied is None:
        return None
    evidence, results = supplied
    points = points_of(template.id, pack.policy.kind, pack.readings)
    changes = pack.readings.templates.get(template.id)
    # With a single result, "what was observed" would only repeat the answer in brief.
    left_out: set[str] = {*(changes.leave_out if changes else ()),
                          *(["observed"] if len(evidence["findings"]) == 1 else [])}
    wanted = tuple(s for s in WORDED if s not in left_out)
    # The title only: facts of the summary came back as if a result had given them.
    named = written.pick(pack.policy.title, lang) or written.pick(pack.title, lang)
    messages = [
        {"role": "system", "content": _fill(_template("system_reading"), {
            "language_name": LANGUAGE_NAMES.get(lang, lang), "min_cell": str(min_cell)})},
        {"role": "user", "content": _fill(_template("reading"), {
            "question": written.pick(answer["text"], lang), "policy": named, "results": results,
            "parts": "\n".join(f"- `{name}`: {_asked(name, template)}" for name in wanted),
            "points": "\n".join(f"- {p.id}: {written.pick(p.text, lang)}" for p in points)})}]
    schema, rules = answer_format(evidence, template, points, wanted), rules_of(evidence, pack)
    kept: dict[str, list[dict[str, Any]]] = {}
    refused: list[list[str]] = []
    answers: list[str] = []
    proposed, seconds, error = 0, 0.0, ""
    try:
        for attempt in range(2):
            result = client.chat(messages, schema, name="reading")
            seconds += result.seconds
            answers.append(result.text)
            claims = _read(result.text, wanted, {p.id for p in points})
            problems = [] if claims else ["the answer did not follow the format"]
            for name, listed in claims.items():
                judged = [(c, check(c, rules, evidence)) for c in listed]
                proposed += len(judged) if attempt == 0 else 0
                good = [bare(c, rules) if name == "next" else c for c, violations in judged if not violations]
                if good and len(good) >= len(kept.get(name, [])):
                    kept[name] = good
                problems += [f"`{name}`: \"{c['text'][:160]}\": {violations[0].message[:300]}"
                             for c, violations in judged if violations]
            refused.append(problems)
            if not problems:
                break
            listed_problems = "\n".join(f"- {p}" for p in problems[:8])
            messages = [*messages, {"role": "assistant", "content": result.text}, {
                "role": "user", "content":
                f"{REPAIR_MARKER}. These sentences were refused by automatic checks:\n{listed_problems}\n"
                "Answer again with the complete JSON object. Keep the others and follow every rule."}]
    except AnswerCut as exc:
        error, seconds = str(exc), seconds + exc.result.seconds
    except LLMError as exc:
        error = str(exc)
    stands_on = basis(chosen_of(answer, may_wait))
    drafts = [{"question": answer["question"], "language": lang, "section": name, "claims": kept[name],
               "basis": stands_on, "model": client.config.model, "seed": client.config.seed,
               "template": f"{template.id}.{template.version}"} for name in wanted if kept.get(name)]
    return {"question": answer["question"], "drafts": drafts, "proposed": proposed,
            "refused_first": len(refused[0]) if refused else 0, "seconds": round(seconds, 1), "error": error,
            "log": {"event": "reading", "question": answer["question"], "language": lang,
                    "messages": messages, "answers": answers, "refused": refused, "error": error,
                    "model": client.config.model,
                    "seconds": round(seconds, 1), "supplied": [f["id"] for f in evidence["findings"]]}}


def draft_readings(run_dir: Path, pack: Pack, client: Client, answers: list[dict[str, Any]], min_cell: int,
                   language: str = "en", questions: list[str] | None = None,
                   may_wait: bool = False,
                   progress: Callable[[int, int], None] | None = None) -> list[dict[str, Any]]:
    """Draft the texts of the questions that have results to rest on. Saved one by one."""
    chosen = [a for a in answers if chosen_of(a, may_wait) and (not questions or a["question"] in questions)]
    done = []
    for number, answer in enumerate(chosen):
        if progress:
            progress(number, len(chosen))
        made = write(client, answer, pack, min_cell, language, may_wait)
        if made is not None:
            save_drafts(run_dir, made["drafts"])
            _log(run_dir, made["log"])
            done.append(made)
    if progress and chosen:
        progress(len(chosen), len(chosen))
    return done


def check_edited(answer: dict[str, Any], pack: Pack, min_cell: int, lang: str,
                 texts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Claims edited by a reviewer: the same checks as for the model, against every accepted result."""
    supplied = supply(answer, pack, min_cell, lang, 0, whole=True)
    if supplied is None:
        raise ReadingError("this question has no accepted result")
    rules = rules_of(supplied[0], pack)
    out = []
    for text in texts:
        claim = {"text": " ".join(str(text.get("text", "")).split()),
                 "cites": [str(c) for c in text.get("cites") or []],
                 **({"point": str(text["point"])} if text.get("point") else {})}
        if not claim["text"]:
            raise ReadingError("a sentence is empty")
        violations = check(claim, rules, supplied[0])
        if violations:
            raise ReadingError(f"\"{str(claim['text'])[:120]}\": {violations[0].message}")
        out.append(bare(claim, rules) if text.get("point") else claim)
    if not out:
        raise ReadingError("an edited text holds one sentence at least")
    return out


__all__ = ["check_edited", "draft_readings", "load_texts", "supply", "write"]
