"""What the table of rules says of an evaluation that is only planned, and the data to ask for."""

from __future__ import annotations

from dataclasses import asdict
from datetime import date
from typing import Any

from polisight.advisor.advise import NOTE, by_question, judged
from polisight.advisor.table import DESIGNS, WINDOW, judge
from polisight.advisor.thresholds import Thresholds
from polisight.core.evaluation import Question
from polisight.methods.registry import Registry
from polisight.planning.declared import SHAPES, Expected, Planned, Size, Version, later
from polisight.planning.facts import version_facts
from polisight.planning.size import SERIES, WITH_FIGURE, study_size

IF = {"en": "If the data are as you describe", "fr": "Si les données sont telles que vous les décrivez"}
TIME = {
    "possible": {"en": "Still possible: the policy has not started.",
                 "fr": "Encore possible : la politique n'a pas commencé."},
    "draw": {"en": "Too late: the policy has started.", "fr": "Trop tard : la politique a commencé."},
    "baseline": {"en": "Too late to collect it: look for a file that already holds it.",
                 "fr": "Trop tard pour les recueillir : cherchez un fichier qui les contient déjà."}}
_BY_ID = {design.id: design for design in DESIGNS}


def _when(row: str, start: date | None, today: date) -> dict[str, str]:
    """Whether what would change a verdict can still be obtained."""
    kind, ahead = WINDOW.get(row, ""), later(start, today)
    if not kind or ahead is None:
        return {}
    return TIME["possible"] if ahead else TIME[kind]


def advice(plan: Planned, version: Version, today: date, methods: Registry,
           limits: Thresholds | None = None) -> dict[str, Any]:
    """The designs that this version would allow. Same table, same thresholds and same words as with data."""
    limits = limits or Thresholds()
    facts, base = version_facts(plan, version, limits)
    policy, start = plan.of(version), plan.policy.timing.start
    designs = judged(facts, base, limits, methods)
    questions = by_question(plan.evaluation, designs, facts, base, limits, [])
    for entry in designs.values():
        entry["time"] = _when(entry["row"], start, today)
        entry["conditions"] = [{**c, "time": _when(c["row"], start, today)} for c in entry["conditions"]]
    for question in questions:
        for blocked in question["not_feasible"]:
            blocked["time"] = _when(blocked["row"], start, today)
    files, sizes = {f.id: f for f in version.files}, []
    by_id = {q.id: q for q in plan.evaluation.questions}
    for question in questions:
        named = by_id[question["question"]]
        entered = {s.indicator: s for s in version.sizes}
        for name in filter(None, (named.primary_outcome, *named.secondary_outcomes)):
            if name not in entered and name != named.primary_outcome:
                continue
            # A main outcome of which nothing is said yet: the answer says what to enter.
            size = entered.get(name) or Size(indicator=name, kind="share")
            file = files.get(plan.evaluation.indicator(size.indicator).dataset)
            for found in question["feasible"]:
                if file is not None and found["design"] in (*WITH_FIGURE, *SERIES):
                    sizes.append({"question": named.id, **study_size(found["design"], size, file, policy,
                                                                     limits)})
    return {"if": IF, "note": NOTE, "thresholds": limits.model_dump(), "undeclared": policy.undeclared(),
            "designs": list(designs.values()), "questions": questions, "sizes": sizes,
            "unanswerable": [q["question"] for q in questions if not q["answerable"]],
            "facts": {name: asdict(item) for name, item in facts.items()}}


# ---- the data to ask for --------------------------------------------------------------------------------


def _without(file: Expected, record: str) -> Expected:
    return file.model_copy(update={"records": [r for r in file.records if r.name != record]})


def _verdict(design: str, plan: Planned, version: Version, files: list[Expected], name: str,
             limits: Thresholds) -> str:
    """Verdict of a design on one expected file."""
    trial = version.model_copy(update={"files": files})
    facts, base = version_facts(plan, trial, limits)
    return judge(_BY_ID[design], facts.get(name, base), limits).verdict


def _asked_by(question: Question, design: str, plan: Planned, version: Version) -> str:
    """The file that answers a question: that of its main outcome, or the first that fits the design."""
    if question.primary_outcome:
        return plan.evaluation.indicator(question.primary_outcome).dataset
    shapes = _BY_ID[design].shapes
    return next((f.id for f in version.files if SHAPES.get(f.shape, f.shape) in shapes), "")


