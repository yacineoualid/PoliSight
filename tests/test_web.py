"""Milestone 5: web application, roles, audit log, expert review, run comparison.

The API is exercised in process, on synthetic data. Jobs are run synchronously with
`run_next` so that the tests do not depend on the timing of the worker thread.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, update
from sqlalchemy.exc import DatabaseError

from polisight.api.app import Settings, create_app
from polisight.jobs.queue import run_next
from polisight.llm.stub import StubServer
from polisight.store.db import AuditEvent, Database, Login, User, create_user, verify_password
from polisight.synth.dz_startup_label import SyntheticStudy
from tests.conftest import PACK_DIR, REPO

PASSWORD = "synthetic-password-1"
HEADERS = {"X-Requested-With": "polisight"}
ROLES = ("administrator", "analyst", "reviewer", "decision_maker")


@dataclass
class Instance:
    db: Database
    home: Path
    clients: dict[str, TestClient]
    study: int
    runs: list[int]

    def __getitem__(self, role: str) -> TestClient:
        return self.clients[role]


def _login(app: Any, name: str) -> TestClient:
    client = TestClient(app, headers=HEADERS)
    assert client.post("/api/auth/login", json={"username": name, "password": PASSWORD}).status_code == 200
    return client


@pytest.fixture(scope="module")
def web(synthetic: SyntheticStudy, tmp_path_factory: pytest.TempPathFactory) -> Iterator[Instance]:
    """An instance with one account per role, one study and two finished runs of it."""
    home = tmp_path_factory.mktemp("web")
    app = create_app(Settings(home=home, packs_dirs=[PACK_DIR.parent], data_roots=[synthetic.out_dir],
                              start_worker=False, static_dir=home / "no-static"))
    db: Database = app.state.db
    for role in ROLES:
        create_user(db, role, role, PASSWORD)
    clients = {role: _login(app, role) for role in ROLES}
    analyst = clients["analyst"]
    created = analyst.post("/api/studies", json={"title": "Synthetic study", "pack": "dz_startup_label",
                                                 "data_dir": str(synthetic.out_dir)})
    assert created.status_code == 200, created.text
    study = created.json()["id"]
    runs = []
    for seed in (None, 11):
        started = analyst.post(f"/api/studies/{study}/runs", json={"seed": seed}).json()
        assert run_next(db)
        job = analyst.get(f"/api/jobs/{started['job']}").json()
        assert job["status"] == "done", job["error"]
        runs.append(started["run"])
    yield Instance(db, home, clients, study, runs)
    db.engine.dispose()


def _actions(web: Instance) -> list[tuple[str, str, dict[str, Any]]]:
    with web.db.session() as session:
        return [(e.actor, e.action, json.loads(e.detail))
                for e in session.scalars(select(AuditEvent).order_by(AuditEvent.id))]


# ---- accounts and sessions --------------------------------------------------------------


def test_sign_in_is_required_and_passwords_are_hashed(web: Instance) -> None:
    app = web["analyst"].app
    anonymous = TestClient(app, headers=HEADERS)
    for path in ("/api/me", "/api/studies", f"/api/runs/{web.runs[0]}", "/api/admin/users"):
        assert anonymous.get(path).status_code == 401, path
    with web.db.session() as session:
        user = session.scalar(select(User).where(User.username == "analyst"))
        assert user is not None
        tokens = [login.token_hash for login in session.scalars(select(Login))]
    assert PASSWORD not in user.password and user.password.startswith("scrypt$")
    assert verify_password(PASSWORD, user.password) and not verify_password(PASSWORD + "x", user.password)
    cookie = web["analyst"].cookies.get("polisight_session")
    assert cookie and cookie not in tokens      # the database holds a hash of the session token


def test_state_changing_requests_need_the_application_header(web: Instance) -> None:
    """A form posted from another site carries the cookie at most, never this header."""
    bare = TestClient(web["analyst"].app)
    bare.cookies.set("polisight_session", web["analyst"].cookies.get("polisight_session") or "")
    assert bare.get("/api/me").status_code == 200
    refused = bare.post("/api/studies", json={"title": "x", "pack": "dz_startup_label", "data_dir": "/"})
    assert refused.status_code == 403
    response = bare.get("/api/me")
    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert response.headers["cache-control"] == "no-store"
    assert "samesite=strict" in web["analyst"].post(
        "/api/auth/login", json={"username": "analyst", "password": PASSWORD}).headers["set-cookie"].lower()


def test_repeated_failures_lock_the_account(web: Instance) -> None:
    create_user(web.db, "locked", "analyst", PASSWORD)
    client = TestClient(web["analyst"].app, headers=HEADERS)
    for _ in range(5):
        assert client.post("/api/auth/login", json={"username": "locked", "password": "wrong"}) \
            .status_code == 401
    assert client.post("/api/auth/login", json={"username": "locked", "password": PASSWORD}) \
        .status_code == 429
    assert ("locked", "login_locked", {}) in _actions(web)


def test_administrator_manages_accounts_and_sees_no_study(web: Instance) -> None:
    admin = web["administrator"]
    for path in ("/api/studies", f"/api/runs/{web.runs[0]}", f"/api/runs/{web.runs[0]}/findings",
                 f"/api/runs/{web.runs[0]}/tables/segment_stock", "/api/packs"):
        assert admin.get(path).status_code == 403, path
    for role in ("analyst", "reviewer", "decision_maker"):
        assert web[role].get("/api/admin/users").status_code == 403
        assert web[role].get("/api/admin/audit").status_code == 403
    assert admin.post("/api/admin/users", json={"username": "short", "role": "analyst",
                                                "password": "short"}).status_code == 400
    made = admin.post("/api/admin/users", json={"username": "second.reviewer", "role": "reviewer",
                                                "password": PASSWORD}).json()
    other = _login(admin.app, "second.reviewer")
    assert other.get("/api/me").json()["role"] == "reviewer"
    assert admin.patch(f"/api/admin/users/{made['id']}", json={"active": False}).json()["active"] is False
    assert other.get("/api/me").status_code == 401          # the open session is closed at once
    own = admin.get("/api/me").json()["id"]
    assert admin.patch(f"/api/admin/users/{own}", json={"active": False}).status_code == 400


# ---- zones --------------------------------------------------------------------------------


def test_study_set_up_reads_declared_directories_only(web: Instance, tmp_path: Path) -> None:
    analyst = web["analyst"]
    outside = analyst.post("/api/studies", json={"title": "x", "pack": "dz_startup_label",
                                                 "data_dir": str(tmp_path)})
    assert outside.status_code == 400 and "data root" in outside.json()["detail"]
    relative = analyst.post("/api/studies", json={"title": "x", "pack": "dz_startup_label",
                                                  "data_dir": "../.."})
    assert relative.status_code == 400
    assert analyst.post("/api/studies", json={"title": "x", "pack": "nope",
                                              "data_dir": str(tmp_path)}).status_code == 400
    assert web["reviewer"].post("/api/studies", json={"title": "x", "pack": "dz_startup_label",
                                                      "data_dir": str(tmp_path)}).status_code == 403


def test_api_serves_released_content_only(web: Instance) -> None:
    """Every table the API returns is the file that passed the disclosure gate, cell for cell."""
    import pandas as pd

    analyst, run = web["analyst"], web.runs[0]
    overview = analyst.get(f"/api/runs/{run}").json()
    assert overview["min_cell"] == 5 and overview["tables"] and overview["summary"]["units"] == 700
    exports = web.home / "runs" / f"study-{web.study}" / f"run-{run}" / "exports"
    for name in overview["tables"]:
        body = analyst.get(f"/api/runs/{run}/tables/{name}").json()
        frame = pd.read_csv(exports / "tables" / f"{name}.csv")
        assert body["columns"] == list(frame.columns) and len(body["rows"]) == len(frame)
        for column in body["counts"]:
            values = [row[column] for row in body["rows"] if row.get(column) is not None]
            assert all(value == 0 or value >= 5 for value in values), (name, column)
    for bad in ("units", "..%2F..%2Fregistry", "Segment_Stock"):
        assert analyst.get(f"/api/runs/{run}/tables/{bad}").status_code == 404
    assert analyst.get(f"/api/runs/{run}/reports/..%2Fmanifest.json").status_code == 404
    # No route serves the store, the vault or a result file of zone B.
    for path in ("/runs/study-1/run-1/store/units.parquet", "/api/runs/1/store", "/polisight.db",
                 "/vaults/study-1/run-1/key"):
        response = analyst.get(path)
        assert response.status_code in {404, 503}, path
    findings = analyst.get(f"/api/runs/{run}/findings").json()["findings"]
    assert findings and all("provenance" not in finding for finding in findings)
    assert web["reviewer"].get(f"/api/runs/{run}/quality").status_code == 403    # the journal is zone B


# ---- expert review ------------------------------------------------------------------------


def test_review_validates_and_sign_off_opens_the_run(web: Instance) -> None:
    analyst, reviewer, decider = web["analyst"], web["reviewer"], web["decision_maker"]
    run = web.runs[0]
    assert decider.get("/api/studies").json() == []                     # nothing signed off yet
    assert decider.get(f"/api/runs/{run}").status_code == 403
    assert analyst.post(f"/api/runs/{run}/findings/F-0001/review",
                        json={"decision": "accepted"}).status_code == 403   # analysts do not validate

    findings = reviewer.get(f"/api/runs/{run}/findings").json()["findings"]
    assert {f["status"] for f in findings} <= {"candidate", "rejected", "artefact"}
    candidates = [f["id"] for f in findings if f["status"] == "candidate"]
    refused = next(f["id"] for f in findings if f["status"] == "rejected")
    url = f"/api/runs/{run}/findings"
    assert reviewer.post(f"{url}/{refused}/review", json={"decision": "accepted"}).status_code == 400
    assert reviewer.post(f"{url}/{candidates[0]}/review", json={"decision": "amended"}).status_code == 400
    assert reviewer.post(f"{run}/signoff").status_code in {404, 405}
    assert reviewer.post(f"/api/runs/{run}/signoff").status_code == 400      # decisions are pending

    profile = next(f["id"] for f in findings if f["kind"] == "segment_profile")
    for finding in candidates:
        body = {"decision": "accepted", "comment": "matches the field"}
        if finding == profile:
            body = {"decision": "amended", "name": "Capital-area services", "comment": ""}
        if finding == candidates[-1]:
            body = {"decision": "rejected", "comment": "not recognised in the field"}
        assert reviewer.post(f"{url}/{finding}/review", json=body).status_code == 200, finding
    signed = reviewer.post(f"/api/runs/{run}/signoff")
    assert signed.status_code == 200 and signed.json()["reviewer"] == "reviewer"

    after = {f["id"]: f for f in reviewer.get(url).json()["findings"]}
    assert after[candidates[0]]["status"] == "validated"
    assert after[profile]["status"] == "validated" and after[profile]["name"] == "Capital-area services"
    assert after[candidates[-1]]["status"] == "rejected"
    assert after[refused]["status"] == "rejected"

    # The decision-maker now sees the run: validated findings only, no report, no journal.
    studies = decider.get("/api/studies").json()
    assert [r["id"] for r in studies[0]["runs"]] == [run]
    seen = decider.get(url).json()["findings"]
    assert seen and {f["status"] for f in seen} == {"validated"}
    assert len(seen) == len(candidates) - 1
    overview = decider.get(f"/api/runs/{run}").json()
    assert overview["reports"] == [] and overview["signoff"]["reviewer"] == "reviewer"
    assert decider.get(f"/api/runs/{run}/reports/report_en.html").status_code == 403
    assert decider.get(f"/api/runs/{run}/quality").status_code == 403
    assert decider.get(f"/api/runs/{web.runs[1]}").status_code == 403    # the other run is not signed off

    # A later decision reopens the review: the run leaves the decision-maker's view.
    assert reviewer.post(f"{url}/{candidates[0]}/review",
                         json={"decision": "accepted", "comment": "confirmed"}).status_code == 200
    assert decider.get(f"/api/runs/{run}").status_code == 403
    assert reviewer.post(f"/api/runs/{run}/signoff").status_code == 200
    history = json.loads((web.home / "runs" / f"study-{web.study}" / f"run-{run}" / "reviews.json")
                         .read_text(encoding="utf-8"))["decisions"]
    assert len(history) == len(candidates) + 1          # the first decision is kept


def test_reports_after_review_follow_the_sign_off(web: Instance) -> None:
    """Runs after the review above: the run is signed off."""
    reviewer, decider, run = web["reviewer"], web["decision_maker"], web.runs[0]
    names = decider.get(f"/api/runs/{run}").json()["reviewed_reports"]
    assert {"report_en.html", "report_fr.html", "report_en.docx", "report_fr.docx"} <= set(names)
    page = decider.get(f"/api/runs/{run}/reviewed-reports/report_en.html")
    assert page.status_code == 200 and len(page.headers["x-content-sha256"]) == 64
    assert "signed off by reviewer" in page.text and "Capital-area services" in page.text
    assert "none of the results of this report has been reviewed" not in page.text
    rejected = next(f["id"] for f in reviewer.get(f"/api/runs/{run}/findings").json()["findings"]
                    if f["review"] and f["review"]["decision"] == "rejected")
    assert f"{rejected} (" not in page.text                 # a rejected finding is not presented
    french = decider.get(f"/api/runs/{run}/reviewed-reports/report_fr.html").text
    assert "signé par reviewer" in french
    assert decider.get(f"/api/runs/{run}/reviewed-reports/manifest.json").status_code == 404
    # The reports written before the review stay closed to a decision-maker.
    assert decider.get(f"/api/runs/{run}/reports/report_en.html").status_code == 403
    # No sign-off, no such report: the other run has none, and a new decision removes them.
    assert reviewer.get(f"/api/runs/{web.runs[1]}").json()["reviewed_reports"] == []
    url = f"/api/runs/{run}/findings/F-0001/review"
    assert reviewer.post(url, json={"decision": "accepted", "comment": "checked again"}).status_code == 200
    assert reviewer.get(f"/api/runs/{run}").json()["reviewed_reports"] == []
    assert reviewer.get(f"/api/runs/{run}/reviewed-reports/report_en.html").status_code == 404
    assert reviewer.post(f"/api/runs/{run}/signoff").status_code == 200
    assert len(reviewer.get(f"/api/runs/{run}").json()["reviewed_reports"]) >= 4


# ---- drafts of the local model ------------------------------------------------------------


def test_drafts_use_validated_findings_and_stay_drafts_until_accepted(web: Instance) -> None:
    admin, analyst, reviewer, decider = (web[r] for r in ROLES)
    run = web.runs[0]
    assert analyst.post(f"/api/runs/{run}/drafts/generate", json={"tasks": ["narration"]}).status_code == 409
    for target, model in (("http://8.8.8.8:11434/v1", "gemma3"), ("http://127.0.0.1:1/v1", "gemma3:cloud"),
                          ("https://api.example.com/v1", "gemma3")):
        refused = admin.put("/api/admin/llm", json={"base_url": target, "model": model})
        assert refused.status_code == 400, target
    assert admin.get("/api/admin/llm").json() == {}
    assert analyst.put("/api/admin/llm", json={"base_url": "http://127.0.0.1:1/v1",
                                               "model": "stub"}).status_code == 403
    with StubServer(ollama=True) as stub:
        endpoint = {"base_url": stub.base_url, "model": "stub"}
        assert admin.put("/api/admin/llm", json=endpoint).status_code == 200
        assert admin.post("/api/admin/llm/check").json()["usable"] is True
        assert analyst.post(f"/api/runs/{run}/drafts/generate",
                            json={"tasks": ["bogus"]}).status_code == 400
        job = analyst.post(f"/api/runs/{run}/drafts/generate",
                           json={"tasks": ["narration"], "language": "fr"}).json()["job"]
        assert run_next(web.db)
        done = analyst.get(f"/api/jobs/{job}").json()
        assert done["status"] == "done" and done["result"]["drafts"] > 0, done
    drafts = reviewer.get(f"/api/runs/{run}/drafts").json()
    validated = {f["id"] for f in decider.get(f"/api/runs/{run}/findings").json()["findings"]}
    assert drafts and all(d["review"]["state"] == "draft" and d["language"] == "fr" for d in drafts)
    cited = {c for d in drafts for claim in d["claims"] for c in claim["cites"]}
    assert cited and cited <= validated                  # the model saw validated findings only
    assert decider.get(f"/api/runs/{run}/drafts").json() == []
    target = drafts[0]["id"]
    assert analyst.post(f"/api/runs/{run}/drafts/{target}/review",
                        json={"state": "accepted"}).status_code == 403
    assert reviewer.post(f"/api/runs/{run}/drafts/{target}/review",
                         json={"state": "accepted"}).status_code == 200
    assert reviewer.post(f"/api/runs/{run}/drafts/{drafts[1]['id']}/review",
                         json={"state": "rejected"}).status_code == 200
    assert [d["id"] for d in decider.get(f"/api/runs/{run}/drafts").json()] == [target]
    # The accepted text, and only it, is part of the report written after the review.
    import html

    report = html.unescape(decider.get(f"/api/runs/{run}/reviewed-reports/report_fr.html").text)
    accepted_text = drafts[0]["claims"][0]["text"]
    assert "Textes acceptés lors de l'examen" in report
    section = report.split("Textes acceptés lors de l'examen")[1].split("<h2")[0]
    rejected_text = drafts[1]["claims"][0]["text"]
    assert accepted_text[:60] in section
    assert rejected_text[:60] not in section or rejected_text == accepted_text


# ---- run comparison -----------------------------------------------------------------------


def test_two_runs_are_compared_on_aggregates(web: Instance) -> None:
    analyst, reviewer = web["analyst"], web["reviewer"]
    a, b = web.runs
    result = analyst.get(f"/api/compare?a={a}&b={b}").json()
    assert result["same_data"] is True and result["a"]["units"] == result["b"]["units"] == 700
    agreement = result["segment_agreement"]
    assert agreement["available"] and agreement["common_units"] == 700
    assert agreement["only_in_a"] == agreement["only_in_b"] == 0 and 0.0 <= agreement["ari"] <= 1.0
    assert result["cohort_composition"]
    text = json.dumps(result)
    assert "entity" not in text and "pseudonym" not in text          # indices and counts, no unit
    # A reviewer gets the aggregate comparison; the vaults are opened for analysts only.
    assert reviewer.get(f"/api/compare?a={a}&b={b}").json()["segment_agreement"]["available"] is False
    assert web["decision_maker"].get(f"/api/compare?a={a}&b={b}").status_code == 403
    assert analyst.get(f"/api/compare?a={a}&b=999").status_code == 404


# ---- audit log (PV-5) ---------------------------------------------------------------------


def test_audit_log_complete(web: Instance) -> None:
    """Runs after the flows above: every kind of event is there, with identifiers and no content."""
    run = web.runs[0]
    report = web["analyst"].get(f"/api/runs/{run}/reports/report_en.html")
    assert report.status_code == 200 and report.headers["x-content-sha256"]
    web["analyst"].get(f"/api/compare?a={web.runs[0]}&b={web.runs[1]}")
    web["decision_maker"].get("/api/admin/users")
    events = _actions(web)
    actions = {action for _, action, _ in events}
    expected = {"login", "login_failed", "login_locked", "denied", "study_created", "run_started",
                "job_done", "view", "finding_reviewed", "run_signed_off", "drafts_requested",
                "draft_accepted", "draft_rejected", "export", "vault_access", "user_created",
                "user_changed", "llm_endpoint_set", "llm_endpoint_refused", "llm_endpoint_checked"}
    assert expected <= actions, expected - actions
    export = next(d for actor, action, d in events if action == "export" and actor == "analyst")
    assert export["file"] == "report_en.html" and export["sha256"] == report.headers["x-content-sha256"]
    # Identifiers and counts only: no statement of a finding, no comment, no name given by a reviewer.
    everything = json.dumps([d for _, _, d in events], ensure_ascii=False)
    for content in ("Capital-area services", "matches the field", "not recognised", PASSWORD, "segments"):
        assert content not in everything, content

    listing = web["administrator"].get("/api/admin/audit?limit=500").json()
    assert listing["total"] >= len(events)
    assert {"id", "at", "actor", "role", "action", "study", "run", "detail"} <= set(listing["events"][0])


def test_audit_log_is_append_only(web: Instance) -> None:
    with pytest.raises(DatabaseError, match="append-only"), web.db.session() as session:
        session.execute(update(AuditEvent).values(actor="someone else"))
    with pytest.raises(DatabaseError, match="append-only"), web.db.session() as session:
        session.execute(delete(AuditEvent))
    with web.db.session() as session:
        assert session.scalar(select(AuditEvent).where(AuditEvent.actor == "someone else")) is None


def test_command_line_creates_accounts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                       capsys: pytest.CaptureFixture[str]) -> None:
    from polisight.cli import main

    monkeypatch.delenv("POLISIGHT_DATABASE_URL", raising=False)
    monkeypatch.setenv("POLISIGHT_PASSWORD", PASSWORD)
    arguments = ["admin", "create-user", "--home", str(tmp_path), "--username", "first", "--role",
                 "administrator"]
    assert main(arguments) == 0
    assert main(arguments) == 2                      # the name is taken
    monkeypatch.setenv("POLISIGHT_PASSWORD", "short")
    assert main([*arguments[:5], "second", *arguments[6:]]) == 2
    out = capsys.readouterr()
    assert "user created: first (administrator)" in out.out and PASSWORD not in out.out + out.err


def test_repository_has_no_instance_file() -> None:
    assert not list(REPO.glob("*.db")) and not (REPO / "runs").exists()


# ---- the interface itself -----------------------------------------------------------------

WEB = REPO / "web"
# Addresses that are identifiers or text, never fetched: XML namespaces, and the link that
# React prints in its error messages.
INERT_URLS = ("http://www.w3.org/", "https://react.dev/")


def _urls(text: str) -> set[str]:
    import re

    return set(re.findall(r"""(?:https?:)?//[A-Za-z0-9][A-Za-z0-9.-]*\.[A-Za-z]{2,}[^\s"'`)<>]*""", text))


