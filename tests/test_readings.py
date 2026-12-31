"""Texts by evaluation question: templates, sections by rules, sections worded by a model
(docs/SPEC_PHASE3.md, section 6)."""

from __future__ import annotations

import copy
import json
import re
import shutil
from collections.abc import Iterator
from pathlib import Path
from string import Formatter
from typing import Any, get_args

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from polisight.api.app import Settings, create_app
from polisight.core.evaluation import QuestionType
from polisight.core.pack import Pack, load_pack
from polisight.evaluation.answers import answers_of
from polisight.jobs.queue import run_next
from polisight.llm import quality
from polisight.llm.client import Client, LLMConfig
from polisight.llm.effects import denied, of_finding, refusal
from polisight.llm.lint import causal_issues
from polisight.llm.readings import check, check_edited, draft_readings, supply, write
from polisight.llm.stub import StubServer
from polisight.readings import rules
from polisight.readings.assemble import readings
from polisight.readings.figures import plain, printed
from polisight.readings.store import ReadingError, basis, decide, load_texts, note_point, save_drafts
from polisight.readings.template import ReadingSpec, points_by_kind, points_of, template_of, templates
from polisight.reports import write_reviewed_reports
from polisight.store.db import Run, Setting, Study, create_user
from polisight.validation.checklist import CHECKLIST
from polisight.validation.review import record_review, reviewed_findings, sign_off
from tests.conftest import REPO, STUDIES

pytestmark = pytest.mark.readings
guardrails = pytest.mark.guardrails
YES = {item: {"answer": "yes", "comment": ""} for item in CHECKLIST}
TRIAL, TRAINING, AIR = "reminder_letter_trial", "training_jobseekers", "clean_air_regulation"
WORDED = ("brief", "observed", "next")
UNROUNDED = re.compile(r"\b[1-9]\d*\.\d{2,}|\b0\.0*[1-9]\d{2,}")


@pytest.fixture(scope="module")
def reviewed(studies: dict[str, dict[str, Any]], tmp_path_factory: pytest.TempPathFactory
             ) -> dict[str, dict[str, Any]]:
    """The three studies after a reviewer accepted every result that can be accepted."""
    out = {}
    for name in STUDIES:
        run = tmp_path_factory.mktemp("reviewed") / name
        shutil.copytree(studies[name]["run"], run)
        for f in reviewed_findings(run)["findings"]:
            if f["status"] == "candidate":
                record_review(run, f["id"], "accepted", "Reviewer A",
                              checklist=YES if f.get("impact") else None)
        sign_off(run, "Reviewer A")
        out[name] = {"pack": studies[name]["pack"], "run": run, "min_cell": studies[name]["bundle"].min_cell}
    return out


@pytest.fixture()
def study(reviewed: dict[str, dict[str, Any]], tmp_path: Path) -> dict[str, Any]:
    """A copy of the trial that a test may change."""
    run = tmp_path / "run"
    shutil.copytree(reviewed[TRIAL]["run"], run)
    return {**reviewed[TRIAL], "run": run}


@pytest.fixture(scope="module")
def stub() -> Iterator[StubServer]:
    with StubServer(ollama=True) as server:
        yield server


def client(stub: StubServer, model: str = "stub") -> Client:
    return Client(LLMConfig(base_url=stub.base_url, model=model, context_tokens=8192))


def written(study: dict[str, Any], lang: str = "en", inside: bool = False) -> dict[str, dict[str, Any]]:
    answers, doc = answers_of(study["pack"], study["run"])
    return readings(answers, doc["findings"], doc["limits"], study["pack"], study["run"], lang, inside=inside)