def _roles_needed(design: str, file: Expected, methods: Registry) -> list[tuple[str, ...]]:
    """What the method declares that it needs, as lists of alternatives, and the file does not have yet."""
    if design not in methods:
        return []
    mine, shape = {r.role for r in file.records}, SHAPES.get(file.shape, file.shape)
    wanted = [r.roles for r in methods.get(design).spec.requires if r.shape == shape]
    if not wanted or any(roles <= mine for roles in wanted):
        return []
    common = frozenset.intersection(*wanted)
    missing: list[tuple[str, ...]] = [(role,) for role in sorted(common - mine)]
    others = [sorted(roles - common) for roles in wanted if roles - common]
    if others and len(others) == len(wanted) and not any(set(o) <= mine for o in others):
        missing.append(tuple(dict.fromkeys(role for other in others for role in other)))
    return missing


def data_to_ask(plan: Planned, version: Version, methods: Registry,
                limits: Thresholds | None = None) -> list[dict[str, Any]]:
    """By expected file: what to record, when, who holds it, and the questions that fail without it.

    Whether a question fails is read in the table of rules: the record is taken away, and the design judged
    again."""
    limits = limits or Thresholds()
    questions = {q.id: q for q in plan.evaluation.questions}
    chosen = [(questions[q], d) for q, d in sorted(version.chosen.items()) if q in questions and d in _BY_ID]
    out: list[dict[str, Any]] = []
    for file in version.files:
        served = [(q, d) for q, d in chosen if _asked_by(q, d, plan, version) == file.id]
        rows = []
        for record in file.records:
            others = [f if f.id != file.id else _without(file, record.name) for f in version.files]
            here = {i.id for i in plan.evaluation.indicators
                    if i.dataset == file.id and i.variable == record.name}
            outcome_of = {q.id for q in questions.values()
                          if here & {q.primary_outcome or "", *q.secondary_outcomes}}
            fails = [q.id for q, d in served if q.primary_outcome in here or (
                not _roles_needed(d, file, methods)
                and _roles_needed(d, _without(file, record.name), methods)) or (
                _verdict(d, plan, version, list(version.files), file.id, limits) != "N"
                and _verdict(d, plan, version, others, file.id, limits) == "N")]
            rows.append({"name": record.name, "label": record.label, "role": record.role,
                         "when": record.when, "fails": fails, "serves": sorted(outcome_of - set(fails))})
        missing: dict[tuple[str, ...], list[str]] = {}
        for question, design in served:
            for roles in _roles_needed(design, file, methods):
                missing.setdefault(roles, []).append(question.id)
        out.append({"file": file.id, "shape": file.shape, "description": file.description,
                    "holder": file.holder, "available": file.available, "both_sides": bool(file.outside),
                    "records": rows,
                    "missing": [{"roles": list(roles), "questions": sorted(set(asked))}
                                for roles, asked in missing.items()]})
    return out


def analyses(plan: Planned, version: Version, methods: Registry) -> list[dict[str, Any]]:
    """The analyses planned, in the form of the entries of an analysis plan (`evaluation/plan.py`). A design
    that needs no locked plan, such as the description of those reached, is not one of them."""
    out = []
    for question in plan.evaluation.questions:
        design = version.chosen.get(question.id)
        if design and design in methods and methods.get(design).spec.needs_locked_plan:
            out.append({"question": question.id, "method": design,
                        "dataset": _asked_by(question, design, plan, version),
                        "primary_outcome": question.primary_outcome,
                        "secondary_outcomes": list(question.secondary_outcomes),
                        "subgroups": [s.by for s in question.subgroups], "alpha": 0.05,
                        "multiplicity": "holm"})
    return out


def check_chosen(plan: Planned, version: Version, found: dict[str, Any]) -> list[str]:
    """Questions whose design is not one that the table allows. Nobody chooses against the table."""
    allowed = {q["question"]: {d["design"] for d in q["feasible"]} for q in found["questions"]}
    return [q for q, design in sorted(version.chosen.items()) if design not in allowed.get(q, set())]