def test_interface_sources_name_no_other_host() -> None:
    """No CDN, font, analytics or remote asset: the sources of the interface name no host."""
    found = {}
    for path in [WEB / "index.html", *sorted((WEB / "src").rglob("*"))]:
        if path.is_file():
            urls = {u for u in _urls(path.read_text(encoding="utf-8")) if not u.startswith(INERT_URLS)}
            if urls:
                found[path.name] = urls
    assert not found, found
    package = json.loads((WEB / "package.json").read_text(encoding="utf-8"))
    assert set(package["dependencies"]) == {"react", "react-dom"}     # nothing else ships to the browser


def test_built_interface_names_no_other_host() -> None:
    static = REPO / "src" / "polisight" / "api" / "static"
    if not (static / "index.html").is_file():
        pytest.skip("the interface is not built (npm ci && npm run build in web/)")
    for path in static.rglob("*"):
        if path.is_file() and path.suffix in {".html", ".js", ".css"}:
            urls = {u for u in _urls(path.read_text(encoding="utf-8")) if not u.startswith(INERT_URLS)}
            assert not urls, (path.name, sorted(urls)[:5])


def test_interface_strings_exist_in_both_languages() -> None:
    """The French table is typed against the English one; this guards the run-time keys."""
    import re

    source = (WEB / "src" / "i18n.tsx").read_text(encoding="utf-8")
    english, french = source.split("const fr:")[0], source.split("const fr:")[1].split("const STRINGS")[0]
    keys = lambda block: set(re.findall(r"(?:^|[\s,{])([A-Za-z_][A-Za-z0-9_]*): \"", block))  # noqa: E731
    assert keys(english) == keys(french) and len(keys(english)) > 150
    for prefix, words in (("st_", ("candidate", "validated", "rejected", "artefact")),
                          ("role_", ROLES), ("step_", ("prepare", "analyse", "report", "draft"))):
        assert all(f"{prefix}{word}" in keys(english) for word in words)