def sections(reading: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {s["id"]: s for s in reading["sections"]}


def answer_of(study: dict[str, Any], question: str) -> dict[str, Any]:
    return next(a for a in answers_of(study["pack"], study["run"])[0] if a["question"] == question)


# ------------------------------------------------------------------ templates and points


def test_each_type_of_question_has_one_template() -> None:
    served = [q for t in templates() for q in t.questions]
    assert sorted(served) == sorted(get_args(QuestionType))
    assert {t.id for t in templates()} == {"reached", "effect", "rule", "value", "voices", "how"}


def test_every_sentence_exists_in_both_languages_with_the_same_blanks() -> None:
    def blanks(text: str) -> set[str]:
        return {name for _, name, _, _ in Formatter().parse(text) if name}

    for key, pair in rules.T.items():
        assert set(pair) == {"en", "fr"} and blanks(pair["en"]) == blanks(pair["fr"]), key
    texts = [t.title for t in templates()] + [s for t in templates() for s in t.cannot.always]
    texts += [s for t in templates() for listed in t.cannot.by_method.values() for s in listed]
    texts += [x for listed in points_by_kind().values() for p in listed for x in (p.title, p.text)]
    assert all(set(t) == {"en", "fr"} and t["en"].strip() and t["fr"].strip() for t in texts)


def test_a_point_is_a_question_and_says_nothing_of_a_policy() -> None:
    for kind, listed in points_by_kind().items():
        assert len({p.id for p in listed}) == len(listed) >= 4, kind
        for point in listed:
            assert all(text.rstrip().endswith("?") for text in point.text.values()), (kind, point.id)
            assert not re.search(r"\d", " ".join(point.text.values()))
            assert set(point.for_) <= {t.id for t in templates()}
    # Every template has points to choose from, whatever the kind of policy, undeclared included.
    for template in templates():
        for kind in [*points_by_kind(), "undeclared"]:
            assert len(points_of(template.id, kind)) >= 1, (template.id, kind)


def test_a_pack_changes_the_words_of_a_model_and_nothing_else() -> None:
    spec = ReadingSpec.model_validate({
        "templates": {"effect": {"title": {"en": "Results of the scheme"}, "leave_out": ["next"]}},
        "points": [{"id": "own", "for": ["effect"], "title": {"en": "Own"}, "text": {"en": "Is it known?"}}]})
    template = template_of("effect_on_outcome", spec.templates)
    assert template.title["en"] == "Results of the scheme" and template.title["fr"]
    assert points_of("effect", "programme", spec)[0].id == "own"
    for wrong in ({"templates": {"effect": {"leave_out": ["certainty"]}}},
                  {"templates": {"effect": {"leave_out": ["cannot"]}}},
                  {"templates": {"effect": {"cannot": {"always": []}}}}, {"templates": {"unknown": {}}},
                  {"points": [{"id": "own", "for": ["unknown"], "title": {"en": "x"}, "text": {"en": "x"}}]}):
        with pytest.raises(ValidationError):
            ReadingSpec.model_validate(wrong)


def test_figures_are_rounded_once_for_a_reader() -> None:
    assert [printed(v, "en") for v in (4.058, -1.299, 0.0312, 1232.0, 95.96, 0.0, 6286293.4, 100.04)] == [
        "4.1", "-1.3", "0.031", "1,232", "96", "0", "6,286,293", "100"]
    assert printed(4.058, "fr") == "4,1" and printed(1232, "fr") == "1\u202f232"
    assert printed(-0.099, "en", like=11.08) == "-0.1"            # both bounds with the same decimals
    assert plain("From 4.058 to 9.416 in 2024 (F-0012, 1,232 units).", "en") == \
        "From 4.1 to 9.4 in 2024 (F-0012, 1,232 units)."


# ------------------------------------------------------------------ without a model


@pytest.mark.parametrize("name", STUDIES)
@pytest.mark.parametrize("lang", ["en", "fr"])
def test_each_question_has_its_text_without_a_model(reviewed: dict[str, dict[str, Any]], name: str,
                                                    lang: str) -> None:
    study = reviewed[name]
    found = written(study, lang)
    assert set(found) == {q.id for q in study["pack"].evaluation.questions}
    for question, reading in found.items():
        by_name = sections(reading)
        assert by_name, question
        if reading["state"] == "answered":
            assert {"brief", "certainty", "cannot", "next"} <= set(by_name) and "state" not in by_name
            assert by_name["brief"]["claims"] and by_name["certainty"]["reasons"]
        else:
            # How a policy works: where to look for evidence is said before there is any.
            told = {"brief", "observed", *(["next"] if reading["template"] != "how" else [])}
            assert by_name["state"]["items"] and not told & set(by_name)
        assert all(s["by"] == "rules" for s in by_name.values())
        said = json.dumps(reading, ensure_ascii=False)
        assert not re.search(r"\{\w+\}", said), "a blank was not filled in"
        assert not UNROUNDED.search(said), "a figure was not rounded"


def test_the_state_of_a_question_decides_what_is_written(studies: dict[str, dict[str, Any]]) -> None:
    study = studies[TRIAL]
    answers, doc = answers_of(study["pack"], study["run"])
    effect = next(a for a in answers if a["type"] == "effect_on_outcome")
    assert effect["state"] == "awaiting"

    def sections_when(status: str, state: str, inside: bool = False) -> dict[str, dict[str, Any]]:
        changed = copy.deepcopy(effect) | {"state": state}
        for f in changed["findings"]:
            f["status"] = status
        found = readings([changed], doc["findings"], doc["limits"], study["pack"], study["run"], "en",
                         inside=inside)
        return sections(found[effect["question"]])

    assert set(sections_when("candidate", "awaiting")) == {"state"}
    assert "not accepted by a reviewer yet" in json.dumps(sections_when("candidate", "awaiting", inside=True))
    assert set(sections_when("validated", "answered")) >= {"brief", "certainty", "cannot", "next"}
    for status, state in (("not_credible", "not_credible"), ("rejected", "not_retained")):
        found = sections_when(status, state)
        assert not set(WORDED) & set(found) and found["certainty"]["step"] == "none", state
    assert "failed a decisive check" in json.dumps(sections_when("not_credible", "not_credible")["cannot"])


def test_an_effect_that_is_not_detected_is_never_told_as_none(reviewed: dict[str, dict[str, Any]]) -> None:
    study = reviewed[TRIAL]
    found = sections(written(study)["EQ1"])
    claim = found["brief"]["claims"][0]
    assert claim["text"].startswith("No effect was detected on") and "no effect detected" in claim["mention"]
    assert re.search(r"95 % interval -?\d+(\.\d)? to -?\d+(\.\d)? percentage points", claim["mention"])
    assert "not a proof that there is none" in json.dumps(found["cannot"])
    assert "contains zero" in json.dumps(found["certainty"]) and found["certainty"]["step"] == "reserved"


# ------------------------------------------------------------------ the scale


def _effect(detected: bool = True, verdict: str = "pass", status: str = "prespecified", low: float = 1.0,
            design: str = "impact.experiment", ident: str = "F-0001") -> dict[str, Any]:
    stats = [{"id": f"{ident}.s{i}", "name": n, "value": v} for i, (n, v) in enumerate(
        (("effect", low + 2), ("interval_low", low), ("interval_high", low + 4)), start=1)]
    return {"id": ident, "kind": "impact_estimate", "family": "impact", "status": "validated", "limits": [],
            "questions": ["EQ1"], "plan": {"status": status, "role": "primary"}, "statistics": stats,
            "impact": {"design": {"id": design, "label": {"en": "a design", "fr": "un plan"}},
                       "detected": detected, "estimand": {"outcome": "x", "unit_of_effect": "points"},
                       "diagnostics": [{"id": "balance", "label": {"en": "balance"}, "verdict": verdict,
                                        "on_fail": "warning"}],
                       "uncertainty": {"interval": [f"{ident}.s2", f"{ident}.s3"]}}}


@pytest.mark.parametrize(("found", "verdict", "step"), [
    ([_effect()], "F", "solid"),
    ([_effect()], "C", "reserved"),                                   # rests on assumptions
    ([_effect(verdict="fail")], "F", "reserved"),                     # a warning
    ([_effect(detected=False, low=-1)], "F", "reserved"),
    ([_effect(status="exploratory")], "F", "fragile"),
    ([_effect(), _effect(design="impact.did", ident="F-0002")], "F", "solid"),
    ([_effect(), _effect(design="impact.did", ident="F-0002", low=40)], "F", "fragile"),   # they disagree
])
def test_the_scale_speaks_of_the_evidence(found: list[dict[str, Any]], verdict: str, step: str) -> None:
    said = rules.certainty(found, {"impact.experiment": verdict, "impact.did": verdict}, {}, "en")
    assert said is not None and said["step"] == step, said
    assert said["reasons"] and not re.search(r"\b(score|rank|grade)\b", json.dumps(said))


def test_what_rests_on_a_supposition_is_never_solid() -> None:
    base = {"id": "F-0001", "statistics": [], "limits": [], "questions": ["EQ1"], "status": "validated"}
    simulation = {**base, "simulation": {"coverage": "wider", "take_up": {"source": "full"}}}
    assert rules.certainty([simulation], {}, {}, "en")["step"] == "reserved"  # type: ignore[index]
    narrow = {**base, "simulation": {"coverage": "beneficiaries", "take_up": {"source": "full"}}}
    assert rules.certainty([narrow], {}, {}, "en")["step"] == "fragile"     # type: ignore[index]
    scenario = {**base, "cost": {"basis": "assumption", "rests_on": [], "entered": []}}
    assert rules.certainty([scenario], {}, {}, "en")["step"] == "fragile"   # type: ignore[index]
    # What documents provide for is not what is done, and those who answer are not everybody.
    document = {**base, "document": {"claim": "x"}}
    assert rules.certainty([document], {}, {}, "en")["step"] == "reserved"  # type: ignore[index]
    for kappa, step in ((0.95, "reserved"), (0.7, "fragile")):
        theme = {**base, "qualitative": {"agreement": {"kappa": kappa}}}
        assert rules.certainty([theme], {}, {}, "en")["step"] == step       # type: ignore[index]
    # A cost cannot be surer than the effect it rests on.
    rests = {**base, "id": "F-0002", "cost": {"basis": "finding", "rests_on": ["F-0001"], "entered": []}}
    weak = _effect(status="exploratory")
    assert rules.certainty([rests], {}, {"F-0001": weak}, "en")["step"] == "fragile"  # type: ignore[index]


# ------------------------------------------------------------------ the mention added after a claim


@guardrails
def test_the_claim_as_displayed_follows_the_whole_rule(reviewed: dict[str, dict[str, Any]]) -> None:
    """What PoliSight adds is what the rule asks for: with it, a claim passes the check that knows of no
    mention. Nothing is loosened by who writes it."""
    seen = 0
    for name in (TRIAL, TRAINING):
        for lang in ("en", "fr"):
            for reading in written(reviewed[name], lang).values():
                findings = {f["id"]: f for f in reviewed_findings(reviewed[name]["run"])["findings"]}
                for section in reading["sections"]:
                    for claim in section.get("claims", []):
                        effects = {i: {**(of_finding(findings[i]) or {}), "validated": True}
                                   for i in claim["cites"] if findings[i].get("impact")}
                        if effects and section["id"] != "next":
                            seen += 1
                            assert all(e["design"][lang].split(" (")[0] in claim["mention"]
                                       for e in effects.values())
                            assert all(i in claim["mention"] for i in claim["cites"])
    assert seen >= 6


@guardrails
def test_a_mention_does_not_excuse_a_wrong_claim(reviewed: dict[str, dict[str, Any]]) -> None:
    study = reviewed[TRIAL]
    answer = answer_of(study, "EQ1")
    evidence, _ = supply(answer, study["pack"], study["min_cell"], "en", 8192) or ({}, "")
    from polisight.llm.generate import rules_of

    known, cite = rules_of(evidence, study["pack"]), [evidence["findings"][0]["id"]]
    good = {"text": "The trial did not detect an effect of the letter on returns filed on time.",
            "cites": cite}
    assert check(good, known, evidence) == []
    for text, kind in (("The letter raised the share of returns filed on time.", "causal"),
                       ("The letter reduced late returns.", "causal"),
                       ("The trial did not detect an effect; 83.7 % came on time.", "figure_existence"),
                       ("Late taxpayers are fraudsters.", "labelling")):
        assert kind in {v.check for v in check({"text": text, "cites": cite}, known, evidence)}, text
        with pytest.raises(ReadingError):
            check_edited(answer, study["pack"], study["min_cell"], "en", [{"text": text, "cites": cite}])
    # Without a result that gives an effect, causal wording is refused as before.
    described = answer_of(study, "EQ2")
    evidence, _ = supply(described, study["pack"], study["min_cell"], "en", 8192) or ({}, "")
    known, cite = rules_of(evidence, study["pack"]), [evidence["findings"][0]["id"]]
    increased = {"text": "The letter increased the share of the first group.", "cites": cite}
    assert check(increased, known, evidence)
    # An effect that was not accepted cannot be worded, mention or not.
    first = next(f for f in answer["findings"] if f.get("impact"))
    effect = {**(of_finding(first) or {}), "validated": False}
    assert refusal("The trial did not detect an effect.", ["F-1"], [], {"F-1": effect}, mentioned=True)


@pytest.mark.disclosure
def test_a_model_receives_released_and_rounded_figures(reviewed: dict[str, dict[str, Any]]) -> None:
    for study in reviewed.values():
        for answer in answers_of(study["pack"], study["run"])[0]:
            supplied = supply(answer, study["pack"], study["min_cell"], "en", 8192)
            if supplied is None:
                continue
            evidence, text = supplied
            assert {f["status"] for f in evidence["findings"]} == {"validated"}
            assert not UNROUNDED.search(text) and not re.search("p value|diagnostic", text)
            for finding in evidence["findings"]:
                for s in finding["statistics"]:
                    if not s.get("withheld"):
                        count = s.get("numerator_n")
                        assert count is None or count == 0 or count >= study["min_cell"]
            assert len(text) <= 6000 + 4000     # one result always enters; the others while there is room


@guardrails
def test_a_model_is_not_given_what_a_real_one_misused(reviewed: dict[str, dict[str, Any]],
                                                      stub: StubServer) -> None:
    """Seen with a light model: the smallest detectable effect quoted as the estimate, the parts of a time
    series quoted as results, a fact of the policy's description attributed to a result, the estimate of an
    effect that was not detected given as the answer."""
    for study in reviewed.values():
        for answer in answers_of(study["pack"], study["run"])[0]:
            made = write(client(stub), answer, study["pack"], study["min_cell"], "en")
            if made is None:
                continue
            asked = made["log"]["messages"][1]["content"]
            summary = study["pack"].policy.summary.get("en", "")
            assert not summary or summary not in asked
            assert not re.search("detectable|slope|level change|bandwidth|placebo", asked)
            effects = [f for f in supply(answer, study["pack"], study["min_cell"], "en", 8192)[0]["findings"]
                       if f.get("effect")]                                            # type: ignore[index]
            for f in effects:
                names = {s["name"] for s in f["statistics"]}
                assert names <= {"effect", "treated_units", "comparison_units"}
                assert ("effect" in names) == f["effect"]["detected"]
            assert all(f"for whom: {f['estimand']['population']['en']}" in asked for f in effects)
            assert not re.search(r"\b(19|20)\d\d-\d\d\b", asked)        # a month copied is not a figure


@guardrails
def test_the_group_of_an_effect_is_written_in_words_after_the_sentence(reviewed: dict[str, dict[str, Any]]
                                                                       ) -> None:
    """A light model read `rural_school: 0` as the rural schools: right figure, opposite meaning."""
    finding = {**_effect(), "subject": {"subgroup": "rural_school=0"}}
    assert rules.group_of(finding, "en") == "not “rural school”"
    assert rules.group_of(finding, "fr") == "hors « rural school »"
    assert rules.group_of({"subject": {"subgroup": "rural_school=1"}}, "en") == "“rural school”"
    known = {finding["id"]: finding}
    assert "; not “rural school”; 95 % interval" in rules.mentions(["F-0001"], known, "en")
    study = reviewed[TRAINING]
    answer = answer_of(study, "EQ2")
    _, text = supply(answer, study["pack"], study["min_cell"], "en", 8192) or ({}, "")
    assert "- only for the group: gender: man" in text and "gender=" not in text
    # PoliSight's own sentence names the group: the mention does not repeat it.
    own = sections(written(study)["EQ2"])["observed"]["claims"][0]
    assert "(gender: man)" in own["text"] and "gender" not in own["mention"]


@guardrails
def test_numbers_of_a_name_or_a_population_are_no_false_alarms(reviewed: dict[str, dict[str, Any]]) -> None:
    from polisight.llm.generate import rules_of
    from polisight.llm.readings import _read

    study = reviewed[AIR]
    evidence, text = supply(answer_of(study, "EQ2"), study["pack"], study["min_cell"], "en", 8192) or ({}, "")
    known = rules_of(evidence, study["pack"])
    synthetic = next(f["id"] for f in evidence["findings"]
                     if "6 treated places" in f["estimand"]["population"]["en"])
    assert "PM10" in text
    for said, passes in (("The yearly mean of particulate matter 10 fell in the 6 treated places.", True),
                         ("The yearly mean of particulate matter 25 fell in the 6 treated places.", False),
                         ("The yearly mean of particulate matter 10 fell in the 7 treated places.", False)):
        assert (check({"text": said, "cites": [synthetic]}, known, evidence) == []) is passes, said
    raw = json.dumps({"brief": [{"text": "It fell (F-0001, F-0002) in the places covered [F-0001].",
                                 "cites": ["F-0001"]}]})
    assert _read(raw, ("brief",), set())["brief"][0]["text"] == "It fell in the places covered."


# ------------------------------------------------------------------ with a model


def test_a_draft_waits_for_a_reviewer_and_enters_the_reports_once_accepted(study: dict[str, Any],
                                                                           stub: StubServer) -> None:
    answers, _ = answers_of(study["pack"], study["run"])
    done = draft_readings(study["run"], study["pack"], client(stub), answers, study["min_cell"])
    assert {d["question"] for d in done} == {"EQ1", "EQ2"} and all(len(d["drafts"]) == 3 for d in done)
    # A decision-maker still reads PoliSight's own sentences, and is not told of a draft.
    outside = sections(written(study)["EQ1"])
    assert all(s["by"] == "rules" and "draft" not in s for s in outside.values())
    inside = sections(written(study, inside=True)["EQ1"])
    assert inside["brief"]["draft"]["state"] == "draft" and inside["brief"]["by"] == "rules"
    assert not {"certainty", "cannot"} & {t[2] for t in load_texts(study["run"])}
    chosen = rules.choose(answer_of(study, "EQ1"))
    for section in WORDED:
        decide(study["run"], "EQ1", "en", section, "accepted", "Reviewer A", stands_on=basis(chosen))
    after = sections(written(study)["EQ1"])
    assert [after[s]["by"] for s in WORDED] == ["model"] * 3 and after["certainty"]["by"] == "rules"
    assert after["brief"]["claims"][0]["mention"].startswith("(a randomised experiment")
    write_reviewed_reports(study["run"], study["pack"])
    report = (study["run"] / "reviewed" / "report_en.html").read_text("utf-8")
    text = after["next"]["claims"][0]["text"]
    assert text in report and "Drafted by a local language model (stub) and accepted by Reviewer A" in report
    french = (study["run"] / "reviewed" / "report_fr.html").read_text("utf-8")
    assert text not in french and "Ce texte a été rédigé par PoliSight" in french


def test_a_text_no_longer_stands_when_its_results_change(study: dict[str, Any], stub: StubServer) -> None:
    answers, _ = answers_of(study["pack"], study["run"])
    draft_readings(study["run"], study["pack"], client(stub), answers, study["min_cell"], questions=["EQ1"])
    chosen = rules.choose(answer_of(study, "EQ1"))
    decide(study["run"], "EQ1", "en", "brief", "accepted", "Reviewer A", stands_on=basis(chosen))
    assert sections(written(study)["EQ1"])["brief"]["by"] == "model"
    dropped = chosen[-1]["id"]
    record_review(study["run"], dropped, "rejected", "Reviewer A")
    now = sections(written(study, inside=True)["EQ1"])["brief"]
    assert now["by"] == "rules" and now["draft"]["stands"] is False
    with pytest.raises(ReadingError, match="draft it again"):
        decide(study["run"], "EQ1", "en", "brief", "accepted", "Reviewer A",
               stands_on=basis(rules.choose(answer_of(study, "EQ1"))))
    # A new draft takes its place; a text that stands and was accepted is not replaced by a draft.
    draft_readings(study["run"], study["pack"], client(stub), answers_of(study["pack"], study["run"])[0],
                   study["min_cell"], questions=["EQ1"])
    assert sections(written(study, inside=True)["EQ1"])["brief"]["draft"]["stands"] is True
    decide(study["run"], "EQ1", "en", "brief", "accepted", "Reviewer A",
           stands_on=basis(rules.choose(answer_of(study, "EQ1"))))
    kept = load_texts(study["run"])["EQ1", "en", "brief"]
    assert save_drafts(study["run"], [{**kept, "claims": []}]) == 0


@guardrails
@pytest.mark.parametrize("fault", ["invented-figure", "causal", "uncited", "labelling", "invalid-json"])
def test_a_refused_sentence_never_reaches_a_reader(study: dict[str, Any], stub: StubServer, fault: str
                                                   ) -> None:
    answers, _ = answers_of(study["pack"], study["run"])
    done = draft_readings(study["run"], study["pack"], client(stub, f"stub:{fault}"), answers,
                          study["min_cell"], questions=["EQ1"])
    kept = {d["section"] for d in done[0]["drafts"]}
    assert done[0]["refused_first"] >= 1 and "brief" not in kept
    assert kept == (set() if fault == "invalid-json" else {"observed", "next"})
    assert sections(written(study, inside=True)["EQ1"])["brief"]["claims"]      # PoliSight's own sentences
    # The second request says what was refused, and is enough when the model corrects itself.
    done = draft_readings(study["run"], study["pack"], client(stub, f"stub:{fault}-once"), answers,
                          study["min_cell"], questions=["EQ1"])
    assert {d["section"] for d in done[0]["drafts"]} == set(WORDED) and done[0]["refused_first"] >= 1


@guardrails
def test_results_not_accepted_are_worded_only_when_descriptive_and_asked(studies: dict[str, dict[str, Any]],
                                                                         stub: StubServer, tmp_path: Path
                                                                         ) -> None:
    run = tmp_path / "run"
    shutil.copytree(studies[TRIAL]["run"], run)
    waiting = {**studies[TRIAL], "run": run}
    answers, _ = answers_of(waiting["pack"], run)
    assert draft_readings(run, waiting["pack"], client(stub), answers, 5) == []
    done = draft_readings(run, waiting["pack"], client(stub), answers, 5, may_wait=True)
    assert [d["question"] for d in done] == ["EQ2"]                      # never the effect of EQ1
    found = sections(written(waiting, inside=True)["EQ2"])["brief"]
    assert found["draft"]["waiting"] and found["claims"] == []
    assert set(sections(written(waiting)["EQ2"])) == {"state"}           # nothing for a decision-maker


def test_a_reviewer_may_cite_a_result_that_did_not_fit_in_the_request(study: dict[str, Any]) -> None:
    answer = answer_of(study, "EQ1")
    fitted, _ = supply(answer, study["pack"], study["min_cell"], "en", 3300) or ({"findings": []}, "")
    everything = {f["id"] for f in rules.choose(answer)}
    left_out = sorted(everything - {f["id"] for f in fitted["findings"]})
    assert fitted["findings"] and left_out
    text = {"text": "No effect was detected in this group.", "cites": left_out[-1:]}
    assert check_edited(answer, study["pack"], study["min_cell"], "en", [text])[0]["cites"] == left_out[-1:]


def test_a_pack_leaves_a_section_out(study: dict[str, Any], stub: StubServer) -> None:
    pack = study["pack"].model_copy(update={"readings": ReadingSpec.model_validate(
        {"templates": {"effect": {"leave_out": ["next"]}}})})
    answers, _ = answers_of(pack, study["run"])
    done = draft_readings(study["run"], pack, client(stub), answers, study["min_cell"], questions=["EQ1"])
    assert {d["section"] for d in done[0]["drafts"]} == {"brief", "observed"}
    assert "next" not in sections(written({**study, "pack": pack}, inside=True)["EQ1"])


def test_the_evaluator_s_notes_stay_out_of_the_report_unless_asked(study: dict[str, Any]) -> None:
    point = written(study, inside=True)["EQ1"]["points"][0]["id"]
    said = {"done": True, "comment": "Asked the tax office."}
    note_point(study["run"], "EQ1", point, "analyst", **said, in_report=False)
    assert written(study)["EQ1"]["points"] == []
    assert next(p for p in written(study, inside=True)["EQ1"]["points"] if p["id"] == point)["done"]
    write_reviewed_reports(study["run"], study["pack"])
    path = study["run"] / "reviewed" / "report_en.html"
    assert "Asked the tax office." not in path.read_text("utf-8")
    note_point(study["run"], "EQ1", point, "analyst", **said, in_report=True)
    write_reviewed_reports(study["run"], study["pack"])
    assert "Asked the tax office." in path.read_text("utf-8")


def test_two_people_note_points_at_once(tmp_path: Path) -> None:
    from concurrent.futures import ThreadPoolExecutor

    from polisight.readings.store import carry_points, load_points

    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda i: note_point(tmp_path / "a", "EQ1", f"p{i}", "x", done=True, comment="",
                                           in_report=False), range(40)))
    assert len(load_points(tmp_path / "a")["EQ1"]) == 40
    carry_points(tmp_path / "a", tmp_path / "b")                 # the notes follow the study to a new run
    assert load_points(tmp_path / "b") == load_points(tmp_path / "a")


