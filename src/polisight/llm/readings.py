"""The three sections of a text by question that a local model may word (docs/SPEC_PHASE3.md, section 6).

One short request by question. The model receives the accepted results of that question, with their figures
rounded as they are printed, and the points among which it may choose what to look at next. Each claim is
checked alone: a refused one is asked again once, then left out, and PoliSight's own sentences take the place
of a section that holds none.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from polisight.core.pack import Pack
from polisight.disclosure.export import release_findings
from polisight.llm.client import TABLE_CHARS, AnswerCut, Client, LLMError, room
from polisight.llm.evidence import MUST_SAY, _slim, complete
from polisight.llm.generate import LANGUAGE_NAMES, REPAIR_MARKER, _fill, _log, _template, rules_of
from polisight.llm.guardrails import Rules, Violation, check_item
from polisight.llm.schema import Claim, InsightItem
from polisight.readings import rules as written
from polisight.readings.figures import plain, printed, rounded
from polisight.readings.store import ReadingError, basis, load_texts, save_drafts
from polisight.readings.template import MAX_NEXT, WORDED, Point, Template, points_of, template_of

INSTRUCTIONS = 1100              # tokens: the rules, the question, the points and the policy
ROOM = 3000                      # tokens of results: enough for a question, short enough for a laptop
MOST_FIGURES = 12                # by result; the first ones carry the statement
# Figures that a reader does not need, or that "How sure we are" already covers.
TECHNICAL = ("diagnostic_", "standard_error", "p_value", "adjusted_", "subgroups_differ", "placebo",
             "sensitivity", "stability_", "borderline", "mean_silhouette", "atypical_cases_at_rate",
             "bandwidth", "estimate_", "jump_", "leave_one_out", "reference_")


def _result(finding: dict[str, Any], lang: str) -> dict[str, Any]:
    """A result as it is given: statement and figures rounded for a reader, without the technical ones."""
    slim = _slim(finding, lang)
    slim["statement"] = written.described(finding, lang) or plain(slim["statement"], lang)
    kept = [s for s in slim["statistics"] if not s["name"].startswith(TECHNICAL)
            and not s["name"].endswith("p_value")]
    slim["statistics"] = [s if s.get("withheld") else {**s, "value": rounded(float(s["value"]))}
                          for s in kept[:MOST_FIGURES]]
    return slim


def _lines(finding: dict[str, Any], lang: str) -> list[str]:
    out = [f"RESULT {finding['id']}", finding["statement"]]
    for s in finding["statistics"]:
        label = s["name"].replace("_", " ") + (f", {s['group']}" if s.get("group") else "")
        if not s.get("withheld"):
            out.append(f"- {s['id']} {label}: {printed(s['value'], lang)} {s.get('unit') or ''}".rstrip())
    effect = finding.get("effect")
    if effect:
        out.append("- effect detected" if effect["detected"] else "- no effect was detected")
    if finding.get("must_say"):
        out.append(f"- nature: {MUST_SAY[finding['must_say']][0]}")
    return [*out, ""]


def chosen_of(answer: dict[str, Any], may_wait: bool = False) -> list[dict[str, Any]]:
    """Results that a text may rest on. `may_wait`: descriptive ones that no reviewer has decided on yet."""
    if answer["state"] == "answered":
        return written.choose(answer)
    return written.waiting(answer) if may_wait and answer["state"] == "awaiting" else []


def supply(answer: dict[str, Any], pack: Pack, min_cell: int, lang: str, context_tokens: int,
           may_wait: bool = False) -> tuple[dict[str, Any], str] | None:
    """The results of a question that fit in a short request, as an evidence pack and as text."""
    chosen = release_findings(chosen_of(answer, may_wait), min_cell)
    if not chosen:
        return None
    budget = min(room(context_tokens, INSTRUCTIONS, TABLE_CHARS), int(ROOM * TABLE_CHARS))
    kept: list[dict[str, Any]] = []
    lines: list[str] = []
    for finding in chosen:
        slim = _result(finding, lang)
        more = _lines(slim, lang)
        if kept and sum(map(len, lines)) + sum(map(len, more)) > budget:
            break
        kept.append(slim)
        lines += more
    body = {"study_id": pack.id, "run_id": "", "task": "reading", "part": answer["question"],
            "language": lang, "policy_context": {}, "variables": [], "limits": [],
            "rules": {"min_cell": min_cell, "citation": "required"},
            "disclosure": {"checked": True, "min_cell": min_cell}, "question": answer["question"]}
    return complete(body, kept, {"min_cell": float(min_cell)}), "\n".join(lines).strip()


def answer_format(evidence: dict[str, Any], template: Template, points: list[Point],
                  wanted: tuple[str, ...]) -> dict[str, Any]:
    findings = [f["id"] for f in evidence["findings"]]
    figures = [s["id"] for f in evidence["findings"] for s in f["statistics"] if not s.get("withheld")]
    claim: dict[str, Any] = {
        "type": "object", "additionalProperties": False, "required": ["text", "cites"], "properties": {
            "text": {"type": "string", "minLength": 1},
            "cites": {"type": "array", "minItems": 1, "items": {"type": "string", "enum": findings}},
            **({"figures": {"type": "array", "items": {"type": "string", "enum": figures}}} if figures
               else {})}}
    step = {**claim, "required": ["point", *claim["required"]], "properties": {
        "point": {"type": "string", "enum": [p.id for p in points]}, **claim["properties"]}}
    parts = {"brief": (claim, 1), "observed": (claim, template.max_observed), "next": (step, MAX_NEXT)}
    return {"type": "object", "additionalProperties": False, "required": list(wanted), "properties": {
        name: {"type": "array", "minItems": 1, "maxItems": parts[name][1], "items": parts[name][0]}
        for name in wanted}}


def check(claim: dict[str, Any], rules: Rules) -> list[Violation]:
    """Every check of generated text, on the claim as it is displayed: with the mention that follows it."""
    item = InsightItem(claims=[Claim(text=claim["text"], cites=claim["cites"],
                                     figures=claim.get("figures") or [])])
    return check_item(item, rules, mentioned=True)


def bare(claim: dict[str, Any], rules: Rules) -> dict[str, Any]:
    """A suggestion that passes every check on its own needs no method nor interval after it."""
    item = InsightItem(claims=[Claim(text=claim["text"], cites=claim["cites"], figures=[])])
    return {**claim, "bare": True} if not check_item(item, rules) else claim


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
                "text": " ".join(said.split()),
                "cites": [str(c) for c in dict.fromkeys(item["cites"])],
                "figures": [str(f) for f in item.get("figures") or []],
                **({"point": item["point"]} if name == "next" else {})})
    return out


def write(client: Client, answer: dict[str, Any], pack: Pack, min_cell: int, lang: str,
          may_wait: bool = False) -> dict[str, Any] | None:
    """The drafts of one question, with what was asked, answered and refused. None: nothing to write from."""
    supplied = supply(answer, pack, min_cell, lang, client.config.context_tokens, may_wait)
    if supplied is None:
        return None
    evidence, results = supplied
    template = template_of(answer["type"], pack.readings.templates)
    points = points_of(template.id, pack.policy.kind, pack.readings)
    changes = pack.readings.templates.get(template.id)
    wanted = tuple(s for s in WORDED if not changes or s not in changes.leave_out)
    named = " ".join(filter(None, (written.pick(t, lang) for t in (pack.policy.title, pack.policy.summary))))
    messages = [
        {"role": "system", "content": _fill(_template("system_reading"), {
            "language_name": LANGUAGE_NAMES.get(lang, lang), "min_cell": str(min_cell)})},
        {"role": "user", "content": _fill(_template("reading"), {
            "question": written.pick(answer["text"], lang), "brief": template.brief,
            "observed": template.observed, "policy": named or "not described", "results": results,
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
                judged = [(c, check(c, rules)) for c in listed]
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
    supplied = supply(answer, pack, min_cell, lang, 1_000_000)
    if supplied is None:
        raise ReadingError("this question has no accepted result")
    rules = rules_of(supplied[0], pack)
    out = []
    for text in texts:
        claim = {"text": " ".join(str(text.get("text", "")).split()),
                 "cites": [str(c) for c in text.get("cites") or []], "figures": [],
                 **({"point": str(text["point"])} if text.get("point") else {})}
        if not claim["text"]:
            raise ReadingError("a sentence is empty")
        violations = check(claim, rules)
        if violations:
            raise ReadingError(f"\"{str(claim['text'])[:120]}\": {violations[0].message}")
        out.append(bare(claim, rules) if text.get("point") else claim)
    if not out:
        raise ReadingError("an edited text holds one sentence at least")
    return out


__all__ = ["check_edited", "draft_readings", "load_texts", "supply", "write"]
