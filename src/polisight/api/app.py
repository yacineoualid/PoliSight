"""FastAPI application (docs/SPEC.md, section 4.4).

Rules that every route follows:

- study content is served from zone C (`exports/` of a run) only; the journal, which is
  zone B, is served to analysts;
- a decision-maker sees signed-off runs, validated findings and accepted drafts, nothing else;
- an administrator manages users and settings and sees no study content;
- every login, view, run, decision, draft acceptance, export and vault access is written to
  the audit log, with identifiers and counts, never content.
"""

from __future__ import annotations

import json
import re
import shutil
import threading
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from polisight import __version__
from polisight.analysis.compare import CompareError, compare_runs
from polisight.api.downloads import add_downloads
from polisight.api.drafts import add_drafts
from polisight.api.exchange import add_exchange, refuse_on_received
from polisight.api.personal import add_personal
from polisight.api.planning import add_planning
from polisight.api.plans import add_plans
from polisight.api.readings import add_readings
from polisight.api.stage import can_be_planned, stage
from polisight.api.study_views import Tools, add_study_views
from polisight.api.texts import add_texts
from polisight.core import french
from polisight.core.pack import Pack, PackError, load_pack
from polisight.core.registry import sha256_file
from polisight.disclosure.export import DisclosureError
from polisight.engine import model_home, says_offline
from polisight.evaluation.plan import (
    deviations,
    pack_entries,
    run_lock,
)
from polisight.exchange.package import received_of
from polisight.jobs.queue import (
    LLM_SETTING,
    Worker,
    enqueue,
    llm_config,
    private_model,
    stop_job,
    use_offered,
)
from polisight.llm.client import LLMConfig
from polisight.llm.doctor import diagnose
from polisight.llm.egress import EgressError, check_model_tag, check_target
from polisight.llm.generate import DraftError, load_drafts
from polisight.llm.generate import review as review_draft
from polisight.llm.schema import TASKS
from polisight.methods.registry import load_registry
from polisight.personal import Instance
from polisight.planning.protocol import planned_before
from polisight.readings.rules import mention
from polisight.reports import REVIEWED_DIR, ReportError, write_reviewed_reports
from polisight.reports.strings import LANGUAGES
from polisight.store.db import (
    EVALUATOR,
    ROLES,
    AuditEvent,
    Database,
    Job,
    Received,
    Run,
    Setting,
    Study,
    User,
    check_password_rules,
    close_login,
    close_logins_of,
    create_user,
    hash_password,
    holds,
    open_login,
    roles_of,
    user_of_token,
    verify_password,
)
from polisight.validation.checklist import CHECKLIST
from polisight.validation.review import ReviewError, record_review, reviewed_findings, sign_off

COOKIE = "polisight_session"
STUDY_ROLES = ("analyst", "reviewer", "decision_maker")
MAX_FAILURES, LOCK_SECONDS = 5, 300
_NAME = re.compile(r"[a-z0-9_]+")


@dataclass
class Settings:
    home: Path                                   # database, runs and vaults of this instance
    packs_dirs: list[Path] = field(default_factory=list)
    data_roots: list[Path] = field(default_factory=list)   # the only places sources are read from
    database_url: str | None = None
    secure_cookies: bool = False                 # set when served over HTTPS
    start_worker: bool = True
    uploads: bool = True                         # files can be sent from the browser (section 14.1)
    static_dir: Path = Path(__file__).parent / "static"
    personal: bool = False                       # one person, on their own computer (`polisight personal`)
    allowed_hosts: tuple[str, ...] = ()          # when set, the only `Host` that the application answers to
    instance: Instance | None = None             # the program that serves it, in personal mode


class LoginBody(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=200)


