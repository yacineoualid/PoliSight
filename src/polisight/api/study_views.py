"""Routes by evaluation question, and the follow-up of recommendations (sections 14.2 and 14.4)."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Response
from pydantic import BaseModel, Field

from polisight.core.french import figures, statement
from polisight.core.pack import Pack
from polisight.evaluation.answers import answers_of
from polisight.evaluation.theory import SAYS, TheoryError, decide, place, settles, theory_view, withdraw
from polisight.evaluation.theory import STATES as THEORY_STATES
from polisight.llm.client import LLMConfig
from polisight.llm.generate import released_drafts
from polisight.methods.registry import load_registry
from polisight.readings.how import own_step
from polisight.readings.rules import SCALE, mentions
from polisight.reports.strings import LANGUAGES
from polisight.store.db import Database, Run, User, holds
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
    model: Callable[[str], LLMConfig | None]        # the model server for a use, when one serves it
    new_run: Callable[..., dict[str, Any]]          # a run of a study, in the queue: its number and its job
    visible: Callable[[Run, User], dict[str, Any]]  # the results that an account may read
    refresh: Callable[[Run], None]                  # writes the reports after review again, once signed off

    @staticmethod
    def seed_of(run: Run) -> int:
        return int(json.loads((Path(run.directory) / "registry.json").read_text(encoding="utf-8"))["seed"])


def _cell(value: object) -> str:
    """A cell that a spreadsheet would read as a formula is written as text."""
    text = ", ".join(value) if isinstance(value, list) else "" if value is None else str(value)
    return f"'{text}" if text[:1] in "=+-@\t\r" and text else text


class EvidenceBody(BaseModel):
    target: str = Field(max_length=200)
    finding: str = Field(max_length=40)
    says: str
    why: dict[str, str]


class EvidenceDecision(BaseModel):
    comment: str = ""


def _advised(run_dir: Path) -> list[dict[str, Any]]:
    path = run_dir / "evaluation" / "advice.json"
    return list(json.loads(path.read_text(encoding="utf-8"))["designs"]) if path.is_file() else []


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
        answers, _ = answers_of(pack, directory)
        titles = {spec.id: dict(spec.title) for spec in load_registry().specs()}
        # A decision-maker sees accepted results; the state of a question says when others await a decision.
        only = {"validated"} if user.role == "decision_maker" else {"validated", "candidate", "not_credible"}
        for answer in answers:
            answer["findings"] = [
                {"id": f["id"], "status": f["status"], "kind": f["kind"],
                 "statement": statement(f),
                 "named": bool(f.get("questions")), "role": (f.get("plan") or {}).get("role", "none")}
                for f in answer["findings"] if f["status"] in only]
            kept = ("design", "title", "verdict", "reason", "conditions")
            answer["possible"] = [{k: figures(d[k]) for k in kept} for d in answer["possible"]]
            answer["planned"] = [{"id": m, "title": titles.get(m, {"en": m})} for m in answer["planned"]]
            for outcome in answer["outcomes"]:
                indicator = pack.evaluation.indicator(outcome["id"])
                outcome["label"] = indicator.label or {"en": indicator.variable}
                outcome["unit"] = indicator.unit
        return {"policy": policy, "theory": theory, "questions": answers}

    # ---- evidence along the theory of change ----------------------------------------

    @app.get("/api/runs/{run_pk}/theory")
    def theory(run_pk: int, user: User = Depends(everyone)) -> dict[str, Any]:
        """The state of each link, factor and step. A decision-maker reads accepted evidence only."""
        run = tools.get_run(run_pk, user, "theory")
        directory, pack = Path(run.directory), tools.pack_of(run)
        findings = reviewed_findings(directory)["findings"]
        view = theory_view(pack, directory, findings)
        inside = user.role != "decision_maker"
        by_id = {f["id"]: f for f in findings}
        sure = {d["design"]: d["verdict"] for d in _advised(directory)}
        shown = []
        for item in view.evidence:
            if item.state != "accepted" and not inside:
                continue
            finding = by_id.get(item.finding)
            step = own_step(finding, sure, by_id) if finding else None
            shown.append({**{k: v for k, v in asdict(item).items() if k != "content"},
                          "mention": {lang: mentions([item.finding], by_id, lang) for lang in LANGUAGES},
                          "certainty": SCALE[step][1] if step else {}})
        usable = [{"id": f["id"], "statement": statement(f), "kind": f["kind"],
                   "detected": f["impact"]["detected"] if f.get("impact") else None,
                   "settles": settles(f, pack)}
                  for f in findings if f["status"] == "validated"] if inside else []
        return {"theory": pack.evaluation.theory_of_change.model_dump(mode="json"), "links": view.links,
                "factors": view.factors, "steps": view.steps, "evidence": shown, "alone": view.alone,
                "findings": usable, "states": list(THEORY_STATES), "says": list(SAYS)}

    @app.post("/api/runs/{run_pk}/theory")
    def place_evidence(run_pk: int, body: EvidenceBody, user: User = Depends(tools.require("analyst"))
                       ) -> dict[str, str]:
        """An analyst says what an accepted result means for a link. It waits for a reviewer."""
        run = tools.get_run(run_pk, user, "theory")
        directory = Path(run.directory)
        try:
            name = place(directory, tools.pack_of(run), reviewed_findings(directory)["findings"],
                         target=body.target, finding=body.finding, says=body.says, why=body.why,
                         by=user.username)
        except TheoryError as exc:
            raise HTTPException(400, str(exc)) from exc
        db.audit(user.username, user.role, "evidence_placed", study_id=run.study_id, run_pk=run.id,
                 evidence=name, target=body.target, finding=body.finding, says=body.says)
        return {"id": name}

    @app.post("/api/runs/{run_pk}/theory/{name}/{action}")
    def act_on_evidence(run_pk: int, name: str, action: str, body: EvidenceDecision,
                        user: User = Depends(tools.require("analyst", "reviewer"))) -> dict[str, bool]:
        """A reviewer accepts or rejects a piece of evidence; an analyst withdraws it."""
        role = {"accept": "reviewer", "reject": "reviewer", "withdraw": "analyst"}.get(action)
        if role is None:
            raise HTTPException(404, "no such action")
        if not holds(user.role, role):
            raise HTTPException(403, "a reviewer decides on evidence, and an analyst withdraws it")
        run = tools.get_run(run_pk, user, "theory")
        directory = Path(run.directory)
        findings = reviewed_findings(directory)["findings"]
        try:
            if action == "withdraw":
                withdraw(directory, findings, name, user.username)
            else:
                decide(directory, findings, name, f"{action}ed", user.username, comment=body.comment)
        except TheoryError as exc:
            raise HTTPException(400, str(exc)) from exc
        tools.refresh(run)                  # accepted evidence is part of the reports after review
        db.audit(user.username, user.role, f"evidence_{action}", study_id=run.study_id, run_pk=run.id,
                 evidence=name)
        return {"ok": True}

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
                if not holds(user.role, "reviewer"):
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
