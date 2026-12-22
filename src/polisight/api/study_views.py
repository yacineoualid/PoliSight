"""Routes by evaluation question, and the follow-up of recommendations (sections 14.2 and 14.4)."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Response
from pydantic import BaseModel, Field

from polisight.core.pack import Pack
from polisight.evaluation.answers import by_question
from polisight.evaluation.matrix import build_matrix
from polisight.llm.client import LLMConfig
from polisight.llm.generate import released_drafts
from polisight.methods.registry import load_registry
from polisight.reports.strings import LANGUAGES
from polisight.store.db import Database, Run, User
from polisight.store.recommendations import STATUSES, FollowUpError, change, listed, open_recommendation
from polisight.validation.recommendation import RecommendationError, check_written
from polisight.validation.review import reviewed_findings

FIELDS = ("id", "study", "run", "title", "text", "rests_on", "status", "owner", "due", "overdue",
          "created_by", "created_at", "changed_at", "changed_by", "note")


class RecommendationBody(BaseModel):
    draft: str = Field(default="", max_length=80)            # an accepted draft, or a text of one's own
    title: str = Field(default="", max_length=300)
    text: str = Field(default="", max_length=4000)
    rests_on: list[str] = Field(default=[], max_length=50)
    language: str = "en"


class ChangeBody(BaseModel):
    status: str | None = None
    owner: str | None = Field(default=None, max_length=200)
    due: str | None = Field(default=None, max_length=10)
    note: str = Field(default="", max_length=2000)


@dataclass(frozen=True)
class Tools:
    """What the application lends to its groups of routes."""

    db: Database
    require: Callable[..., Callable[..., User]]
    get_run: Callable[[int, User, str], Run]
    pack_of: Callable[[Run], Pack]
    signed_off: Callable[[Run], bool]
    study_roles: tuple[str, ...]
    home: Path
    uploads: bool                                   # whether files can be sent from the browser
    model: Callable[[], LLMConfig | None]           # the model server, when one is configured

    @staticmethod
    def seed_of(run: Run) -> int:
        return int(json.loads((Path(run.directory) / "registry.json").read_text(encoding="utf-8"))["seed"])


def _cell(value: object) -> str:
    """A cell that a spreadsheet would read as a formula is written as text."""
    text = ", ".join(value) if isinstance(value, list) else "" if value is None else str(value)
    return f"'{text}" if text[:1] in "=+-@\t\r" and text else text


def add_study_views(app: FastAPI, tools: Tools) -> None:
    db, everyone = tools.db, tools.require(*tools.study_roles)

    @app.get("/api/runs/{run_pk}/questions")
    def questions(run_pk: int, user: User = Depends(everyone)) -> dict[str, Any]:
        """The policy as declared, and what the study says on each evaluation question."""
        run = tools.get_run(run_pk, user, "questions")
        directory, pack = Path(run.directory), tools.pack_of(run)
        policy = pack.policy.model_dump(mode="json", include={
            "title", "summary", "kind", "applies_to", "timing", "assignment", "objectives",
            "intended_outcomes", "concurrent_events", "jurisdiction"})
        theory = pack.evaluation.theory_of_change.model_dump(mode="json")
        if not pack.evaluation.questions:
            return {"policy": policy, "theory": theory, "questions": []}
        path = directory / "evaluation" / "advice.json"
        advice = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
        methods = load_registry()
        doc = reviewed_findings(directory)
        answers = by_question(pack, build_matrix(pack, methods, directory), doc["findings"], advice)
        titles = {spec.id: dict(spec.title) for spec in methods.specs()}
        # A decision-maker sees accepted results; the state of a question says when others await a decision.
        only = {"validated"} if user.role == "decision_maker" else {"validated", "candidate", "not_credible"}
        for answer in answers:
            answer["findings"] = [
                {"id": f["id"], "status": f["status"], "kind": f["kind"], "statement": f["statement"]["text"],
                 "named": bool(f.get("questions")), "role": (f.get("plan") or {}).get("role", "none")}
                for f in answer["findings"] if f["status"] in only]
            answer["possible"] = [{k: d[k] for k in ("design", "title", "verdict", "reason", "conditions")}
                                  for d in answer["possible"]]
            answer["planned"] = [{"id": m, "title": titles.get(m, {"en": m})} for m in answer["planned"]]
            for outcome in answer["outcomes"]:
                indicator = pack.evaluation.indicator(outcome["id"])
                outcome["label"] = indicator.label or {"en": indicator.variable}
                outcome["unit"] = indicator.unit
        return {"policy": policy, "theory": theory, "questions": answers}

    # ---- recommendations ----------------------------------------------------------

    def visible(user: User) -> list[dict[str, Any]]:
        """Recommendations of the runs that this role can open, with whether their basis still stands."""
        out = []
        accepted: dict[int, set[str] | None] = {}
        for item in listed(db):
            if item["run"] not in accepted:
                with db.session() as session:
                    run = session.get(Run, item["run"])
                hidden = run is None or run.status != "done" or (
                    user.role == "decision_maker" and not tools.signed_off(run))
                accepted[item["run"]] = None if hidden or run is None else {
                    f["id"] for f in reviewed_findings(Path(run.directory))["findings"]
                    if f["status"] == "validated"}
            basis = accepted[item["run"]]
            if basis is not None:
                out.append({**item, "lost": sorted(set(item["rests_on"]) - basis)})
        return out

    @app.get("/api/recommendations")
    def recommendations(user: User = Depends(everyone)) -> dict[str, Any]:
        found = visible(user)
        db.audit(user.username, user.role, "view", resource="recommendations")
        return {"statuses": list(STATUSES), "recommendations": found}

    @app.get("/api/recommendations.csv")
    def export(user: User = Depends(everyone)) -> Response:
        out = io.StringIO()
        sheet = csv.writer(out, lineterminator="\n")
        sheet.writerow(FIELDS)
        rows = visible(user)
        for item in rows:
            last = item["history"][-1]
            line = {**item, "study": item["study_id"], "changed_at": last["at"], "changed_by": last["by"],
                    "note": last["note"]}
            sheet.writerow([_cell(line[name]) for name in FIELDS])
        db.audit(user.username, user.role, "export", file="recommendations.csv", rows=len(rows))
        return Response("\ufeff" + out.getvalue(), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="recommendations.csv"'})

    @app.post("/api/runs/{run_pk}/recommendations")
    def follow(run_pk: int, body: RecommendationBody,
               user: User = Depends(tools.require("analyst", "reviewer"))) -> dict[str, Any]:
        """Follow up a draft that a reviewer accepted, or a recommendation that a reviewer writes."""
        run = tools.get_run(run_pk, user, "recommendations")
        directory = Path(run.directory)
        try:
            if body.draft:
                draft = next((d for d in released_drafts(directory)
                              if d["id"] == body.draft and d["kind"] == "recommendations"), None)
                if draft is None:
                    raise FollowUpError("no accepted recommendation has this identifier")
                content = {"title": draft["title"], "text": " ".join(c["text"] for c in draft["claims"]),
                           "language": draft["language"], "rests_on": draft["recommendation"]["rests_on"]}
            else:
                if user.role != "reviewer":
                    raise HTTPException(403, "a reviewer writes the recommendations that no model drafted")
                if body.language not in LANGUAGES:
                    raise FollowUpError("unknown language")
                content = {"title": body.title, "text": body.text, "language": body.language,
                           "rests_on": body.rests_on}
                check_written(reviewed_findings(directory), tools.pack_of(run), **content)
            number = open_recommendation(db, study_id=run.study_id, run_pk=run.id, by=user.username,
                                         role=user.role, draft_id=body.draft, **content)
        except (FollowUpError, RecommendationError) as exc:
            raise HTTPException(400, str(exc)) from exc
        db.audit(user.username, user.role, "recommendation_opened", study_id=run.study_id, run_pk=run.id,
                 recommendation=number, written_by_a_person=not body.draft)
        return {"id": number}

    @app.post("/api/recommendations/{number}/history")
    def record(number: int, body: ChangeBody, user: User = Depends(everyone)) -> dict[str, Any]:
        """One more line in the history. Nothing is overwritten, and nobody is notified."""
        item = next((r for r in visible(user) if r["id"] == number), None)
        if item is None:
            raise HTTPException(404, "no such recommendation")
        try:
            new = change(db, number, by=user.username, role=user.role, status=body.status, owner=body.owner,
                         due=body.due, note=body.note)
        except FollowUpError as exc:
            raise HTTPException(400, str(exc)) from exc
        db.audit(user.username, user.role, "recommendation_changed", study_id=item["study_id"],
                 run_pk=item["run"], recommendation=number, status=new["status"])
        return new
