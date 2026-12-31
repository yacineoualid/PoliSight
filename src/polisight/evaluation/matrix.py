"""Evaluation matrix: question, indicator, data, method, findings.

docs/SPEC_PHASE2.md, section 6.3. Derived from the pack, the method registry, the
locked plan and the findings of the run; never typed. A question that no method can
answer with the data declared is printed as such.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from polisight.advisor.table import DESIGNS
from polisight.core.evaluation import CRITERIA, MECHANISM
from polisight.core.pack import Pack
from polisight.evaluation.plan import DIRECTORY, run_lock

UNANSWERABLE = "cannot be answered with the data declared"
NO_METHOD = "no method available in this version answers this question"
PENDING = "a design is feasible; its method is not available in this version"
NO_PLAN_NEEDED = "can be answered without a locked plan; not run yet"
ON_THE_THEORY = "answered by evidence placed on the theory of change"
NO_THEORY = "the study declares no link of a theory of change"
COLUMNS = (
    "criterion",
    "question",
    "type",
    "indicator",
    "role",
    "dataset",
    "variable",
    "designs_feasible",
    "methods_possible",
    "method_planned",
    "status",
    "findings",
    "reason",
)


def build_matrix(pack: Pack, methods: Any, run_dir: Path | None = None) -> list[dict[str, Any]]:
    """One row per question and indicator (one row for a question without indicator)."""
    from polisight.methods.registry import applicable

    if pack.received and run_dir is not None:       # what the data allow was judged where the data are
        return list(json.loads((run_dir / DIRECTORY / "matrix.json").read_text(encoding="utf-8"))["rows"])
    lock = run_lock(run_dir) if run_dir is not None else None
    findings: list[dict[str, Any]] = []
    ran: dict[str, str] = {}
    if run_dir is not None:
        if (run_dir / "findings.json").exists():
            findings = json.loads((run_dir / "findings.json").read_text(encoding="utf-8"))["findings"]
        record = run_dir / "results" / "methods.json"
        if record.exists():
            ran = {r["id"]: r["status"] for r in json.loads(record.read_text(encoding="utf-8"))}
    advice: dict[str, Any] = {}
    if run_dir is not None and (run_dir / DIRECTORY / "advice.json").exists():
        doc = json.loads((run_dir / DIRECTORY / "advice.json").read_text(encoding="utf-8"))
        advice = {q["question"]: q for q in doc["questions"]}
    rows = []
    order = {name: i for i, name in enumerate(CRITERIA)}
    for question in sorted(pack.evaluation.questions, key=lambda q: (order[q.criterion], q.id)):
        answering = [spec for spec in methods.specs() if question.type in spec.answers]
        possible, reasons = [], []
        for spec in answering:
            usable, reason, _ = applicable(spec, pack)
            if usable:
                possible.append(spec.id)
            else:
                reasons.append(f"{spec.id}: {reason}")
        if not answering:
            reasons.append(f"no registered method answers questions of type `{question.type}`")
        planned = [e.method for e in lock.plan.entries if e.question == question.id] if lock else []
        cited = sorted(f["id"] for f in findings if question.id in (f.get("questions") or []))
        # The exploratory analysis of phase 1 does not name questions: it answers the
        # questions of its types as a whole.
        whole = [m for m in possible if ran.get(m) == "run" and m == "structure.exploratory"]
        advised = advice.get(question.id)
        if question.type == MECHANISM:
            linked = bool(pack.evaluation.theory_of_change.links)
            reasons = [] if linked else [NO_THEORY]
        feasible = [f"{d['design']} ({d['verdict']})" for d in advised["feasible"]] if advised else []
        if question.type == MECHANISM:
            status = UNANSWERABLE if reasons else ON_THE_THEORY
        elif advised is not None and not advised["answerable"] and not possible:
            # The advisor judged every design that could answer it, and none is feasible.
            status = UNANSWERABLE
            reasons = [f"{b['design']} row {b['row']}: {b['reason']['en']}" for b in advised["not_feasible"]]
        elif not possible and feasible:
            status = PENDING
        elif not possible:
            # Without the advisor's verdicts, the data are not blamed while a design that could
            # answer the question has no method in this version.
            unbuilt = any(question.type in d.answers and d.id not in methods for d in DESIGNS)
            status = NO_METHOD if unbuilt or not answering else UNANSWERABLE
        elif cited or whole:
            status = "findings produced"
        elif planned:
            status = "planned"
        elif any(not methods.get(m).spec.needs_locked_plan for m in possible):
            status = NO_PLAN_NEEDED
        else:
            status = "not planned"
        named: list[tuple[str | None, str]] = [
            *([(question.primary_outcome, "primary")] if question.primary_outcome else []),
            *[(i, "secondary") for i in question.secondary_outcomes],
        ]
        for indicator_id, role in named or [(None, "")]:
            indicator = pack.evaluation.indicator(indicator_id) if indicator_id else None
            rows.append(
                {
                    "criterion": question.criterion,
                    "question": question.id,
                    "type": question.type,
                    "indicator": indicator_id or "",
                    "role": role,
                    "dataset": indicator.dataset if indicator else "",
                    "variable": indicator.variable if indicator else "",
                    "designs_feasible": "; ".join(feasible),
                    "methods_possible": "; ".join(possible),
                    "method_planned": "; ".join(planned),
                    "status": status,
                    "findings": "; ".join(cited),
                    "reason": "; ".join(reasons) if not possible else "",
                }
            )
    return rows


def unanswerable(rows: list[dict[str, Any]]) -> list[str]:
    """Questions for which methods exist but the data declared allow none of them."""
    return sorted({row["question"] for row in rows if row["status"] == UNANSWERABLE})


def without_method(rows: list[dict[str, Any]]) -> list[str]:
    """Questions of a type that no registered method answers: a limit of the tool, not of the data."""
    return sorted({row["question"] for row in rows if row["status"] == NO_METHOD})


def write_matrix(run_dir: Path, pack: Pack, methods: Any) -> list[dict[str, Any]]:
    """Write the matrix of a run. A pack without questions has no matrix, and nothing is written."""
    if not pack.evaluation.questions:
        return []
    rows = build_matrix(pack, methods, run_dir)
    target = run_dir / DIRECTORY
    target.mkdir(parents=True, exist_ok=True)
    with (target / "matrix.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    doc = {"rows": rows, "unanswerable": unanswerable(rows), "without_method": without_method(rows)}
    (target / "matrix.json").write_text(
        json.dumps(doc, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    return rows
