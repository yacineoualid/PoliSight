"""What the study says on each evaluation question: the content of the report by question and of the
decision-maker's view (docs/SPEC_PHASE2.md, sections 14.2 and 14.3).

Derived from the evaluation matrix, the advice and the findings; nothing is analysed here.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from polisight.core.evaluation import MECHANISM, Question
from polisight.core.pack import Pack
from polisight.evaluation.matrix import (
    NO_METHOD,
    NO_PLAN_NEEDED,
    ON_THE_THEORY,
    PENDING,
    UNANSWERABLE,
)
from polisight.evaluation.theory import View, links_of, theory_view
from polisight.validation.review import reviewed_findings

# Questions that the description of the population answers as a whole.
DESCRIBED = frozenset({"reach_and_structure", "targeting"})
STATES = ("answered", "awaiting", "not_credible", "not_retained", "unanswerable", "no_method",
          "pending_method", "can_be_run", "planned", "not_planned")
_FROM_MATRIX = {UNANSWERABLE: "unanswerable", NO_METHOD: "no_method", PENDING: "pending_method",
                NO_PLAN_NEEDED: "can_be_run", ON_THE_THEORY: "can_be_run",
                "planned": "planned", "not planned": "not_planned",
                "findings produced": "can_be_run"}
_BY_STATUS = (("validated", "answered"), ("candidate", "awaiting"), ("not_credible", "not_credible"),
              ("rejected", "not_retained"))


def _descriptive(finding: dict[str, Any]) -> bool:
    return finding.get("family") in (None, "descriptive") and finding["status"] != "artefact"


def _on_the_theory(question: Question, pack: Pack, view: View, findings: list[dict[str, Any]]
                   ) -> tuple[str | None, list[dict[str, Any]]]:
    """State of a question on how the policy works, and the results that a person placed for it."""
    theory = pack.evaluation.theory_of_change
    links = links_of(theory, question.nodes)
    placed = [e for t in (*links, *view.factors) for e in view.on(t, "accepted", "waiting")]
    accepted = any(e.state == "accepted" and e.target in links for e in placed)
    named = {e.finding for e in placed if e.state == "accepted"}
    state = "answered" if accepted else "awaiting" if placed else None
    return state, [f for f in findings if f["id"] in named]


def by_question(pack: Pack, rows: list[dict[str, Any]], findings: list[dict[str, Any]],
                advice: dict[str, Any] | None = None, view: View | None = None) -> list[dict[str, Any]]:
    """One entry per question, in the order of the matrix (criterion, then question). `view` is the theory of
    change with its evidence, for the questions on how the policy works."""
    advised = {q["question"]: q for q in (advice or {}).get("questions", [])}
    designs = {d["design"]: d for d in (advice or {}).get("designs", [])}
    questions = {q.id: q for q in pack.evaluation.questions}
    out = []
    for name in dict.fromkeys(row["question"] for row in rows):
        question, mine = questions[name], [r for r in rows if r["question"] == name]
        found = [f for f in findings if name in (f.get("questions") or [])]
        described = question.type in DESCRIBED
        if described:
            found += [f for f in findings if _descriptive(f) and f not in found]
        statuses = {f["status"] for f in found}
        state = next((state for status, state in _BY_STATUS if status in statuses), None) \
            or _FROM_MATRIX[mine[0]["status"]]
        if question.type == MECHANISM and view is not None:
            placed, found = _on_the_theory(question, pack, view, findings)
            state = placed or _FROM_MATRIX[mine[0]["status"]]
        said = advised.get(name)
        possible = [{**designs[d["design"]], "verdict": d["verdict"]}
                    for d in (said["feasible"] if said else [])]
        blocked = [{**b, "title": designs[b["design"]]["title"]}
                   for b in (said["not_feasible"] if said else [])]
        out.append({
            "question": name, "criterion": question.criterion, "type": question.type, "text": question.text,
            "state": state, "described": described, "findings": found, "nodes": question.nodes,
            "planned": sorted({m for r in mine for m in r["method_planned"].split("; ") if m}),
            "possible": possible, "blocked": blocked, "reason": mine[0]["reason"],
            "outcomes": [{"id": r["indicator"], "role": r["role"], "dataset": r["dataset"]}
                         for r in mine if r["indicator"]]})
    return out


def answers_of(pack: Pack, run_dir: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The answers of a run as they stand after the decisions of its reviewers, and its findings."""
    from polisight.evaluation.matrix import build_matrix
    from polisight.methods.registry import load_registry

    doc = reviewed_findings(run_dir)
    path = run_dir / "evaluation" / "advice.json"
    advice = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    view = theory_view(pack, run_dir, doc["findings"])
    return by_question(pack, build_matrix(pack, load_registry(), run_dir), doc["findings"], advice, view), doc