# ---- preparation of an impact evaluation (milestone 7) -----------------------------------


def test_impact_design_is_separate_and_not_for_decision_makers(web: Instance) -> None:
    run = web.runs[0]
    design = web["analyst"].get(f"/api/runs/{run}/impact-design")
    assert design.status_code == 200
    body = design.json()
    assert body["kind"] == "counterfactual_design" and body["separate_from_findings"] is True
    # The first pack has no comparison pool and no outcome after entry: readiness, no estimate.
    assert body["estimates_produced"] is False and body["outcomes"] == []
    assert {c["id"]: c["status"] for c in body["conditions"]}["comparison"] == "not_met"
    assert web["reviewer"].get(f"/api/runs/{run}/impact-design").status_code == 200
    for role in ("decision_maker", "administrator"):
        assert web[role].get(f"/api/runs/{run}/impact-design").status_code == 403, role
    assert any(action == "view" and detail.get("resource") == "impact_design"
               for _, action, detail in _actions(web))
    # Nothing of it in what the other routes serve.
    for path in ("", "/findings"):
        assert "counterfactual" not in web["analyst"].get(f"/api/runs/{run}{path}").text.replace(
            "L-no-counterfactual", "")
    overview = web["analyst"].get(f"/api/runs/{run}").json()
    assert not any("design" in name for name in overview["reports"] + overview["tables"])


