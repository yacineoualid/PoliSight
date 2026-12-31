"""Job queue stored in the database, with one worker (docs/SPEC.md, section 12).

A job is a row. The worker claims the oldest queued row, runs it and records the
outcome. Error messages of the pipeline never contain values taken from a data row.
"""

from __future__ import annotations

import json
import shutil
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy import select

from polisight.advisor.advise import write_advice
from polisight.analysis.pipeline import analyse
from polisight.core.pack import load_pack
from polisight.engine import OFFERED, Installed
from polisight.evaluation.answers import answers_of
from polisight.evaluation.plan import run_lock
from polisight.library.answers import ask
from polisight.library.store import Library
from polisight.llm.client import Client, LLMConfig
from polisight.llm.generate import draft_tasks
from polisight.llm.readings import draft_readings
from polisight.methods.runner import run_methods, start_findings
from polisight.planning.protocol import attach
from polisight.prep.pipeline import prepare
from polisight.prep.privacy import KEY_FILE, Vault
from polisight.prep.review import read_decisions
from polisight.qualitative.coding import code_corpus, propose
from polisight.readings.store import carry_points
from polisight.reports import REVIEWED_DIR, write_reports
from polisight.store.db import Database, Job, Protocol, Run, Setting, Study, StudyDraft, now
from polisight.validation.review import add_analyst

LLM_SETTING = "llm"
STOPPABLE = ("draft", "texts", "readings")      # work made of requests to the model, saved one by one


def enqueue(db: Database, kind: str, run_pk: int, actor: str, **params: Any) -> int:
    with db.session() as session:
        job = Job(kind=kind, run_pk=run_pk, params=json.dumps(params), created_by=actor)
        session.add(job)
        session.flush()
        return job.id


def private_model(db: Database) -> dict[str, Any] | None:
    """What is known of PoliSight's own model on a personal computer, when it is the one in use."""
    with db.session() as session:
        row = session.get(Setting, LLM_SETTING)
    value: dict[str, Any] = json.loads(row.value) if row else {}
    return value if value.get("private") else None


def own_server(db: Database) -> bool:
    """Whether somebody declared a model server by hand: it is then the one in use."""
    return llm_config(db) is not None and private_model(db) is None


def set_private_model(db: Database, base_url: str | None, installed: Installed | None) -> None:
    """Point the application to its private engine, or away from it. A server that somebody declared stays."""
    with db.session() as session:
        row = session.get(Setting, LLM_SETTING)
        if row is not None and not json.loads(row.value).get("private"):
            return
        if base_url is None or installed is None:
            if row is not None:
                session.delete(row)
            return
        session.merge(Setting(key=LLM_SETTING, value=json.dumps({
            "private": True, "base_url": base_url, "model": installed.model, "name": installed.name,
            "context_tokens": installed.window, "verdicts": installed.verdicts})))


def use_offered(db: Database, use: str) -> bool:
    """Whether the model may be asked for this use: a private model only does what its test allowed."""
    value = private_model(db)
    return value is None or value["verdicts"].get(use) in OFFERED


def llm_config(db: Database) -> LLMConfig | None:
    with db.session() as session:
        row = session.get(Setting, LLM_SETTING)
    if row is None:
        return None
    value = json.loads(row.value)
    if not value.get("base_url") or not value.get("model"):
        return None
    return LLMConfig(base_url=value["base_url"], model=value["model"],
                     context_tokens=int(value.get("context_tokens", 8192)),
                     embedding_model=str(value.get("embedding_model") or ""))


class JobStopped(Exception):
    """Somebody asked for the work to stop. What was done is kept."""


def stop_job(db: Database, job_id: int) -> str:
    """Ask for a job on the model to stop: at once if it waits, after the request in progress if it runs."""
    with db.session() as session:
        job = session.get(Job, job_id)
        if job is None or job.kind not in STOPPABLE:
            raise ValueError("this work cannot be stopped")
        if job.status == "queued":
            job.status, job.finished_at = "stopped", now()
        elif job.status == "running":
            job.status = "stopping"
        return job.status


def _reporter(db: Database, job_id: int, name: str) -> Callable[[int, int], None]:
    """Progress of requests to the model: how many are done, and the seconds left at the pace seen so far."""
    started = time.monotonic()

    def report(done: int, total: int) -> None:
        with db.session() as session:
            job = session.get(Job, job_id)
            assert job is not None
            if job.status == "stopping" and done < total:
                raise JobStopped
            left = round((time.monotonic() - started) / done * (total - done)) if done else -1
            job.step = f"{name} {done}/{total} {left}"

    return report


def _set(db: Database, job_id: int, **fields: Any) -> None:
    with db.session() as session:
        job = session.get(Job, job_id)
        assert job is not None
        for key, value in fields.items():
            setattr(job, key, value)