@pytest.mark.determinism
def test_the_same_results_give_the_same_text(reviewed: dict[str, dict[str, Any]]) -> None:
    for study in reviewed.values():
        assert json.dumps(written(study)) == json.dumps(written(study))


# ------------------------------------------------------------------ routes


@pytest.fixture()
def office(study: dict[str, Any], stub: StubServer, tmp_path: Path) -> Iterator[dict[str, Any]]:
    app = create_app(Settings(home=tmp_path / "home", packs_dirs=[REPO / "packs"], data_roots=[tmp_path],
                              start_worker=False, static_dir=tmp_path / "none"))
    db = app.state.db
    out: dict[str, Any] = {"db": db, "run": study["run"], "path": "/api/runs/1/readings"}
    for role in ("administrator", "analyst", "reviewer", "decision_maker"):
        create_user(db, role, role, "synthetic-password-1")
        out[role] = TestClient(app, headers={"X-Requested-With": "polisight"})
        assert out[role].post("/api/auth/login", json={
            "username": role, "password": "synthetic-password-1"}).is_success
    with db.session() as session:
        session.add(Study(id=1, title="t", pack_path=str(REPO / "packs" / TRIAL), pack_id=TRIAL,
                          data_dir=str(tmp_path), created_by="analyst"))
        session.flush()
        session.add(Run(id=1, study_id=1, directory=str(study["run"]), vault="", status="done",
                        created_by="analyst"))
        session.add(Setting(key="llm", value=json.dumps({"base_url": stub.base_url, "model": "stub"})))
    yield out
    db.engine.dispose()


