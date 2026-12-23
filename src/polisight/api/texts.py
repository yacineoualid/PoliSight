"""Documents, contributions and the names that matched nothing, for the people who work on a run
(docs/SPEC_PHASE2.md, sections 11 and 14.2)."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import yaml
from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from polisight.api.study_views import Tools
from polisight.builder import files
from polisight.jobs.queue import enqueue
from polisight.library.extract import DocumentError
from polisight.library.store import Library
from polisight.prep.privacy import KEY_FILE, Vault
from polisight.prep.review import ReviewQueueError, decide, queue
from polisight.qualitative.agreement import (
    BLIND,
    DEFAULT_SAMPLE,
    agreement,
    code_one,
    draw_sample,
    next_to_code,
    still_blind,
)
from polisight.qualitative.codebook import approve, approved
from polisight.qualitative.corpus import (
    QualitativeError,
    corpus_hash,
    folder,
    load_contributions,
    read_json,
)
from polisight.qualitative.method import MIN_KAPPA
from polisight.qualitative.records import MIN_SAMPLE, human_coding, load_coding
from polisight.reports.strings import LANGUAGES
from polisight.store.db import Run, User, holds

SHOWN = 200  # contributions read at once
MAX_DOCUMENT = 50_000_000


class AskBody(BaseModel):
    question: str = Field(min_length=3, max_length=600)
    question_id: str = Field(default="", max_length=40)
    language: str = "en"


class KeepBody(BaseModel):
    answer: str = Field(max_length=20)


class CodebookBody(BaseModel):
    codes: list[dict[str, Any]] = Field(max_length=40)


class SampleBody(BaseModel):
    n: int = Field(default=DEFAULT_SAMPLE, ge=1, le=2000)


class CodesBody(BaseModel):
    codes: list[str] = Field(max_length=40)


class DecisionBody(BaseModel):
    link: str = Field(max_length=100)
    name: str = Field(max_length=500)
    unit: str = Field(default="", max_length=500)


def add_texts(app: FastAPI, tools: Tools) -> None:
    db = tools.db
    analyst, readers = tools.require("analyst"), tools.require("analyst", "reviewer")

    def refused(exc: Exception) -> HTTPException:
        return HTTPException(400, str(exc))

    def start(run: Run, user: User, action: str, **params: Any) -> dict[str, int]:
        """A task that calls the model, or writes findings: in the queue, not in a request."""
        use = {"ask": "documents", "propose": "open_answers", "code": "open_answers"}.get(action)
        if use is not None and tools.model(use) is None:
            raise HTTPException(409, "no model server is configured")
        job = enqueue(db, "texts", run.id, user.username, action=action, by=user.username, **params)
        db.audit(user.username, user.role, f"texts_{action}", study_id=run.study_id, run_pk=run.id)
        return {"job": job}

    # ---- documents ----------------------------------------------------------------

    @app.get("/api/runs/{run_pk}/library")
    def library(run_pk: int, user: User = Depends(readers)) -> dict[str, Any]:
        found = Library(Path(tools.get_run(run_pk, user, "library").directory))
        places = {p.id: {"section": p.section, "page": p.page, "last_page": p.last_page, "text": p.text}
                  for p in found.passages}
        cited = {s["passage"] for a in found.answers for c in a["claims"] for s in c["sources"]} \
            | {n["passage"] for a in found.answers for n in a["nearest"]}
        return {"documents": found.documents, "answers": found.answers, "index": found.index,
                "passages": {k: v for k, v in places.items() if k in cited},
                "llm": tools.model("documents") is not None}

    @app.post("/api/runs/{run_pk}/library/files")
    async def add_document(run_pk: int, name: str, request: Request, user: User = Depends(analyst)
                           ) -> dict[str, Any]:
        """A policy text. A file that holds personal data does not belong here; the screen says so."""
        run = tools.get_run(run_pk, user, "library")
        if not tools.uploads:
            raise HTTPException(403, "uploads are switched off on this instance: ask its administrator")
        chunks, size = [], 0
        async for chunk in request.stream():
            size += len(chunk)
            if size > MAX_DOCUMENT:
                raise HTTPException(413, f"larger than {MAX_DOCUMENT // 1_000_000} MB")
            chunks.append(chunk)

        def add() -> dict[str, Any]:
            with tempfile.TemporaryDirectory() as temporary:
                stored = files.store(Path(temporary) / "in", name, chunks)
                return Library(Path(run.directory)).add(Path(temporary) / "in" / stored["name"])

        try:
            entry = await run_in_threadpool(add)
        except (files.UploadError, DocumentError) as exc:
            raise refused(exc) from exc
        db.audit(user.username, user.role, "document_added", study_id=run.study_id, run_pk=run.id,
                 document=entry["id"], sha256=entry["sha256"])
        return entry

    @app.post("/api/runs/{run_pk}/library/ask")
    def ask(run_pk: int, body: AskBody, user: User = Depends(readers)) -> dict[str, int]:
        if body.language not in LANGUAGES:
            raise HTTPException(400, "unknown language")
        run = tools.get_run(run_pk, user, "library")
        return start(run, user, "ask", question=body.question, question_id=body.question_id,
                     language=body.language)

    @app.post("/api/runs/{run_pk}/library/keep")
    def keep(run_pk: int, body: KeepBody, user: User = Depends(analyst)) -> dict[str, int]:
        run = tools.get_run(run_pk, user, "library")
        try:
            Library(Path(run.directory)).keep(body.answer, user.username)
        except DocumentError as exc:
            raise refused(exc) from exc
        return start(run, user, "findings", method="library.documents")

    # ---- contributions ------------------------------------------------------------

    @app.get("/api/runs/{run_pk}/voices")
    def voices(run_pk: int, user: User = Depends(readers)) -> dict[str, Any]:
        """Where the coding stands. Counts, codes and agreement: no text of a contribution."""
        run = tools.get_run(run_pk, user, "contributions")
        directory, least = Path(run.directory), tools.pack_of(run).privacy.min_cell
        contributions = load_contributions(directory)
        found, person = approved(directory), human_coding(directory)
        draft = folder(directory) / "codebook_draft.yaml"
        record = read_json(folder(directory) / "coding.json")
        drawn = read_json(folder(directory) / "sample.json")
        current = found is not None and record.get("codebook") == found[0].hash \
            and record.get("corpus") == corpus_hash(directory)
        rows: list[dict[str, Any]] = []
        blind = still_blind(directory)
        if person is not None and current and record.get("complete") and not blind:
            for r in agreement(directory, least):
                assessed = {k: v for k, v in r.by_language.items() if v[0] >= least}
                rows.append({"code": r.code, "contributions": r.n, "kappa": r.kappa,
                             "by_language": {k: {"contributions": n, "kappa": v}
                                             for k, (n, v) in assessed.items()}})
        return {
            "contributions": len(contributions),
            "groups": sorted({c.group for c in contributions} - {""}),
            "languages": sorted({c.language for c in contributions} - {""}),
            "codebook": found[1] if found else None,
            "proposal": yaml.safe_load(draft.read_text(encoding="utf-8"))["codes"]
            if draft.is_file() and holds(user.role, "analyst") else None,
            "coding": {k: record.get(k) for k in ("model", "complete", "coded", "not_coded")}
            if current else None,
            "sample": {"drawn": len(drawn["contributions"]), "done": len(person["codes"]) if person else 0,
                       "needed": MIN_SAMPLE, "coded_by": person["coded_by"] if person else ""}
            if found and drawn.get("codebook") == found[0].hash else None,
            "agreement": rows, "min_kappa": MIN_KAPPA, "llm": tools.model("open_answers") is not None}

    @app.post("/api/runs/{run_pk}/voices/propose")
    def propose(run_pk: int, user: User = Depends(analyst)) -> dict[str, int]:
        return start(tools.get_run(run_pk, user, "contributions"), user, "propose")

    @app.post("/api/runs/{run_pk}/voices/codebook")
    def approve_codebook(run_pk: int, body: CodebookBody, user: User = Depends(analyst)) -> dict[str, Any]:
        """The person who is signed in approves the codebook in their own name."""
        run = tools.get_run(run_pk, user, "contributions")
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "codebook.yaml"
            path.write_text(yaml.safe_dump({"codes": body.codes}, allow_unicode=True), encoding="utf-8")
            try:
                entry = approve(Path(run.directory), path, user.username)
            except QualitativeError as exc:
                raise refused(exc) from exc
        db.audit(user.username, user.role, "codebook_approved", study_id=run.study_id, run_pk=run.id,
                 codes=len(entry["codes"]), hash=entry["hash"])
        return {"hash": entry["hash"], "codes": len(entry["codes"])}

    @app.post("/api/runs/{run_pk}/voices/code")
    def code(run_pk: int, user: User = Depends(analyst)) -> dict[str, int]:
        run = tools.get_run(run_pk, user, "contributions")
        if approved(Path(run.directory)) is None:
            raise HTTPException(400, "approve a codebook first")
        return start(run, user, "code")

    @app.post("/api/runs/{run_pk}/voices/sample")
    def sample(run_pk: int, body: SampleBody, user: User = Depends(analyst)) -> dict[str, int]:
        run = tools.get_run(run_pk, user, "contributions")
        try:
            count = draw_sample(Path(run.directory), seed=tools.seed_of(run), n=body.n)
        except QualitativeError as exc:
            raise refused(exc) from exc
        db.audit(user.username, user.role, "sample_drawn", study_id=run.study_id, run_pk=run.id, n=count)
        return {"drawn": count}

    @app.get("/api/runs/{run_pk}/voices/sample")
    def next_contribution(run_pk: int, user: User = Depends(analyst)) -> dict[str, Any]:
        """One contribution to code, for an analyst. It says nothing of what the model coded."""
        run = tools.get_run(run_pk, user, "contribution_text")
        try:
            return next_to_code(Path(run.directory))
        except QualitativeError as exc:
            raise refused(exc) from exc

    @app.post("/api/runs/{run_pk}/voices/sample/{contribution}")
    def code_by_hand(run_pk: int, contribution: str, body: CodesBody, user: User = Depends(analyst)
                     ) -> dict[str, int]:
        run = tools.get_run(run_pk, user, "contributions")
        try:
            entry = code_one(Path(run.directory), contribution, body.codes, user.username)
        except QualitativeError as exc:
            raise refused(exc) from exc
        return {"done": len(entry["codes"])}

    @app.post("/api/runs/{run_pk}/voices/themes")
    def themes(run_pk: int, user: User = Depends(analyst)) -> dict[str, int]:
        return start(tools.get_run(run_pk, user, "contributions"), user, "findings",
                     method="qualitative.themes")

    @app.get("/api/runs/{run_pk}/voices/read/{code}")
    def read(run_pk: int, code: str, user: User = Depends(analyst)) -> dict[str, Any]:
        """Contributions under a code: analysts only, and written in the audit log."""
        run = tools.get_run(run_pk, user, "contributions")
        if human_coding(Path(run.directory)) is None or still_blind(Path(run.directory)):
            raise HTTPException(400, BLIND)
        try:
            _, first, _ = load_coding(Path(run.directory))
        except QualitativeError as exc:
            raise refused(exc) from exc
        chosen = [c for c in load_contributions(Path(run.directory)) if code in (first.get(c.id) or [])]
        db.audit(user.username, user.role, "contributions_read", study_id=run.study_id, run_pk=run.id,
                 code=code[:40], contributions=len(chosen))
        return {"code": code, "total": len(chosen),
                "contributions": [{"id": c.id, "group": c.group, "text": c.text} for c in chosen[:SHOWN]]}

    # ---- names that matched nothing -----------------------------------------------

    def vault_of(run: Run) -> Vault:
        if not (Path(run.vault) / KEY_FILE).is_file():
            raise HTTPException(404, "this run has no vault")
        return Vault(Path(run.vault), Path(run.directory))

    def later(run: Run) -> int | None:
        with db.session() as session:
            return session.scalar(select(Run.id).where(
                Run.study_id == run.study_id, Run.id > run.id, Run.status == "done")
                .order_by(Run.id.desc()).limit(1))

    @app.get("/api/runs/{run_pk}/linkage")
    def linkage(run_pk: int, user: User = Depends(analyst)) -> dict[str, Any]:
        """Names from the vault, for an analyst: each reading is written in the audit log."""
        run = tools.get_run(run_pk, user, "linkage")
        found = queue(vault_of(run))
        db.audit(user.username, user.role, "vault_access", study_id=run.study_id, run_pk=run.id,
                 purpose="names that matched nothing", names=len(found))
        return {"queue": found, "later": later(run)}

    @app.post("/api/runs/{run_pk}/linkage")
    def decide_name(run_pk: int, body: DecisionBody, user: User = Depends(analyst)) -> dict[str, int]:
        """Applied to the next run of the study: this one is not changed. The next run takes the decisions
        of the latest one: anywhere else they would be recorded and never read."""
        run = tools.get_run(run_pk, user, "linkage")
        if later(run) is not None:
            raise HTTPException(409, f"decide in the latest run of the study (run {later(run)})")
        try:
            decisions = decide(vault_of(run), body.link, body.name, body.unit)
        except ReviewQueueError as exc:
            raise refused(exc) from exc
        db.audit(user.username, user.role, "linkage_decided", study_id=run.study_id, run_pk=run.id,
                 link=body.link, attached=bool(body.unit))
        return {"decided": sum(len(v) for v in decisions.values())}