def _decisions(db: Database, run: Run) -> dict[str, dict[str, str]]:
    """What analysts decided on unmatched names, in the latest run of the study that holds decisions."""
    with db.session() as session:
        earlier = list(session.scalars(select(Run).where(
            Run.study_id == run.study_id, Run.id < run.id, Run.status == "done").order_by(Run.id.desc())))
    for before in earlier:
        if (Path(before.vault) / KEY_FILE).is_file():
            found = read_decisions(Vault(Path(before.vault), Path(before.directory)))
            if found:
                return found
    return {}


def protocols_of(db: Database, study_id: int) -> list[dict[str, Any]]:
    """The protocols sealed for a study before its data, in order."""
    with db.session() as session:
        found = session.scalars(select(Protocol).join(StudyDraft, StudyDraft.id == Protocol.draft_id).where(
            StudyDraft.study_id == study_id).order_by(Protocol.number))
        return [json.loads(p.sealed) for p in found]


def _keep_notes(db: Database, run: Run) -> None:
    """The evaluator's notes on the points of each question stay with the study, from one run to the next."""
    with db.session() as session:
        before = session.scalar(select(Run).where(
            Run.study_id == run.study_id, Run.id < run.id,
            Run.status == "done").order_by(Run.id.desc()).limit(1))
    if before is not None:
        carry_points(Path(before.directory), Path(run.directory))


def _texts(db: Database, job_id: int, run: Run, study: Study, params: dict[str, Any]) -> dict[str, Any]:
    """Work on documents and contributions: questions, codebook, coding, and the findings they give."""
    run_dir, action = Path(run.directory), params["action"]
    _set(db, job_id, step=action)
    if action == "findings":
        add_analyst(run_dir, str(params["by"]))
        records = run_methods(run_dir, load_pack(study.pack_path), [params["method"]], by=params["by"])
        write_reports(run_dir, load_pack(study.pack_path))
        shutil.rmtree(run_dir / REVIEWED_DIR, ignore_errors=True)   # the review is open again
        return {"methods": {r["id"]: r.get("findings", 0) for r in records}}
    config = llm_config(db)
    if config is None:
        raise RuntimeError("no model server is configured (administration, language model)")
    client = Client(config)
    if action == "ask":
        answer = ask(Library(run_dir), client, params["question"], language=params["language"],
                     question_id=params["question_id"])
        return {"answer": answer["id"], "found": answer["found"]}
    seed = int(json.loads((run_dir / "registry.json").read_text(encoding="utf-8"))["seed"])
    if action == "propose":
        return {"codes": propose(run_dir, client, seed=seed)[1]}
    done = code_corpus(run_dir, client, seed=seed, progress=_reporter(db, job_id, "code"))
    return {k: done[k] for k in ("contributions", "coded", "not_coded")}


def _run_study(db: Database, job_id: int, run: Run, study: Study, params: dict[str, Any]) -> dict[str, Any]:
    pack = load_pack(study.pack_path)
    run_dir, vault = Path(run.directory), Path(run.vault)
    _set(db, job_id, step="prepare")
    prepared = prepare(pack, Path(study.data_dir), run_dir, vault, mode="product",
                       seed=params.get("seed"), decisions=_decisions(db, run) if pack.linkage else None)
    _keep_notes(db, run)
    add_analyst(run_dir, run.created_by)
    attach(run_dir, protocols_of(db, study.id))
    analysed: dict[str, Any] = {}
    if pack.has_registry:
        _set(db, job_id, step="analyse")
        analysed = analyse(run_dir, pack).summary
    else:                       # no list of units: nothing to explore until a planned method runs
        start_findings(run_dir, pack)
    _set(db, job_id, step="report")
    bundle = write_reports(run_dir, pack)
    _set(db, job_id, step="advise")
    advice = write_advice(pack, run_dir, Path(study.data_dir))
    summary = {"units": prepared.summary["units"], "k": analysed.get("k"),
               "findings": analysed.get("findings", {}), "tables": len(bundle.tables),
               "withheld_cells": bundle.withheld_cells, "structure_retained": bundle.structure_retained,
               "designs_feasible": sum(entry["verdict"] != "N" and entry["rank"] > 0
                                       for entry in advice["designs"])}
    with db.session() as session:
        row = session.get(Run, run.id)
        assert row is not None
        row.run_id, row.summary = prepared.summary["run_id"], json.dumps(summary)
    return summary


