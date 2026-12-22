"""Follow-up of recommendations and the view by evaluation question (sections 14.2 and 14.4)."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, inspect, text, update
from sqlalchemy.exc import DatabaseError

from polisight.api.app import Settings, create_app
from polisight.jobs.queue import run_next
from polisight.store import db as store
from polisight.store.db import Database, RecommendationEvent, create_user
from polisight.store.recommendations import STATUSES, listed
from polisight.synth import generate
from polisight.validation.checklist import CHECKLIST
from tests.conftest import REPO

PASSWORD, HEADERS = "synthetic-password-1", {"X-Requested-With": "polisight"}
ROLES = ("administrator", "analyst", "reviewer", "decision_maker")
YES = {item: {"answer": "yes", "comment": ""} for item in CHECKLIST}
LETTERS, AIR = "reminder_letter_trial", "clean_air_regulation"


@pytest.fixture(scope="module")
def office(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, Any]]:
    """Two studies run in the application: the trial is reviewed and signed off, the regulation is not."""
    home = tmp_path_factory.mktemp("office")
    data = {name: generate(name, home / "data" / name, n_units=units, seed=42).out_dir
            for name, units in ((LETTERS, 1200), (AIR, 24))}
    app = create_app(Settings(home=home / "home", packs_dirs=[REPO / "packs"], data_roots=[home / "data"],
                              start_worker=False, static_dir=home / "none"))
    db: Database = app.state.db
    out: dict[str, Any] = {"db": db}
    for role in ROLES:
        create_user(db, role, role, PASSWORD)
        out[role] = TestClient(app, headers=HEADERS)
        assert out[role].post("/api/auth/login", json={"username": role, "password": PASSWORD}).is_success
    for name in (LETTERS, AIR):
        study = out["analyst"].post("/api/studies", json={"title": name, "pack": name,
                                                          "data_dir": str(data[name])}).json()["id"]
        out[name] = out["analyst"].post(f"/api/studies/{study}/runs", json={}).json()["run"]
        assert run_next(db)
        assert out["analyst"].post(f"/api/runs/{out[name]}/plan").is_success and run_next(db)
    findings = out["reviewer"].get(f"/api/runs/{out[LETTERS]}/findings").json()["findings"]
    out["effect"] = next(f["id"] for f in findings if f.get("impact") and f["status"] == "candidate")
    for f in findings:
        if f["status"] == "candidate":
            keep = f["id"] == out["effect"]
            body = {"decision": "accepted" if keep else "rejected", "checklist": YES if keep else None}
            assert out["reviewer"].post(f"/api/runs/{out[LETTERS]}/findings/{f['id']}/review",
                                        json=body).is_success
            out.setdefault("refused", f["id"]) if not keep else None
    assert out["reviewer"].post(f"/api/runs/{out[LETTERS]}/signoff").is_success
    yield out
    db.engine.dispose()


def write(office: dict[str, Any], role: str = "reviewer", run: str = LETTERS, **changes: Any) -> Any:
    body = {"title": "Keep the letter in the next campaign", "text": "The tax office examines whether the "
            "letter becomes part of the yearly campaign.", "rests_on": [office["effect"]], **changes}
    return office[role].post(f"/api/runs/{office[run]}/recommendations", json=body)


# ------------------------------------------------------------------ view by question


def test_each_role_sees_what_the_study_says_on_each_question(office: dict[str, Any]) -> None:
    path = f"/api/runs/{office[LETTERS]}/questions"
    reviewer = office["reviewer"].get(path).json()
    decider = office["decision_maker"].get(path).json()
    first = {q["question"]: q for q in decider["questions"]}
    assert first["EQ1"]["state"] == "answered"
    assert [f["id"] for f in first["EQ1"]["findings"]] == [office["effect"]]
    assert all(f["status"] == "validated" for q in decider["questions"] for f in q["findings"])
    assert [q["state"] for q in reviewer["questions"]] == [q["state"] for q in decider["questions"]]
    assert reviewer["policy"]["assignment"]["mechanism"] == "randomised"
    assert office["administrator"].get(path).status_code == 403


def test_a_decision_maker_waits_for_the_sign_off(office: dict[str, Any]) -> None:
    path = f"/api/runs/{office[AIR]}/questions"
    assert office["decision_maker"].get(path).status_code == 403
    answers = {q["question"]: q for q in office["analyst"].get(path).json()["questions"]}
    assert answers["EQ2"]["state"] == "awaiting" and answers["EQ3"]["state"] == "unanswerable"
    assert answers["EQ3"]["blocked"][0]["reason"]["fr"] and not answers["EQ3"]["possible"]
    assert {p["title"]["en"] for p in answers["EQ2"]["planned"]} == {
        "Difference in differences", "Synthetic control"}
    # No count behind the verdicts, and no figure of a place: declarations, verdicts and statements only.
    assert "facts" not in json.dumps(answers)
    theory = office["analyst"].get(path).json()["theory"]
    assert len(theory["nodes"]) == 5 and theory["links"]


# ------------------------------------------------------------------ what a recommendation may rest on


@pytest.mark.guardrails
def test_a_recommendation_rests_on_accepted_results(office: dict[str, Any]) -> None:
    for changes, why in (({"rests_on": []}, "names at least one result"), ({"title": " "}, "title"),
                         ({"rests_on": [office["refused"]]}, "absent from the evidence"),
                         ({"rests_on": ["F-9999"]}, "absent from the evidence"),
                         ({"language": "xx"}, "unknown language"),
                         ({"text": "The letter increased the share of returns filed on time."},
                          "causal|design"),
                         ({"text": "Taxpayers who are fraudsters receive two letters."}, "label")):
        refused = write(office, **changes)
        assert refused.status_code == 400 and any(
            part in refused.json()["detail"] for part in why.split("|")), (changes, refused.text)
    assert write(office, run=AIR).status_code == 400              # nothing was accepted in that run
    assert write(office, role="analyst").status_code == 403       # a reviewer writes, or accepts a draft
    assert write(office, role="decision_maker").status_code == 403
    assert office["analyst"].post(f"/api/runs/{office[LETTERS]}/recommendations",
                                  json={"draft": "D-none"}).status_code == 400
    # A person may quote a figure of their own: a delay, a budget.
    accepted = write(office, title="Decide within 6 months", text="The tax office decides within 6 months.")
    assert accepted.is_success, accepted.text


def test_every_change_is_kept_with_its_author(office: dict[str, Any]) -> None:
    number = write(office).json()["id"]
    path = f"/api/recommendations/{number}/history"
    decider, analyst = office["decision_maker"], office["analyst"]
    assert decider.post(path, json={"status": "accepted", "owner": "Tax office, campaigns unit"}).is_success
    assert analyst.post(path, json={"due": "2020-01-31", "note": "Agreed at the committee"}).is_success
    for body, why in (({}, "nothing changes"), ({"status": "accepted"}, "nothing changes"),
                      ({"status": "forgotten"}, "the status is one of"), ({"due": "soon"}, "YYYY-MM-DD"),
                      ({"status": "dropped"}, "say why")):
        refused = analyst.post(path, json=body)
        assert refused.status_code == 400 and why in refused.json()["detail"], body
    found = next(r for r in decider.get("/api/recommendations").json()["recommendations"]
                 if r["id"] == number)
    assert (found["status"], found["owner"], found["due"]) == (
        "accepted", "Tax office, campaigns unit", "2020-01-31")
    assert found["overdue"] and found["lost"] == []
    assert [(e["by"], e["status"]) for e in found["history"]] == [
        ("reviewer", "proposed"), ("decision_maker", "accepted"), ("analyst", "accepted")]
    assert analyst.post(path, json={"status": "done"}).is_success
    items = listed(office["db"], today=date(2020, 1, 1))
    assert items[-1]["status"] == "done" or not items[-1]["overdue"]
    assert not next(i for i in items if i["id"] == number)["overdue"]        # what is done is not late
    assert office["administrator"].get("/api/recommendations").status_code == 403
    assert analyst.post("/api/recommendations/9999/history", json={"note": "x"}).status_code == 404


def test_the_history_cannot_be_rewritten(office: dict[str, Any]) -> None:
    write(office)
    for statement in (update(RecommendationEvent).values(note="another"), delete(RecommendationEvent),
                      text("UPDATE recommendations SET title = 'x'"), text("DELETE FROM recommendations")):
        with pytest.raises(DatabaseError, match="append-only"), office["db"].session() as session:
            session.execute(statement)


def test_a_recommendation_says_when_its_basis_is_gone(office: dict[str, Any]) -> None:
    number = write(office).json()["id"]
    review = f"/api/runs/{office[LETTERS]}/findings/{office['effect']}/review"

    def lost(role: str) -> list[str] | None:
        found = {r["id"]: r for r in office[role].get("/api/recommendations").json()["recommendations"]}
        return found[number]["lost"] if number in found else None

    assert lost("reviewer") == []
    assert office["reviewer"].post(review, json={"decision": "rejected"}).is_success
    try:
        assert lost("reviewer") == [office["effect"]]
        assert lost("decision_maker") is None                     # the review is open again
    finally:
        assert office["reviewer"].post(review, json={"decision": "accepted", "checklist": YES}).is_success
        assert office["reviewer"].post(f"/api/runs/{office[LETTERS]}/signoff").is_success
    assert lost("decision_maker") == []


def test_the_list_is_exported_without_formulas(office: dict[str, Any]) -> None:
    write(office, title="=HYPERLINK(1)")
    answer = office["decision_maker"].get("/api/recommendations.csv")
    assert answer.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(io.StringIO(answer.content.decode("utf-8-sig"))))
    assert len(rows) == len(office["reviewer"].get("/api/recommendations").json()["recommendations"])
    assert "'=HYPERLINK(1)" in {row["title"] for row in rows}
    assert {row["status"] for row in rows} <= set(STATUSES)
    events = office["administrator"].get("/api/admin/audit?limit=300").json()["events"]
    actions = {e["action"] for e in events}
    assert {"recommendation_opened", "recommendation_changed", "export"} <= actions
    assert not any("HYPERLINK" in json.dumps(e) for e in events)              # the log holds no text


# ------------------------------------------------------------------ database


@pytest.mark.packaging
def test_a_database_of_version_1_gains_the_tables(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    url = f"sqlite:///{tmp_path / 'old.db'}"
    new = ("recommendation_events", "recommendations")
    old = Database(url)
    with old.session() as session:                                # what version 1 wrote
        for table in new:
            session.execute(text(f"DROP TABLE {table}"))
        session.merge(store.Setting(key=store.SCHEMA_KEY, value="1"))
    old.engine.dispose()
    opened = Database(url)
    assert set(new) <= set(inspect(opened.engine).get_table_names())
    with opened.session() as session:
        row = session.get(store.Setting, store.SCHEMA_KEY)
        assert row is not None and int(row.value) == store.SCHEMA_VERSION == 2
    with pytest.raises(DatabaseError, match="append-only"), opened.session() as session:
        session.execute(text(
            "INSERT INTO recommendation_events "
            "(recommendation_id, at, actor, role, status, owner, due, note) "
            "VALUES (1, '2026-01-01', 'a', 'analyst', 'proposed', '', '', '')"))
        session.execute(text("DELETE FROM recommendation_events"))
    opened.engine.dispose()
