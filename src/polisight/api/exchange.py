"""Routes of a review from another computer (docs/SPEC_PHASE4.md, section 6).

They exist in personal mode only: on a server, reviewers have accounts. The application writes a file and
reads one; a person sends it. A received study holds released results: what can be asked of it is a closed
list.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from polisight.api.study_views import Tools
from polisight.core.french import statement
from polisight.exchange.answer import (
    MAX_ANSWER,
    Answer,
    answers_received,
    carry_over,
    decided_here,
    read_answer,
    record_answer,
    reviewable,
    write_answer,
)
from polisight.exchange.keys import code_of, public_key
from polisight.exchange.package import (
    FOLDER,
    MAX_FILE,
    ExchangeError,
    install,
    read_request,
    received_of,
    sent_of,
    summary,
    write_request,
)
from polisight.store.db import Colleague, Database, Received, Run, Study, User
from polisight.validation.review import ReviewError, released_doc

_RUN, _RUNS_OF = re.compile(r"/api/runs/(\d+)(/.*)?"), re.compile(r"/api/studies/(\d+)/runs")
# What a page may ask of a received study. Everything else is refused, routes to come included.
ALLOWED = {"GET": re.compile(r"|/findings|/tables/[a-z0-9_]+(/file)?|/workbook|/plan|/advice|/questions"
                             r"|/readings|/theory|/drafts|/exchange(/.*)?"),
           "POST": re.compile(r"/findings/[^/]+/review|/signoff|/theory/[^/]+/(accept|reject)"
                              r"|/readings/[^/]+/[^/]+/review|/exchange/answer|/pictures")}


class RequestBody(BaseModel):
    quotes: bool = True


class AnswerBody(BaseModel):
    name: str = Field(min_length=1, max_length=64)


def refuse_on_received(db: Database, request: Request) -> None:
    """A received study holds results and nothing to run: refuse what is not on the list."""
    path = request.url.path
    run, study = _RUN.fullmatch(path), _RUNS_OF.fullmatch(path)
    if run is None and study is None:
        return
    with db.session() as session:
        if run is not None:
            found = session.scalar(select(Received.id).where(Received.run_pk == int(run[1])))
        else:
            assert study is not None
            found = session.scalar(select(Received.id).where(Received.study_id == int(study[1])))
    if found is None:
        return
    allowed = ALLOWED.get(request.method)
    if run is None or allowed is None or not allowed.fullmatch(run[2] or ""):
        raise HTTPException(409, "this study was received for review: it holds results, and no data to work "
                                 "on")


async def _body(request: Request, limit: int) -> bytes:
    content = bytearray()
    async for chunk in request.stream():
        content += chunk
        if len(content) > limit:
            raise HTTPException(413, f"larger than {limit // 1_000_000} MB")
    return bytes(content)


def add_exchange(app: FastAPI, tools: Tools, personal: bool) -> None:
    if not personal:
        return
    db, home = tools.db, tools.home
    analyst, reviewer = tools.require("analyst"), tools.require("reviewer")

    def title_of(run: Run) -> str:
        with db.session() as session:
            study = session.get(Study, run.study_id)
        assert study is not None
        return study.title

    def known(key: str) -> list[dict[str, Any]]:
        """The answers of the same computer that were recorded here before."""
        with db.session() as session:
            rows = list(session.scalars(select(Colleague).where(Colleague.key == key).order_by(Colleague.id)))
        return [{"name": c.name, "at": c.created_at.isoformat(timespec="seconds")} for c in rows]

    @app.get("/api/runs/{run_pk}/exchange")
    def state(run_pk: int, user: User = Depends(tools.require("analyst", "reviewer"))) -> dict[str, Any]:
        """What was sent and answered, or, for a received study, what was decided here."""
        run = tools.get_run(run_pk, user, "exchange")
        directory = Path(run.directory)
        origin = received_of(directory)
        if origin is not None:
            made = decided_here(directory)
            return {"received": {k: origin[k] for k in ("title", "by", "at", "round", "quotes", "opened_at")},
                    "code": code_of(public_key(home)), "total": reviewable(directory),
                    "decided": {k: len(made[k]) for k in ("decisions", "evidence", "texts")},
                    "signed_off": made["signoff"] is not None,
                    "answer": (directory / FOLDER / "answer.json").is_file()}
        try:
            holds_ = summary(directory)
        except ReviewError:
            holds_ = None
        return {"received": None, "holds": holds_, "answers": [
                    {k: v for k, v in a.items() if k not in ("key", "digest")}
                    for a in answers_received(directory)],
                "sent": [{k: s[k] for k in ("round", "at", "by", "quotes", "size")}
                         for s in sent_of(directory)["sent"]]}

    # ---- the analyst ----------------------------------------------------------------

    @app.post("/api/runs/{run_pk}/exchange/requests")
    def ask(run_pk: int, body: RequestBody, user: User = Depends(analyst)) -> dict[str, Any]:
        """Write the review file. The person sends it, by the means that their organisation allows."""
        run = tools.get_run(run_pk, user, "exchange")
        try:
            entry, _ = write_request(Path(run.directory), tools.pack_of(run), title_of(run), user.username,
                                     quotes=body.quotes)
        except ExchangeError as exc:
            raise HTTPException(400, str(exc)) from exc
        db.audit(user.username, user.role, "review_file_written", study_id=run.study_id, run_pk=run.id,
                 round=entry["round"], sha256=entry["sha256"], quotes=body.quotes)
        return {"round": entry["round"], "size": entry["size"]}

    @app.get("/api/runs/{run_pk}/exchange/requests/{number}")
    def request_file(run_pk: int, number: int, user: User = Depends(analyst)) -> Response:
        run = tools.get_run(run_pk, user, "exchange")
        path = Path(run.directory) / FOLDER / f"request-{number}.zip"
        entry = next((s for s in sent_of(Path(run.directory))["sent"] if s["round"] == number), None)
        if entry is None or not path.is_file():
            raise HTTPException(404, "no such file")
        db.audit(user.username, user.role, "export", study_id=run.study_id, run_pk=run.id,
                 file=f"review file {number}", sha256=entry["sha256"])
        return _download(path.read_bytes(), "application/zip",
                         f"polisight_review_{tools.pack_of(run).id}_{number}.zip")

    @app.post("/api/runs/{run_pk}/exchange/answers")
    async def answer_file(run_pk: int, request: Request, record: bool = False, user: User = Depends(analyst)
                          ) -> dict[str, Any]:
        """Check an answer and show who decided what; record it when the analyst says so."""
        run = tools.get_run(run_pk, user, "exchange")
        directory, content = Path(run.directory), await _body(request, MAX_ANSWER)
        try:
            answer = read_answer(content, directory, home)
            if not record:
                return _shown(answer, directory) | {"known": known(answer.key)}
            entry = record_answer(answer, directory, tools.pack_of(run), user.username,
                                  after=lambda: tools.refresh(run))
        except ExchangeError as exc:
            db.audit(user.username, user.role, "answer_refused", study_id=run.study_id, run_pk=run.id,
                     reason=str(exc)[:200])
            raise HTTPException(400, str(exc)) from exc
        with db.session() as session:
            session.add(Colleague(key=answer.key, name=answer.payload.name, run_pk=run.id,
                                  created_by=user.username))
        db.audit(user.username, user.role, "answer_recorded", study_id=run.study_id, run_pk=run.id,
                 code=answer.code, own=answer.own, decisions=entry["decisions"],
                 signed_off=entry["signed_off"])
        return {k: v for k, v in entry.items() if k not in ("key", "digest")}

    # ---- the reviewer ---------------------------------------------------------------

    @app.post("/api/exchange/received")
    async def open_file(request: Request, user: User = Depends(reviewer)) -> dict[str, Any]:
        """Open a review file as a received study."""
        content = await _body(request, MAX_FILE)
        try:
            asked = read_request(content)
            with db.session() as session:
                rows = list(session.scalars(select(Received).order_by(Received.id)))
                again = next((r for r in rows if r.request == asked.id), None)
                before = next((r for r in reversed(rows) if r.thread == asked.head["thread"]), None)
                last = session.get(Run, before.run_pk) if before else None
            if again is not None:
                return {"study": again.study_id, "run": again.run_pk, "kept": 0, "again": True}
            kept: list[int] = []
            carry = (lambda run: kept.append(carry_over(Path(last.directory), run))) if last else None
            directory = install(asked, home / "received" / asked.id[:24], user.username, carry)
        except ExchangeError as exc:
            db.audit(user.username, user.role, "review_file_refused", reason=str(exc)[:200])
            raise HTTPException(400, str(exc)) from exc
        head = asked.head
        with db.session() as session:
            study = Study(title=head["title"][:200], pack_path=str(directory.parent / "study"),
                          pack_id=str(released_doc(directory)["study_id"])[:100], data_dir="",
                          created_by=user.username)
            session.add(study)
            session.flush()
            run = Run(study_id=study.id, directory=str(directory), vault="", status="done",
                      run_id=str(released_doc(directory)["run_id"])[:32], created_by=user.username)
            session.add(run)
            session.flush()
            session.add(Received(study_id=study.id, run_pk=run.id, request=asked.id,
                                 thread=head["thread"][:64], round=head["round"], sender=head["by"][:200],
                                 created_by=user.username))
            found = {"study": study.id, "run": run.id}
        db.audit(user.username, user.role, "review_file_opened", study_id=found["study"], run_pk=found["run"],
                 request=asked.id, round=head["round"])
        return {**found, "kept": sum(kept), "again": False}

    @app.post("/api/runs/{run_pk}/exchange/answer")
    def make_answer(run_pk: int, body: AnswerBody, user: User = Depends(reviewer)) -> dict[str, Any]:
        run = tools.get_run(run_pk, user, "exchange")
        try:
            write_answer(Path(run.directory), home, body.name)
        except ExchangeError as exc:
            raise HTTPException(400, str(exc)) from exc
        db.audit(user.username, user.role, "answer_written", study_id=run.study_id, run_pk=run.id)
        return {"ok": True}

    @app.get("/api/runs/{run_pk}/exchange/answer")
    def the_answer(run_pk: int, user: User = Depends(reviewer)) -> Response:
        run = tools.get_run(run_pk, user, "exchange")
        path, origin = Path(run.directory) / FOLDER / "answer.json", received_of(Path(run.directory))
        if origin is None or not path.is_file():
            raise HTTPException(404, "no answer was written yet")
        db.audit(user.username, user.role, "export", study_id=run.study_id, run_pk=run.id, file="answer")
        return _download(path.read_bytes(), "application/json",
                         f"polisight_answer_{tools.pack_of(run).id}_{origin['round']}.json")


def _shown(answer: Answer, run_dir: Path) -> dict[str, Any]:
    findings = {f["id"]: f for f in released_doc(run_dir)["findings"]}
    said = answer.as_dict()
    for item in said["decisions"]:
        item["statement"] = statement(findings[item["finding"]])
    return said


def _download(content: bytes, kind: str, name: str) -> Response:
    return Response(content, media_type=kind, headers={
        "Content-Disposition": f'attachment; filename="{re.sub(r"[^A-Za-z0-9_.-]", "_", name)}"'})