def test_texts_are_drafted_decided_on_and_read_by_role(office: dict[str, Any]) -> None:
    path = office["path"]
    assert office["administrator"].get(path).status_code == 403
    assert office["decision_maker"].post(f"{path}/generate", json={}).status_code == 403
    assert office["analyst"].post(f"{path}/generate", json={"questions": ["EQ9"]}).status_code == 400
    assert office["analyst"].post(f"{path}/generate", json={"language": "xx"}).status_code == 400
    assert office["analyst"].get(f"{path}?lang=xx").status_code == 400
    job = office["analyst"].post(f"{path}/generate", json={"language": "en"}).json()["job"]
    assert run_next(office["db"])
    done = office["analyst"].get(f"/api/jobs/{job}").json()
    assert done["status"] == "done" and done["result"]["sections"] == 6 and done["result"]["errors"] == []

    def brief(role: str) -> dict[str, Any]:
        return sections(office[role].get(path).json()["readings"]["EQ1"])["brief"]

    assert "draft" in brief("reviewer") and "draft" not in brief("decision_maker")
    review = f"{path}/EQ1/brief/review"
    assert office["analyst"].post(review, json={"state": "accepted"}).status_code == 403
    for body in ({"state": "forgotten"}, {"state": "edited"},
                 {"state": "edited", "claims": [{"text": "The letter raised returns by 40 %.",
                                                 "cites": brief("reviewer")["draft"]["claims"][0]["cites"]}]},
                 {"state": "edited", "claims": [{"text": "Nothing is known.", "cites": ["F-9999"]}]}):
        assert office["reviewer"].post(review, json=body).status_code == 400, body
    accept = {"state": "accepted"}
    assert office["reviewer"].post(f"{path}/EQ1/certainty/review", json=accept).status_code == 400
    assert office["reviewer"].post(f"{path}/EQ9/brief/review", json=accept).status_code == 404
    edited = "The trial did not detect an effect of the letter on returns filed on time."
    cites = brief("reviewer")["draft"]["claims"][0]["cites"]
    assert office["reviewer"].post(review, json={
        "state": "edited", "claims": [{"text": edited, "cites": cites}]}).is_success
    shown = brief("decision_maker")
    assert shown["by"] == "model" and shown["claims"][0]["text"] == edited
    assert shown["reviewer"] == "reviewer"
    assert "interval" in shown["claims"][0]["mention"]
    report = (office["run"] / "reviewed" / "report_en.html").read_text("utf-8")
    assert report.count(edited) == 2                          # in the summary, and under the question
    point = office["analyst"].get(path).json()["readings"]["EQ1"]["points"][0]["id"]
    note = f"{path}/EQ1/points/{point}"
    noted = {"done": True, "comment": "Checked", "in_report": True}
    assert office["analyst"].put(note, json=noted).is_success
    assert office["decision_maker"].put(note, json={}).status_code == 403
    assert office["analyst"].put(f"{path}/EQ1/points/none", json={}).status_code == 404
    assert office["decision_maker"].get(path).json()["readings"]["EQ1"]["points"][0]["comment"] == "Checked"
    actions = {e["action"] for e in office["administrator"].get("/api/admin/audit").json()["events"]}
    assert {"readings_requested", "reading_edited", "point_noted"} <= actions


