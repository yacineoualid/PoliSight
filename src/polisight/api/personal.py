"""Routes of PoliSight on one computer: first start, demonstration, stop (docs/SPEC_PHASE3.md, section
5.1)."""

from __future__ import annotations

import secrets
import subprocess
import sys
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, Field

from polisight.api.study_views import Tools
from polisight.core.pack import load_pack
from polisight.engine import assistant_running, model_home, read_installed
from polisight.jobs.queue import own_server
from polisight.personal import Instance
from polisight.reports.render import pdf_available
from polisight.shipped import packs_dir
from polisight.store.db import EVALUATOR, Study, User, create_user, first_start
from polisight.synth import demonstration_size, generate, generators


class FirstStartBody(BaseModel):
    code: str = Field(max_length=100)
    username: str = Field(max_length=64)
    password: str = Field(max_length=200)


INVENTED = {"en": "invented data", "fr": "données inventées"}


class DemonstrationBody(BaseModel):
    pack: str
    lang: Literal["en", "fr"] = "en"                 # of the name that the study is given


def add_personal(app: FastAPI, tools: Tools, instance: Instance | None, sign_in: Any) -> None:
    """Added in every mode: the interface asks which one it is. The other routes exist in personal mode."""
    db = tools.db

    @app.get("/api/personal")
    def about() -> dict[str, Any]:
        if instance is None:
            return {"personal": False}
        return {"personal": True, "first_start": first_start(db)}

    if instance is None:
        return
    here = instance
    evaluator = tools.require(EVALUATOR)

    @app.post("/api/personal/first-start")
    def begin(body: FirstStartBody, request: Request, response: Response) -> dict[str, Any]:
        """Create the account of the person who started the program, and sign them in."""
        if not secrets.compare_digest(body.code.encode(), here.code.encode()):
            raise HTTPException(403, "open the address shown in the window of PoliSight")
        if not first_start(db):
            raise HTTPException(409, "an account exists already: sign in")
        try:
            user = create_user(db, body.username, EVALUATOR, body.password, personal=True)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        here.code = secrets.token_urlsafe(24)               # used once
        db.audit(user.username, user.role, "first_start")
        answer: dict[str, Any] = sign_in(user, response)
        return answer

    @app.get("/api/personal/computer")
    def computer(user: User = Depends(evaluator)) -> dict[str, Any]:
        found = [(p.name, load_pack(p)) for p in packs_dir().iterdir() if p.name in generators()]
        # The shortest study first: fewest questions, and after them those that ask none.
        asked = {name: len(pack.evaluation.questions) for name, pack in found}
        found.sort(key=lambda one: (asked[one[0]] == 0, asked[one[0]], one[0]))
        packs = [{"id": name, "title": pack.title} for name, pack in found]
        return {"home": str(here.home), "address": here.address, "pdf": pdf_available(),
                "demonstrations": packs}

    @app.post("/api/personal/demonstration")
    def demonstration(body: DemonstrationBody, user: User = Depends(evaluator)) -> dict[str, Any]:
        """A study on invented data, from a shipped pack, with its first run in the queue."""
        if body.pack not in generators() or not (packs_dir() / body.pack).is_dir():
            raise HTTPException(400, "unknown study pack")
        units = demonstration_size(body.pack)
        data = here.home / "demonstrations" / f"{body.pack}_{units}"        # another size, another folder
        if not data.is_dir():
            generate(body.pack, data, n_units=units, seed=42)
        with db.session() as session:
            policy = load_pack(packs_dir() / body.pack).title
            study = Study(title=f"{policy.get(body.lang) or policy['en']} · {INVENTED[body.lang]}"[:200],
                          pack_path=str(packs_dir() / body.pack),
                          pack_id=body.pack, data_dir=str(data), created_by=user.username)
            session.add(study)
            session.flush()
            number = study.id
        db.audit(user.username, user.role, "demonstration_added", study_id=number, pack=body.pack)
        return {"study": number, **tools.new_run(number, user)}

    @app.get("/api/personal/model")
    def model(user: User = Depends(evaluator)) -> dict[str, Any]:
        """The private model of this computer: what is installed, for which uses, and whether it runs."""
        root = model_home(here.home)
        installed = read_installed(root)
        return {"installed": vars(installed) if installed else None, "own_server": own_server(db),
                "running": here.keeper is not None and here.keeper.in_use,
                "problem": here.keeper.problem if here.keeper else "", "assistant": assistant_running(root)}

    @app.post("/api/personal/model/assistant")
    def assistant(user: User = Depends(evaluator)) -> dict[str, bool]:
        """Open the assistant. It is another program: the application itself never downloads."""
        if assistant_running(model_home(here.home)) is None:
            options: dict[str, Any] = {"creationflags": 0x00000010} if sys.platform == "win32" else {}
            subprocess.Popen([sys.executable, "-m", "polisight.cli", "setup", "--home", str(here.home)],
                             cwd=here.home, **options)
        db.audit(user.username, user.role, "model_assistant_opened")
        return {"ok": True}

    @app.post("/api/personal/stop")
    def stop(user: User = Depends(tools.require(EVALUATOR, *tools.study_roles, "administrator"))
             ) -> dict[str, bool]:
        """Stop the program. A run or a draft in progress is lost: the interface says so before."""
        db.audit(user.username, user.role, "stopped")
        here.stop()
        return {"stopping": True}
