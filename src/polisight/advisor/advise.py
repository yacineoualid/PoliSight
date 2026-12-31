"""The advice of a study: every design with its verdict, by evaluation question.

Output: `<run>/evaluation/advice.json`. It lists what is feasible, on which
conditions, what is not and which data would change that, and the questions that
cannot be answered with the data declared.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from polisight.advisor.facts import Facts, comparison_pool_facts, dataset_facts, intake_facts
from polisight.advisor.mde import minimum_detectable_effect
from polisight.advisor.plugins import plugin_designs
from polisight.advisor.readiness import assess
from polisight.advisor.table import DESIGNS, SEVERITY, Design, Judgement, judge
from polisight.advisor.thresholds import Thresholds
from polisight.core.evaluation import CRITERIA, MECHANISM, EvaluationSpec
from polisight.core.pack import Pack
from polisight.validation.review import ReviewError, reviewed_findings

FILE = "advice.json"
LABELS = {"F": "feasible", "C": "feasible on conditions", "N": "not feasible"}
NOTE = (
    "The thresholds are conventions, not proofs of validity. A feasible design still rests on "
    "assumptions that the data cannot verify; they are stated with each result."
)


def _plain(values: dict[str, Any]) -> dict[str, Any]:
    """Counts come from numpy: turn them into plain numbers and booleans."""
    return {key: value.item() if hasattr(value, "item") else value for key, value in values.items()}


def _validated_impact(run_dir: Path) -> bool:
    """Whether a reviewer has accepted an effect of this run."""
    try:
        findings = reviewed_findings(run_dir)["findings"]
    except ReviewError:
        return False
    return any(f.get("family") == "impact" and f["status"] == "validated" for f in findings)


def collect_facts(
    pack: Pack, run_dir: Path, data_dir: Path | None = None
) -> tuple[dict[str, Facts], dict[str, Any] | None]:
    """Facts by dataset, and the readiness of a study with a unit registry. A declared comparison
    pool is read from `data_dir`; without it, nothing is assumed about the pool."""
    facts = {name: dataset_facts(pack, run_dir, name) for name in pack.datasets}
    registry = pack.registry_dataset()
    readiness = assess(pack, run_dir, data_dir)
    if registry and readiness is not None:
        covariates = len(pack.counterfactual.covariates)
        facts[registry] = comparison_pool_facts(facts[registry], readiness, covariates)
    validated = _validated_impact(run_dir)
    valued = any(o.value is not None for o in pack.economics.outcomes)
    documents = sum(f.documents for f in facts.values())
    contributions = sum(f.contributions for f in facts.values())
    for name, item in facts.items():
        facts[name] = replace(
            item,
            validated_impact_finding=validated,
            documents=documents,
            contributions=contributions,
            outcome_value_declared=valued,
        )
    return facts, readiness


def _judgement(design: Design, facts: dict[str, Facts], base: Facts, limits: Thresholds) -> Judgement:
    candidates = [f for f in facts.values() if f.shape in design.shapes] if design.shapes else []
    if not candidates:
        any_facts = next(iter(facts.values()), base)
        shared = replace(
            base,
            validated_impact_finding=any_facts.validated_impact_finding,
            outcome_value_declared=any_facts.outcome_value_declared,
            documents=any_facts.documents,
            contributions=any_facts.contributions,
        )
        return judge(design, shared, limits)
    judged = [judge(design, f, limits) for f in candidates]
    return min(judged, key=lambda j: SEVERITY[j.verdict])


def _on_datasets(
    entry: dict[str, Any],
    design: Design,
    facts: dict[str, Facts],
    base: Facts,
    limits: Thresholds,
    holding: set[str],
) -> dict[str, Any]:
    """The verdict of a design for a question whose outcomes are in the datasets `holding`."""
    if not design.shapes or not holding or entry["dataset"] in holding:
        return entry
    found = _judgement(design, {k: v for k, v in facts.items() if k in holding}, base, limits)
    return {
        **entry,
        "verdict": found.verdict,
        "row": found.row,
        "reason": found.reason,
        "remedy": found.remedy,
        "conditions": [{"row": row, "text": text} for row, text in found.conditions],
    }


def advise(
    pack: Pack,
    run_dir: Path,
    data_dir: Path | None = None,
    *,
    methods: Any = None,
    thresholds: Thresholds | None = None,
) -> dict[str, Any]:
    """Build the advice of a prepared run. Pure function of the facts once they are counted."""
    run_dir = run_dir.resolve()
    limits = thresholds or Thresholds.model_validate(pack.advisor.get("thresholds", {}))
    facts, readiness = collect_facts(pack, run_dir, data_dir)
    base = intake_facts(pack)
    added = plugin_designs(pack, methods)
    designs = judged(facts, base, limits, methods, lambda design, name: minimum_detectable_effect(
        design, facts[name], pack, run_dir, limits))
    questions = by_question(pack.evaluation, designs, facts, base, limits, added)
    advice = {
        "schema_version": 1,
        "pack": {"id": pack.id, "version": pack.version},
        "note": NOTE,
        "thresholds": limits.model_dump(),
        "intake_undeclared": pack.policy.undeclared(),
        "facts": {name: _plain(asdict(item)) for name, item in facts.items()},
        "readiness": readiness,
        "designs": [designs[d.id] for d in DESIGNS]
        + [{k: v for k, v in e.items() if k != "answers"} | {"verdict_label": LABELS[e["verdict"]]}
           for e in added],
        "questions": questions,
        "unanswerable": [q["question"] for q in questions if not q["answerable"]],
    }
    return advice


def judged(facts: dict[str, Facts], base: Facts, limits: Thresholds, methods: Any = None,
           size: Callable[[str, str], dict[str, Any] | None] | None = None) -> dict[str, dict[str, Any]]:
    """Every design with its verdict. The facts were counted in the data, or declared before there are any.
    `size` gives the smallest detectable effect of a design on a dataset."""
    designs: dict[str, dict[str, Any]] = {}
    for design in DESIGNS:
        found = _judgement(design, facts, base, limits)
        entry: dict[str, Any] = {
            "design": design.id,
            "title": design.title,
            "dataset": found.dataset,
            "verdict": found.verdict,
            "verdict_label": LABELS[found.verdict],
            "row": found.row,
            "reason": found.reason,
            "remedy": found.remedy,
            "conditions": [{"row": row, "text": text} for row, text in found.conditions],
            "rank": design.rank,
            "method_registered": methods is not None and design.id in methods,
        }
        if size is not None and found.verdict != "N" and design.rank > 0 and found.dataset:
            entry["minimum_detectable_effect"] = size(design.id, found.dataset)
        designs[design.id] = entry
    return designs


def by_question(evaluation: EvaluationSpec, designs: dict[str, dict[str, Any]], facts: dict[str, Facts],
                base: Facts, limits: Thresholds, added: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """For each evaluation question, the designs that can answer it, the preferred one first."""

    def rank(entry: dict[str, Any]) -> float:
        # An interrupted series with a comparison series ranks before matching.
        controlled = entry["design"] == "impact.its" and any(c["row"] == "I5" for c in entry["conditions"])
        return 6 if controlled else entry["rank"]

    order = {name: i for i, name in enumerate(CRITERIA)}
    questions = []
    for question in sorted(evaluation.questions, key=lambda q: (order[q.criterion], q.id)):
        answering = [d for d in DESIGNS if question.type in d.answers]
        # A design answers a question only on the data that hold the outcomes of that question.
        named = [i for i in [question.primary_outcome, *question.secondary_outcomes] if i]
        holding = {evaluation.indicator(i).dataset for i in named}
        found = [_on_datasets(designs[d.id], d, facts, base, limits, holding) for d in answering]
        others = [e for e in added if question.type in e["answers"]]
        # What a plug-in brings comes after the designs that the table judges.
        feasible = sorted((e for e in found if e["verdict"] != "N"), key=rank) \
            + [e for e in others if e["verdict"] != "N"]
        found += others
        blocked = [e for e in found if e["verdict"] == "N"]
        # No design answers it: evidence is placed on the links of the theory of change.
        placed = question.type == MECHANISM and bool(evaluation.theory_of_change.links)
        questions.append(
            {
                "question": question.id,
                "criterion": question.criterion,
                "type": question.type,
                "text": question.text,
                "answerable": bool(feasible) or placed,
                "feasible": [{"design": e["design"], "verdict": e["verdict"]} for e in feasible],
                "preferred": feasible[0]["design"] if feasible else None,
                "not_feasible": [
                    {"design": e["design"], "row": e["row"], "reason": e["reason"], "remedy": e["remedy"]}
                    for e in blocked
                ],
            }
        )
    return questions


def write_advice(
    pack: Pack, run_dir: Path, data_dir: Path | None = None, *, methods: Any = None
) -> dict[str, Any]:
    advice = advise(pack, run_dir, data_dir, methods=methods)
    target = run_dir / "evaluation"
    target.mkdir(parents=True, exist_ok=True)
    (target / FILE).write_text(
        json.dumps(advice, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )
    # The evaluation matrix reads the verdicts: write it again with them.
    from polisight.evaluation.matrix import write_matrix
    from polisight.methods.registry import load_registry

    write_matrix(run_dir, pack, methods if methods is not None else load_registry())
    return advice