def test_the_command_prints_counts_and_no_text(study: dict[str, Any], stub: StubServer,
                                               capsys: pytest.CaptureFixture[str]) -> None:
    from polisight.cli import main

    assert main(["llm", "readings", "--pack", str(REPO / "packs" / TRIAL), "--run", str(study["run"]),
                 "--base-url", stub.base_url, "--model", "stub"]) == 0
    out = capsys.readouterr().out
    assert re.search(r"EQ1\s+\d+\s+0\s+3 of 3", out) and "letter" not in out


def test_shipped_packs_load_with_their_points() -> None:
    for folder in sorted((REPO / "packs").iterdir()):
        pack = load_pack(folder)
        for question in pack.evaluation.questions:
            template = template_of(question.type, pack.readings.templates)
            points = points_of(template.id, pack.policy.kind, pack.readings)
            assert len(points) >= 2, (folder.name, question.id)
            assert not [p.id for p in points for text in p.text.values()
                        if any(i.rule == "labelling" for i in causal_issues(text))]


def test_the_page_submitted_to_the_author_is_up_to_date() -> None:
    import importlib.util

    import yaml

    spec = importlib.util.spec_from_file_location("page", REPO / "tools" / "build_readings_doc.py")
    assert spec is not None and spec.loader is not None
    page = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(page)
    text = page.TARGET.read_text("utf-8")
    assert page.build() == text, "run python tools/build_readings_doc.py"
    example = yaml.safe_load(text.split("```yaml\n")[1].split("```")[0])
    assert ReadingSpec.model_validate(example["readings"]).templates["effect"].leave_out == ["next"]


