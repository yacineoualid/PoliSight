"""Creation of a study in the browser (docs/SPEC_PHASE2.md, section 14.1).

Uploaded files are raw data with identifiers. They are written under the home of the instance, never under
the web root; an administrator sees their names, sizes and ages, and can switch uploads off.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, get_args

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from polisight.api.study_views import Tools
from polisight.builder import files
from polisight.builder.columns import ColumnsError, describe, frequent, sheets
from polisight.builder.draft import Draft, DraftError, check, study_identifier, write_pack
from polisight.core.evaluation import CRITERIA, LEVELS, QuestionType
from polisight.core.pack import MIN_CELL_FLOOR
from polisight.core.policy import Mechanism, PolicySpec
from polisight.llm.assist import extract_intake
from polisight.llm.client import Client
from polisight.llm.setup import ROLES as SHAPE_ROLES
from polisight.llm.setup import suggest_columns
from polisight.prep.ops import _REGISTRY as OPERATIONS
from polisight.store.db import Protocol, Study, StudyDraft, User, now

CHUNK, MAX_CONTENT = 1 << 20, 2_000_000


class TitleBody(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ContentBody(BaseModel):
    content: dict[str, Any]


class ColumnsBody(BaseModel):
    sheet: str | None = None
    skip_rows: int = Field(default=0, ge=0, le=50)
    headers: list[str] = Field(default=[], max_length=2000)    # declared not to identify anybody
    shape: str = "register"


class IntakeBody(BaseModel):
    text: str = Field(min_length=20, max_length=60_000)
    language: str = "en"


def readable(exc: ValidationError) -> str:
    """Validation errors in the words of the fields, without what was typed."""
    found = [f"{'.'.join(str(p) for p in e['loc']) or 'study'}: {e['msg'].removeprefix('Value error, ')}"
             for e in exc.errors()]
    return "; ".join(dict.fromkeys(found[:6]))


def add_drafts(app: FastAPI, tools: Tools) -> None:
    db, analyst = tools.db, tools.require("analyst")

    def folder(number: int) -> Path:
        return tools.home / "uploads" / f"draft-{number}"

    def get(number: int) -> StudyDraft:
        with db.session() as session:
            draft = session.get(StudyDraft, number)
        if draft is None:
            raise HTTPException(404, "no such draft")
        return draft

    def path_of(number: int, name: str) -> Path:
        try:
            path = folder(number) / files.safe_name(name)
        except files.UploadError as exc:
            raise HTTPException(400, str(exc)) from exc
        if not path.is_file():
            raise HTTPException(404, "no such file")
        return path

    def parsed(draft: StudyDraft) -> Draft:
        try:
            return Draft.model_validate({"id": study_identifier(draft.title), "title": {"en": draft.title},
                                         **json.loads(draft.content)})
        except ValidationError as exc:
            raise HTTPException(400, readable(exc)) from exc

    @app.get("/api/vocabulary")
    def vocabulary(user: User = Depends(analyst)) -> dict[str, Any]:
        """The closed lists that the forms offer: nothing else can be declared."""
        steps = {name: model.model_json_schema() for name, (model, _) in sorted(OPERATIONS.items())}
        return {"kinds": [k for k in get_args(PolicySpec.model_fields["kind"].annotation)],
                "mechanisms": list(get_args(Mechanism)), "criteria": list(CRITERIA), "levels": list(LEVELS),
                "question_types": list(get_args(QuestionType)), "roles": {k: list(v) for k, v in
                                                                          SHAPE_ROLES.items()},
                "steps": {name: {"fields": s.get("properties", {}), "required": s.get("required", [])}
                          for name, s in steps.items()},
                "uploads": tools.uploads, "llm": tools.model("documents") is not None}

    # ---- drafts -------------------------------------------------------------------

    @app.get("/api/drafts")
    def drafts(user: User = Depends(analyst)) -> list[dict[str, Any]]:
        with db.session() as session:
            found = list(session.scalars(select(StudyDraft).order_by(StudyDraft.id)))
        return [{"id": d.id, "title": d.title, "created_by": d.created_by, "study": d.study_id,
                 "planning": "planning" in json.loads(d.content),
                 "updated_at": d.updated_at.isoformat(timespec="seconds")} for d in found]

    @app.post("/api/drafts")
    def open_draft(body: TitleBody, user: User = Depends(analyst)) -> dict[str, int]:
        with db.session() as session:
            draft = StudyDraft(title=body.title.strip(), created_by=user.username)
            session.add(draft)
            session.flush()
            number = draft.id
        db.audit(user.username, user.role, "draft_study_opened", draft=number)
        return {"id": number}

    @app.get("/api/drafts/{number}")
    def read_draft(number: int, user: User = Depends(analyst)) -> dict[str, Any]:
        draft = get(number)
        return {"id": draft.id, "title": draft.title, "study": draft.study_id,
                "content": json.loads(draft.content), "files": files.listed(folder(number))}

    @app.put("/api/drafts/{number}")
    def save_draft(number: int, body: ContentBody, user: User = Depends(analyst)) -> dict[str, bool]:
        """Saved as it stands, complete or not: `check` says what is missing."""
        content = json.dumps(body.content, ensure_ascii=False)
        if len(content) > MAX_CONTENT:
            raise HTTPException(400, "this draft is too large")
        get(number)
        with db.session() as session:
            draft = session.get(StudyDraft, number)
            assert draft is not None
            draft.content, draft.updated_at = content, now()
        return {"ok": True}

    @app.delete("/api/drafts/{number}")
    def drop_draft(number: int, user: User = Depends(analyst)) -> dict[str, bool]:
        """A draft that became a study keeps its files: the runs of the study read them."""
        if get(number).study_id is not None:
            raise HTTPException(400, "this draft became a study: its files are still needed")
        with db.session() as session:
            if session.scalar(select(Protocol).where(Protocol.draft_id == number).limit(1)) is not None:
                raise HTTPException(400, "a protocol was sealed from this draft: it is kept")
        shutil.rmtree(folder(number), ignore_errors=True)
        with db.session() as session:
            session.delete(session.get(StudyDraft, number))
        db.audit(user.username, user.role, "draft_study_deleted", draft=number)
        return {"ok": True}

    # ---- files --------------------------------------------------------------------

    @app.post("/api/drafts/{number}/files")
    async def upload(number: int, name: str, request: Request, user: User = Depends(analyst)
                     ) -> dict[str, Any]:
        if not tools.uploads:
            raise HTTPException(403, "uploads are switched off on this instance: ask its administrator")
        get(number)
        root = tools.home / "uploads"
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.TemporaryFile(dir=root) as spool:      # not /tmp, which is memory in the container
            size = 0
            async for chunk in request.stream():
                size += len(chunk)
                if size > files.MAX_BYTES:
                    raise HTTPException(413, f"larger than {files.MAX_BYTES // 1_000_000} MB")
                spool.write(chunk)
            spool.seek(0)
            try:
                done = await run_in_threadpool(files.store, folder(number), name,
                                               iter(lambda: spool.read(CHUNK), b""))
            except files.UploadError as exc:
                raise HTTPException(400, str(exc)) from exc
        db.audit(user.username, user.role, "file_uploaded", draft=number, **done)
        return done

    @app.delete("/api/drafts/{number}/files/{name}")
    def remove(number: int, name: str, user: User = Depends(tools.require("analyst", "administrator"))
               ) -> dict[str, bool]:
        path = path_of(number, name)
        files.delete(folder(number), path.name)
        db.audit(user.username, user.role, "file_deleted", draft=number, name=path.name)
        return {"ok": True}

    @app.get("/api/drafts/{number}/files/{name}/sheets")
    def list_sheets(number: int, name: str, user: User = Depends(analyst)) -> dict[str, Any]:
        try:
            return {"sheets": sheets(path_of(number, name))}
        except ColumnsError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/drafts/{number}/files/{name}/columns")
    def columns(number: int, name: str, body: ColumnsBody, user: User = Depends(analyst)) -> dict[str, Any]:
        """Types and counts of each column. No value is given before the identifiers are declared."""
        try:
            return describe(path_of(number, name), body.sheet, body.skip_rows)
        except ColumnsError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/drafts/{number}/files/{name}/values")
    def values(number: int, name: str, body: ColumnsBody, user: User = Depends(analyst)) -> dict[str, Any]:
        """Frequent values of the columns that the analyst declared not to identify anybody."""
        try:
            found = frequent(path_of(number, name), body.sheet, body.headers, MIN_CELL_FLOOR, body.skip_rows)
        except ColumnsError as exc:
            raise HTTPException(400, str(exc)) from exc
        db.audit(user.username, user.role, "column_values_viewed", draft=number, file=name,
                 columns=len(body.headers))
        return found

    @app.post("/api/drafts/{number}/files/{name}/suggest")
    def suggest(number: int, name: str, body: ColumnsBody, user: User = Depends(analyst)) -> dict[str, Any]:
        """Roles proposed by the local model. Nothing is applied: the analyst accepts one by one."""
        config = tools.model("documents")
        if config is None:
            raise HTTPException(409, "no model server is configured")
        if body.shape not in SHAPE_ROLES:
            raise HTTPException(400, "unknown shape")
        path = path_of(number, name)
        try:
            described = {c["header"]: c for c in describe(path, body.sheet, body.skip_rows)["columns"]}
            shown = frequent(path, body.sheet, body.headers, MIN_CELL_FLOOR, body.skip_rows)
        except ColumnsError as exc:
            raise HTTPException(400, str(exc)) from exc
        sent = [{**described[h], "values": [v["value"] for v in shown[h].get("values", [])]}
                for h in body.headers if described[h]["identifier"] != "direct"
                and described[h]["type"] not in ("text", "empty")]
        policy = json.loads(get(number).content).get("policy", {})
        said = " ".join(str((policy.get(k) or {}).get("en") or "") for k in ("title", "summary"))
        db.audit(user.username, user.role, "column_roles_asked", draft=number, columns=len(sent))
        return suggest_columns(Client(config), sent, body.shape, said) if sent else {
            "suggestions": [], "reason": "no column can be shown to the model"}

    @app.post("/api/drafts/{number}/intake")
    def intake(number: int, body: IntakeBody, user: User = Depends(analyst)) -> dict[str, Any]:
        """Values that a pasted policy text supports, each with the words that support it."""
        config = tools.model("documents")
        if config is None:
            raise HTTPException(409, "no model server is configured")
        get(number)
        db.audit(user.username, user.role, "intake_extraction_asked", draft=number, characters=len(body.text))
        return extract_intake(Client(config), body.text, body.language)

    # ---- check, then create -------------------------------------------------------

    @app.post("/api/drafts/{number}/check")
    def check_draft(number: int, user: User = Depends(analyst)) -> dict[str, Any]:
        """Prepare the data once, in a directory that is deleted, and give the counts of what was done."""
        try:
            return check(parsed(get(number)), folder(number))
        except DraftError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/drafts/{number}/create")
    def create(number: int, user: User = Depends(analyst)) -> dict[str, Any]:
        """Write the study pack and open the study. A pack that runs were made with is never changed: the
        same draft created again gives another pack."""
        draft = parsed(get(number))
        root = tools.home / "packs"
        base, copy = draft.id[:44], 1
        while (root / draft.id).exists():
            copy += 1
            draft = draft.model_copy(update={"id": f"{re.sub(r'_[0-9]+$', '', base)}_{copy}"})
        try:
            check(draft, folder(number))
            pack = write_pack(draft, root / draft.id)
        except DraftError as exc:
            shutil.rmtree(root / draft.id, ignore_errors=True)
            raise HTTPException(400, str(exc)) from exc
        with db.session() as session:
            study = Study(title=get(number).title, pack_path=str(root / draft.id), pack_id=draft.id,
                          data_dir=str(folder(number).resolve()), created_by=user.username)
            session.add(study)
            session.flush()
            study_id = study.id
            row = session.get(StudyDraft, number)
            assert row is not None
            row.study_id = study_id
        db.audit(user.username, user.role, "study_created", study_id=study_id, pack=draft.id, draft=number,
                 pack_hash=pack.content_hash)
        return {"study": study_id, "pack": draft.id}

    @app.get("/api/admin/uploads")
    def uploads(user: User = Depends(tools.require("administrator"))) -> dict[str, Any]:
        """Raw files kept on the server: names, sizes and ages, never their content."""
        out = []
        with db.session() as session:
            for draft in session.scalars(select(StudyDraft).order_by(StudyDraft.id)):
                out += [{"draft": draft.id, "title": draft.title, "study": draft.study_id, **f}
                        for f in files.listed(folder(draft.id))]
        return {"enabled": tools.uploads, "files": out}
