"""Tables and pictures taken away (docs/SPEC_PHASE4.md, section 7.2).

The same rights as on screen, and a line in the audit log for each. A picture is drawn by the browser: it asks
here first."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Response
from pydantic import BaseModel, Field

from polisight.api.study_views import Tools
from polisight.reports.strings import LANGUAGES, text
from polisight.reports.workbook import About, csv_of, tables_of, workbook
from polisight.store.db import Run, Study, User

EXCEL = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class PictureBody(BaseModel):
    chart: str = Field(min_length=1, max_length=200)
    kind: Literal["svg", "png"]
    result: str = Field(default="", max_length=40)


def add_downloads(app: FastAPI, tools: Tools) -> None:
    db, readers = tools.db, tools.require(*tools.study_roles)

    def language(name: str) -> str:
        if name not in LANGUAGES:
            raise HTTPException(400, "unknown language")
        return name

    def about(run: Run, doc: dict[str, Any], lang: str) -> About:
        with db.session() as session:
            study = session.get(Study, run.study_id)
        assert study is not None
        notes, same = [], doc.get("same_person")
        if same:
            notes.append(text("same_person_all" if len(same["findings"]) == same["accepted"]
                              else "same_person_some", lang).format(
                name=", ".join(same["people"]), n=len(same["findings"]), total=same["accepted"],
                ids=", ".join(same["findings"])))
        notes += [text("elsewhere", lang).format(name=o["name"], code=o["code"], n=o["results"])
                  for o in doc.get("elsewhere", [])]
        return About(study.title, run.id, str(doc["run_id"]), run.created_at.isoformat(),
                     int(doc["min_cell"]), doc["signoff"], notes)

    def named(run: Run, what: str, doc: dict[str, Any], suffix: str) -> str:
        """The name says whether the results were reviewed: a file travels without its page."""
        state = "reviewed" if doc["signoff"] else "not_reviewed"
        study = re.sub(r"[^A-Za-z0-9]+", "_", tools.pack_of(run).id).strip("_")
        return f"{study}_run{run.id}_{what}_{state}.{suffix}"

    def sent(content: bytes, name: str, kind: str, run: Run, user: User) -> Response:
        db.audit(user.username, user.role, "export", study_id=run.study_id, run_pk=run.id, file=name)
        return Response(content, media_type=kind,
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/api/runs/{run_pk}/tables/{name}/file")
    def one_table(run_pk: int, name: str, kind: Literal["xlsx", "csv"] = "xlsx", lang: str = "en",
                  user: User = Depends(readers)) -> Response:
        run, lang = tools.get_run(run_pk, user, f"table_file:{name[:40]}"), language(lang)
        tables = tables_of(Path(run.directory), [name])
        if not tables:
            raise HTTPException(404, "no such table")
        doc = tools.visible(run, user)
        if kind == "csv":
            return sent(csv_of(tables[name]), named(run, name, doc, "csv"), "text/csv; charset=utf-8", run,
                        user)
        content = workbook(about(run, doc, lang), tables, None, lang, datetime.now(UTC))
        return sent(content, named(run, name, doc, "xlsx"), EXCEL, run, user)

    @app.get("/api/runs/{run_pk}/workbook")
    def every_table(run_pk: int, lang: str = "en", user: User = Depends(readers)) -> Response:
        """The results that this reader sees, and all the tables of the run."""
        run, lang = tools.get_run(run_pk, user, "workbook"), language(lang)
        doc = tools.visible(run, user)
        content = workbook(about(run, doc, lang), tables_of(Path(run.directory)), doc["findings"], lang,
                           datetime.now(UTC))
        return sent(content, named(run, "tables", doc, "xlsx"), EXCEL, run, user)

    @app.post("/api/runs/{run_pk}/pictures")
    def picture(run_pk: int, body: PictureBody, user: User = Depends(readers)) -> dict[str, bool]:
        """A chart is taken away as a picture. The browser draws it; the audit log keeps who took it."""
        run = tools.get_run(run_pk, user, "picture")
        if body.result and body.result not in {f["id"] for f in tools.visible(run, user)["findings"]}:
            raise HTTPException(404, "no such result")
        db.audit(user.username, user.role, "export", study_id=run.study_id, run_pk=run.id,
                 file=f"picture.{body.kind}", chart=body.chart, result=body.result)
        return {"ok": True}
