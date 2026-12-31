"""Analysis plan: declared before outcomes are analysed, locked with a hash and a time.

docs/SPEC_PHASE2.md, section 6.4. A locked plan is never edited. An amendment is a
new plan that names the hash of its parent and gives a reason. Work outside the
plan is allowed and is recorded as a deviation.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, model_validator

from polisight.core.pack import Pack

LOCK_FILE = "plan.lock.json"
DIRECTORY = "evaluation"
DEVIATIONS_FILE = "deviations.json"


class PlanError(ValueError):
    pass


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PlanEntry(_Model):
    question: str
    method: str
    dataset: str
    primary_outcome: str | None = None
    secondary_outcomes: list[str] = []
    subgroups: list[str] = []
    parameters: dict[str, Any] = {}
    alpha: float = 0.05
    multiplicity: Literal["holm", "bh", "none"] = "holm"

    @model_validator(mode="after")
    def _level(self) -> PlanEntry:
        if not 0 < self.alpha < 1:
            raise ValueError("alpha is a probability")
        if self.primary_outcome in self.secondary_outcomes:
            raise ValueError("the primary outcome is also listed as secondary")
        return self


class Plan(_Model):
    schema_version: int = 1
    pack: dict[str, str]  # id, version, hash: the plan is written for one pack content
    parent: str | None = None  # hash of the locked plan this one amends
    reason: str = ""  # why it amends its parent
    entries: list[PlanEntry]

    @model_validator(mode="after")
    def _consistent(self) -> Plan:
        keys = [(e.question, e.method) for e in self.entries]
        if len(keys) != len(set(keys)):
            raise ValueError("a question is planned once per method")
        if self.parent and not self.reason.strip():
            raise ValueError("an amendment states its reason")
        if set(self.pack) != {"id", "version", "hash"}:
            raise ValueError("`pack` holds id, version and hash")
        primaries: dict[str, set[str]] = {}
        for entry in self.entries:
            if entry.primary_outcome:
                primaries.setdefault(entry.question, set()).add(entry.primary_outcome)
        several = sorted(q for q, found in primaries.items() if len(found) > 1)
        if several:
            raise ValueError(f"one primary outcome per question; several declared for {several}")
        return self

    def entry(self, question: str | None, method: str) -> PlanEntry | None:
        for entry in self.entries:
            if entry.method == method and question in (None, entry.question):
                return entry
        return None


class Lock(_Model):
    hash: str
    at: str
    by: str


class LockedPlan(_Model):
    plan: Plan
    lock: Lock


def canonical(plan: Plan) -> str:
    return json.dumps(plan.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def plan_hash(plan: Plan) -> str:
    return hashlib.sha256(canonical(plan).encode("utf-8")).hexdigest()


def draft_plan(
    pack: Pack, entries: list[dict[str, Any]], *, parent: str | None = None, reason: str = ""
) -> Plan:
    try:
        return Plan(
            pack={"id": pack.id, "version": pack.version, "hash": pack.content_hash},
            parent=parent,
            reason=reason,
            entries=[PlanEntry(**e) for e in entries],
        )
    except (ValueError, TypeError) as exc:
        raise PlanError(f"invalid plan: {exc}") from exc


def pack_entries(pack: Pack) -> list[dict[str, Any]]:
    """Analyses that the pack proposes (`designs`), in the form of plan entries."""
    return [dict(entry) for entry in pack.designs]


def load_plan(path: Path, pack: Pack) -> Plan:
    """Read a plan written by the analyst (YAML: `entries`, and `parent` with `reason` to amend)."""
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError) as exc:
        raise PlanError("the plan file cannot be read") from exc
    if not isinstance(raw, dict) or not isinstance(raw.get("entries"), list):
        raise PlanError("a plan file holds a list of `entries`")
    unknown = sorted(set(raw) - {"entries", "parent", "reason"})
    if unknown:
        raise PlanError(f"unknown keys in the plan file: {unknown}")
    return draft_plan(pack, raw["entries"], parent=raw.get("parent"), reason=raw.get("reason", ""))


def check_plan(plan: Plan, pack: Pack, methods: Any) -> None:
    """A plan names questions, methods, datasets and outcomes that exist and fit together.

    `methods` is a method registry (`polisight.methods.registry.Registry`).
    """
    from polisight.methods.registry import applicable

    if plan.pack["hash"] != pack.content_hash:
        raise PlanError("the plan was written for another content of the pack")
    questions = {q.id: q for q in pack.evaluation.questions}
    indicators = {i.id for i in pack.evaluation.indicators}
    for entry in plan.entries:
        where = f"{entry.question} / {entry.method}"
        question = questions.get(entry.question)
        if question is None:
            raise PlanError(f"{where}: the pack declares no such question")
        if entry.method not in methods:
            raise PlanError(f"{where}: no such method is registered")
        spec = methods.get(entry.method).spec
        if question.type not in spec.answers:
            raise PlanError(f"{where}: the method does not answer questions of type `{question.type}`")
        if entry.dataset not in pack.datasets:
            raise PlanError(f"{where}: dataset `{entry.dataset}` is not declared")
        usable, reason, datasets = applicable(spec, pack)
        if not usable:
            raise PlanError(f"{where}: {reason}")
        if entry.dataset not in datasets:
            raise PlanError(
                f"{where}: dataset `{entry.dataset}` does not have the shape and roles the method needs"
            )
        named = [entry.primary_outcome, *entry.secondary_outcomes]
        stray = sorted({i for i in named if i} - indicators)
        if stray:
            raise PlanError(f"{where}: undeclared indicators {stray}")
        if question.primary_outcome and entry.primary_outcome not in (None, question.primary_outcome):
            raise PlanError(f"{where}: the primary outcome of the question is {question.primary_outcome}")
        try:
            spec.parameters.model_validate(entry.parameters)
        except ValueError as exc:
            raise PlanError(f"{where}: invalid parameters: {exc}") from exc


def lock_plan(plan: Plan, by: str, *, at: datetime | None = None) -> LockedPlan:
    if not by.strip():
        raise PlanError("a lock names its author")
    moment = (at or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds")
    return LockedPlan(plan=plan, lock=Lock(hash=plan_hash(plan), at=moment, by=by.strip()))


def write_lock(locked: LockedPlan, path: Path) -> None:
    if path.exists():
        raise PlanError("a locked plan is never overwritten; write an amendment to a new file")
    path.write_text(
        json.dumps(locked.model_dump(mode="json"), indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def read_lock(path: Path) -> LockedPlan:
    """Read a locked plan and verify that it was not edited after the lock."""
    try:
        locked = LockedPlan.model_validate(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        raise PlanError("the locked plan cannot be read") from exc
    if plan_hash(locked.plan) != locked.lock.hash:
        raise PlanError("the plan was edited after it was locked: its hash no longer matches")
    return locked


def diff_plans(old: Plan, new: Plan) -> list[str]:
    """What changed between two plans, one line per entry."""
    return [f"{what:8s} {key[0]} / {key[1]}{': ' + ', '.join(fields) if fields else ''}"
            for what, key, fields in diff_entries(old.entries, new.entries)]


def diff_entries(old: list[PlanEntry], new: list[PlanEntry]) -> list[tuple[str, tuple[str, str], list[str]]]:
    """Entries added, removed or changed, with the fields that differ."""
    found: list[tuple[str, tuple[str, str], list[str]]] = []
    before = {(e.question, e.method): e for e in old}
    after = {(e.question, e.method): e for e in new}
    for key in sorted(set(before) | set(after)):
        if key not in after:
            found.append(("removed", key, []))
        elif key not in before:
            found.append(("added", key, []))
        else:
            a, b = before[key].model_dump(), after[key].model_dump()
            changed = sorted(name for name in a if a[name] != b[name])
            if changed:
                found.append(("changed", key, changed))
    return found


def attach_lock(run_dir: Path, locked: LockedPlan) -> None:
    """Copy the locked plan into a run. A run accepts one plan; another plan needs another run."""
    target = run_dir / DIRECTORY / LOCK_FILE
    if target.exists():
        if read_lock(target).lock.hash != locked.lock.hash:
            raise PlanError("this run already holds another locked plan; an amended plan needs a new run")
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    write_lock(locked, target)


def run_lock(run_dir: Path) -> LockedPlan | None:
    target = run_dir / DIRECTORY / LOCK_FILE
    return read_lock(target) if target.exists() else None


def deviations(run_dir: Path) -> list[dict[str, Any]]:
    path = run_dir / DIRECTORY / DEVIATIONS_FILE
    if not path.exists():
        return []
    return list(json.loads(path.read_text(encoding="utf-8")))


def record_deviation(run_dir: Path, *, what: str, why: str, by: str, at: datetime | None = None) -> str:
    """Record work done outside the locked plan. Returns its identifier (DV-nnn)."""
    if not why.strip():
        raise PlanError("a deviation from the plan states its reason")
    items = deviations(run_dir)
    for item in items:
        if item["what"] == what and item["why"] == why.strip():
            return str(item["id"])
    identifier = f"DV-{len(items) + 1:03d}"
    moment = (at or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds")
    items.append({"id": identifier, "what": what, "why": why.strip(), "by": by, "at": moment})
    path = run_dir / DIRECTORY / DEVIATIONS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return identifier