class StudyBody(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    pack: str
    data_dir: str


class RunBody(BaseModel):
    seed: int | None = None


class ReviewBody(BaseModel):
    decision: str
    comment: str = Field(default="", max_length=2000)
    name: str = Field(default="", max_length=80)
    checklist: dict[str, Any] | None = None


class DraftJobBody(BaseModel):
    tasks: list[str] | None = None
    language: str = "en"
    include_candidates: bool = False


class DraftReviewBody(BaseModel):
    state: str
    content: dict[str, Any] | None = None


class UserBody(BaseModel):
    username: str
    role: str
    password: str = Field(max_length=200)


class UserPatch(BaseModel):
    role: str | None = None
    active: bool | None = None
    password: str | None = Field(default=None, max_length=200)


class LLMBody(BaseModel):
    base_url: str = Field(max_length=300)
    model: str = Field(max_length=200)
    embedding_model: str = Field(default="", max_length=200)
    context_tokens: int = Field(default=8192, ge=2048, le=1_000_000)


def _records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = json.loads(frame.to_json(orient="records", double_precision=6))
    return rows


def _inside(path: Path, roots: list[Path]) -> bool:
    resolved = path.resolve()
    return any(resolved == root.resolve() or root.resolve() in resolved.parents for root in roots)


def create_app(settings: Settings) -> FastAPI:
    settings.home.mkdir(parents=True, exist_ok=True)
    db = Database(settings.database_url or f"sqlite:///{settings.home / 'polisight.db'}")
    worker = Worker(db)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if settings.start_worker:
            worker.start()
        yield
        if settings.start_worker:
            worker.stop()

    def closed_list(request: Request) -> None:
        if user_of_token(db, request.cookies.get(COOKIE)) is not None:
            refuse_on_received(db, request)

    app = FastAPI(title="PoliSight", version=__version__, docs_url=None, redoc_url=None,
                  openapi_url=None, lifespan=lifespan, dependencies=[Depends(closed_list)])
    app.state.db, app.state.settings, app.state.worker = db, settings, worker
    failures: dict[str, tuple[int, float]] = {}

    @app.middleware("http")
    async def harden(request: Request, call_next: Callable[[Request], Any]) -> Response:
        # On a personal computer, a page of another site must not reach the application through a name that
        # it makes point here.
        if settings.allowed_hosts and request.headers.get("host", "") not in settings.allowed_hosts:
            return JSONResponse({"detail": "unknown host"}, status_code=421)
        # A state-changing request must come from the application's own pages.
        if request.method not in {"GET", "HEAD", "OPTIONS"} and request.url.path.startswith("/api/") \
                and request.headers.get("x-requested-with") != "polisight":
            return JSONResponse({"detail": "missing X-Requested-With header"}, status_code=403)
        response: Response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    # ---- authentication and roles -------------------------------------------------

    def current(request: Request) -> User:
        user = user_of_token(db, request.cookies.get(COOKIE))
        if user is None:
            raise HTTPException(401, "not signed in")
        return user

    def require(*roles: str) -> Callable[[User], User]:
        def check(user: User = Depends(current)) -> User:
            if not any(holds(user.role, role) for role in roles):
                db.audit(user.username, user.role, "denied", need=list(roles))
                raise HTTPException(403, "this role cannot do that")
            return user
        return check

    def public(user: User) -> dict[str, Any]:
        return {"id": user.id, "username": user.username, "role": user.role, "roles": roles_of(user.role),
                "active": user.active}

    def sign_in(user: User, response: Response) -> dict[str, Any]:
        response.set_cookie(COOKIE, open_login(db, user), httponly=True, samesite="strict",
                            secure=settings.secure_cookies, max_age=8 * 3600, path="/")
        db.audit(user.username, user.role, "login")
        return public(user)

    @app.post("/api/auth/login")
    def login(body: LoginBody, response: Response) -> dict[str, Any]:
        name = body.username.strip()
        count, until = failures.get(name, (0, 0.0))
        if count >= MAX_FAILURES and time.monotonic() < until:
            db.audit(name[:64], "", "login_locked")
            raise HTTPException(429, "too many failed attempts; try again later")
        with db.session() as session:
            user = session.scalar(select(User).where(User.username == name))
        # The hash is computed even for an unknown user, so that timing tells nothing.
        valid = verify_password(body.password, user.password if user else hash_password("x" * 12))
        if user is None or not valid or not user.active:
            failures[name] = (count + 1, time.monotonic() + LOCK_SECONDS)
            db.audit(name[:64], "", "login_failed")
            raise HTTPException(401, "wrong user name or password")
        failures.pop(name, None)
        return sign_in(user, response)

    @app.post("/api/auth/logout")
    def logout(request: Request, response: Response, user: User = Depends(current)) -> dict[str, bool]:
        close_login(db, request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE, path="/")
        db.audit(user.username, user.role, "logout")
        return {"ok": True}

    @app.get("/api/health")
    def health() -> dict[str, str]:
        """For a container health check: the process answers and the database is reachable."""
        with db.session() as session:
            session.scalar(select(func.count()).select_from(Setting))
        return {"status": "ok", "version": __version__}

    def model_for(use: str) -> LLMConfig | None:
        """The model for a use: `texts`, `documents`, `open_answers`, or `study`, the drafts on a whole study.
        A private model only serves those that its test on this computer allowed: never `study`, which that
        test does not cover and for which light models were found too weak (docs/SPEC_PHASE3.md, 13.1)."""
        return llm_config(db) if use_offered(db, use) else None

    @app.get("/api/me")
    def me(user: User = Depends(current)) -> dict[str, Any]:
        return {**public(user), "version": __version__, "languages": list(LANGUAGES),
                "llm_configured": model_for("texts") is not None, "personal": settings.personal,
                "study_drafts": model_for("study") is not None,
                "model_verdicts": (private_model(db) or {}).get("verdicts", {})}

    # ---- studies and runs ---------------------------------------------------------

    def packs() -> dict[str, Path]:
        found = {}
        for root in [*settings.packs_dirs, settings.home / "packs"]:
            for path in sorted(root.glob("*/pack.yaml")):
                found[path.parent.name] = path.parent
        return found

    def signed_off(run: Run) -> bool:
        try:
            return run.status == "done" and reviewed_findings(Path(run.directory))["signoff"] is not None
        except ReviewError:
            return False

    def get_run(run_pk: int, user: User, resource: str) -> Run:
        with db.session() as session:
            run = session.get(Run, run_pk)
        if run is None:
            raise HTTPException(404, "no such run")
        if run.status != "done":
            raise HTTPException(409, f"the run is {run.status}")
        if user.role == "decision_maker" and not signed_off(run):
            raise HTTPException(403, "this run has not been signed off by a reviewer")
        db.audit(user.username, user.role, "view", study_id=run.study_id, run_pk=run.id, resource=resource)
        return run

    def run_public(run: Run) -> dict[str, Any]:
        return {"id": run.id, "study_id": run.study_id, "run_id": run.run_id, "status": run.status,
                "created_by": run.created_by, "created_at": run.created_at.isoformat(timespec="seconds"),
                "summary": json.loads(run.summary), "signed_off": signed_off(run)}

    def policy_of(study: Study) -> Pack | None:
        """The pack of a study, or none when it can no longer be read: the study is still listed."""
        try:
            return load_pack(study.pack_path)
        except (PackError, ValueError, OSError):
            return None

    def readable(run: Run, user: User) -> int | None:
        """How many findings an account may read in a finished run, those of its plan included."""
        if run.status != "done":
            return None
        try:
            found = reviewed_findings(Path(run.directory))["findings"]
        except ReviewError:
            return None
        return sum(1 for f in found if user.role != "decision_maker" or f["status"] == "validated")

    def stage_of(run: Run, pack: Pack | None, user: User) -> dict[str, Any] | None:
        """Where a finished run stands, for those who work on it. A decision-maker reads what is signed."""
        directory = Path(run.directory)
        if pack is None or run.status != "done" or user.role == "decision_maker":
            return None
        try:
            doc = reviewed_findings(directory)
        except ReviewError:
            return None
        if run_lock(directory) is not None:
            last = last_analysis(run)
            state = {"queued": "running", "running": "running", "failed": "stopped"}.get(
                last.status if last else "", "locked")
        else:
            proposed = bool(pack_entries(pack) or planned_before(directory, pack))
            state = "open" if can_be_planned(pack, proposed) else "none"
        return stage(doc["findings"], plan=state, signed=doc["signoff"] is not None,
                     received=received_of(directory) is not None)

    @app.get("/api/packs")
    def list_packs(user: User = Depends(require("analyst"))) -> list[dict[str, Any]]:
        out = []
        for name, path in packs().items():
            try:
                pack = load_pack(path)
            except (PackError, ValueError):
                continue
            out.append({"id": name, "title": pack.title, "version": pack.version,
                        "unit": pack.unit.get("label", {}), "min_cell": pack.privacy.min_cell,
                        "sources": sorted(pack.sources), "equity_dimensions": pack.equity_dimensions})
        return out

    @app.get("/api/studies")
    def list_studies(user: User = Depends(require(*STUDY_ROLES))) -> list[dict[str, Any]]:
        with db.session() as session:
            studies = list(session.scalars(select(Study).order_by(Study.id)))
            received = {r.study_id: r for r in session.scalars(select(Received))}
            runs = list(session.scalars(select(Run).order_by(Run.id)))
        out = []
        for study in studies:
            pack = policy_of(study)
            visible = [r for r in runs if r.study_id == study.id
                       and (user.role != "decision_maker" or signed_off(r))]
            if user.role == "decision_maker" and not visible:
                continue
            out.append({"id": study.id, "title": study.title, "pack": study.pack_id,
                        "policy": pack.title if pack else {}, "created_by": study.created_by,
                        "runs": [{**run_public(r), "stage": stage_of(r, pack, user),
                                  "findings": readable(r, user)} for r in visible],
                        "received": {"by": received[study.id].sender, "round": received[study.id].round}
                        if study.id in received else None})
        return out

    @app.post("/api/studies")
    def create_study(body: StudyBody, user: User = Depends(require("analyst"))) -> dict[str, Any]:
        available = packs()
        if body.pack not in available:
            raise HTTPException(400, "unknown study pack")
        data_dir = Path(body.data_dir)
        if not data_dir.is_absolute() or not _inside(data_dir, settings.data_roots):
            raise HTTPException(400, "the data directory must be inside a directory that the "
                                     "administrator declared as a data root")
        if not data_dir.is_dir():
            raise HTTPException(400, "the data directory does not exist on the server")
        with db.session() as session:
            study = Study(title=body.title.strip(), pack_path=str(available[body.pack]), pack_id=body.pack,
                          data_dir=str(data_dir.resolve()), created_by=user.username)
            session.add(study)
            session.flush()
            study_id = study.id
        db.audit(user.username, user.role, "study_created", study_id=study_id, pack=body.pack)
        return {"id": study_id}

    def new_run(study_id: int, user: User, seed: int | None = None) -> dict[str, Any]:
        with db.session() as session:
            if session.get(Study, study_id) is None:
                raise HTTPException(404, "no such study")
            run = Run(study_id=study_id, directory="", vault="", created_by=user.username)
            session.add(run)
            session.flush()
            # The vault is kept apart from the run directory, one per run.
            run.directory = str(settings.home / "runs" / f"study-{study_id}" / f"run-{run.id}")
            run.vault = str(settings.home / "vaults" / f"study-{study_id}" / f"run-{run.id}")
            run_pk = run.id
        job = enqueue(db, "run", run_pk, user.username, seed=seed)
        db.audit(user.username, user.role, "run_started", study_id=study_id, run_pk=run_pk, seed=seed)
        return {"run": run_pk, "job": job}

    @app.post("/api/studies/{study_id}/runs")
    def start_run(study_id: int, body: RunBody, user: User = Depends(require("analyst"))) -> dict[str, Any]:
        return new_run(study_id, user, body.seed)

    @app.get("/api/jobs/{job_id}")
    def job_status(job_id: int, user: User = Depends(require("analyst", "reviewer"))) -> dict[str, Any]:
        with db.session() as session:
            job = session.get(Job, job_id)
        if job is None:
            raise HTTPException(404, "no such job")
        return {"id": job.id, "kind": job.kind, "run": job.run_pk, "status": job.status, "step": job.step,
                "error": job.error, "result": json.loads(job.result)}

    @app.post("/api/jobs/{job_id}/stop")
    def stop(job_id: int, user: User = Depends(require("analyst"))) -> dict[str, str]:
        """What the model has already written is kept."""
        try:
            status = stop_job(db, job_id)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        db.audit(user.username, user.role, "job_stop_asked", job=job_id)
        return {"status": status}

    # ---- content of a run (zone C) ------------------------------------------------

    def manifest(run: Run) -> dict[str, Any]:
        data: dict[str, Any] = json.loads((Path(run.directory) / "exports" / "manifest.json")
                                          .read_text(encoding="utf-8"))
        return data

    def reviewed_manifest(run: Run) -> dict[str, Any] | None:
        path = Path(run.directory) / REVIEWED_DIR / "manifest.json"
        if not path.is_file() or not signed_off(run):
            return None
        data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        return data

    def refresh_reviewed_reports(run: Run) -> None:
        """Reports after review exist exactly while the review is signed off. Those of a received study are
        written where its tables are, once the answer is there."""
        shutil.rmtree(Path(run.directory) / REVIEWED_DIR, ignore_errors=True)
        if not signed_off(run) or pack_of(run).received:
            return
        with db.session() as session:
            study = session.get(Study, run.study_id)
        assert study is not None
        accepted = [d for d in load_drafts(Path(run.directory))
                    if d["review"]["state"] in {"accepted", "edited"}]
        write_reviewed_reports(Path(run.directory), load_pack(study.pack_path), accepted_texts=accepted)

    def visible_findings(run: Run, user: User) -> dict[str, Any]:
        doc = reviewed_findings(Path(run.directory))
        if user.role == "decision_maker":
            doc["findings"] = [f for f in doc["findings"] if f["status"] == "validated"]
        for finding in doc["findings"]:
            finding.pop("provenance", None)
            finding["mention"] = {lang: mention(finding, lang) for lang in LANGUAGES}
        if any(finding.get("family") == "impact" for finding in doc["findings"]):
            doc["checklist"] = CHECKLIST
        # The files of the run keep one form; what is displayed is put in both languages, figures included.
        return {**doc, "findings": [french.displayed(f) for f in doc["findings"]],
                "limits": french.limits(doc.get("limits", []))}

    @app.get("/api/runs/{run_pk}")
    def run_overview(run_pk: int, user: User = Depends(require(*STUDY_ROLES))) -> dict[str, Any]:
        run = get_run(run_pk, user, "overview")
        files = manifest(run)
        doc = visible_findings(run, user)
        registry = json.loads((Path(run.directory) / "registry.json").read_text(encoding="utf-8"))
        with db.session() as session:
            study = session.get(Study, run.study_id)
        assert study is not None
        pack = load_pack(study.pack_path)
        reports = sorted(name for name in files["files"] if name.startswith("report_")) \
            if user.role != "decision_maker" else []
        reviewed = reviewed_manifest(run)
        counts: dict[str, int] = {}
        for finding in doc["findings"]:
            counts[finding["status"]] = counts.get(finding["status"], 0) + 1
        return {**run_public(run), "study": {"id": study.id, "title": study.title, "pack": pack.title,
                                             "unit": pack.unit.get("label", {})},
                "questions": len(pack.evaluation.questions), "linkage": bool(pack.linkage),
                "contributions": any(d.shape == "qualitative_corpus" for d in pack.datasets.values()),
                "min_cell": files["min_cell"], "tables": sorted(files["tables"]),
                "withheld_cells": files["withheld_cells"], "reports": reports,
                "reviewed_reports": sorted(reviewed["files"]) if reviewed else [], "finding_counts": counts,
                "limits": doc.get("limits", []), "signoff": doc["signoff"],
                "same_person": doc.get("same_person"), "elsewhere": doc.get("elsewhere", []),
                "received": received_of(Path(run.directory)) is not None, "stage": stage_of(run, pack, user),
                "registry": {k: registry[k] for k in ("run_id", "seed", "mode", "code_version",
                                                      "created_at", "libraries") if k in registry}}

    @app.get("/api/runs/{run_pk}/tables/{name}")
    def run_table(run_pk: int, name: str, user: User = Depends(require(*STUDY_ROLES))) -> dict[str, Any]:
        run = get_run(run_pk, user, f"table:{name[:40]}")
        tables = manifest(run)["tables"]
        if not _NAME.fullmatch(name) or name not in tables:
            raise HTTPException(404, "no such table")
        frame = pd.read_csv(Path(run.directory) / "exports" / "tables" / f"{name}.csv")
        return {"name": name, "columns": list(frame.columns), "rows": _records(frame),
                "counts": tables[name]["rule"]["counts"],
                "withheld_cells": tables[name]["gate"]["withheld_cells"]}

    @app.get("/api/runs/{run_pk}/findings")
    def run_findings(run_pk: int, user: User = Depends(require(*STUDY_ROLES))) -> dict[str, Any]:
        return visible_findings(get_run(run_pk, user, "findings"), user)

    @app.get("/api/runs/{run_pk}/quality")
    def run_quality(run_pk: int, user: User = Depends(require("analyst"))) -> dict[str, Any]:
        run = get_run(run_pk, user, "journal")
        lines = (Path(run.directory) / "journal.jsonl").read_text(encoding="utf-8").splitlines()
        entries = [json.loads(line) for line in lines if line.strip()]
        return {"journal": french.journal(
            {k: e.get(k) for k in ("seq", "step", "source", "operation", "message", "counts")}
            for e in entries)}

    def pack_of(run: Run) -> Pack:
        with db.session() as session:
            study = session.get(Study, run.study_id)
        assert study is not None
        return load_pack(study.pack_path)

    def waiting_methods(directory: Path) -> list[str]:
        """Methods of the locked plan that need an accepted effect, in the order of the plan."""
        lock, path = run_lock(directory), directory / "results" / "methods.json"
        if lock is None or not path.is_file():
            return []
        records = json.loads(path.read_text(encoding="utf-8"))
        waiting = {r["id"] for r in records if r["status"] == "waiting"}
        return [m for m in dict.fromkeys(e.method for e in lock.plan.entries) if m in waiting]

    def last_analysis(run: Run) -> Job | None:
        with db.session() as session:
            return session.scalars(select(Job).where(Job.run_pk == run.id, Job.kind == "impact")
                                   .order_by(Job.id.desc()).limit(1)).first()

    def stopped(run: Run) -> str:
        last = last_analysis(run)
        return last.error if last is not None and last.status == "failed" else ""

    @app.get("/api/runs/{run_pk}/plan")
    def analysis_plan(run_pk: int, user: User = Depends(require("analyst", "reviewer"))) -> dict[str, Any]:
        """The locked plan of the run, or the analyses that the pack proposes; and why its analyses
        stopped, when they did."""
        run = get_run(run_pk, user, "plan")
        pack, lock = pack_of(run), run_lock(Path(run.directory))
        entries = [e.model_dump() for e in lock.plan.entries] if lock else \
            pack_entries(pack) or planned_before(Path(run.directory), pack)
        return {"entries": entries, "lock": lock.lock.model_dump() if lock else None,
                "waiting": waiting_methods(Path(run.directory)), "stopped": stopped(run) if lock else "",
                "deviations": deviations(Path(run.directory)),
                "questions": {q.id: q.text for q in pack.evaluation.questions},
                "outcomes": {i.id: i.label for i in pack.evaluation.indicators},
                "methods": {s.id: s.title for s in load_registry().specs()}}

    @app.post("/api/runs/{run_pk}/plan/continue")
    def run_what_waited(run_pk: int, user: User = Depends(require("analyst"))) -> dict[str, Any]:
        """Run the analyses of the locked plan that needed an accepted effect, or all of them again when
        they stopped before their end."""
        run = get_run(run_pk, user, "plan")
        waiting = waiting_methods(Path(run.directory))
        if not waiting and not stopped(run):
            raise HTTPException(400, "no analysis of the plan is waiting")
        some = {"methods": waiting} if waiting else {}
        job = enqueue(db, "impact", run.id, user.username, by=user.username, **some)
        db.audit(user.username, user.role, "plan_continued", study_id=run.study_id, run_pk=run.id,
                 methods=len(waiting))
        return {"job": job}

    @app.get("/api/runs/{run_pk}/advice")
    def advice(run_pk: int, user: User = Depends(require("analyst", "reviewer"))) -> dict[str, Any]:
        """Which designs the policy and the data allow. A table of rules, not a finding: no effect
        is estimated here, and it holds counts only."""
        run = get_run(run_pk, user, "advice")
        path = Path(run.directory) / "evaluation" / "advice.json"
        if not path.is_file():
            raise HTTPException(404, "this run has no design advice")
        found: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        found.pop("facts", None)        # the counts behind the verdicts stay with the run
        return dict(french.figures(found))

    @app.post("/api/runs/{run_pk}/findings/{finding_id}/review")
    def review_finding(run_pk: int, finding_id: str, body: ReviewBody,
                       user: User = Depends(require("reviewer"))) -> dict[str, Any]:
        run = get_run(run_pk, user, "review")
        try:
            entry = record_review(Path(run.directory), finding_id, body.decision, user.username,
                                  comment=body.comment, name=body.name, checklist=body.checklist)
        except ReviewError as exc:
            raise HTTPException(400, str(exc)) from exc
        refresh_reviewed_reports(run)      # the sign-off is gone, and its reports with it
        db.audit(user.username, user.role, "finding_reviewed", study_id=run.study_id, run_pk=run.id,
                 finding=finding_id, decision=body.decision, renamed=bool(body.name))
        return entry

    @app.post("/api/runs/{run_pk}/signoff")
    def signoff(run_pk: int, user: User = Depends(require("reviewer"))) -> dict[str, Any]:
        run = get_run(run_pk, user, "signoff")
        try:
            signed = sign_off(Path(run.directory), user.username)
        except ReviewError as exc:
            raise HTTPException(400, str(exc)) from exc
        try:
            refresh_reviewed_reports(run)
        except (ReportError, DisclosureError) as exc:
            raise HTTPException(500, f"signed off, but the reports could not be written: {exc}") from exc
        db.audit(user.username, user.role, "run_signed_off", study_id=run.study_id, run_pk=run.id)
        return signed

    # ---- drafts written by the local model ----------------------------------------

    @app.get("/api/runs/{run_pk}/drafts")
    def drafts(run_pk: int, user: User = Depends(require(*STUDY_ROLES))) -> list[dict[str, Any]]:
        run = get_run(run_pk, user, "drafts")
        found = load_drafts(Path(run.directory))
        if user.role == "decision_maker":
            found = [d for d in found if d["review"]["state"] in {"accepted", "edited"}]
        return found

    @app.post("/api/runs/{run_pk}/drafts/generate")
    def generate_drafts(run_pk: int, body: DraftJobBody,
                        user: User = Depends(require("analyst"))) -> dict[str, Any]:
        run = get_run(run_pk, user, "drafts")
        if model_for("study") is None:
            raise HTTPException(409, "drafts on a whole study need a larger model than that of this computer"
                                if private_model(db) else "no model server is configured")
        if body.language not in LANGUAGES or any(t not in TASKS or t == "qa" for t in body.tasks or []):
            raise HTTPException(400, "unknown task or language")
        job = enqueue(db, "draft", run.id, user.username, tasks=body.tasks, language=body.language,
                      include_candidates=body.include_candidates)
        db.audit(user.username, user.role, "drafts_requested", study_id=run.study_id, run_pk=run.id,
                 tasks=body.tasks, language=body.language, include_candidates=body.include_candidates)
        return {"job": job}

    @app.post("/api/runs/{run_pk}/drafts/{draft_id}/review")
    def review_one_draft(run_pk: int, draft_id: str, body: DraftReviewBody,
                         user: User = Depends(require("reviewer"))) -> dict[str, Any]:
        run = get_run(run_pk, user, "draft_review")
        with db.session() as session:
            study = session.get(Study, run.study_id)
        assert study is not None
        try:
            draft = review_draft(Path(run.directory), load_pack(study.pack_path), draft_id, body.state,
                                 user.username, content=body.content)
        except DraftError as exc:
            raise HTTPException(400, str(exc)) from exc
        refresh_reviewed_reports(run)      # accepted texts are part of the reports after review
        db.audit(user.username, user.role, f"draft_{body.state}", study_id=run.study_id, run_pk=run.id,
                 draft=draft_id)
        return draft

    # ---- exports and comparison ---------------------------------------------------

    @app.get("/api/runs/{run_pk}/reports/{name}")
    def download_report(run_pk: int, name: str,
                        user: User = Depends(require("analyst", "reviewer"))) -> FileResponse:
        run = get_run(run_pk, user, "report")
        files = manifest(run)["files"]
        if name not in files or not name.startswith("report_") or "/" in name or "\\" in name:
            raise HTTPException(404, "no such report")
        path = Path(run.directory) / "exports" / name
        digest = sha256_file(path)
        db.audit(user.username, user.role, "export", study_id=run.study_id, run_pk=run.id, file=name,
                 sha256=digest)
        return FileResponse(path, filename=name, headers={"X-Content-SHA256": digest})

    @app.get("/api/runs/{run_pk}/reviewed-reports/{name}")
    def download_reviewed_report(run_pk: int, name: str,
                                 user: User = Depends(require(*STUDY_ROLES))) -> FileResponse:
        run = get_run(run_pk, user, "reviewed_report")
        reviewed = reviewed_manifest(run)
        if reviewed is None or name not in reviewed["files"]:
            raise HTTPException(404, "no such report")
        path = Path(run.directory) / REVIEWED_DIR / name
        digest = sha256_file(path)
        db.audit(user.username, user.role, "export", study_id=run.study_id, run_pk=run.id, file=name,
                 sha256=digest, after_review=True)
        return FileResponse(path, filename=f"reviewed_{name}", headers={"X-Content-SHA256": digest})

    @app.get("/api/compare")
    def compare(a: int, b: int, user: User = Depends(require("analyst", "reviewer"))) -> dict[str, Any]:
        run_a, run_b = get_run(a, user, "compare"), get_run(b, user, "compare")
        if pack_of(run_a).received:
            raise HTTPException(409, "this study was received for review: it holds results only")
        if run_a.study_id != run_b.study_id:
            raise HTTPException(400, "the two runs belong to different studies")
        with db.session() as session:
            study = session.get(Study, run_a.study_id)
        assert study is not None
        vaults = holds(user.role, "analyst")     # the agreement index reads both vaults: analysts only
        try:
            result = compare_runs(Path(run_a.directory), Path(run_b.directory), load_pack(study.pack_path),
                                  vault_a=Path(run_a.vault) if vaults else None,
                                  vault_b=Path(run_b.vault) if vaults else None)
        except CompareError as exc:
            raise HTTPException(400, str(exc)) from exc
        if vaults:
            db.audit(user.username, user.role, "vault_access", study_id=study.id, run_pk=run_b.id,
                     purpose="agreement of two runs", other_run=run_a.id)
        agreement = result["segment_agreement"]
        if "reason" in agreement:
            agreement = {**agreement, "reason": french.both(agreement["reason"])}
        return {**result, "segment_agreement": agreement, "note": french.both(result["note"])}

    # ---- administration -----------------------------------------------------------

    @app.get("/api/admin/users")
    def users(user: User = Depends(require("administrator"))) -> list[dict[str, Any]]:
        with db.session() as session:
            return [public(u) for u in session.scalars(select(User).order_by(User.id))]

    @app.post("/api/admin/users")
    def add_user(body: UserBody, user: User = Depends(require("administrator"))) -> dict[str, Any]:
        try:
            created = create_user(db, body.username, body.role, body.password, personal=settings.personal)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        db.audit(user.username, user.role, "user_created", target=created.username, target_role=body.role)
        return public(created)

    @app.patch("/api/admin/users/{user_id}")
    def change_user(user_id: int, body: UserPatch,
                    user: User = Depends(require("administrator"))) -> dict[str, Any]:
        with db.session() as session:
            target = session.get(User, user_id)
            if target is None:
                raise HTTPException(404, "no such user")
            if target.id == user.id and (body.active is False or (body.role and body.role != user.role)):
                raise HTTPException(400, "an administrator cannot remove their own access")
            if body.role is not None:
                if body.role not in ROLES and not (settings.personal and body.role == EVALUATOR):
                    raise HTTPException(400, "unknown role")
                target.role = body.role
            if body.active is not None:
                target.active = body.active
            if body.password is not None:
                try:
                    check_password_rules(body.password)
                except ValueError as exc:
                    raise HTTPException(400, str(exc)) from exc
                target.password = hash_password(body.password)
            name = target.username
        close_logins_of(db, user_id)    # a changed account signs in again
        db.audit(user.username, user.role, "user_changed", target=name, new_role=body.role,
                 active=body.active, password_reset=body.password is not None)
        with db.session() as session:
            changed = session.get(User, user_id)
            assert changed is not None
            return public(changed)

    @app.get("/api/admin/audit")
    def audit_log(limit: int = 100, offset: int = 0,
                  user: User = Depends(require("administrator"))) -> dict[str, Any]:
        limit = max(1, min(limit, 500))
        with db.session() as session:
            total = session.scalar(select(func.count()).select_from(AuditEvent)) or 0
            rows = list(session.scalars(select(AuditEvent).order_by(AuditEvent.id.desc())
                                        .limit(limit).offset(max(0, offset))))
        return {"total": total, "events": [
            {"id": e.id, "at": e.at.isoformat(timespec="seconds"), "actor": e.actor, "role": e.role,
             "action": e.action, "study": e.study_id, "run": e.run_pk, "detail": json.loads(e.detail)}
            for e in rows]}

    @app.get("/api/admin/llm")
    def get_llm(user: User = Depends(require("administrator"))) -> dict[str, Any]:
        with db.session() as session:
            row = session.get(Setting, LLM_SETTING)
        value: dict[str, Any] = json.loads(row.value) if row else {}
        return value

    @app.put("/api/admin/llm")
    def set_llm(body: LLMBody, user: User = Depends(require("administrator"))) -> dict[str, Any]:
        try:   # refused before it is stored: a server outside the network, a hosted model tag
            check_target(body.base_url)
            check_model_tag(body.model)
            if body.embedding_model:
                check_model_tag(body.embedding_model)
        except EgressError as exc:
            db.audit(user.username, user.role, "llm_endpoint_refused", model=body.model)
            raise HTTPException(400, str(exc)) from exc
        with db.session() as session:
            session.merge(Setting(key=LLM_SETTING, value=json.dumps(body.model_dump())))
        db.audit(user.username, user.role, "llm_endpoint_set", base_url=body.base_url, model=body.model)
        return body.model_dump()

    @app.delete("/api/admin/llm")
    def clear_llm(user: User = Depends(require("administrator"))) -> dict[str, bool]:
        if private_model(db) is not None:
            raise HTTPException(409, "the model of this computer is managed by its assistant")
        with db.session() as session:
            row = session.get(Setting, LLM_SETTING)
            if row is not None:
                session.delete(row)
        db.audit(user.username, user.role, "llm_endpoint_cleared")
        return {"ok": True}

    checked: dict[str, Any] = {"running": False, "usable": None, "lines": []}

    @app.post("/api/admin/llm/check")
    def check_llm(user: User = Depends(require("administrator"))) -> dict[str, Any]:
        """Start the check: it takes minutes on a processor, more than a proxy waits."""
        config = llm_config(db)
        if config is None:
            raise HTTPException(409, "no model server is configured")
        if not checked["running"]:
            checked.update(running=True, usable=None, lines=[])

            def work() -> None:
                try:
                    private = private_model(db) is not None
                    lines, ok = diagnose(
                        config, offline=says_offline(model_home(settings.home)) if private else None)
                except Exception as exc:           # shown to the administrator, not lost in a thread
                    lines, ok = [f"the check stopped: {type(exc).__name__}: {exc}"[:500]], False
                checked.update(running=False, usable=ok, lines=lines)
                db.audit(user.username, user.role, "llm_endpoint_checked", usable=ok)

            threading.Thread(target=work, daemon=True, name="polisight-llm-check").start()
        return {"running": True}

    @app.get("/api/admin/llm/check")
    def check_result(user: User = Depends(require("administrator"))) -> dict[str, Any]:
        return dict(checked)

    tools = Tools(db=db, require=require, get_run=get_run, pack_of=pack_of, signed_off=signed_off,
                  study_roles=STUDY_ROLES, home=settings.home, uploads=settings.uploads,
                  model=model_for, visible=visible_findings, refresh=refresh_reviewed_reports,
                  new_run=new_run)
    add_study_views(app, tools)
    add_readings(app, tools)
    add_downloads(app, tools)
    add_drafts(app, tools)
    add_planning(app, tools)
    add_texts(app, tools)
    add_plans(app, tools)
    add_personal(app, tools, settings.instance, sign_in)
    add_exchange(app, tools, settings.personal)

    # ---- the single-page application ----------------------------------------------

    @app.get("/api/{rest:path}")
    def unknown(rest: str) -> None:
        raise HTTPException(404, "no such route")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> Response:
        root = settings.static_dir
        target = (root / path).resolve() if path else root / "index.html"
        if path and target.is_file() and root.resolve() in target.parents:
            return FileResponse(target)
        index = root / "index.html"
        if index.is_file():
            return FileResponse(index, headers={"Cache-Control": "no-store"})
        return JSONResponse({"detail": "the web interface is not built: run `npm ci && npm run build` "
                                       "in web/"}, status_code=503)

    return app
