"""The analysis plan, edited on screen, then locked (docs/SPEC_PHASE2.md, sections 6.4 and 14.2)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from polisight.api.study_views import Tools
from polisight.core.datasets import CORPUS_SHAPES
from polisight.core.pack import Pack
from polisight.evaluation.plan import (
    Plan,
    PlanError,
    attach_lock,
    check_plan,
    draft_plan,
    lock_plan,
    pack_entries,
    run_lock,
)
from polisight.impact.common import MAX_LEVELS
from polisight.jobs.queue import enqueue
from polisight.methods.context import dataset_path
from polisight.methods.registry import applicable, load_registry
from polisight.store.db import Run, User

GROUP_ROLES = ("equity_dimension", "covariate", "stratum")


class PlanBody(BaseModel):
    entries: list[dict[str, Any]] | None = Field(default=None, max_length=60)   # none: what the pack proposes
    amends: int | None = None                        # a run of the study whose plan this one amends
    reason: str = Field(default="", max_length=2000)


def _values(run_dir: Path, pack: Pack, dataset: str) -> dict[str, int]:
    """How many different values each characteristic of a dataset has: counts, never values."""
    spec = pack.datasets[dataset]
    path = dataset_path(run_dir, dataset, spec)
    names = list(dict.fromkeys(v for role in GROUP_ROLES for v in [*spec.many(role), spec.one(role)] if v))
    if not path.is_file() or not names:
        return {}
    found = pd.read_csv(path, usecols=lambda c: c in names)
    return {str(c): int(found[c].nunique()) for c in found.columns}


def add_plans(app: FastAPI, tools: Tools) -> None:
    db, analyst = tools.db, tools.require("analyst")

    def planned(run: Run, pack: Pack, body: PlanBody) -> Plan:
        """The plan as declared, checked against the pack and the installed methods."""
        entries = pack_entries(pack) if body.entries is None else body.entries
        if not entries:
            raise PlanError("the plan holds no analysis")
        parent = None
        if body.amends is not None:
            with db.session() as session:
                other = session.get(Run, body.amends)
            lock = run_lock(Path(other.directory)) if other and other.study_id == run.study_id else None
            if lock is None:
                raise PlanError("that run holds no locked plan")
            parent = lock.lock.hash
        plan = draft_plan(pack, entries, parent=parent, reason=body.reason)
        check_plan(plan, pack, load_registry())
        for entry in plan.entries:
            # What the estimators would refuse once the plan is locked, and a run holds one plan.
            values = _values(Path(run.directory), pack, entry.dataset) if entry.subgroups else {}
            many = sorted(n for n in entry.subgroups if values.get(n, 0) > MAX_LEVELS)
            if many:
                raise PlanError(f"{entry.question}: {', '.join(many)} cannot define groups: more than "
                                f"{MAX_LEVELS} different values")
        return plan

    @app.get("/api/runs/{run_pk}/plan/options")
    def options(run_pk: int, user: User = Depends(analyst)) -> dict[str, Any]:
        """What a plan can name: questions, methods with their verdict, datasets and their variables."""
        run = tools.get_run(run_pk, user, "plan")
        pack, methods = tools.pack_of(run), load_registry()
        path = Path(run.directory) / "evaluation" / "advice.json"
        advice = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"designs": []}
        verdicts = {d["design"]: d for d in advice["designs"]}
        found = []
        for spec in methods.specs():
            usable, _, datasets = applicable(spec, pack)
            if not usable or not spec.needs_locked_plan:
                continue
            said = verdicts.get(spec.id, {})
            found.append({"id": spec.id, "family": spec.family, "title": dict(spec.title),
                          "answers": sorted(spec.answers), "datasets": datasets,
                          "verdict": said.get("verdict"), "reason": said.get("reason", {}),
                          "parameters": spec.parameters.model_json_schema()})
        with db.session() as session:
            runs = list(session.scalars(select(Run).where(Run.study_id == run.study_id, Run.id != run.id,
                                                          Run.status == "done").order_by(Run.id)))
        earlier = [{"run": r.id, "hash": lock.lock.hash, "at": lock.lock.at} for r in runs
                   if (lock := run_lock(Path(r.directory))) is not None]
        return {"methods": found, "earlier": earlier,
                "questions": [{"id": q.id, "type": q.type, "text": q.text, "primary": q.primary_outcome,
                               "secondary": q.secondary_outcomes} for q in pack.evaluation.questions],
                "indicators": [{"id": i.id, "label": i.label or {"en": i.variable}, "dataset": i.dataset}
                               for i in pack.evaluation.indicators],
                "datasets": {name: {"shape": spec.shape,
                                    "roles": {role: [names] if isinstance(names, str) else names
                                              for role, names in spec.roles.items()},
                                    "groups": [v for v, n in _values(Path(run.directory), pack, name).items()
                                               if 2 <= n <= MAX_LEVELS]}
                             for name, spec in pack.datasets.items() if spec.shape not in CORPUS_SHAPES}}

    @app.post("/api/runs/{run_pk}/plan/check")
    def check(run_pk: int, body: PlanBody, user: User = Depends(analyst)) -> dict[str, Any]:
        run = tools.get_run(run_pk, user, "plan")
        try:
            plan = planned(run, tools.pack_of(run), body)
        except PlanError as exc:
            return {"ok": False, "problem": str(exc)}
        return {"ok": True, "entries": len(plan.entries)}

    @app.post("/api/runs/{run_pk}/plan")
    def lock_and_run(run_pk: int, body: PlanBody | None = None, user: User = Depends(analyst)
                     ) -> dict[str, Any]:
        """Lock the plan and run it. A run holds one plan, and it is never edited: to change it, amend it in
        another run, with a reason."""
        run = tools.get_run(run_pk, user, "plan")
        pack, directory = tools.pack_of(run), Path(run.directory)
        if run_lock(directory) is not None:
            raise HTTPException(409, "this run already holds a locked plan")
        try:
            plan = planned(run, pack, body or PlanBody())
            attach_lock(directory, lock_plan(plan, user.username))
        except PlanError as exc:
            raise HTTPException(400, str(exc)) from exc
        job = enqueue(db, "impact", run.id, user.username, by=user.username)
        db.audit(user.username, user.role, "plan_locked", study_id=run.study_id, run_pk=run.id,
                 entries=len(plan.entries), amends=body.amends if body else None)
        return {"job": job}