@guardrails
def test_no_sentence_says_that_there_is_no_effect(reviewed: dict[str, dict[str, Any]]) -> None:
    """Not detected is not none: a light model added, after a right sentence, that there was no effect."""
    for said in ("Le traitement reçu au seuil n'a eu aucun effet sur ce résultat.",
                 "The letter had no effect on returns.", "There was no effect on attendance.",
                 "The grant did not have any effect on enrolment.", "La mesure est sans effet.",
                 "La politique n'a pas eu d'effet.", "Il n'y a aucun effet sur les crédits.",
                 "The letter showed no significant effect.",
                 "No effect was detected. The treatment had no effect on credits."):
        assert denied(said), said
    for said in ("No effect was detected on the share of returns.", "The trial did not detect an effect.",
                 "Aucun effet n'a été détecté sur les crédits.", "There was no effect detected on credits.",
                 "This does not mean that there is no effect.", "Cela ne prouve pas qu'il n'y a pas d'effet.",
                 "Examine whether the letter had no effect on late filers.",
                 "No comparison group: nothing here measures an effect."):
        assert denied(said) is None, said
    study = reviewed[TRIAL]
    answer = answer_of(study, "EQ1")
    with pytest.raises(ReadingError, match="nothing here proves"):
        check_edited(answer, study["pack"], study["min_cell"], "en", [
            {"text": "The letter had no effect.", "cites": [rules.choose(answer)[0]["id"]]}])


