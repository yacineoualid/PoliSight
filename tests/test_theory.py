"""Evidence along the theory of change (docs/SPEC_PHASE4.md, section 5).

What can be placed and what is refused; the state of a link; the text on how the policy works, whose words are
a closed list; the evidence that falls with its result; the report, the application and its roles.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from polisight.advisor.advise import write_advice
from polisight.api.app import Settings, create_app
from polisight.core.evaluation import MECHANISM, Link, TheoryOfChange, link_id
from polisight.core.pack import Pack, load_pack
from polisight.evaluation.answers import answers_of
from polisight.evaluation.plan import draft_plan, lock_plan, pack_entries
from polisight.evaluation.theory import (
    SAYS,
    STATES,
    TheoryError,
    decide,
    links_of,
    place,
    settles,
    theory_view,
    withdraw,
)
from polisight.jobs.queue import run_next
from polisight.llm.lint import causal_issues
from polisight.methods.runner import run_methods, start_findings
from polisight.prep.pipeline import prepare
from polisight.readings.assemble import readings
from polisight.readings.how import FRAGILE, RESERVED
from polisight.readings.rules import SCALE, T
from polisight.readings.template import points_of, templates
from polisight.reports import write_reports, write_reviewed_reports
from polisight.reports.model import Report
from polisight.reports.render import to_html
from polisight.reports.theory import T as IN_REPORT
from polisight.reports.theory import add_theory
from polisight.store.db import Run as RunRow
from polisight.store.db import Study, create_user
from polisight.synth import generate
from polisight.validation.checklist import CHECKLIST
from polisight.validation.review import record_review, reviewed_findings, sign_off
from tests.conftest import REPO
from tests.test_web import HEADERS

pytestmark = pytest.mark.theory
MEALS, AIR = "school_meals_rollout", "clean_air_regulation"
YES = {item: {"answer": "yes"} for item in CHECKLIST}
WHY = {"en": "The meals are served in every school of the programme", "fr": "Les repas sont servis partout"}
PASSWORD = "synthetic-password-1"


@pytest.fixture(scope="module")
def analysed(tmp_path_factory: pytest.TempPathFactory) -> dict[str, tuple[Pack, Path, Path]]:
    """Both studies that declare a theory, with their effects accepted by a reviewer."""
    out = {}
    for name, units, method in ((MEALS, 160, "impact.staggered"), (AIR, 40, "impact.did")):
        root = tmp_path_factory.mktemp(name)
        pack = load_pack(REPO / "packs" / name)
        data = generate(name, root / "data", n_units=units, seed=42).out_dir
        prepare(pack, data, root / "run", root / "vault")
        write_advice(pack, root / "run", data)
        plan = draft_plan(pack, [e for e in pack_entries(pack) if e["method"].startswith("impact.")])
        run_methods(root / "run", pack, [method], lock=lock_plan(plan, "ada"), by="ada")
        write_reports(root / "run", pack, formats=["html"])
        for finding in reviewed_findings(root / "run")["findings"]:
            if finding["status"] == "candidate":
                record_review(root / "run", finding["id"], "accepted", "grace", checklist=YES)
        sign_off(root / "run", "grace")
        out[name] = (pack, root / "run", data)
    return out


@pytest.fixture()
def study(analysed: dict[str, tuple[Pack, Path, Path]], tmp_path: Path, request: pytest.FixtureRequest
          ) -> tuple[Pack, Path, list[dict[str, Any]]]:
    pack, run, _ = analysed[getattr(request, "param", MEALS)]
    shutil.copytree(run, tmp_path / "run")
    return pack, tmp_path / "run", reviewed_findings(tmp_path / "run")["findings"]


def _effect(findings: list[dict[str, Any]]) -> dict[str, Any]:
    return next(f for f in findings if f.get("impact") and f["status"] == "validated"
                and f["impact"]["detected"])


def _others(findings: list[dict[str, Any]], count: int) -> list[dict[str, Any]]:
    """Accepted results of other kinds, made from the first: what a document or a theme would give."""
    made = []
    for number in range(count):
        said = {"en": f"The decree says {number}", "fr": f"Le décret dit {number}"}
        made.append({**findings[0], "id": f"F-9{number:03d}", "status": "validated", "impact": None,
                     "kind": "document_evidence", "family": "document", "questions": ["EQ3"], "limits": [],
                     "document": {"wording": "quotation"}, "subject": {}, "statement": {"text": said}})
    return made


# ------------------------------------------------------------------------------------- what can be placed


def test_the_state_of_a_link_follows_from_what_was_accepted(study: Any) -> None:
    pack, run, findings = study
    found = findings + _others(findings, 3)
    first = link_id(pack.evaluation.theory_of_change.links[0])

    def state() -> str:
        return theory_view(pack, run, found).links[first]

    assert state() == "unexamined"
    seen = {"unexamined"}
    for number, says, after in ((0, "unsettled", "unsettled"), (1, "supports", "supported"),
                                (2, "against", "mixed")):
        name = place(run, pack, found, target=first, finding=f"F-9{number:03d}", says=says, why=WHY, by="ada")
        assert state() in seen                          # it waits: nothing changes before a reviewer
        decide(run, found, name, "accepted", "grace")
        assert state() == after
        seen.add(after)
    decide(run, found, "EV-002", "rejected", "grace", comment="the decree speaks of something else")
    assert state() == "contradicted"
    withdraw(run, found, "EV-003", "ada")
    assert state() == "unsettled"
    assert seen | {"contradicted"} == set(STATES)
    # The history keeps everything, in order.
    kinds = [e["kind"] for e in json.loads((run / "evaluation" / "theory.json").read_text("utf-8"))["events"]]
    assert kinds == ["placed", "decided"] * 3 + ["decided", "withdrawn"]


def test_what_is_refused(study: Any) -> None:
    pack, run, findings = study
    effect, other = _effect(findings), _others(findings, 2)
    first, last = [link_id(k) for k in pack.evaluation.theory_of_change.links]
    silent = {**effect, "id": "F-8000", "impact": {**effect["impact"], "detected": False}}
    broken = {**effect, "id": "F-8001", "status": "not_credible"}
    waiting = {**effect, "id": "F-8002", "status": "candidate"}
    found = [*findings, *other, silent, broken, waiting]

    def said(**change: Any) -> str:
        asked = {"target": last, "finding": other[0]["id"], "says": "supports", "why": WHY, "by": "ada",
                 **change}
        with pytest.raises(TheoryError) as refused:
            place(run, pack, found, **asked)
        return str(refused.value)

    assert "no such link" in said(target="A1>R1") and "accepted can be placed" in said(finding="F-0999")
    for name in ("F-8001", "F-8002"):
        assert "accepted can be placed" in said(finding=name)
    for says in ("supports", "against"):
        assert "does not mean that there is none" in said(finding="F-8000", says=says)
    assert "one sentence" in said(why={"en": "  "}) and "one sentence" in said(why={"de": "Ja"})
    # A result that measures nothing cannot be given causal words; an effect can: its design follows it.
    causes = {"en": "The meals led to a rise in attendance"}
    assert "states an effect" in said(why=causes)
    assert "pejorative" in said(why={"en": "Some schools are fraudulent"})
    # The effect of the whole policy says nothing of its last step.
    for says in ("supports", "against"):
        assert "that of the whole policy" in said(finding=effect["id"], says=says)
    place(run, pack, found, target=last, finding=effect["id"], says="unsettled", why=causes, by="ada")
    assert "already placed" in said(finding=effect["id"], says="unsettled")
    # The same result on both links of the only path.
    assert "every link of a path" in said(target=first, finding=effect["id"], says="unsettled")
    place(run, pack, found, target="F1", finding=effect["id"], says="unsettled", why=WHY, by="ada")


def test_evidence_falls_with_its_result_and_is_not_decided_on_again(study: Any) -> None:
    pack, run, findings = study
    effect = _effect(findings)
    last = link_id(pack.evaluation.theory_of_change.links[-1])
    name = place(run, pack, findings, target=last, finding=effect["id"], says="unsettled", why=WHY, by="ada")
    decide(run, findings, name, "accepted", "grace")
    assert theory_view(pack, run, findings).links[last] == "unsettled"
    changed = [{**f, "statement": {"text": {"en": "Another text"}}} if f["id"] == effect["id"] else f
               for f in findings]
    refused = [{**f, "status": "rejected"} if f["id"] == effect["id"] else f for f in findings]
    for after in (changed, refused, []):
        view = theory_view(pack, run, after)
        assert view.links[last] == "unexamined" and view.evidence[0].state == "fallen" and not view.examined
        with pytest.raises(TheoryError, match="no longer stands"):
            decide(run, after, name, "accepted", "grace")
    record_review(run, effect["id"], "rejected", "grace")
    assert theory_view(pack, run, reviewed_findings(run)["findings"]).links[last] == "unexamined"


def test_an_effect_speaks_of_a_link_only_when_the_policy_leads_straight_to_its_outcome(study: Any) -> None:
    pack, _, findings = study
    effect, theory = _effect(findings), pack.evaluation.theory_of_change
    assert settles(effect, pack) == [] and settles(_others(findings, 1)[0], pack) is None
    straight = theory.model_copy(update={"links": [Link(source="A1", target="R1"), *theory.links]})
    shorter = pack.model_copy(update={"evaluation": pack.evaluation.model_copy(
        update={"theory_of_change": straight})})
    assert settles(effect, shorter) == ["A1>R1"]
    assert settles({**effect, "impact": {**effect["impact"], "detected": False}}, shorter) == []


def test_steps_are_filled_by_rule(study: Any) -> None:
    pack, run, findings = study
    effect = _effect(findings)
    steps = theory_view(pack, run, findings).steps
    assert steps["R1"]["state"] == "measured" and effect["id"] in steps["R1"]["findings"]
    assert steps["A1"] == {"state": "unmeasured", "findings": []}
    silent = [{**f, "impact": {**f["impact"], "detected": False}} if f.get("impact") else f for f in findings]
    assert theory_view(pack, run, silent).steps["R1"]["state"] == "undetected"
    broken = [{**f, "status": "not_credible"} for f in findings]
    assert theory_view(pack, run, broken).steps["R1"]["state"] == "not_credible"
    described = [{**_others(findings, 1)[0], "questions": ["EQ1"]}]
    assert theory_view(pack, run, described).steps["R1"]["state"] == "described"


# ----------------------------------------------------------------------------------- the text, all by rules


def test_the_words_are_a_closed_list_that_claims_no_effect() -> None:
    """No sentence of the template, and no word of the report, reads as the claim of an effect."""
    template = next(t for t in templates() if t.id == "how")
    assert template.questions == [MECHANISM] and template.worded is False
    fixed = [text for key, pair in T.items() if key.startswith("how_") for text in pair.values()]
    fixed += [text for pair in template.cannot.always for text in pair.values()]
    fixed += [text for pair in IN_REPORT.values() for text in pair]
    # "Impacts" is the name of a level of the theory of change.
    assert len(fixed) > 100 and [text for text in fixed if causal_issues(text) and text != "Impacts"] == []
    assert all({"en", "fr"} == set(pair) for key, pair in T.items() if key.startswith("how_"))
    assert {f"how_{s}" for s in STATES} <= set(T)
    assert len(points_of("how", "programme")) >= 2


@pytest.mark.parametrize("study", [MEALS, AIR], indirect=True)
def test_the_text_says_what_is_documented_and_never_more_than_reservations(study: Any) -> None:
    pack, run, findings = study
    effect, others = _effect(findings), _others(findings, 6)
    found, links = findings + others, [link_id(k) for k in pack.evaluation.theory_of_change.links]
    question = next(q.id for q in pack.evaluation.questions if q.type == MECHANISM)

    def text(lang: str = "en") -> dict[str, Any]:
        answers, doc = answers_of(pack, run)
        for answer in answers:
            answer["findings"] = [f for f in found if f["id"] in {e.finding for e in theory_view(
                pack, run, found).evidence}] if answer["question"] == question else answer["findings"]
        view = theory_view(pack, run, found)
        state = "answered" if view.examined else "can_be_run"
        answers = [{**a, "state": state} if a["question"] == question else a for a in answers]
        return readings(answers, found, doc["limits"], pack, run, lang, inside=True)[question]

    before = text()
    assert before["template"] == "how" and [s["id"] for s in before["sections"]] == ["state", "next"]
    assert "Look for evidence on" in before["sections"][1]["claims"][0]["text"]
    for number, link in enumerate(links[:-1]):
        name = place(run, pack, found, target=link, finding=others[number]["id"], says="supports", why=WHY,
                     by="ada")
        decide(run, found, name, "accepted", "grace")
    partly = {s["id"]: s for s in text()["sections"]}
    assert partly["certainty"]["step"] == SCALE[FRAGILE][0]
    assert any("Not every step is documented" in r for r in partly["certainty"]["reasons"])
    for finding, says in ((others[-2], "supports"), (effect, "unsettled")):
        name = place(run, pack, found, target=links[-1], finding=finding["id"], says=says, why=WHY, by="ada")
        decide(run, found, name, "accepted", "grace")
    name = place(run, pack, found, target="F1", finding=others[-1]["id"], says="against", why=WHY, by="ada")
    decide(run, found, name, "accepted", "grace")
    for lang in ("en", "fr"):
        whole = {s["id"]: s for s in text(lang)["sections"]}
        assert whole["certainty"]["step"] == SCALE[RESERVED][0]       # every link documented, and no higher
        assert all(s["by"] == "rules" for s in whole.values())
        assert whole["brief"]["claims"][0]["text"].startswith(T["how_supported"][lang].split("{")[0])
        said = [c["text"] for s in ("brief", "observed") for c in whole[s]["claims"]]
        assert [t for t in said if causal_issues(t)] == []
        always = next(t for t in templates() if t.id == "how").cannot.always
        assert whole["cannot"]["items"][:2] == [pair[lang] for pair in always]
        # The design and the interval follow the evidence that measures an effect.
        mine = next(c for c in whole["observed"]["claims"] if c["cites"] == [effect["id"]])
        assert effect["id"] in mine["mention"] and "95" in mine["mention"]


def test_a_question_can_name_the_steps_it_is_about() -> None:
    theory = TheoryOfChange.model_validate({
        "nodes": [{"id": n, "level": level, "text": {"en": n}} for n, level in (
            ("A", "activity"), ("B", "output"), ("C", "output"), ("D", "outcome"))],
        "links": [{"source": "A", "target": "B"}, {"source": "A", "target": "C"},
                  {"source": "B", "target": "D"}],
        "external_factors": [{"text": {"en": "weather"}}, {"id": "WAR", "text": {"en": "a war"}}]})
    assert links_of(theory, ["C"]) == ["A>C"] and len(links_of(theory, [])) == 3
    assert [f.id for f in theory.external_factors] == ["F1", "WAR"]
    with pytest.raises(ValueError, match="declared once"):
        TheoryOfChange.model_validate({**theory.model_dump(), "links": [{"source": "A", "target": "B"}] * 2})


def test_a_question_without_a_theory_cannot_be_answered(tmp_path: Path) -> None:
    raw = yaml.safe_load((REPO / "packs" / MEALS / "pack.yaml").read_text("utf-8"))
    raw["evaluation"]["theory_of_change"] = {}
    for question in raw["evaluation"]["questions"]:
        question.pop("nodes", None)
    (tmp_path / MEALS).mkdir()
    (tmp_path / MEALS / "pack.yaml").write_text(yaml.safe_dump(raw), encoding="utf-8")
    pack = load_pack(tmp_path / MEALS)
    answers, _ = answers_of(pack, _prepared(pack, tmp_path))
    state = {a["question"]: a["state"] for a in answers}
    assert state["EQ5"] == "unanswerable"
    assert "no link of a theory of change" in next(a["reason"] for a in answers if a["question"] == "EQ5")


def _prepared(pack: Pack, root: Path) -> Path:
    data = generate(MEALS, root / "data", n_units=24, seed=1).out_dir
    prepare(pack, data, root / "run", root / "vault")
    start_findings(root / "run", pack)
    write_advice(pack, root / "run", data)
    write_reports(root / "run", pack, formats=["html"])
    return root / "run"


# ---------------------------------------------------------------------------------- the report and the pages


@pytest.mark.parametrize("study", [MEALS, AIR], indirect=True)
def test_the_report_shows_the_evidence_in_both_languages(study: Any) -> None:
    pack, run, findings = study
    links = [link_id(k) for k in pack.evaluation.theory_of_change.links]
    effect = _effect(findings)
    name = place(run, pack, findings, target=links[-1], finding=effect["id"], says="unsettled", why=WHY,
                 by="ada")
    write_reviewed_reports(run, pack, formats=["html"])
    waiting = (run / "reviewed" / "report_en.html").read_text("utf-8")
    assert WHY["en"] not in waiting and IN_REPORT["unexamined"][0] in waiting
    decide(run, findings, name, "accepted", "ada")
    write_reviewed_reports(run, pack, formats=["html", "docx"])
    for column, lang in enumerate(("en", "fr")):
        page = (run / "reviewed" / f"report_{lang}.html").read_text("utf-8").replace("&#x27;", "'")
        for key in ("h_theory", "unsettled", "unexamined", "measured", "f_unexamined"):
            assert IN_REPORT[key][column] in page, (key, lang)
        assert WHY[lang] in page
        assert IN_REPORT["alone"][column].split("{")[0] in page       # placed and accepted by the same person
        # First the links that nobody has examined.
        table = page[page.index(IN_REPORT["c_links"][column]):]
        assert table.index(IN_REPORT["unexamined"][column]) < table.index(IN_REPORT["unsettled"][column])
        # The sign and the dashes say the state without the colour.
        assert 'stroke-dasharray="2 4"' in page and ">?</text>" in page


TO_REACH = {"unexamined": [], "supported": ["supports"], "contradicted": ["against"],
            "mixed": ["supports", "against"], "unsettled": ["unsettled"]}


@pytest.mark.parametrize("state", STATES)
@pytest.mark.parametrize("study", [MEALS, AIR], indirect=True)
def test_each_state_is_shown_in_the_report_and_on_the_page(study: Any, state: str) -> None:
    """The report of both studies, and the words of the page, which are the same as its own."""
    pack, run, findings = study
    found, theory = findings + _others(findings, 2), pack.evaluation.theory_of_change
    for number, says in enumerate(TO_REACH[state]):
        for target in (link_id(theory.links[-1]), theory.external_factors[0].id):
            name = place(run, pack, found, target=target, finding=f"F-9{number:03d}", says=says, why=WHY,
                         by="ada")
            decide(run, found, name, "accepted", "grace")
    view = theory_view(pack, run, found)
    assert view.links[link_id(theory.links[-1])] == view.factors[theory.external_factors[0].id] == state
    page = (REPO / "web" / "src" / "i18n.tsx").read_text("utf-8").split("const fr:")
    for column, lang in enumerate(("en", "fr")):
        report = Report(title="", subtitle="", lang=lang)
        add_theory(report, theory, view, found, lang)
        html = to_html(report, "").replace("&#x27;", "'")
        # In the legend of the drawing and in the table of the links; for the factor, in its own words.
        assert html.count(IN_REPORT[state][column]) >= 2, (state, lang)
        assert IN_REPORT[f"f_{state}"][column] in html
        assert f'link_{state}: "{IN_REPORT[state][column]}"' in page[column]
        assert f'factor_{state}: "{IN_REPORT[f"f_{state}"][column]}"' in page[column]


@pytest.fixture()
def office(analysed: dict[str, tuple[Pack, Path, Path]], tmp_path: Path) -> Iterator[dict[str, Any]]:
    shutil.copytree(analysed[MEALS][1], tmp_path / "run")
    app = create_app(Settings(home=tmp_path / "home", packs_dirs=[REPO / "packs"], data_roots=[tmp_path],
                              start_worker=False, static_dir=tmp_path / "none"))
    out: dict[str, Any] = {"db": app.state.db}
    with app.state.db.session() as session:
        session.add(Study(id=1, title="Meals", pack_path=str(REPO / "packs" / MEALS), pack_id=MEALS,
                          data_dir=str(tmp_path), created_by="analyst"))
        session.flush()
        session.add(RunRow(id=1, study_id=1, directory=str(tmp_path / "run"), vault="", status="done",
                           created_by="analyst"))
    for role in ("analyst", "reviewer", "decision_maker", "administrator"):
        create_user(app.state.db, role, role, PASSWORD)
        out[role] = TestClient(app, headers=HEADERS)
        assert out[role].post("/api/auth/login", json={"username": role, "password": PASSWORD}).is_success
    yield out
    app.state.db.engine.dispose()


def test_an_analyst_places_a_reviewer_decides_and_a_decision_maker_reads(office: dict[str, Any]) -> None:
    analyst, reviewer, decider = office["analyst"], office["reviewer"], office["decision_maker"]
    state = analyst.get("/api/runs/1/theory").json()
    assert state["links"] == {"A1>P1": "unexamined", "P1>R1": "unexamined"} and state["says"] == list(SAYS)
    effect = next(f["id"] for f in state["findings"] if f["detected"])
    assert next(f["settles"] for f in state["findings"] if f["id"] == effect) == []
    body = {"target": "P1>R1", "finding": effect, "says": "unsettled", "why": WHY}
    assert reviewer.post("/api/runs/1/theory", json=body).status_code == 403
    assert decider.post("/api/runs/1/theory", json=body).status_code == 403
    assert office["administrator"].get("/api/runs/1/theory").status_code == 403
    assert analyst.post("/api/runs/1/theory", json={**body, "says": "proves"}).status_code == 400
    name = analyst.post("/api/runs/1/theory", json=body).json()["id"]
    assert decider.get("/api/runs/1/theory").json()["evidence"] == []        # it waits for a reviewer
    questions = {q["question"]: q for q in analyst.get("/api/runs/1/questions").json()["questions"]}
    assert questions["EQ5"]["state"] == "awaiting"
    assert analyst.post(f"/api/runs/1/theory/{name}/accept", json={}).status_code == 403
    assert reviewer.post(f"/api/runs/1/theory/{name}/withdraw", json={}).status_code == 403
    assert reviewer.post(f"/api/runs/1/theory/{name}/praise", json={}).status_code == 404
    assert reviewer.post(f"/api/runs/1/theory/{name}/accept", json={}).is_success
    read = decider.get("/api/runs/1/theory").json()
    assert read["links"]["P1>R1"] == "unsettled" and read["findings"] == []
    item = read["evidence"][0]
    assert item["why"] == WHY and effect in item["mention"]["en"] and item["certainty"]["en"] in (
        "Solid", "With reservations", "Fragile")
    assert "content" not in item
    answer = decider.get("/api/runs/1/readings?lang=fr").json()["readings"]["EQ5"]
    assert [s["id"] for s in answer["sections"]][:2] == ["brief", "observed"]
    actions = [e["action"] for e in office["administrator"].get("/api/admin/audit").json()["events"]]
    assert {"evidence_placed", "evidence_accept"} <= set(actions)
    # No model words this text, even where one is configured.
    assert run_next(office["db"]) is False


def test_the_same_evidence_gives_the_same_report(study: Any, tmp_path: Path) -> None:
    pack, run, findings = study
    effect = _effect(findings)
    name = place(run, pack, findings, target="P1>R1", finding=effect["id"], says="unsettled", why=WHY,
                 by="ada")
    decide(run, findings, name, "accepted", "grace")
    first = write_reviewed_reports(run, pack)
    assert write_reviewed_reports(run, pack) == first