def _impact(db: Database, job_id: int, run: Run, study: Study, params: dict[str, Any]) -> dict[str, Any]:
    """Run the methods of the locked plan, then write the exports and reports again."""
    pack, run_dir = load_pack(study.pack_path), Path(run.directory)
    lock = run_lock(run_dir)
    if lock is None:
        raise RuntimeError("the run has no locked analysis plan")
    _set(db, job_id, step="impact")
    add_analyst(run_dir, str(params.get("by", "")))
    methods = params.get("methods") or list(dict.fromkeys(entry.method for entry in lock.plan.entries))
    records = run_methods(run_dir, pack, methods, by=params.get("by", ""), data_dir=Path(study.data_dir),
                          may_wait=True)
    _set(db, job_id, step="report")
    write_reports(run_dir, pack)
    shutil.rmtree(run_dir / REVIEWED_DIR, ignore_errors=True)   # the review is open again
    return {"methods": {r["id"]: r.get("findings", 0) for r in records}}


def _draft(db: Database, job_id: int, run: Run, study: Study, params: dict[str, Any]) -> dict[str, Any]:
    config = llm_config(db)
    if config is None:
        raise RuntimeError("no model server is configured (administration, language model)")
    pack = load_pack(study.pack_path)
    _set(db, job_id, step="draft")
    generations = draft_tasks(Path(run.directory), pack, Client(config), params.get("tasks"),
                              params.get("language", "en"),
                              include_candidates=bool(params.get("include_candidates")),
                              progress=_reporter(db, job_id, "draft"))
    return {"calls": len(generations), "drafts": sum(len(g.drafts) for g in generations),
            "fallbacks": sum(g.outcome == "fallback" for g in generations)}


def _readings(db: Database, job_id: int, run: Run, study: Study, params: dict[str, Any]) -> dict[str, Any]:
    """Texts by evaluation question: one short request by question that has results to rest on."""
    config = llm_config(db)
    if config is None:
        raise RuntimeError("no model server is configured (administration, language model)")
    pack, run_dir = load_pack(study.pack_path), Path(run.directory)
    _set(db, job_id, step="readings")
    min_cell = json.loads((run_dir / "exports" / "manifest.json").read_text(encoding="utf-8"))["min_cell"]
    done = draft_readings(run_dir, pack, Client(config), answers_of(pack, run_dir)[0], int(min_cell),
                          params.get("language", "en"), params.get("questions"),
                          may_wait=bool(params.get("may_wait")), progress=_reporter(db, job_id, "readings"))
    return {"questions": len(done), "sections": sum(len(d["drafts"]) for d in done),
            "refused": sum(d["refused_first"] for d in done),
            "errors": [d["error"] for d in done if d["error"]]}


def run_next(db: Database) -> bool:
    """Claim and run the oldest queued job. Returns False when the queue is empty."""
    with db.session() as session:
        job = session.scalar(select(Job).where(Job.status == "queued").order_by(Job.id).limit(1))
        if job is None:
            return False
        job.status = "running"
        job_id, kind, params = job.id, job.kind, json.loads(job.params)
        run = session.get(Run, job.run_pk)
        assert run is not None
        study = session.get(Study, run.study_id)
        assert study is not None
        if kind == "run":
            run.status = "running"
    try:
        work = {"run": _run_study, "impact": _impact, "texts": _texts,
                "readings": _readings}.get(kind, _draft)
        result = work(db, job_id, run, study, params)
        status, error = "done", ""
    except JobStopped:
        result, status, error = {}, "stopped", ""
    except Exception as exc:
        # Pipeline errors carry counts and names of columns, never values of a row.
        result, status, error = {}, "failed", f"{type(exc).__name__}: {exc}"[:1000]
    with db.session() as session:
        row = session.get(Job, job_id)
        assert row is not None
        row.status, row.error, row.result, row.finished_at = status, error, json.dumps(result), now()
        if kind == "run":
            target = session.get(Run, run.id)
            assert target is not None
            target.status = status
    db.audit(job_created_by(db, job_id), "system", f"job_{status}", study_id=study.id, run_pk=run.id,
             kind=kind, job=job_id)
    return True


def job_created_by(db: Database, job_id: int) -> str:
    with db.session() as session:
        job = session.get(Job, job_id)
        return job.created_by if job else "system"


class Worker:
    """One background thread that empties the queue; started with the server."""

    def __init__(self, db: Database, poll_seconds: float = 0.5) -> None:
        self.db, self.poll = db, poll_seconds
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="polisight-worker")

    def _loop(self) -> None:
        while not self._stop.is_set():
            if not run_next(self.db):
                self._stop.wait(self.poll)

    def start(self) -> None:
        # Jobs left running by a stopped server are marked failed, never silently re-run.
        with self.db.session() as session:
            for job in session.scalars(select(Job).where(Job.status.in_(("running", "stopping")))):
                job.status, job.error, job.finished_at = "failed", "interrupted by a restart", now()
                run = session.get(Run, job.run_pk)
                if run is not None and job.kind == "run":
                    run.status = "failed"
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=10)