@guardrails
def test_a_point_of_the_list_may_ask_what_would_have_happened(reviewed: dict[str, dict[str, Any]]) -> None:
    from polisight.llm.generate import rules_of

    study = reviewed[TRIAL]
    evidence, _ = supply(answer_of(study, "EQ2"), study["pack"], study["min_cell"], "en", 8192) or ({}, "")
    known, cite = rules_of(evidence, study["pack"]), [evidence["findings"][0]["id"]]
    for said, asks in (("Examine whether taxpayers would have filed on time without the letter.", True),
                       ("Vérifier si les contribuables auraient déclaré à temps sans la lettre.", True),
                       ("Without the letter, taxpayers would have filed late.", False)):
        assert (check({"text": said, "cites": cite, "point": "anyway"}, known, evidence) == []) is asks, said
        assert check({"text": said, "cites": cite}, known, evidence), "only in a suggestion"


@guardrails
def test_a_total_cost_is_not_the_cost_of_one_unit() -> None:
    """A light model gave the whole cost as the cost of one more student."""
    from polisight.llm.guardrails import Rules

    cost = {"id": "F-0001", "horizon": [2022, 2023], "statistics": [
        {"id": "F-0001.s1", "name": "cost", "value": 4827184.0, "unit": "u"},
        {"id": "F-0001.s2", "name": "threshold", "value": 60000.0, "unit": "u"}]}
    index = [{"ref": s["id"], "value": s["value"], "unit": "u", "finding": "F-0001"}
             for s in cost["statistics"]]                                           # type: ignore[attr-defined]
    known = Rules({"F-0001"}, set(), set(), set(), index, set(), 5, task="reading")
    for said, passes in (
            ("Le coût d'un étudiant de plus est de 4 827 184 unités fictives.", False),
            ("The cost per additional student is 4,827,184.", False),
            ("In total, 4,827,184 were spent.", True),
            ("No cost per additional student can be given; in total, 4,827,184 were spent.", True)):
        found = [v for v in check({"text": said, "cites": ["F-0001"]}, known, {"findings": [cost]})
                 if "total cost" in v.message]
        assert (not found) is passes, said


