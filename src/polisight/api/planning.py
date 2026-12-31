"""Routes of an evaluation planned before its data (docs/SPEC_PHASE4.md, section 4).

What is typed is in the draft of the study. These routes read it, judge it and seal it; none of them writes a
result, and none reads a file of units.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from polisight.api.study_views import Tools
from polisight.llm.setup import ROLES as SHAPE_ROLES
from polisight.methods.registry import load_registry
from polisight.planning.advice import data_to_ask
from polisight.planning.declared import MAX_VERSIONS, Planned, PlanningError, planned
from polisight.planning.document import protocol_report
from polisight.planning.protocol import build, check_seal, compared, of_run, seal
from polisight.reports.render import pdf_available, to_docx, to_html, to_pdf
from polisight.reports.strings import LANGUAGES, text
from polisight.store.db import Protocol, StudyDraft, User

TYPES = {"html": "text/html; charset=utf-8", "pdf": "application/pdf",
         "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


class SealBody(BaseModel):
    reason: str = Field(default="", max_length=2000)


def add_planning(app: FastAPI, tools: Tools) -> None:
    db, analyst = tools.db, tools.require("analyst")

    def draft_of(number: int) -> StudyDraft:
        with db.session() as session:
            draft = session.get(StudyDraft, number)
        if draft is None:
            raise HTTPException(404, "no such draft")
        return draft

    def read(number: int) -> tuple[StudyDraft, dict[str, Any], Planned]:
        draft = draft_of(number)
        content: dict[str, Any] = json.loads(draft.content)
        try:
            return draft, content, planned(content, draft.title)
        except PlanningError as exc:
            raise HTTPException(400, str(exc)) from exc

    def sealed_of(number: int) -> list[Protocol]:
        with db.session() as session:
            return list(session.scalars(select(Protocol).where(Protocol.draft_id == number)
                                        .order_by(Protocol.number)))

    def now(number: int) -> dict[str, Any]:
        _, content, plan = read(number)
        return build(plan, content, date.today(), load_registry())

    @app.get("/api/planning/vocabulary")
    def words(user: User = Depends(analyst)) -> dict[str, Any]:
        """What the pages on planning offer: shapes of files, and what each can hold."""
        roles = {k: list(v) for k, v in SHAPE_ROLES.items() if k not in ("linked", "contributions")}
        return {"roles": {**roles, "contributions": [], "documents": []}, "versions": MAX_VERSIONS,
                "pdf": pdf_available()}

    @app.get("/api/drafts/{number}/planning")
    def state(number: int, user: User = Depends(analyst)) -> dict[str, Any]:
        """Verdicts, sizes and data to ask for, by version; what is still open; the seals."""
        found = now(number)
        _, _, plan = read(number)
        methods = load_registry()
        for version in found["versions"]:
            version["data"] = data_to_ask(plan, plan.planning.version(version["id"]), methods)
            version["advice"].pop("facts")          # what was declared, in the names of the engine
        seals = [json.loads(p.sealed)["seal"] for p in sealed_of(number)]
        last = json.loads(sealed_of(number)[-1].sealed)["content"] if seals else None
        changed = last is None or last["declared"] != found["declared"]
        return {**{k: found[k] for k in ("versions", "retained", "open")}, "seals": seals, "changed": changed}

    @app.post("/api/drafts/{number}/protocol")
    def seal_protocol(number: int, body: SealBody, user: User = Depends(analyst)) -> dict[str, Any]:
        draft = draft_of(number)
        if draft.study_id is not None:
            raise HTTPException(400, "this study has its data: what changes now belongs in its analysis plan")
        content, before = now(number), sealed_of(number)
        try:
            done = seal(content, user.username, parent=json.loads(before[-1].sealed) if before else None,
                        reason=body.reason)
        except PlanningError as exc:
            raise HTTPException(400, str(exc)) from exc
        mark = done["seal"]
        with db.session() as session:
            session.add(Protocol(draft_id=number, number=mark["number"], hash=mark["hash"],
                                 sealed=json.dumps(done, ensure_ascii=False, sort_keys=True),
                                 created_by=user.username))
        db.audit(user.username, user.role, "protocol_sealed", draft=number, number=mark["number"],
                 hash=mark["hash"])
        return {"seal": mark}

    @app.get("/api/drafts/{number}/protocol/{which}/{name}")
    def download(number: int, which: str, name: str, user: User = Depends(analyst)) -> Response:
        """A sealed protocol by its number, or the draft as it stands (`draft`), as a document."""
        stem, _, kind = name.partition(".")
        lang = stem.removeprefix("protocol_")
        if kind not in TYPES or lang not in LANGUAGES or stem != f"protocol_{lang}":
            raise HTTPException(404, "no such document")
        if kind == "pdf" and not pdf_available():
            raise HTTPException(409, "PDF is not available here: print the HTML document from the browser")
        if which == "draft":
            content, sealed = now(number), None
        else:
            row = next((p for p in sealed_of(number) if str(p.number) == which), None)
            if row is None:
                raise HTTPException(404, "no such protocol")
            sealed = check_seal(json.loads(row.sealed))
            content = sealed["content"]
        report = protocol_report(content, lang, sealed)
        html = to_html(report, text("withheld", lang))
        body = to_docx(report) if kind == "docx" else to_pdf(html) if kind == "pdf" else html.encode("utf-8")
        db.audit(user.username, user.role, "protocol_downloaded", draft=number, protocol=which, file=name)
        return Response(body, media_type=TYPES[kind], headers={
            "Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/api/runs/{run_pk}/protocol")
    def since(run_pk: int, user: User = Depends(tools.require("analyst", "reviewer"))) -> dict[str, Any]:
        """What the protocol of the study expected, and what the data hold."""
        run = tools.get_run(run_pk, user, "protocol")
        found = of_run(Path(run.directory))
        if found is None:
            return {"seal": None}
        least = tools.pack_of(run).privacy.min_cell
        return {"seal": found["seal"], "history": found["history"], "compared": compared(
            found, Path(run.directory), least)}
