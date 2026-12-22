"""Two tasks that help with the design advisor, and decide nothing.

`intake_extraction` proposes values for the policy intake from a text pasted by the
evaluator; each proposal quotes the words that support it, and nothing is saved until
a person confirms it. `advisor_explanation` rewrites the advisor's verdicts in plain
language; every paragraph cites rows of the decision table and states the verdict the
table gave. An answer that fails its checks is replaced by the text of the table.

docs/SPEC_PHASE2.md, section 8.5. The model is the local one, behind the egress guard.
"""

from __future__ import annotations

import json
import re
from datetime import date
from typing import Any, get_args

from polisight.core.policy import Mechanism, PolicySpec
from polisight.llm.client import Client, LLMError

KINDS = tuple(k for k in get_args(PolicySpec.model_fields["kind"].annotation) if k != "undeclared")
MECHANISMS = tuple(m for m in get_args(Mechanism) if m != "undeclared")
# Fields of the intake that a text can support, with the kind of value each takes.
INTAKE_FIELDS: dict[str, str] = {
    "kind": "choice", "assignment.mechanism": "choice", "timing.start": "date",
    "timing.announced": "date", "timing.end": "date", "threshold.cutoff": "number",
    "summary": "text", "objective": "text",
}
CHOICES = {"kind": KINDS, "assignment.mechanism": MECHANISMS}
VERDICT_WORDS = {
    "en": {"F": "feasible", "C": "feasible on conditions", "N": "not feasible"},
    "fr": {"F": "possible", "C": "possible sous conditions", "N": "impossible"},
}
INTAKE_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["fields"],
    "properties": {"fields": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["field", "value", "span"],
        "properties": {"field": {"type": "string", "enum": sorted(INTAKE_FIELDS)},
                       "value": {"type": "string"}, "span": {"type": "string"}}}}},
}
EXPLANATION_SCHEMA: dict[str, Any] = {
    "type": "object", "additionalProperties": False, "required": ["paragraphs"],
    "properties": {"paragraphs": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["text", "rows"],
        "properties": {"text": {"type": "string"},
                       "rows": {"type": "array", "items": {"type": "string"}}}}}},
}
SYSTEM = ("You help an evaluator of public policies. You answer with JSON only, in the schema given. "
          "You never add information that is not in the material between the tags.")