@guardrails
def test_the_cost_of_one_more_is_not_the_cost_of_one_reached() -> None:
    """A light model wrote "the cost for each unit reached is 312", which is the cost of one more pupil at the
    expected level: by pupil reached, it is 240."""
    from polisight.llm.guardrails import Rules

    def refused(statement: str, said: str) -> bool:
        cost = {"id": "F-0001", "horizon": [2020, 2023], "statement": statement, "statistics": [
            {"id": "F-0001.s1", "name": "cost", "value": 1248000.0, "unit": "u"},
            {"id": "F-0001.s2", "name": "units_reached", "value": 5200.0, "unit": ""},
            {"id": "F-0001.s3", "name": "cost_per_unit", "value": 312.0, "unit": "u"}]}
        index = [{"ref": s["id"], "value": s["value"], "unit": s["unit"], "finding": "F-0001"}
                 for s in cost["statistics"]]                                       # type: ignore[attr-defined]
        known = Rules({"F-0001"}, set(), set(), set(), index, set(), 5, task="reading")
        return any("unit of result" in v.message for v in check(
            {"text": said, "cites": ["F-0001"]}, known, {"findings": [cost]}))

    more = "Le coût est de 312 u par élève de plus au niveau attendu."
    for said, wrong in (
            ("Le coût pour chaque unité atteinte est de 312 u par élève au niveau attendu.", True),
            ("Le coût est de 312 u par élève au niveau attendu.", True),
            ("The cost per beneficiary is 312.", True),
            ("The cost for each person reached is 312, for one more pupil.", True),
            ("Le coût est de 312 u par élève de plus au niveau attendu.", False),
            ("Each additional pupil costs 312, for 5,200 units reached.", False),
            ("Au total, 1 248 000 u ont été dépensées pour 5 200 unités atteintes.", False)):
        assert refused(more, said) is wrong, said
    # The unit of result may itself be a person, or a quantity: the pack says it.
    assert not refused("The cost is 312 u per beneficiary.", "It costs 312 per beneficiary.")
    assert not refused("The cost is 312 u per point of attendance.", "One point of attendance costs 312.")


@guardrails
def test_a_cost_comes_with_the_years_that_it_counts() -> None:
    """A light model wrote "over one year" of a value that covered six."""
    from polisight.llm.readings import _lines, _result

    pack = load_pack(REPO / "packs" / "school_meals_rollout")
    stats = [{"id": f"F-0001.s{i}", "name": n, "value": v, "unit": "u"} for i, (n, v) in enumerate(
        (("net_present_value", -5.0), ("net_present_value_low", -9.0), ("net_present_value_high", 1.0),
         ("benefit_cost_ratio", 0.8), ("share_positive", 6.0)), start=1)]
    finding = {"id": "F-0001", "kind": "cost_benefit", "status": "validated", "functions": [],
               "statement": {"text": {"en": "x"}}, "statistics": stats, "cost": {
                   "basis": "finding", "horizon": [2019, 2024], "currency": "u", "outcome": "IND1",
                   "perspective": "society", "price_year": 2019, "discount_rate": {"value": 0.03}}}
    lines = "\n".join(_lines(_result(finding, pack, "en", False), "en"))
    assert "- period counted: 2019 to 2024" in lines and "share positive" not in lines
    assert "2019-2024, society as a whole, prices of 2019, discounted at 3 %" in rules.mention(finding, "en")


def test_the_cost_of_a_rule_rises_or_falls() -> None:
    """"The cost would change by 384 000" does not say which way: a reader may take it for a saving."""
    for amount, english, french in ((384000, "would rise by 384", "augmenterait de 384"),
                                    (-384000, "would fall by 384", "baisserait de 384"),
                                    (0, "would not change", "ne changerait pas")):
        found = quality._finding(1, {"rule": "a rule", "enter": 6, "leave": 7, "cost": amount,
                                     "currency": "units"})
        for lang, words in (("en", english), ("fr", french)):
            said = rules.short(found, Pack.model_construct(), lang)
            assert words in said and "-" not in said, said
