"""The advice of a study: every design with its verdict, by evaluation question.

Output: `<run>/evaluation/advice.json`. It lists what is feasible, on which
conditions, what is not and which data would change that, and the questions that
cannot be answered with the data declared.
"""

from __future__ import annotations

import json
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from polisight.advisor.facts import Facts, comparison_pool_facts, dataset_facts, intake_facts
from polisight.advisor.mde import minimum_detectable_effect
from polisight.advisor.table import DESIGNS, SEVERITY, Design, Judgement, judge
from polisight.advisor.thresholds import Thresholds
from polisight.core.evaluation import CRITERIA
from polisight.core.pack import Pack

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
    path = run_dir / "findings.json"
    if not path.exists():
        return False
    findings = json.loads(path.read_text(encoding="utf-8"))["findings"]
    return any(f.get("family") == "impact" and f["status"] == "validated" for f in findings)


def needs_readiness(pack: Pack, run_dir: Path) -> bool:
    """Whether the study declares a comparison pool whose readiness has to be assessed."""
    return bool(
        pack.registry_dataset()
        and (run_dir / "store" / "study_table.csv").exists()
        and (pack.counterfactual.comparison is not None or pack.counterfactual.outcomes)
    )


def collect_facts(
    pack: Pack, run_dir: Path, readiness_design: dict[str, Any] | None = None
) -> tuple[dict[str, Facts], list[dict[str, Any]]]:
    """Facts by dataset, and the readiness conditions of a declared comparison pool.

    `readiness_design` is the readiness assessment of the comparison pool, computed by the
    caller: the module that reads the pool stays apart from this one. Without it, nothing
    is assumed about a pool.
    """
    facts = {name: dataset_facts(pack, run_dir, name) for name in pack.datasets}
    readiness: list[dict[str, Any]] = []
    registry = pack.registry_dataset()
    if registry and readiness_design is not None:
        design = readiness_design
        readiness = [
            {"id": c["id"], "status": c["status"], "detail": c["detail"]} for c in design["conditions"]
        ]
        facts[registry] = comparison_pool_facts(facts[registry], design, len(pack.counterfactual.covariates))
    validated = _validated_impact(run_dir)
    eligibility = pack.policy.applies_to.eligibility if pack.policy.applies_to else {}
    documents = sum(f.documents for f in facts.values())
    contributions = sum(f.contributions for f in facts.values())
    for name, item in facts.items():
        facts[name] = replace(
            item,
            validated_impact_finding=validated,
            documents=documents,
            contributions=contributions,
            rule_variables_recorded=bool(eligibility.get("rule")),
            covers_non_beneficiaries=item.comparison_units,
        )
    return facts, readiness


def _judgement(design: Design, facts: dict[str, Facts], base: Facts, limits: Thresholds) -> Judgement:
    candidates = [f for f in facts.values() if f.shape in design.shapes] if design.shapes else []
    if not candidates:
        any_facts = next(iter(facts.values()), base)
        shared = replace(
            base,
            validated_impact_finding=any_facts.validated_impact_finding,
            documents=any_facts.documents,
            contributions=any_facts.contributions,
        )
        return judge(design, shared, limits)
    judged = [judge(design, f, limits) for f in candidates]
    return min(judged, key=lambda j: SEVERITY[j.verdict])


def advise(
    pack: Pack,
    run_dir: Path,
    readiness_design: dict[str, Any] | None = None,
    *,
    methods: Any = None,
    thresholds: Thresholds | None = None,
) -> dict[str, Any]:
    """Build the advice of a prepared run. Pure function of the facts once they are counted."""
    run_dir = run_dir.resolve()
    limits = thresholds or Thresholds.model_validate(pack.advisor.get("thresholds", {}))
    facts, readiness = collect_facts(pack, run_dir, readiness_design)
    base = intake_facts(pack)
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
        if found.verdict != "N" and design.rank > 0 and found.dataset:
            entry["minimum_detectable_effect"] = minimum_detectable_effect(
                design.id, facts[found.dataset], pack, run_dir, limits
            )
        designs[design.id] = entry

    def rank(entry: dict[str, Any]) -> float:
        # An interrupted series with a comparison series ranks before matching.
        controlled = entry["design"] == "impact.its" and any(c["row"] == "I5" for c in entry["conditions"])
        return 6 if controlled else entry["rank"]

    order = {name: i for i, name in enumerate(CRITERIA)}
    questions = []
    for question in sorted(pack.evaluation.questions, key=lambda q: (order[q.criterion], q.id)):
        answering = [d for d in DESIGNS if question.type in d.answers]
        feasible = sorted((designs[d.id] for d in answering if designs[d.id]["verdict"] != "N"), key=rank)
        blocked = [designs[d.id] for d in answering if designs[d.id]["verdict"] == "N"]
        questions.append(
            {
                "question": question.id,
                "criterion": question.criterion,
                "type": question.type,
                "text": question.text,
                "answerable": bool(feasible),
                "feasible": [{"design": e["design"], "verdict": e["verdict"]} for e in feasible],
                "preferred": feasible[0]["design"] if feasible else None,
                "not_feasible": [
                    {"design": e["design"], "row": e["row"], "reason": e["reason"], "remedy": e["remedy"]}
                    for e in blocked
                ],
            }
        )
    advice = {
        "schema_version": 1,
        "pack": {"id": pack.id, "version": pack.version},
        "note": NOTE,
        "thresholds": limits.model_dump(),
        "intake_undeclared": pack.policy.undeclared(),
        "facts": {name: _plain(asdict(item)) for name, item in facts.items()},
        "readiness": readiness,
        "designs": [designs[d.id] for d in DESIGNS],
        "questions": questions,
        "unanswerable": [q["question"] for q in questions if not q["answerable"]],
    }
    return advice


def write_advice(
    pack: Pack, run_dir: Path, readiness_design: dict[str, Any] | None = None, *, methods: Any = None
) -> dict[str, Any]:
    advice = advise(pack, run_dir, readiness_design, methods=methods)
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
