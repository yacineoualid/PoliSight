"""End-to-end browser test of the demonstration study, in English and French (milestone 5).

The server runs here, on synthetic data, with the stub model server; a headless browser
drives the built interface (`web/e2e/demo.cjs`). The test is skipped when Node, Playwright
or the built interface is missing: build it with `npm ci && npm run build` in `web/`.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from polisight import personal
from polisight.advisor.advise import write_advice
from polisight.core.pack import load_pack
from polisight.library.answers import ask
from polisight.library.store import Library
from polisight.llm.client import Client, LLMConfig
from polisight.llm.stub import StubServer
from polisight.methods.runner import run_methods
from polisight.prep.pipeline import prepare
from polisight.qualitative.agreement import read_sample, write_sample
from polisight.qualitative.codebook import approve
from polisight.qualitative.coding import code_corpus
from polisight.reports import write_reports
from polisight.synth import generate
from polisight.synth.dz_startup_label import SyntheticStudy
from polisight.validation.checklist import CHECKLIST
from polisight.validation.review import add_analyst, record_review, reviewed_findings, sign_off
from tests.conftest import PACK_DIR, REPO
from tests.test_qualitative import fill

SCRIPT = REPO / "web" / "e2e" / "demo.cjs"
STATIC = REPO / "src" / "polisight" / "api" / "static"
PASSWORD = "synthetic-password-1"

pytestmark = pytest.mark.e2e


def _playwright_available(node: str) -> bool:
    done = subprocess.run([node, "-e", "require('playwright')"], cwd=SCRIPT.parent, capture_output=True)
    return done.returncode == 0


def _node() -> str:
    """Node, when the interface is built and a browser can drive it. In CI, a skip is a failure."""
    node = shutil.which("node")
    required = os.environ.get("POLISIGHT_REQUIRE_E2E") == "1"      # set by CI: a skip there is a failure
    if node is None or not (STATIC / "index.html").is_file():
        assert not required, "the interface is not built"
        pytest.skip("needs Node and the built interface (npm ci && npm run build in web/)")
    if not _playwright_available(node):
        assert not required, "Playwright is not installed"
        pytest.skip("needs Playwright (npm ci in web/e2e, then npx playwright install chromium)")
    return node


def _drive(script: str, tmp_path: Path, data: list[Path], runs: list[tuple[Path, Path]] | None = None
           ) -> dict[str, Any]:
    """Serve an instance on synthetic data and run a browser script against it. `runs` are runs made on
    the command line (pack, run directory), registered in the instance before it is driven."""
    node = _node()
    import uvicorn

    from polisight.api.app import Settings, create_app
    from polisight.store.db import Run, Study, create_user

    app = create_app(Settings(home=tmp_path / "home", packs_dirs=[PACK_DIR.parent],
                              data_roots=data))
    for name, role in (("admin", "administrator"), ("analyst", "analyst"), ("reviewer", "reviewer"),
                       ("decider", "decision_maker")):
        create_user(app.state.db, name, role, PASSWORD)
    for number, (folder, run) in enumerate(runs or [], start=1):
        with app.state.db.session() as session:
            session.add(Study(id=number, title=folder.name, pack_path=str(folder), pack_id=folder.name,
                              data_dir=str(data[0]), created_by="analyst"))
            session.flush()
            session.add(Run(study_id=number, directory=str(run), vault="", status="done",
                            created_by="analyst"))
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning",
                                           access_log=False))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 20
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    assert server.started
    shots = os.environ.get("POLISIGHT_E2E_SHOTS", "")
    try:
        with StubServer(ollama=True) as stub:
            env = {**os.environ, "BASE_URL": f"http://127.0.0.1:{port}", "DATA_DIR": str(data[0]),
                   **{f"DATA_DIR_{i}": str(path) for i, path in enumerate(data[1:], start=2)},
                   "PASSWORD": PASSWORD, "STUB_URL": stub.base_url, "SHOTS": shots}
            done = subprocess.run([node, str(SCRIPT.parent / script)], cwd=SCRIPT.parent, env=env,
                                  capture_output=True, text=True, timeout=900)
    finally:
        server.should_exit = True
        thread.join(timeout=20)
        app.state.db.engine.dispose()
    assert done.returncode == 0, done.stderr[-3000:]
    summary: dict[str, Any] = json.loads(done.stdout.strip().splitlines()[-1])
    assert summary["ok"] and summary["foreign_requests"] == 0 and summary["page_errors"] == 0
    return summary


def test_demonstration_study_in_the_browser(synthetic: SyntheticStudy, tmp_path: Path) -> None:
    assert _drive("demo.cjs", tmp_path, [synthetic.out_dir])["steps"] >= 30


def test_effects_in_the_browser(tmp_path: Path) -> None:
    """A plan is locked and run, an effect is reviewed, a result that is not credible is shown, and
    three studies without a list of units show the chart of their design. A simulation and, once their
    effect is accepted, cost results are shown."""
    data = [generate(pack, tmp_path / pack, n_units=units, seed=42).out_dir
            for pack, units in (("reminder_letter_trial", 1200), ("training_jobseekers", 700),
                                ("school_meals_rollout", 200), ("study_grant_threshold", 2000),
                                ("clean_air_regulation", 40))]
    assert _drive("effects.cjs", tmp_path, data)["steps"] >= 26


def test_texts_in_the_browser(tmp_path: Path) -> None:
    """What a document says is shown with its words and their place; a theme with its agreement."""
    air, meals = PACK_DIR.parent / "clean_air_regulation", PACK_DIR.parent / "school_meals_rollout"
    data = [generate(folder.name, tmp_path / folder.name, n_units=24, seed=42).out_dir
            for folder in (air, meals)]
    runs = [(folder, tmp_path / f"run-{folder.name}") for folder in (air, meals)]
    for (folder, run), source in zip(runs, data, strict=True):
        prepare(load_pack(folder), source, run, tmp_path / f"vault-{folder.name}")
    with StubServer(ollama=True) as stub:
        client = Client(LLMConfig(stub.base_url, "stub"))
        library = Library(runs[0][1])
        answer = ask(library, client, "Who carries out the controls?", question_id="EQ1")
        library.keep(answer["id"], "analyst")
        approve(runs[1][1], meals / "codebook.yaml", "analyst")
        code_corpus(runs[1][1], client, seed=42)
    write_sample(runs[1][1], seed=42)
    fill(runs[1][1], {"attendance": 60})                       # the person reads this code otherwise
    read_sample(runs[1][1], "person")
    for (folder, run), method in zip(runs, ("library.documents", "qualitative.themes"), strict=True):
        run_methods(run, load_pack(folder), [method])
        write_reports(run, load_pack(folder), formats=["html"])
    write_advice(load_pack(air), runs[0][1])
    write_reports(runs[0][1], load_pack(air), formats=["html"])
    assert _drive("texts.cjs", tmp_path, data, runs)["steps"] >= 26


def test_the_text_of_a_question_in_the_browser(studies: dict[str, dict[str, Any]], tmp_path: Path) -> None:
    """Written by PoliSight, drafted by the model, decided on by a reviewer, read by a decision-maker."""
    folder, run = PACK_DIR.parent / "reminder_letter_trial", tmp_path / "run"
    shutil.copytree(studies[folder.name]["run"], run)
    for finding in reviewed_findings(run)["findings"]:
        if finding["status"] == "candidate":
            yes = {item: {"answer": "yes", "comment": ""} for item in CHECKLIST}
            record_review(run, finding["id"], "accepted", "reviewer",
                          checklist=yes if finding.get("impact") else None)
    sign_off(run, "reviewer")
    assert _drive("readings.cjs", tmp_path, [tmp_path], [(folder, run)])["steps"] >= 18


def test_one_person_on_their_own_computer_in_the_browser(tmp_path: Path) -> None:
    """The real program, from its first start to its last click."""
    node, window = _node(), tmp_path / "window.txt"
    with window.open("w", encoding="utf-8") as out:
        program = subprocess.Popen(
            [sys.executable, "-m", "polisight.cli", "personal", "--home", str(tmp_path / "home"),
             "--no-browser"], stdout=out, stderr=subprocess.STDOUT,
            env={**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"})
        try:
            deadline = time.monotonic() + 60
            while personal.already_running(tmp_path / "home") is None:
                assert program.poll() is None and time.monotonic() < deadline, window.read_text("utf-8")
                time.sleep(0.2)
            address = next(x for x in window.read_text("utf-8").split() if "/#/welcome/" in x)
            done = subprocess.run(
                [node, str(SCRIPT.parent / "personal.cjs")], cwd=SCRIPT.parent, capture_output=True,
                text=True, timeout=600, env={**os.environ, "WELCOME_URL": address,
                                  "SHOTS": os.environ.get("POLISIGHT_E2E_SHOTS", "")})
            assert done.returncode == 0, done.stderr[-3000:]
            summary = json.loads(done.stdout.strip().splitlines()[-1])
            assert summary["ok"] and summary["steps"] >= 12
            assert program.wait(timeout=30) == 0
        finally:
            if program.poll() is None:
                program.kill()
                program.wait(timeout=30)


def test_a_language_model_is_installed_from_the_browser(tmp_path: Path) -> None:
    """PoliSight and its assistant, two programs: from no model to a verdict, by download then by USB key.
    The sites and the engine are stand-ins (tests/local_sites.py, tests/fake_engine.py)."""
    node, home, programs = _node(), tmp_path / "home", []
    shots = os.environ.get("POLISIGHT_E2E_SHOTS", "")
    environment = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8",
                   "PYTHONPATH": str(REPO)}

    def begin(name: str, *command: str) -> str:
        window = tmp_path / f"{name}.txt"
        with window.open("w", encoding="utf-8") as out:
            programs.append(subprocess.Popen([sys.executable, *command], stdout=out, stderr=subprocess.STDOUT,
                                             cwd=REPO, env=environment))
        deadline = time.monotonic() + 60
        while not (found := [x for x in window.read_text("utf-8").split() if "/#/" in x]):
            assert programs[-1].poll() is None and time.monotonic() < deadline, window.read_text("utf-8")
            time.sleep(0.2)
        return found[0]

    try:
        address = begin("polisight", "-m", "polisight.cli", "personal", "--home", str(home), "--no-browser")
        helper = begin("assistant", str(REPO / "tests" / "serve_assistant.py"), str(home),
                       str(tmp_path / "stand-ins"))
        done = subprocess.run(
            [node, str(SCRIPT.parent / "setup.cjs")], cwd=SCRIPT.parent, capture_output=True, text=True,
            timeout=300, env={**os.environ, "WELCOME_URL": address, "ASSISTANT_URL": helper,
                              "KEY": str(tmp_path / "key"), "SHOTS": shots})
        assert done.returncode == 0, done.stderr[-3000:]
        summary = json.loads(done.stdout.strip().splitlines()[-1])
        assert summary["ok"] and summary["steps"] >= 14
        assert [program.wait(timeout=30) for program in programs] == [0, 0]
    finally:
        for program in programs:
            if program.poll() is None:
                program.kill()
                program.wait(timeout=30)


def test_a_study_is_created_and_worked_on_in_the_browser(tmp_path: Path) -> None:
    """From an upload to an effect without a file of declarations, then the plan editor, unmatched names,
    the coding of contributions and the documents."""
    data = tmp_path / "files"
    data.mkdir()
    letter = generate("reminder_letter_trial", tmp_path / "letter", n_units=1200, seed=42).out_dir
    shutil.copy(next(letter.glob("*.csv")), data / "trial.csv")
    firms = [f"Atelier {chr(65 + i)}{chr(75 + i % 9)}" for i in range(24)]
    pd.DataFrame({"Company": firms, "Size": [i % 7 for i in range(24)],
                  "Sector": ["A", "B"] * 12}).to_csv(data / "firms.csv", index=False)
    pd.DataFrame({"Holder": ["Attelier AK", "Boulangerie", *firms[2:]],
                  "Aid": range(24)}).to_csv(data / "aid.csv", index=False)
    said = ["The queue was long at noon, we were waiting for our turn",
            "My child likes the soup and the bread",
            "The kitchen is clean and people are kind", "We wait in line for half an hour every day"]
    voices = pd.DataFrame({"Number": range(60), "Who": ["Parent", "Teacher"] * 30, "Language": ["en"] * 60,
                           "Answer": [f"{said[i % 4]}, class {i}" for i in range(60)]})
    voices.to_csv(data / "voices.csv", index=False)
    (data / "circular.html").write_text(
        "<html><title>Circular on meals</title><h2>Article 2</h2>"
        "<p>The meals are prepared by the municipal kitchen every morning.</p></html>")
    (data / "guide.txt").write_text(
        "Guide for schools\n\nThe register of pupils is kept by the head teacher.\n")
    assert _drive("workbench.cjs", tmp_path, [data])["steps"] >= 20


def test_an_evaluation_is_planned_then_receives_its_data_in_the_browser(tmp_path: Path) -> None:
    """Two versions compared, a protocol sealed and amended, the file added, and what changed since."""
    data = tmp_path / "files"
    data.mkdir()
    letter = generate("reminder_letter_trial", tmp_path / "letter", n_units=1200, seed=42).out_dir
    shutil.copy(next(letter.glob("*.csv")), data / "trial.csv")
    assert _drive("planning.cjs", tmp_path, [data])["steps"] >= 15


def test_a_review_goes_to_another_computer_and_back(studies: dict[str, dict[str, Any]],
                                                    tmp_path: Path) -> None:
    """Two installations, each with its own person: a file goes from one to the other, and an answer back."""
    node = _node()
    import uvicorn

    from polisight.api.app import Settings, create_app
    from polisight.store.db import EVALUATOR, Run, Study, create_user

    name, run = "reminder_letter_trial", tmp_path / "run"
    shutil.copytree(studies[name]["run"], run)
    add_analyst(run, "ada")
    for finding in reviewed_findings(run)["findings"]:                 # reviewed by the analyst alone
        if finding["status"] == "candidate":
            record_review(run, finding["id"], "accepted", "ada", checklist={
                item: {"answer": "yes"} for item in CHECKLIST} if finding.get("impact") else None)
    sign_off(run, "ada")
    servers, addresses = [], []
    for person in ("ada", "grace"):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        home = tmp_path / person
        app = create_app(Settings(home=home, packs_dirs=[PACK_DIR.parent], personal=True, start_worker=False,
                                  instance=personal.Instance(home=home, port=port)))
        create_user(app.state.db, person, EVALUATOR, PASSWORD, personal=True)
        if person == "ada":
            with app.state.db.session() as session:
                session.add(Study(id=1, title="Reminder letters (fictional)", pack_id=name,
                                  pack_path=str(PACK_DIR.parent / name), data_dir="", created_by="ada"))
                session.flush()
                session.add(Run(id=1, study_id=1, directory=str(run), vault="", status="done",
                                created_by="ada"))
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
        threading.Thread(target=server.run, daemon=True).start()
        servers.append(server)
        addresses.append(f"http://127.0.0.1:{port}")
    try:
        deadline = time.monotonic() + 20
        while not all(server.started for server in servers) and time.monotonic() < deadline:
            time.sleep(0.05)
        done = subprocess.run(
            [node, str(SCRIPT.parent / "exchange.cjs")], cwd=SCRIPT.parent, capture_output=True, text=True,
            timeout=300, env={**os.environ, "ADA_URL": addresses[0], "GRACE_URL": addresses[1],
                              "PASSWORD": PASSWORD, "FILES": str(tmp_path),
                              "SHOTS": os.environ.get("POLISIGHT_E2E_SHOTS", "")})
        assert done.returncode == 0, done.stderr[-3000:]
        assert json.loads(done.stdout.strip().splitlines()[-1])["steps"] >= 12
    finally:
        for server in servers:
            server.should_exit = True
    page = (run / "reviewed" / "report_fr.html").read_text("utf-8")
    assert "depuis un autre ordinateur" in page and "même personne" not in page


def test_what_is_taken_away_and_brought_in_the_browser(studies: dict[str, dict[str, Any]],
                                                       tmp_path: Path) -> None:
    """Pictures and tables carry their source and their state; a file of SPSS becomes a study."""
    pytest.importorskip("pyreadstat")
    from openpyxl import load_workbook

    from tests.test_formats import SHORT, TRIAL, save

    files, runs = tmp_path / "files", []
    files.mkdir()
    for name in ("reminder_letter_trial", "training_jobseekers", "clean_air_regulation"):
        runs.append((PACK_DIR.parent / name, tmp_path / name))
        shutil.copytree(studies[name]["run"], tmp_path / name)
    reviewed = tmp_path / TRIAL
    for finding in reviewed_findings(reviewed)["findings"]:
        if finding["status"] == "candidate":
            yes = {item: {"answer": "yes", "comment": ""} for item in CHECKLIST}
            record_review(reviewed, finding["id"], "accepted", "reviewer",
                          checklist=yes if finding.get("impact") else None)
    sign_off(reviewed, "reviewer")
    register = pd.read_csv(next(generate(TRIAL, tmp_path / "source", n_units=300, seed=5).out_dir.glob(
        "*.csv"))).rename(columns=SHORT)
    register["turnover"] = register["turnover"].astype(float).mask(register.index % 40 == 7)
    save(register, files / "register.sav")
    assert _drive("takeaway.cjs", tmp_path, [files], runs)["steps"] >= 16
    said = {name: load_workbook(files / f"{name}.xlsx") for name in ("reviewed", "open", "decider")}
    assert "Signed off by reviewer" in str(said["reviewed"].worksheets[0]["B5"].value)
    assert "Non relu" in str(said["open"].worksheets[0]["B5"].value)
    status = {row[1] for row in said["decider"]["Results"].iter_rows(min_row=2, values_only=True)}
    assert status == {"accepted by a reviewer"}
    assert len({row[1] for row in said["reviewed"]["Results"].iter_rows(min_row=2, values_only=True)}) > 1
