"""PoliSight on one computer, for one person (docs/SPEC_PHASE3.md, section 5.1)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from polisight import personal
from polisight.api.app import Settings, create_app
from polisight.cli import main
from polisight.disclosure.export import build_exports
from polisight.jobs.queue import run_next
from polisight.reports import write_reviewed_reports
from polisight.shipped import packs_dir
from polisight.store.db import EVALUATOR, AuditEvent, Database, Run, create_user, holds, roles_of
from polisight.synth import demonstration_size, generators
from polisight.validation.checklist import CHECKLIST
from polisight.validation.review import add_analyst, analysts, record_review, reviewed_findings, sign_off
from tests.conftest import REPO

pytestmark = pytest.mark.personal
HEADERS = {"X-Requested-With": "polisight"}
PASSWORD = "a-long-invented-password"
TRIAL = "reminder_letter_trial"
YES = {item: {"answer": "yes", "comment": ""} for item in CHECKLIST}


@pytest.fixture()
def desk(tmp_path: Path) -> Iterator[dict[str, Any]]:
    """The application as `polisight personal` serves it, without its window."""
    instance = personal.Instance(home=tmp_path / "home", port=8790)
    stopped: list[bool] = []
    instance.stop = lambda: stopped.append(True)
    app = create_app(Settings(home=instance.home, packs_dirs=[packs_dir()], data_roots=[tmp_path],
                              personal=True, allowed_hosts=instance.hosts, instance=instance,
                              start_worker=False, static_dir=tmp_path / "none"))
    yield {"app": app, "db": app.state.db, "instance": instance, "stopped": stopped,
           "client": TestClient(app, base_url=instance.address, headers=HEADERS)}
    app.state.db.engine.dispose()


def events(desk: dict[str, Any]) -> int:
    with desk["db"].session() as session:
        return int(session.scalar(select(func.count()).select_from(AuditEvent)))


def begin(desk: dict[str, Any], **changes: str) -> Any:
    body = {"code": desk["instance"].code, "username": "claire", "password": PASSWORD, **changes}
    return desk["client"].post("/api/personal/first-start", json=body)


# ------------------------------------------------------------------ the first start


def test_the_first_start_asks_for_the_code_and_works_once(desk: dict[str, Any]) -> None:
    client = desk["client"]
    assert client.get("/api/personal").json() == {"personal": True, "first_start": True}
    assert client.get("/api/studies").status_code == 401
    assert begin(desk, code="something else").status_code == 403         # another user of the computer
    assert begin(desk, password="short").status_code == 400
    code = desk["instance"].code
    done = begin(desk)
    assert done.is_success and done.json()["role"] == EVALUATOR
    me = client.get("/api/me").json()
    assert me["personal"] and set(me["roles"]) == {EVALUATOR, "analyst", "reviewer", "administrator"}
    assert client.get("/api/personal").json()["first_start"] is False
    assert desk["instance"].code != code
    assert begin(desk, username="other", code=code).status_code == 403   # the code was used
    assert begin(desk, username="other").status_code == 409              # and there is an account


def test_the_role_exists_on_a_personal_computer_only(tmp_path: Path, desk: dict[str, Any]) -> None:
    assert holds(EVALUATOR, "analyst") and holds(EVALUATOR, "reviewer")
    assert not holds(EVALUATOR, "decision_maker")
    assert not holds("analyst", "reviewer") and roles_of("reviewer") == ["reviewer"]
    server = create_app(Settings(home=tmp_path / "server", start_worker=False, static_dir=tmp_path / "none"))
    db: Database = server.state.db
    with pytest.raises(ValueError, match="role must be one of"):
        create_user(db, "claire", EVALUATOR, PASSWORD)
    create_user(db, "admin", "administrator", PASSWORD)
    client = TestClient(server, headers=HEADERS)
    assert client.post("/api/auth/login", json={"username": "admin", "password": PASSWORD}).is_success
    assert client.post("/api/admin/users", json={
        "username": "claire", "role": EVALUATOR, "password": PASSWORD}).status_code == 400
    created = client.post("/api/admin/users", json={
        "username": "paul", "role": "analyst", "password": PASSWORD}).json()
    assert client.patch(f"/api/admin/users/{created['id']}", json={"role": EVALUATOR}).status_code == 400
    # No route of the personal mode, on a server.
    assert client.get("/api/personal").json() == {"personal": False}
    for path in ("first-start", "demonstration", "stop"):
        assert client.post(f"/api/personal/{path}", json={}).status_code in {404, 405}
    db.engine.dispose()


def test_only_this_computer_is_answered(desk: dict[str, Any]) -> None:
    """A page of another site that makes its own name point to this computer is refused."""
    for host in ("evil.example", "evil.example:8790", "127.0.0.1:9999", "localhost"):
        assert desk["client"].get("/api/personal", headers={"host": host}).status_code == 421, host
    for host in ("127.0.0.1:8790", "localhost:8790"):
        assert desk["client"].get("/api/personal", headers={"host": host}).is_success


# ------------------------------------------------------------------ one person, from the files to the report


def test_one_person_goes_from_a_demonstration_to_a_report_that_says_so(desk: dict[str, Any]) -> None:
    begin(desk)
    client = desk["client"]
    about = client.get("/api/personal/computer").json()
    assert about["home"] == str(desk["instance"].home)
    assert about["demonstrations"][0]["id"] == TRIAL                    # the shortest study is offered first
    assert client.post("/api/personal/demonstration", json={"pack": "none"}).status_code == 400
    run = client.post("/api/personal/demonstration", json={"pack": TRIAL, "lang": "fr"}).json()["run"]
    path = f"/api/runs/{run}"

    def listed() -> dict[str, Any]:
        study = client.get("/api/studies").json()[-1]
        assert study["title"] == "Essai randomisé d'une lettre de rappel fiscal (fictif) · données inventées"
        row: dict[str, Any] = study["runs"][-1]
        return row

    assert listed()["stage"] is None                                    # not finished
    assert run_next(desk["db"])
    assert listed()["stage"]["next"] == "lock_plan" and client.get(path).json()["stage"]["plan"] == "open"
    assert client.post(f"/api/runs/{run}/plan").is_success
    before = events(desk)
    assert listed()["stage"]["next"] == "wait"
    assert events(desk) == before                                       # a page that waits fills no audit log
    assert run_next(desk["db"])
    # The list counts the results of the plan too.
    row, found = listed(), client.get(f"{path}/findings").json()["findings"]
    assert row["findings"] == len(found) and row["stage"]["next"] == "decide"
    assert row["stage"]["pending"] == sum(f["status"] == "candidate" for f in found) > 3
    assert client.get(path).json()["same_person"] is None               # nothing is accepted yet
    for finding in client.get(f"{path}/findings").json()["findings"]:
        if finding["status"] == "candidate":
            assert client.post(f"{path}/findings/{finding['id']}/review", json={
                "decision": "accepted", "checklist": YES if finding.get("impact") else None}).is_success
    assert listed()["stage"]["next"] == "sign_off"
    assert client.post(f"{path}/signoff").is_success
    overview = client.get(path).json()
    assert overview["stage"]["next"] == "read"
    assert overview["same_person"]["people"] == ["claire"]
    assert len(overview["same_person"]["findings"]) == overview["same_person"]["accepted"] > 3
    with desk["db"].session() as session:
        directory = Path(session.get(Run, run).directory)
    said = {"en": "Analysis and review by the same person: claire. Nobody else has checked these results.",
            "fr": "Analyse et relecture par la même personne : claire. Personne d&#x27;autre n&#x27;a "}
    for lang, text in said.items():
        assert text in (directory / "reviewed" / f"report_{lang}.html").read_text("utf-8")
    from docx import Document

    word = "\n".join(p.text for p in Document(str(directory / "reviewed" / "report_en.docx")).paragraphs)
    assert said["en"] in word
    # A colleague reviews some of them on the same computer: the mention goes for these.
    assert client.post("/api/admin/users", json={
        "username": "paul", "role": "reviewer", "password": PASSWORD}).is_success
    colleague = TestClient(desk["app"], base_url=desk["instance"].address, headers=HEADERS)
    assert colleague.post("/api/auth/login", json={
        "username": "paul", "password": PASSWORD}).is_success
    everything = overview["same_person"]["findings"]
    assert colleague.post(f"{path}/findings/{everything[0]}/review",
                          json={"decision": "accepted"}).is_success
    assert colleague.post(f"{path}/signoff").is_success
    now = client.get(path).json()["same_person"]
    assert now["findings"] == everything[1:] and now["accepted"] == len(everything)
    text = (directory / "reviewed" / "report_en.html").read_text("utf-8")
    assert f"for {len(everything) - 1} of the {len(everything)} accepted results" in text
    assert colleague.post("/api/personal/demonstration", json={"pack": TRIAL}).status_code == 403


def test_the_mention_follows_names_on_the_command_line_too(studies: dict[str, dict[str, Any]],
                                                           tmp_path: Path) -> None:
    """The author of the locked plan is an analyst, whatever the way the study was made."""
    study, run = studies[TRIAL], tmp_path / "run"
    shutil.copytree(study["run"], run)
    assert analysts(run) == {"analyst"}                                  # who locked the plan
    add_analyst(run, "Claire")
    assert analysts(run) == {"analyst", "Claire"}
    for finding in reviewed_findings(run)["findings"]:
        if finding["status"] == "candidate":
            record_review(run, finding["id"], "accepted", "claire ",
                          checklist=YES if finding.get("impact") else None)
    sign_off(run, "claire")
    assert reviewed_findings(run)["same_person"]["people"] == ["claire"]
    write_reviewed_reports(run, study["pack"], formats=["html"])
    report = (run / "reviewed" / "report_en.html").read_text("utf-8")
    assert "Analysis and review by the same person" in report
    first = reviewed_findings(run)["same_person"]["findings"][0]
    record_review(run, first, "accepted", "Paul")
    assert first not in reviewed_findings(run)["same_person"]["findings"]
    assert build_exports(run, study["pack"], write=False).same_person is None     # reports before the review


# ------------------------------------------------------------------ the program


def test_the_folder_is_in_the_profile(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    assert personal.default_home() == tmp_path / "Local" / "PoliSight"
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    assert personal.default_home() == tmp_path / "share" / "polisight"


def _get(address: str) -> Any:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(address, timeout=5) as response:
        return json.loads(response.read())


def test_the_program_starts_once_and_stops_from_the_application(tmp_path: Path) -> None:
    home = tmp_path / "home"
    command = [sys.executable, "-m", "polisight.cli", "personal", "--home", str(home), "--no-browser"]
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}
    program = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                               encoding="utf-8", env=env)
    try:
        address, deadline = None, time.monotonic() + 60
        while address is None and time.monotonic() < deadline and program.poll() is None:
            time.sleep(0.2)
            address = personal.already_running(home)
        assert address is not None
        assert _get(f"{address}/api/personal") == {"personal": True, "first_start": True}
        again = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", env=env,
                               timeout=60)
        assert again.returncode == 0 and "already running" in again.stdout and address in again.stdout
        # The one way in is the address that the window shows.
        said = ""
        assert program.stdout is not None
        while "welcome/" not in said:
            said += program.stdout.readline()
        code = said.split("welcome/")[1].split()[0]
        client = _Browser(address)
        assert client.post("/api/personal/first-start", code=code, username="claire",
                           password=PASSWORD) == 200
        assert client.post("/api/personal/stop") == 200
        assert program.wait(timeout=30) == 0
        assert personal.already_running(home) is None and not (home / personal.RUNNING).exists()
    finally:
        if program.poll() is None:
            program.kill()
        program.wait(timeout=30)
        if program.stdout is not None:
            program.stdout.close()


class _Browser:
    """Requests with the cookie of the session, on the loopback address only."""

    def __init__(self, address: str) -> None:
        import http.cookiejar

        self.address = address
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def post(self, path: str, **body: str) -> int:
        request = urllib.request.Request(
            self.address + path, data=json.dumps(body).encode(), method="POST",
            headers={**HEADERS, "Content-Type": "application/json"})
        with self.opener.open(request, timeout=10) as response:
            return int(response.status)


def test_the_browser_opens_once_the_program_answers(monkeypatch: pytest.MonkeyPatch) -> None:
    opened: list[str] = []
    answers = iter([False, False, True])
    monkeypatch.setattr(personal, "_answers", lambda address: next(answers))
    monkeypatch.setattr(personal.webbrowser, "open", lambda page: opened.append(page) is None)
    assert personal._open_when_ready("http://127.0.0.1:1", "page") and opened == ["page"]
    monkeypatch.setattr(personal, "_answers", lambda address: False)
    assert not personal._open_when_ready("http://127.0.0.1:1", "page", seconds=0.0) and opened == ["page"]


def test_a_forgotten_password_is_replaced_on_the_computer(desk: dict[str, Any], capsys: Any,
                                                          monkeypatch: pytest.MonkeyPatch) -> None:
    begin(desk)
    home = str(desk["instance"].home)
    monkeypatch.setenv("POLISIGHT_PASSWORD", "another-long-password")
    assert main(["personal", "--home", home, "--new-password", "nobody"]) == 2
    assert main(["personal", "--home", home, "--new-password", "claire"]) == 0
    assert "another-long-password" not in capsys.readouterr().out
    client = desk["client"]
    assert client.get("/api/me").status_code == 401                      # sessions are closed
    assert client.post("/api/auth/login", json={
        "username": "claire", "password": PASSWORD}).status_code == 401
    assert client.post("/api/auth/login", json={
        "username": "claire", "password": "another-long-password"}).is_success
    assert main(["personal", "--home", home + "-none", "--new-password", "claire"]) == 2


def test_the_shipped_packs_are_found_without_the_repository(tmp_path: Path) -> None:
    """An installed copy finds its own packs. The wheel itself is built and tried by `tools/smoke_personal.py`
    in the integration: this environment has no build tool."""
    assert packs_dir() == REPO / "packs"
    installed = tmp_path / "lib" / "polisight"
    shutil.copytree(REPO / "src" / "polisight", installed, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(REPO / "packs", installed / "shipped_packs")
    code = "from polisight.shipped import packs_dir; print(packs_dir())"
    done = subprocess.run([sys.executable, "-c", code], cwd=tmp_path, check=True, capture_output=True,
                          text=True, env={**os.environ, "PYTHONPATH": str(tmp_path / "lib")})
    assert Path(done.stdout.strip()).resolve() == (installed / "shipped_packs").resolve()


def test_a_demonstration_has_the_size_that_its_study_was_invented_for() -> None:
    """A study on places compares each with all the others: with 1,000 of them, it took seven minutes."""
    sizes = {name: demonstration_size(name) for name in generators()}
    assert sizes["clean_air_regulation"] == 40 and max(sizes.values()) == 1000
    assert demonstration_size("clean_air_regulation", 300) == 40 and demonstration_size(TRIAL, 300) == 300
