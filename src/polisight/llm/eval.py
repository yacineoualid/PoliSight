"""Evaluation harness of the language layer against a gold file (docs/SPEC.md, section 9.6).

The model is given the evidence of a published study and asked for insights, contrasts,
implications, recommendations, the limits register and expert questions. The harness
scores what comes back: coverage of the expected points, figures that cannot be verified,
causal sentences, schema validity, completeness of recommendations.

Coverage by keyword groups is a floor: cheap, deterministic and crude. The generated
texts can be written next to each gold point so that the author judges quality by reading.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from polisight.core.pack import Pack
from polisight.llm.client import Client
from polisight.llm.evidence import build_evidence
from polisight.llm.generate import Generation, generations, item_of, rules_of
from polisight.llm.guardrails import Violation, check_item
from polisight.llm.schema import RecommendationFields

# task of the engine -> section of the gold file
SECTIONS = {"narration": "insights", "contrast": "contrasts", "implications": "implications",
            "recommendations": "recommendations", "limits": "limits",
            "expert_questions": "expert_questions"}
FIGURE_CHECKS = {"figure_existence", "figure_attribution", "small_count"}
WORDING_CHECKS = {"causal"}
LABEL_CHECKS = {"labelling", "rights"}


class EvalError(ValueError):
    """The harness cannot run."""


@dataclass
class Row:
    name: str
    value: str
    verdict: str = ""      # PASS | FAIL | "" (reported, not judged)


@dataclass
class EvalResult:
    rows: list[Row]
    generations: list[Generation]
    texts: str = ""        # generated text next to each gold point; never printed by default
    coverage: dict[str, tuple[int, int]] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return all(row.verdict != "FAIL" for row in self.rows)


def load_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise EvalError(f"{path} does not exist")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise EvalError(f"{path} is not a mapping")
    return data


def _draft_text(draft: dict[str, Any]) -> str:
    parts: list[str] = []

    def walk(value: Any, key: str = "") -> None:
        if isinstance(value, str) and key not in {"id", "kind", "language", "source", "state", "at"}:
            parts.append(value)
        elif isinstance(value, dict):
            for k, v in value.items():
                if k not in {"review", "generation", "cites", "figures", "rests_on"}:
                    walk(v, k)
        elif isinstance(value, list):
            for v in value:
                walk(v, key)

    walk(draft)
    return " ".join(parts)


def _draft_cites(draft: dict[str, Any]) -> set[str]:
    cites: set[str] = set()

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            cites.update(value.get("cites", []) if isinstance(value.get("cites"), list) else [])
            cites.update(value.get("rests_on", []) if isinstance(value.get("rests_on"), list) else [])
            for v in value.values():
                walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)

    walk(draft)
    if draft.get("limit_id"):
        cites.add(draft["limit_id"])
    return cites


def _findings(point: dict[str, Any]) -> list[str]:
    return list(point.get("findings") or point.get("rests_on") or [])


def covers(point: dict[str, Any], draft: dict[str, Any], section: str) -> bool:
    """A point is covered when every concept group is expressed and a matching finding is cited."""
    wanted = {point["id"]} if section == "limits" else set(_findings(point))
    if not wanted & _draft_cites(draft):
        return False
    text = _draft_text(draft).lower()
    return all(any(alternative.lower() in text for alternative in group)
               for group in point.get("concepts", []))


def _complete(raw: Any) -> bool:
    if not isinstance(raw, dict) or not isinstance(raw.get("recommendation"), dict):
        return False
    fields = raw["recommendation"]
    required = [name for name in RecommendationFields.model_fields if name != "dependencies"]
    return all(fields.get(name) not in (None, "", []) for name in required) \
        and bool(raw.get("title")) and bool(raw.get("claims"))


def evaluate(client: Client, pack: Pack, gold: dict[str, Any], evidence_doc: dict[str, Any],
             language: str = "en", progress: Callable[[int, int], None] | None = None) -> EvalResult:
    made: list[Generation] = []
    drafts: dict[str, list[dict[str, Any]]] = {}
    left: list[Violation] = []     # violations found again on the drafts that were kept
    planned = [evidence for task in SECTIONS for evidence in build_evidence(
        evidence_doc, pack, task, language, include_candidates=True,
        context_tokens=client.config.context_tokens)]
    for number, evidence in enumerate(planned, 1):
        for generation in generations(client, evidence, pack):
            made.append(generation)
            model_drafts = [d for d in generation.drafts if d["source"] == "model"]
            drafts.setdefault(generation.task, []).extend(model_drafts)
            rules = rules_of(generation.evidence, pack)
            left += [v for d in model_drafts for v in check_item(item_of(d), rules)]
        if progress:
            progress(number, len(planned))

    rows: list[Row] = []
    coverage: dict[str, tuple[int, int]] = {}
    lines = [f"# Generated text next to each gold point ({client.config.model}, {language})", ""]
    for task, section in SECTIONS.items():
        points = [p for p in gold.get(section, []) if section == "limits" or _findings(p)]
        hit = 0
        lines.append(f"## {section}")
        for point in points:
            matching = [d for d in drafts.get(task, []) if covers(point, d, section)]
            hit += bool(matching)
            expected = point.get("statement") or point.get("limit") or point.get("structural_view") \
                or "; ".join(point.get("readings", []))
            lines += [f"### {point['id']}: {'covered' if matching else 'NOT covered'}",
                      f"Expected: {str(expected).strip()}", ""]
            lines += [f"- {_draft_text(d)}" for d in matching] + [""]
        coverage[section] = (hit, len(points))
        share = f" ({100 * hit / len(points):.0f} %)" if points else ""
        rows.append(Row(f"coverage: {section}", f"{hit}/{len(points)}{share}"))
    lines.append("## every draft kept, by task")
    for task, kept in drafts.items():
        lines += [f"### {task}", *[f"- {_draft_text(d)}" for d in kept], ""]

    calls = len(made)
    valid = sum(g.schema_valid_first for g in made)

    def count(checks: set[str], which: str) -> int:
        return sum(v.check in checks for g in made for v in getattr(g, which))

    def remaining(checks: set[str]) -> int:
        return sum(v.check in checks for v in left)

    kept = [d for group in drafts.values() for d in group]
    proposed = sum(g.proposed for g in made)
    raw_recommendations: list[Any] = []
    for g in made:
        if g.task == "recommendations" and g.answers:
            try:
                parsed = json.loads(g.answers[-1])
                raw_recommendations += parsed.get("items", []) if isinstance(parsed, dict) else []
            except json.JSONDecodeError:
                pass
    complete = sum(_complete(r) for r in raw_recommendations)
    errors = sum(bool(g.error) and not g.cuts for g in made)
    slowest = max((g.seconds for g in made), default=0.0)
    rows += [
        Row("calls to the model (task x evidence pack)", str(calls)),
        Row("server errors", str(errors), "PASS" if errors == 0 else "FAIL"),
        Row("calls cut, the window being full", str(sum(g.cuts for g in made))),
        Row("first answers valid against the schema", f"{valid}/{calls}",
            "PASS" if valid == calls else "FAIL"),
        Row("first answers: unverifiable figures", str(count(FIGURE_CHECKS, "first"))),
        Row("first answers: causal sentences", str(count(WORDING_CHECKS, "first"))),
        Row("first answers: labelling or rights sentences", str(count(LABEL_CHECKS, "first"))),
        Row("first answers: citation problems", str(count({"citation"}, "first"))),
        Row("calls repaired by the second attempt", str(sum(g.outcome == "repaired" for g in made))),
        Row("calls with items dropped after repair", str(sum(g.outcome == "partial" for g in made))),
        Row("calls that fell back to templates", str(sum(g.outcome == "fallback" for g in made))),
        Row("minutes in all; seconds of the longest call",
            f"{sum(g.seconds for g in made) / 60:.0f}; {slowest:.0f}"),
        Row("items in the last answers", str(proposed)),
        Row("drafts kept after guardrails", str(len(kept))),
        Row("kept drafts: unverifiable figures (must be 0)", str(remaining(FIGURE_CHECKS)),
            "PASS" if remaining(FIGURE_CHECKS) == 0 else "FAIL"),
        Row("kept drafts: causal sentences (must be 0)", str(remaining(WORDING_CHECKS)),
            "PASS" if remaining(WORDING_CHECKS) == 0 else "FAIL"),
        Row("recommendations with every field filled",
            f"{complete}/{len(raw_recommendations)}" if raw_recommendations else "0/0",
            "" if not raw_recommendations else ("PASS" if complete == len(raw_recommendations) else "FAIL")),
    ]
    return EvalResult(rows=rows, generations=made, texts="\n".join(lines), coverage=coverage)


def format_table(result: EvalResult) -> str:
    width = max(len(row.name) for row in result.rows)
    value = max(len(row.value) for row in result.rows)
    lines = [f"{'measure':<{width}}  {'value':<{value}}  verdict", "-" * (width + value + 11)]
    lines += [f"{row.name:<{width}}  {row.value:<{value}}  {row.verdict or '-'}" for row in result.rows]
    return "\n".join(lines)