def _normal(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _parse(raw: str) -> Any:
    try:
        return json.loads(raw)
    except ValueError:
        return None


def _valid_value(field: str, value: str) -> bool:
    kind = INTAKE_FIELDS[field]
    if kind == "choice":
        return value in CHOICES[field]
    if kind == "date":
        try:
            date.fromisoformat(value)
        except ValueError:
            return False
        return True
    if kind == "number":
        try:
            float(value)
        except ValueError:
            return False
        return True
    return bool(value.strip())


def extract_intake(client: Client, text: str, language: str = "en") -> dict[str, Any]:
    """Proposals for the intake, each with the words of the text that support it.

    A proposal is kept only if its field is known, its value has the right form, and its
    span is found in the text. Nothing is written anywhere: the evaluator confirms.
    """
    fields = "\n".join(f"- {name}: {', '.join(CHOICES[name]) if name in CHOICES else kind}"
                       for name, kind in INTAKE_FIELDS.items())
    user = (f"TASK: intake_extraction\nLANGUAGE: {language}\n"
            f"For each field below that the text supports, give its value and the exact words of the "
            f"text that support it (`span`). Leave out a field that the text does not support.\n"
            f"Dates are ISO dates. Fields:\n{fields}\n<policy_text>\n{text}\n</policy_text>")
    try:
        raw = client.chat([{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
                          INTAKE_SCHEMA, name="intake").text
    except LLMError:
        return {"source": "none", "proposals": [], "rejected": 0, "reason": "the model server did not answer"}
    data = _parse(raw)
    if not isinstance(data, dict) or not isinstance(data.get("fields"), list):
        return {"source": "none", "proposals": [], "rejected": 0, "reason": "the answer was not valid"}
    haystack = _normal(text)
    proposals, rejected = [], 0
    for item in data["fields"]:
        ok = (isinstance(item, dict) and item.get("field") in INTAKE_FIELDS
              and isinstance(item.get("value"), str) and isinstance(item.get("span"), str)
              and _valid_value(item["field"], item["value"])
              and bool(_normal(item["span"])) and _normal(item["span"]) in haystack)
        if ok:
            proposals.append({"field": item["field"], "value": item["value"], "span": _normal(item["span"])})
        else:
            rejected += 1
    return {"source": "model", "proposals": proposals, "rejected": rejected, "reason": ""}


def table_text(advice: dict[str, Any], language: str) -> list[dict[str, Any]]:
    """The advisor's verdicts as plain sentences, straight from the decision table."""
    words = VERDICT_WORDS[language]
    paragraphs = []
    for entry in advice["designs"]:
        parts = [f"{entry['title'][language]}: {words[entry['verdict']]}.", entry["reason"][language]]
        parts += [condition["text"][language] for condition in entry["conditions"]]
        if entry["verdict"] == "N" and entry["remedy"]:
            parts.append(entry["remedy"][language])
        paragraphs.append({"text": " ".join(parts),
                           "rows": [entry["row"], *(c["row"] for c in entry["conditions"])]})
    return paragraphs


def _rows_of(advice: dict[str, Any]) -> dict[str, str]:
    """Row identifier -> verdict of the design it belongs to, for the rows that the advice holds."""
    found = {}
    for entry in advice["designs"]:
        for row in (entry["row"], *(c["row"] for c in entry["conditions"])):
            found[f"{entry['design']}|{row}"] = entry["verdict"]
    return found


def explanation_problems(paragraphs: Any, advice: dict[str, Any], language: str) -> list[str]:
    """Why an explanation cannot be used. Empty when every paragraph holds."""
    if not isinstance(paragraphs, list) or not paragraphs:
        return ["no paragraph"]
    words = VERDICT_WORDS[language]
    by_row: dict[str, set[str]] = {}
    for key, verdict in _rows_of(advice).items():
        by_row.setdefault(key.split("|")[1], set()).add(verdict)
    problems = []
    for index, paragraph in enumerate(paragraphs, start=1):
        if not isinstance(paragraph, dict) or not isinstance(paragraph.get("text"), str) \
                or not isinstance(paragraph.get("rows"), list) or not paragraph["rows"]:
            problems.append(f"paragraph {index}: no row of the table is cited")
            continue
        unknown = [row for row in paragraph["rows"] if row not in by_row]
        if unknown:
            problems.append(f"paragraph {index}: cites rows that the advice does not hold")
            continue
        verdicts = set().union(*(by_row[row] for row in paragraph["rows"]))
        text = paragraph["text"].lower()
        # The verdict stated must be the one the table gave. "feasible" alone is also part of the
        # two other wordings, so the longest wording present decides.
        stated = max((v for v, word in words.items() if word in text), key=lambda v: len(words[v]),
                     default=None)
        if stated is None or stated not in verdicts:
            problems.append(f"paragraph {index}: does not state the verdict of the table")
    return problems


def explain_advice(client: Client, advice: dict[str, Any], language: str = "en") -> dict[str, Any]:
    """Plain-language explanation of the advice. Falls back to the text of the table."""
    words = VERDICT_WORDS[language]
    material = [{"design": e["title"][language], "verdict": words[e["verdict"]], "row": e["row"],
                 "reason": e["reason"][language],
                 "conditions": [{"row": c["row"], "text": c["text"][language]} for c in e["conditions"]],
                 "would_change_it": e["remedy"].get(language, "") if e["verdict"] == "N" else ""}
                for e in advice["designs"]]
    user = (f"TASK: advisor_explanation\nLANGUAGE: {language}\n"
            f"Explain each verdict in one short paragraph for a reader who is not a statistician. Keep "
            f"the verdict word exactly as given, cite the rows you used in `rows`, and add nothing.\n"
            f"<advice>\n{json.dumps(material, ensure_ascii=False)}\n</advice>")
    fallback = {"source": "table", "paragraphs": table_text(advice, language)}
    try:
        raw = client.chat([{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
                          EXPLANATION_SCHEMA, name="explanation").text
    except LLMError:
        return {**fallback, "problems": ["the model server did not answer"]}
    data = _parse(raw)
    paragraphs = data.get("paragraphs") if isinstance(data, dict) else None
    problems = explanation_problems(paragraphs, advice, language)
    if problems:
        return {**fallback, "problems": problems}
    return {"source": "model", "paragraphs": paragraphs, "problems": []}
