"""Routes of the texts by evaluation question (docs/SPEC_PHASE3.md, section 6).

PoliSight writes a text for each question; a local model may word three of its sections, and a reviewer
decides on what it wrote. A decision-maker reads PoliSight's sentences and the texts that a reviewer accepted.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from polisight.api.study_views import Tools
from polisight.core.pack import Pack
from polisight.evaluation.answers import answers_of
from polisight.jobs.queue import enqueue
from polisight.llm.readings import check_edited
from polisight.readings.assemble import readings
from polisight.readings.rules import choose
from polisight.readings.store import MAX_COMMENT, ReadingError, basis, decide, note_point
from polisight.readings.template import points_of, template_of
from polisight.reports.strings import LANGUAGES
from polisight.store.db import Run, User


class DraftBody(BaseModel):
    language: str = "en"
    questions: list[str] | None = Field(default=None, max_length=100)
    may_wait: bool = False                   # also from descriptive results that no reviewer accepted yet


class ClaimBody(BaseModel):
    text: str = Field(min_length=1, max_length=600)
    cites: list[str] = Field(min_length=1, max_length=20)
    point: str = Field(default="", max_length=60)


class DecisionBody(BaseModel):
    state: str
    language: str = "en"
    claims: list[ClaimBody] | None = Field(default=None, max_length=8)      # of an edited text


class PointBody(BaseModel):
    done: bool = False
    comment: str = Field(default="", max_length=MAX_COMMENT)
    in_report: bool = False


def _min_cell(run_dir: Path) -> int:
    found = json.loads((run_dir / "exports" / "manifest.json").read_text(encoding="utf-8"))
    return int(found["min_cell"])


def add_readings(app: FastAPI, tools: Tools) -> None:
    db, everyone = tools.db, tools.require(*tools.study_roles)
    evaluators = tools.require("analyst", "reviewer")

    def language(name: str) -> str:
        if name not in LANGUAGES:
            raise HTTPException(400, "unknown language")
        return name

    def question_of(run: Run, name: str) -> tuple[Pack, dict[str, Any]]:
        pack = tools.pack_of(run)
        found = next((a for a in answers_of(pack, Path(run.directory))[0] if a["question"] == name), None)
        if found is None:
            raise HTTPException(404, "no such question")
        return pack, found

    @app.get("/api/runs/{run_pk}/readings")
    def texts(run_pk: int, lang: str = "en", user: User = Depends(everyone)) -> dict[str, Any]:
        run, lang = tools.get_run(run_pk, user, "readings"), language(lang)
        pack, directory = tools.pack_of(run), Path(run.directory)
        if not pack.evaluation.questions:
            return {"model": False, "readings": {}}
        answers, doc = answers_of(pack, directory)
        return {"model": tools.model("texts") is not None and not pack.received, "readings": readings(
            answers, doc["findings"], doc.get("limits", []), pack, directory, lang,
            inside=user.role != "decision_maker")}

    @app.post("/api/runs/{run_pk}/readings/generate")
    def generate(run_pk: int, body: DraftBody, user: User = Depends(evaluators)) -> dict[str, Any]:
        run = tools.get_run(run_pk, user, "readings")
        if tools.model("texts") is None:
            raise HTTPException(409, "no model server is configured")
        language(body.language)
        known = {q.id for q in tools.pack_of(run).evaluation.questions}
        if set(body.questions or []) - known:
            raise HTTPException(400, "unknown question")
        job = enqueue(db, "readings", run.id, user.username, language=body.language,
                      questions=body.questions, may_wait=body.may_wait)
        db.audit(user.username, user.role, "readings_requested", study_id=run.study_id, run_pk=run.id,
                 questions=body.questions, language=body.language, may_wait=body.may_wait)
        return {"job": job}

    @app.post("/api/runs/{run_pk}/readings/{question}/{section}/review")
    def review(run_pk: int, question: str, section: str, body: DecisionBody,
               user: User = Depends(tools.require("reviewer"))) -> dict[str, Any]:
        run, lang = tools.get_run(run_pk, user, "reading_review"), language(body.language)
        directory = Path(run.directory)
        pack, answer = question_of(run, question)
        try:
            claims = check_edited(answer, pack, _min_cell(directory), lang,
                                  [c.model_dump() for c in body.claims]) if body.claims else None
            chosen = choose(answer) if answer["state"] == "answered" else []
            if body.state != "rejected" and not chosen:
                raise ReadingError("a text is accepted after the results it rests on")
            decide(directory, question, lang, section, body.state, user.username, stands_on=basis(chosen),
                   claims=claims)
        except ReadingError as exc:
            raise HTTPException(400, str(exc)) from exc
        tools.refresh(run)                  # accepted texts are part of the reports after review
        db.audit(user.username, user.role, f"reading_{body.state}", study_id=run.study_id, run_pk=run.id,
                 question=question, section=section, language=lang)
        return {"ok": True}

    @app.put("/api/runs/{run_pk}/readings/{question}/points/{point}")
    def note(run_pk: int, question: str, point: str, body: PointBody,
             user: User = Depends(evaluators)) -> dict[str, Any]:
        """The evaluator's own list: ticked, commented, and put in the report only when asked."""
        run = tools.get_run(run_pk, user, "readings")
        pack, answer = question_of(run, question)
        template = template_of(answer["type"], pack.readings.templates)
        if point not in {p.id for p in points_of(template.id, pack.policy.kind, pack.readings)}:
            raise HTTPException(404, "no such point")
        entry = note_point(Path(run.directory), question, point, user.username, done=body.done,
                           comment=body.comment, in_report=body.in_report)
        tools.refresh(run)
        db.audit(user.username, user.role, "point_noted", study_id=run.study_id, run_pk=run.id,
                 question=question, point=point, in_report=body.in_report)
        return entry