def test_impact_estimates_are_served_when_their_conditions_are_met(
        tmp_path_factory: pytest.TempPathFactory) -> None:
    from polisight.synth import generate

    home = tmp_path_factory.mktemp("impact")
    study = generate("training_jobseekers", home / "data", n_units=700, seed=4)
    app = create_app(Settings(home=home / "home", packs_dirs=[PACK_DIR.parent], data_roots=[study.out_dir],
                              start_worker=False, static_dir=home / "no-static"))
    db: Database = app.state.db
    create_user(db, "analyst", "analyst", PASSWORD)
    analyst = _login(app, "analyst")
    created = analyst.post("/api/studies", json={"title": "Training", "pack": "training_jobseekers",
                                                 "data_dir": str(study.out_dir)}).json()
    started = analyst.post(f"/api/studies/{created['id']}/runs", json={"seed": None}).json()
    assert run_next(db)
    job = analyst.get(f"/api/jobs/{started['job']}").json()
    assert job["status"] == "done", job["error"]
    body = analyst.get(f"/api/runs/{started['run']}/impact-design").json()
    assert body["estimates_produced"] is True
    rows = body["outcomes"][0]["estimates"]
    assert {row["id"] for row in rows} == {"raw_difference", "matched", "did", "matched_did"}
    assert all(row["assumptions"] for row in rows) and body["assumptions"]
    # The findings of the same run know nothing of the outcome used here.
    assert "months_worked" not in analyst.get(f"/api/runs/{started['run']}/findings").text
    db.engine.dispose()


