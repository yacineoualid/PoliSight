"""Runs registered methods on a prepared run and keeps the record of what was run.

`results/methods.json` lists every method asked for, with its version, the
distribution that provides it and what happened: run, or not applicable with the
reason. Findings of phase 2 methods are merged into `findings.json`; the exploratory
analysis writes that file itself, exactly as in phase 1.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from polisight.advisor.plugins import KNOWN, assignment_problem
from polisight.core.pack import Pack
from polisight.evaluation.matrix import write_matrix
from polisight.evaluation.plan import (
    LockedPlan,
    PlanEntry,
    PlanError,
    attach_lock,
    pack_entries,
    record_deviation,
    run_lock,
)
from polisight.methods.context import MethodContext, MethodError, NotReadyError
from polisight.methods.registry import Registry, applicable, load_registry
from polisight.methods.spec import MethodResult
from polisight.validation.review import reopen

RECORD = "methods.json"


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8"
    )


def _findings_doc(run_dir: Path, registry: dict[str, Any], pack: Pack) -> dict[str, Any]:
    path = run_dir / "findings.json"
    if path.exists():
        return dict(_read(path))
    return {
        "schema_version": 1,
        "run_id": registry["run_id"],
        "study_id": pack.id,
        "findings": [],
        "limits": [],
    }


def _number(finding: dict[str, Any]) -> int:
    try:
        return int(str(finding["id"]).split("-")[-1])
    except ValueError:
        return 0


def start_findings(run_dir: Path, pack: Pack) -> None:
    """An empty list of findings, for a study whose first method has not run yet."""
    if not (run_dir / "findings.json").exists():
        _write(run_dir / "findings.json", _findings_doc(run_dir, _read(run_dir / "registry.json"), pack))


def run_methods(
    run_dir: Path,
    pack: Pack,
    method_ids: list[str],
    *,
    lock: LockedPlan | None = None,
    deviation_reason: str | None = None,
    by: str = "command line",
    registry: Registry | None = None,
    data_dir: Path | None = None,
    may_wait: bool = False,
) -> list[dict[str, Any]]:
    """Run the methods in order. Returns one record per method (also written to the run). With
    `may_wait`, a method that needs an accepted effect is recorded as waiting instead of failing."""
    run_dir = run_dir.resolve()
    if not (run_dir / "registry.json").exists():
        raise MethodError("not a prepared run directory")
    run_registry = _read(run_dir / "registry.json")
    if run_registry["pack"]["hash"] != pack.content_hash:
        raise MethodError("the run was prepared with another content of the pack")
    methods = registry if registry is not None else load_registry()
    for method_id in method_ids:
        methods.get(method_id)  # an unknown method stops everything before any work
    if lock is not None:
        if lock.plan.pack["hash"] != pack.content_hash:
            raise PlanError("the plan was locked for another content of the pack")
        attach_lock(run_dir, lock)
    lock = run_lock(run_dir)

    path = run_dir / "results" / RECORD
    records: dict[str, dict[str, Any]] = {r["id"]: r for r in _read(path)} if path.exists() else {}
    for method_id in method_ids:
        method = methods.get(method_id)
        spec = method.spec
        record: dict[str, Any] = {
            "id": spec.id,
            "version": spec.version,
            "family": spec.family,
            "provider": methods.provider(spec.id),
        }
        usable, reason, datasets = applicable(spec, pack)
        if not usable:
            records[spec.id] = {**record, "status": "not_applicable", "reason": reason}
            continue
        if spec.id not in KNOWN and (problem := assignment_problem(spec, pack)) is not None:
            # The designs of the decision table check themselves against it; a plug-in is held to what it
            # declares.
            raise MethodError(f"{spec.id} is not feasible (row P2): {problem['en']}")
        planned = lock is not None and lock.plan.entry(None, spec.id) is not None
        deviation = None
        if spec.needs_locked_plan:
            if lock is None:
                raise PlanError(f"method {spec.id} runs only under a locked analysis plan")
            if not planned:
                if not deviation_reason:
                    raise PlanError(
                        f"method {spec.id} is not in the locked plan: state the reason "
                        f"for this deviation, or amend the plan"
                    )
                deviation = record_deviation(
                    run_dir, what=f"method {spec.id} run outside the plan", why=deviation_reason, by=by
                )
        doc = _findings_doc(run_dir, run_registry, pack)
        others = [f for f in doc["findings"] if (f.get("method") or {}).get("id") != spec.id]
        ctx = MethodContext(
            pack=pack,
            run_dir=run_dir,
            spec=spec,
            registry=run_registry,
            lock=lock,
            deviation=deviation,
            planned=planned,
            first_finding_number=1 + max((_number(f) for f in others), default=0),
            data_dir=data_dir.resolve() if data_dir is not None else None,
        )
        if spec.id == "structure.exploratory":
            result = method.run(ctx, pack.analysis)
        else:
            # One pass per planned question. Outside the plan, the pack's own proposal is used.
            entries: list[PlanEntry | None] = [
                e for e in (lock.plan.entries if lock is not None else []) if e.method == spec.id
            ]
            if not entries:
                entries = [PlanEntry(**e) for e in pack_entries(pack) if e.get("method") == spec.id]
            produced: dict[str, Any] = {}
            limits: dict[str, Any] = {}
            waiting = ""
            for entry in entries or [None]:
                ctx.entry = entry
                try:
                    given = spec.parameters.model_validate(entry.parameters if entry else {})
                    partial = method.run(ctx, given)
                except NotReadyError as exc:
                    if not may_wait:
                        raise
                    waiting = str(exc)
                    continue
                produced.update({f.id: f for f in partial.findings})
                limits.update({item["id"]: item for item in partial.limits})
            if waiting and not produced:
                records[spec.id] = {**record, "status": "waiting", "reason": waiting}
                continue
            result = MethodResult(findings=list(produced.values()), limits=list(limits.values()))
            datasets = list(dict.fromkeys(e.dataset for e in entries if e is not None)) or datasets
        if result.wrote_findings:
            # The method rewrote findings.json: put back the findings of the other methods.
            kept = [f for f in others if f.get("method")]
            if kept:
                doc = _findings_doc(run_dir, run_registry, pack)
                doc["findings"] = doc["findings"] + kept
                _write(run_dir / "findings.json", doc)
        else:
            stray = sorted({f.kind for f in result.findings} - set(spec.finding_kinds))
            if stray:
                raise MethodError(f"method {spec.id} returned findings of undeclared kinds: {stray}")
            doc["findings"] = others + [f.model_dump() for f in result.findings]
            known = {limit["id"] for limit in doc["limits"]}
            doc["limits"] = doc["limits"] + [item for item in result.limits if item["id"] not in known]
            if any(f["schema_version"] == 2 for f in doc["findings"]):
                doc["schema_version"] = 2
            _write(run_dir / "findings.json", doc)
        if ctx.journal.entries:
            ctx.journal.write(ctx.directory, name="journal", audit=False)
        records[spec.id] = {
            **record,
            "status": "run",
            "datasets": datasets,
            "plan": ctx.plan_ref().status if spec.needs_locked_plan else "not required",
            "findings": len(result.findings)
            if not result.wrote_findings
            else sum(result.summary.get("findings", {}).values()),
        }
    ordered = [records[name] for name in sorted(records)]
    _write(path, ordered)
    write_matrix(run_dir, pack, methods)
    reopen(run_dir)
    return [records[name] for name in method_ids]