# ---- design advisor (milestone 9) --------------------------------------------------------


def test_design_advice_is_served_to_analysts_and_reviewers(web: Instance) -> None:
    run = web.runs[0]
    response = web["analyst"].get(f"/api/runs/{run}/advice")
    assert response.status_code == 200
    body = response.json()
    verdicts = {entry["design"]: entry["verdict"] for entry in body["designs"]}
    # The first pack has a unit registry and no comparison: structure is feasible, no impact design is.
    assert verdicts["structure.exploratory"] == "F"
    assert all(verdict == "N" for design, verdict in verdicts.items() if design.startswith("impact."))
    matching = next(entry for entry in body["designs"] if entry["design"] == "impact.matching")
    assert matching["row"] == "M1" and matching["reason"]["fr"] and matching["remedy"]["fr"]
    assert "assignment.mechanism" in body["intake_undeclared"] and "conventions" in body["note"]
    assert "facts" not in body                          # the counts behind the verdicts are not served
    assert web["reviewer"].get(f"/api/runs/{run}/advice").status_code == 200
    for role in ("decision_maker", "administrator"):
        assert web[role].get(f"/api/runs/{run}/advice").status_code == 403, role
    assert any(action == "view" and detail.get("resource") == "advice" for _, action, detail in _actions(web))
