"""An evaluation planned before there are any data (docs/SPEC_PHASE4.md, section 4).

The advisor on declared facts against the advisor on data; the size of a study against simulated studies; the
data to ask for; the protocol, its seal and what it becomes when the data arrive.
"""

from __future__ import annotations

import copy
import json
import math
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
import yaml
from fastapi.testclient import TestClient

from polisight.advisor.advise import advise
from polisight.advisor.drift import comparison_variance, from_correlations, observed, standard_error
from polisight.advisor.mde import multiplier
from polisight.advisor.table import DESIGNS, WINDOW
from polisight.advisor.thresholds import Thresholds
from polisight.api.app import Settings, create_app
from polisight.core.pack import load_pack
from polisight.core.policy import PolicySpec
from polisight.impact.panel import group_time
from polisight.jobs.queue import run_next
from polisight.methods.registry import load_registry
from polisight.planning.advice import advice, analyses, check_chosen, data_to_ask
from polisight.planning.declared import Expected, Planned, PlanningError, Size, planned
from polisight.planning.document import protocol_report
from polisight.planning.protocol import build, check_seal, digest, of_run, seal
from polisight.planning.size import study_size
from polisight.prep.pipeline import prepare
from polisight.reports.model import Heading
from polisight.reports.render import to_docx, to_html
from polisight.store.db import create_user
from polisight.synth import generate
from tests.conftest import REPO
from tests.test_builder import trial
from tests.test_web import HEADERS

pytestmark = pytest.mark.planning
TODAY, LIMITS = date(2027, 1, 10), Thresholds()
Z = multiplier(0.05, 0.80)


def _record(name: str, role: str, when: str = "before") -> dict[str, Any]:
    return {"name": name, "role": role, "when": when}


# What somebody would have written before receiving the files of each shipped pack.
EXPECTED: dict[str, tuple[int, list[dict[str, Any]]]] = {
    "clean_air_regulation": (40, [
        {"id": "air_by_district", "shape": "place_panel", "inside": 6, "outside": 34, "before": 9, "after": 4,
         "frequency": "year", "records": [_record("pm10", "outcome", "both")]},
        {"id": "national_air", "shape": "time_series", "before": 72, "after": 48, "frequency": "month",
         "records": [_record("pm10_index", "outcome", "both")]},
        {"id": "decree_texts", "shape": "documents", "inside": 1}]),
    "reminder_letter_trial": (1200, [
        {"id": "study", "shape": "register", "inside": 600, "outside": 600, "records": [
            _record("assigned", "treatment", "policy"), _record("opened", "treatment_received", "policy"),
            _record("complete_file", "outcome", "after"), _record("age", "covariate")]}]),
    "school_meals_rollout": (240, [
        {"id": "schools_by_year", "shape": "unit_panel", "inside": 190, "outside": 50, "groups_inside": 18,
         "groups_outside": 6, "before": 4, "after": 6, "waves": 3, "frequency": "year", "records": [
             _record("attendance", "outcome", "both"), _record("pupils", "covariate")]},
        {"id": "parent_consultation", "shape": "contributions", "inside": 240}]),
    "study_grant_threshold": (1500, [
        {"id": "study", "shape": "register", "inside": 600, "outside": 900, "near": 370, "graded": True,
         "records": [_record("income", "running_variable"), _record("grant_paid", "treatment", "policy"),
                     _record("enrolled_second_year", "outcome", "after"), _record("mark", "covariate"),
                     _record("household_income", "covariate")]}]),
}


def _of_pack(name: str, files: list[dict[str, Any]]) -> Planned:
    raw = yaml.safe_load((REPO / "packs" / name / "pack.yaml").read_text(encoding="utf-8"))
    raw["evaluation"]["indicators"] = raw["evaluation"].get("indicators", [])
    return planned({"policy": raw["policy"], "evaluation": raw["evaluation"],
                    "economics": raw.get("economics"),
                    "planning": {"versions": [{"id": "V1", "assignment": raw["policy"]["assignment"],
                                               "files": files}]}}, name)


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_the_table_says_the_same_before_the_data_and_with_them(name: str, tmp_path: Path) -> None:
    """Facts typed by hand against facts counted in the files: same verdict, for the same reason."""
    units, files = EXPECTED[name]
    pack = load_pack(REPO / "packs" / name)
    study = generate(name, tmp_path / "data", n_units=units, seed=5)
    prepare(pack, study.out_dir, tmp_path / "run", tmp_path / "vault")
    counted = {e["design"]: (e["verdict"], e["row"]) for e in advise(
        pack, tmp_path / "run", study.out_dir)["designs"]}
    plan = _of_pack(name, files)
    declared = {e["design"]: (e["verdict"], e["row"]) for e in advice(
        plan, plan.planning.version(), TODAY, load_registry())["designs"]}
    apart = {d: (declared[d], counted[d]) for d in declared if declared[d] != counted[d]}
    assert apart == {}


# ------------------------------------------------------------------------------- the size, by simulation


def _found(estimate: np.ndarray, error: np.ndarray) -> float:
    return float(np.mean(np.abs(estimate / error) > 1.96))


def _size(**figures: Any) -> Size:
    said = {k: {"value": v, "source": "test"} if isinstance(v, int | float) else v
            for k, v in figures.items()}
    return Size.model_validate({"indicator": "IND1", "kind": said.pop("kind", "mean"), **said})


def _policy(mechanism: str, **detail: Any) -> PolicySpec:
    return PolicySpec.model_validate({"assignment": {"mechanism": mechanism, **detail},
                                      "timing": {"start": "2028-01-01"}})


DRAWN = _policy("randomised", randomisation={"level": "unit"})
CHOSEN = _policy("application_and_selection")


def test_two_groups_with_loss_and_partial_take_up() -> None:
    rng, reps = np.random.default_rng(3), 3000
    file = Expected(id="f", shape="register", inside=300, outside=300)
    partly = _policy("randomised", randomisation={"level": "unit", "compliance": "partial"})
    found = study_size("impact.experiment", _size(spread=2.0, loss=0.2, take_up=0.5), file, partly, LIMITS)
    effect, kept = found["smallest"]["low"], 240
    inside = rng.normal(0, 2, (reps, kept)) + effect * (rng.random((reps, kept)) < 0.5)
    outside = rng.normal(0, 2, (reps, kept))
    error = np.sqrt((inside.var(axis=1, ddof=1) + outside.var(axis=1, ddof=1)) / kept)
    assert 0.77 < _found(inside.mean(1) - outside.mean(1), error) < 0.83


def test_a_share_is_read_in_points() -> None:
    rng, reps, n = np.random.default_rng(4), 4000, 500
    file = Expected(id="f", shape="register", inside=n, outside=n)
    found = study_size("impact.experiment", _size(kind="share", level=0.30), file, DRAWN, LIMITS)
    points = found["smallest"]["low"]
    assert 7 < points < 9
    a, b = rng.binomial(n, 0.30 + points / 100, reps) / n, rng.binomial(n, 0.30, reps) / n
    assert 0.76 < _found(a - b, np.sqrt(a * (1 - a) / n + b * (1 - b) / n)) < 0.83


def test_whole_groups_drawn_by_lot() -> None:
    rng, reps, groups, size, icc = np.random.default_rng(5), 3000, 30, 20, 0.1
    file = Expected(id="f", shape="register", inside=groups * size, outside=groups * size,
                    groups_inside=groups, groups_outside=groups)
    policy = _policy("randomised", randomisation={"level": "cluster"})
    found = study_size("impact.experiment", _size(spread=1.0, alike_in_group=icc), file, policy, LIMITS)
    means = rng.normal(0, math.sqrt(icc + (1 - icc) / size), (reps, 2, groups))
    means[:, 0] += found["smallest"]["low"]
    error = np.sqrt(means.var(axis=2, ddof=1).sum(1) / groups)
    assert 0.76 < _found(means[:, 0].mean(1) - means[:, 1].mean(1), error) < 0.83


def test_places_that_enter_as_a_whole_make_the_study_smaller_than_it_looks() -> None:
    panel = Expected(id="f", shape="unit_panel", inside=900, outside=900, before=4, after=4)
    size = _size(spread=1.0, alike_next=0.6, alike_far=0.2, alike_in_group=0.05)
    alone = study_size("impact.did", size, panel, CHOSEN, LIMITS)
    offices = panel.model_copy(update={"groups_inside": 45, "groups_outside": 45})
    placed = study_size("impact.did", size, offices, _policy("place_based"), LIMITS)
    # 20 units by place: 1 + 19 x 0.05.
    assert placed["smallest"]["low"] == pytest.approx(alone["smallest"]["low"] * math.sqrt(1.95), rel=1e-6)


DRIFTS = [(0.5, 0.0), (0.0, 0.8), (0.3, 0.9)]


def _outcomes(rng: np.random.Generator, units: int, periods: int, lasting: float, fade: float) -> np.ndarray:
    apart = np.abs(np.subtract.outer(np.arange(periods), np.arange(periods)))
    alike = lasting + (1 - lasting) * float(fade) ** apart
    return rng.normal(size=(units, periods)) @ np.linalg.cholesky(alike + 1e-10 * np.eye(periods)).T


def _estimated(rng: np.random.Generator, cohorts: list[tuple[int, int]], outside: int, periods: int,
               drift: tuple[float, float], detectable: Any, reps: int = 350) -> float:
    """Share of simulated studies in which the real estimator finds the effect called detectable."""
    entry = np.concatenate([*(np.full(n, float(start)) for n, start in cohorts), np.full(outside, np.inf)])
    after = np.arange(periods)[None, :] >= entry[:, None]
    codes, seen = np.arange(len(entry)), 0
    for _ in range(reps):
        table = _outcomes(rng, len(entry), periods, *drift)
        table = table + after * detectable(table)
        effect = group_time(table, entry, codes).overall.effect(np.array([1.0]), 0.05)
        seen += effect.low * effect.high > 0
    return seen / reps


@pytest.mark.parametrize("drift", DRIFTS)
def test_before_and_after_with_an_outcome_that_drifts(drift: tuple[float, float]) -> None:
    """From what an evaluator enters: how alike a unit is one period later, and many periods later."""
    lasting, fade = drift
    near = lasting + (1 - lasting) * fade
    policy, size = CHOSEN, _size(spread=1.0, alike_next=near, alike_far=lasting)
    one = Expected(id="f", shape="unit_panel", inside=120, outside=120, before=5, after=4, frequency="year")
    waves = one.model_copy(update={"waves": 3, "inside": 180})
    rng = np.random.default_rng(6)
    for design, file, cohorts in (("impact.did", one, [(120, 5)]),
                                  ("impact.staggered", waves, [(60, 5), (60, 6), (60, 7)])):
        effect = study_size(design, size, file, policy, LIMITS)["smallest"]["low"]
        share = _estimated(rng, cohorts, 120, 9, drift, lambda _, e=effect: e)
        assert 0.73 < share < 0.87, (design, drift, share)


@pytest.mark.parametrize("drift", DRIFTS)
def test_the_advisor_reads_the_drift_in_the_earlier_periods(drift: tuple[float, float]) -> None:
    """With data: the same figure, from the periods before the start (P4 section 1.2)."""
    cohorts, outside, periods = [(100, 4)], 100, 8

    def detectable(table: np.ndarray) -> float:
        early = table[:, :4]
        long = pd.DataFrame({"unit": np.repeat(np.arange(len(early)), 4),
                             "at": np.tile(np.arange(4), len(early)), "y": early.ravel()})
        found = observed(long, "unit", "at", "y")
        assert found is not None and found.known
        return Z * standard_error(cohorts, outside, periods, found)

    share = _estimated(np.random.default_rng(7), cohorts, outside, periods, drift, detectable)
    assert 0.73 < share < 0.87, (drift, share)


def test_with_two_earlier_periods_the_reading_is_the_cautious_one() -> None:
    table = _outcomes(np.random.default_rng(8), 4000, 2, 0.5, 0.0)
    long = pd.DataFrame({"unit": np.repeat(np.arange(4000), 2), "at": np.tile([0, 1], 4000),
                         "y": table.ravel()})
    found = observed(long, "unit", "at", "y")
    assert found is not None and not found.known and found.fade == pytest.approx(0.5, abs=0.05)
    truth = standard_error([(100, 2)], 100, 6, from_correlations(1.0, 0.5, 0.5))
    assert standard_error([(100, 2)], 100, 6, found) > truth
    assert observed(long[long["at"] == 0], "unit", "at", "y") is None


def test_the_variance_of_the_simplest_comparison_is_the_known_one() -> None:
    # One period before, one after, nothing in common: 2 (1/n1 + 1/n0).
    assert comparison_variance([(50, 1)], 80, 2, 0.0) == pytest.approx(2 * (1 / 50 + 1 / 80))
    assert math.isnan(comparison_variance([(50, 0)], 80, 2, 0.0))       # no period before
    with pytest.raises(ValueError, match="not more alike"):
        from_correlations(1.0, 0.3, 0.6)


def test_no_figure_without_what_it_rests_on() -> None:
    register = Expected(id="f", shape="register", inside=100, outside=100)
    panel = Expected(id="f", shape="unit_panel", inside=100, outside=100, before=4, after=4)
    partly = _policy("randomised", randomisation={"level": "unit", "compliance": "partial"})
    grouped = register.model_copy(update={"groups_inside": 10, "groups_outside": 10})
    for design, size, file, policy, missing in (
            ("impact.experiment", _size(), register, DRAWN, "spread"),
            ("impact.experiment", _size(kind="share"), register, DRAWN, "level"),
            ("impact.experiment", _size(spread=1), register, partly, "take_up"),
            ("impact.experiment", _size(spread=1), register.model_copy(update={"outside": None}), DRAWN,
             "units"),
            ("impact.matching", _size(spread=1), grouped, CHOSEN,
             "alike_in_group"),
            ("impact.did", _size(spread=1), panel, CHOSEN, "alike_next"),
            ("impact.did", _size(spread=1, alike_next=0.6), panel, CHOSEN, "alike_far"),
            ("impact.did", _size(spread=1, alike_next=0.3, alike_far=0.6), panel, CHOSEN,
             "order"),
            ("impact.did", _size(spread=1, alike_next=0.6, alike_far=0.2), panel.model_copy(
                update={"after": None}), CHOSEN, "periods"),
            # Whole places enter: the number of units alone would promise too much.
            ("impact.did", _size(spread=1, alike_next=0.6, alike_far=0.2), panel, _policy("place_based"),
             "groups"),
            ("impact.staggered", _size(spread=1, alike_next=0.6, alike_far=0.2), panel, _policy(
                "phased_rollout", rollout={"level": "place"}), "groups"),
            ("impact.rd", _size(spread=1), register, _policy("threshold", threshold={
                "running_variable": "score", "cutoff": 10, "side": "below"}), "near")):
        found = study_size(design, size, file, policy, LIMITS)
        assert (found["smallest"], found["missing"]) == (None, missing), (design, missing)
        assert found["why"]["en"] and found["why"]["fr"]
    for design in ("impact.its", "impact.synthetic_control"):
        found = study_size(design, _size(spread=1), panel, CHOSEN, LIMITS)
        assert found["smallest"] is None and "study with data" in found["why"]["en"]


def test_ranges_give_both_ends_and_the_size_needed() -> None:
    file = Expected(id="f", shape="register", inside=200, outside=100)
    size = _size(kind="share", level={"low": 0.4, "high": 0.7, "source": "survey of 2024"}, matters=10.0)
    found = study_size("impact.experiment", size, file, DRAWN, LIMITS)
    low, high = found["smallest"]["low"], found["smallest"]["high"]
    # A share varies most at one half, which lies inside the range and at neither end.
    assert high == pytest.approx(100 * Z * 0.5 * math.sqrt(1 / 200 + 1 / 100), rel=1e-6)
    assert low == pytest.approx(100 * Z * math.sqrt(0.21) * math.sqrt(1 / 200 + 1 / 100), rel=1e-6)
    needed = found["needed"]
    assert needed["high"]["inside"] == math.ceil(200 * (high / 10) ** 2) and found["enough"] == "no"
    bigger = file.model_copy(update=needed["high"])
    assert study_size("impact.experiment", size, bigger, DRAWN, LIMITS)["enough"] == "yes"


def test_an_announced_policy_loses_the_periods_in_between() -> None:
    file = Expected(id="f", shape="unit_panel", inside=100, outside=100, before=6, after=4, frequency="year")
    size = _size(spread=1.0, alike_next=0.9, alike_far=0.1)
    plain = study_size("impact.did", size, file, CHOSEN, LIMITS)["smallest"]["low"]
    early = PolicySpec.model_validate({"assignment": {"mechanism": "application_and_selection"}, "timing": {
        "announced": "2026-01-01", "start": "2028-01-01"}})
    assert study_size("impact.did", size, file, early, LIMITS)["smallest"]["low"] > plain


# --------------------------------------------------------------------- the data to ask for, and the protocol


def letters() -> dict[str, Any]:
    """The evaluation of the reminder letter, as somebody would plan it a year before."""
    declared = {k: v for k, v in trial("letters.csv").items() if k in ("policy", "evaluation")}
    declared["evaluation"]["questions"].append({
        "id": "EQ2", "criterion": "sustainability", "type": "reach_and_structure",
        "text": {"en": "Who receives the letter?", "fr": "Qui reçoit la lettre ?"}})
    figure = {"value": 0.62, "source": "share filed on time last year, annual report"}
    records = [_record("letter_drawn", "treatment", "policy"),
               _record("letter_delivered", "treatment_received", "policy"),
               _record("filed_on_time", "outcome", "after"), _record("years_registered", "covariate"),
               _record("tax_office", "stratum")]
    drawn = {"id": "V1", "name": {"en": "Drawn by lot", "fr": "Tirage au sort"},
             "assignment": declared["policy"]["assignment"],
             "files": [{"id": "trial_register", "shape": "register", "description": "Register of the tax "
                                                                                    "office",
                        "holder": "Tax office", "available": "June 2028", "inside": 500, "outside": 500,
                        "records": records}],
             "sizes": [{"indicator": "IND1", "kind": "share", "level": figure,
                        "take_up": {"low": 0.8, "high": 0.95, "source": "postal service"},
                        "matters": {"value": 5, "source": "head of the office"}}],
             "chosen": {"EQ1": "impact.experiment", "EQ2": "structure.exploratory"}}
    everybody = {"id": "V2", "name": {"en": "Everybody at once"}, "assignment": {"mechanism": "universal"},
                 "files": [{**drawn["files"][0], "outside": None}]}
    return {**declared, "planning": {
        "versions": [drawn, everybody], "retained": "V1", "calendar": [{"when": "2028-03", "text": {
            "en": "Draw by lot", "fr": "Tirage au sort"}}],
        "protection": {"en": "Files stay at the tax office."}, "ethics": {}}}


def _built(content: dict[str, Any], today: date = TODAY) -> dict[str, Any]:
    return build(planned(content, "Reminder letter"), content, today, load_registry())


def test_what_fails_without_each_record() -> None:
    content = letters()
    plan = planned(content, "Reminder letter")
    file = data_to_ask(plan, plan.planning.version("V1"), load_registry())[0]
    fails = {r["name"]: r["fails"] for r in file["records"]}
    assert fails["filed_on_time"] == ["EQ1"]                 # the outcome of the question
    assert fails["letter_drawn"] == ["EQ1"]                  # what the method declares that it needs
    assert fails["years_registered"] == [] and fails["tax_office"] == []
    assert file["missing"] == [] and file["both_sides"]
    content["planning"]["versions"][0]["files"][0]["records"] = [_record("filed_on_time", "outcome", "after")]
    plan = planned(content, "Reminder letter")
    asked = data_to_ask(plan, plan.planning.version("V1"), load_registry())[0]["missing"]
    assert asked == [{"roles": ["treatment"], "questions": ["EQ1"]}]


def test_what_can_still_be_obtained_depends_on_the_start() -> None:
    content = letters()
    plan = planned(content, "Reminder letter")
    everybody = plan.planning.version("V2")
    for today, said in ((date(2023, 1, 1), "Still possible"), (date(2024, 6, 1), "Too late")):
        found = advice(plan, everybody, today, load_registry())
        blocked = next(d for d in found["designs"] if d["design"] == "impact.experiment")
        assert blocked["row"] == "E1" and blocked["time"]["en"].startswith(said)
    assert set(WINDOW) <= {row.id for design in DESIGNS for row in design.rows}


def test_a_protocol_says_what_is_open_and_refuses_a_design_that_the_table_refuses() -> None:
    content = letters()
    found = _built(content)
    assert [(o["id"], o["about"]) for o in found["open"]] == [("too_small", "EQ1")]
    sealed = seal(found, "ada")
    assert check_seal(sealed)["seal"]["number"] == 1 and sealed["seal"]["parent"] is None
    content["planning"]["versions"][0]["chosen"]["EQ1"] = "impact.rd"
    with pytest.raises(PlanningError, match="EQ1: The design chosen is not one"):
        seal(_built(content), "ada")
    content["planning"]["retained"] = ""
    with pytest.raises(PlanningError, match="No version"):
        seal(_built(content), "ada")
    plan = planned(letters(), "x")
    assert check_chosen(plan, plan.planning.version("V1"), found["versions"][0]["advice"]) == []
    assert analyses(plan, plan.planning.version("V1"), load_registry())[0]["method"] == "impact.experiment"


def test_a_seal_is_broken_by_any_change_and_an_amendment_gives_its_reason() -> None:
    first = seal(_built(letters()), "ada")
    for path in (("content", "declared", "policy", "kind"), ("seal", "at"), ("seal", "content")):
        edited = copy.deepcopy(first)
        target = edited
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = "2020-01-01"
        with pytest.raises(PlanningError, match="changed after it was sealed"):
            check_seal(edited)
    with pytest.raises(PlanningError, match="nothing has changed"):
        seal(_built(letters()), "ada", parent=first, reason="again")
    content = letters()
    content["planning"]["versions"][0]["files"][0]["inside"] = 1500
    with pytest.raises(PlanningError, match="reason"):
        seal(_built(content), "ada", parent=first)
    second = seal(_built(content), "ada", parent=first, reason="more offices take part")
    assert second["seal"]["parent"] == first["seal"]["hash"] and second["seal"]["number"] == 2


def test_the_document_holds_every_part_in_both_languages_and_every_source() -> None:
    sealed = seal(_built(letters()), "ada")
    heads: dict[str, list[int]] = {}
    for lang, words in (("en", ["annual report", "head of the office", "Tax office", "Drawn by lot",
                                "will not be able to conclude", "Every figure of this protocol is a "
                                                                "projection",
                                "does not prove anything to others", "an effect smaller than"]),
                        ("fr", ["annual report", "Tirage au sort", "ne pourra pas conclure", "projections",
                                "ne prouve rien à autrui", "un effet plus petit que"])):
        report = protocol_report(sealed["content"], lang, sealed)
        said = report.text()
        assert [w for w in words if w not in said] == []
        heads[lang] = [b.level for b in report.blocks if isinstance(b, Heading)]
        assert to_docx(report)[:2] == b"PK" and "<table" in to_html(report, "withheld")
        assert "not sealed" not in said and "n'est pas scellé" not in said
    assert heads["en"] == heads["fr"] and len(heads["en"]) >= 10
    draft = protocol_report(sealed["content"], "en").text()
    assert "Draft: this protocol is not sealed." in draft and "Still to be settled" in draft


@pytest.mark.determinism
def test_the_same_plan_gives_the_same_protocol() -> None:
    first, second = _built(letters()), _built(letters())
    assert digest(first) == digest(second)
    for lang in ("en", "fr"):
        assert to_docx(protocol_report(first, lang)) == to_docx(protocol_report(second, lang))


def test_a_seal_reads_the_same_whatever_the_table_becomes(monkeypatch: pytest.MonkeyPatch) -> None:
    sealed = seal(_built(letters()), "ada")
    before = to_html(protocol_report(sealed["content"], "en", sealed), "withheld")
    monkeypatch.setattr("polisight.planning.advice.judged", lambda *a, **k: 1 / 0)
    assert to_html(protocol_report(sealed["content"], "en", sealed), "withheld") == before


# ------------------------------------------------------------------------- from the protocol to the report


@pytest.fixture()
def office(tmp_path: Path) -> Any:
    app = create_app(Settings(home=tmp_path / "home", packs_dirs=[REPO / "packs"], data_roots=[tmp_path],
                              start_worker=False, static_dir=tmp_path / "none"))
    out: dict[str, Any] = {"db": app.state.db, "root": tmp_path}
    for role in ("analyst", "reviewer", "administrator"):
        create_user(app.state.db, role, role, "a long password")
        out[role] = TestClient(app, headers=HEADERS)
        assert out[role].post("/api/auth/login", json={"username": role, "password": "a long password"}
                              ).is_success
    yield out
    app.state.db.engine.dispose()


def test_planned_sealed_amended_then_the_data_arrive(office: dict[str, Any], tmp_path: Path) -> None:
    analyst, reviewer, db = office["analyst"], office["reviewer"], office["db"]
    draft = analyst.post("/api/drafts", json={"title": "Reminder letter"}).json()["id"]
    path = f"/api/drafts/{draft}"
    content = letters()
    assert analyst.put(path, json={"content": content}).is_success
    assert reviewer.get(f"{path}/planning").status_code == 403
    state = analyst.get(f"{path}/planning").json()
    assert [v["id"] for v in state["versions"]] == ["V1", "V2"] and state["seals"] == [] and state["changed"]
    assert "facts" not in state["versions"][0]["advice"] and state["versions"][0]["data"][0]["records"]
    assert analyst.post(f"{path}/protocol", json={}).json()["seal"]["number"] == 1
    assert analyst.get(f"{path}/planning").json()["changed"] is False
    assert analyst.post(f"{path}/protocol", json={"reason": "x"}).status_code == 400       # nothing changed
    content["planning"]["versions"][0]["files"][0]["inside"] = 700
    analyst.put(path, json={"content": content})
    assert analyst.post(f"{path}/protocol", json={}).status_code == 400                    # no reason
    assert analyst.post(f"{path}/protocol", json={"reason": "more offices"}).json()["seal"]["number"] == 2
    for which, name in (("1", "protocol_en.docx"), ("2", "protocol_fr.html"), ("draft", "protocol_en.html")):
        assert analyst.get(f"{path}/protocol/{which}/{name}").is_success, (which, name)
    assert "Numéro 2" in analyst.get(f"{path}/protocol/2/protocol_fr.html").text
    for wrong in ("3/protocol_en.html", "1/protocol_de.html", "1/report_en.html"):
        assert analyst.get(f"{path}/protocol/{wrong}").status_code == 404
    assert analyst.delete(path).status_code == 400                      # a sealed protocol is kept
    assert "no data yet" in analyst.post(f"{path}/create").json()["detail"]

    source = next(generate("reminder_letter_trial", tmp_path / "letters", n_units=1200, seed=42
                           ).out_dir.glob("*.csv"))
    analyst.post(f"{path}/files?name=letters.csv", content=source.read_bytes())
    analyst.put(path, json={"content": {**content, "tables": trial("letters.csv")["tables"]}})
    study = analyst.post(f"{path}/create").json()["study"]
    assert analyst.post(f"{path}/protocol", json={"reason": "late"}).status_code == 400
    run = analyst.post(f"/api/studies/{study}/runs", json={}).json()["run"]
    assert run_next(db)
    found = reviewer.get(f"/api/runs/{run}/protocol").json()
    assert found["seal"]["number"] == 2 and len(found["history"]) == 2
    rows = {r["what"]: (r["expected"], r["found"]) for r in found["compared"]["files"][0]["rows"]}
    assert rows["inside"][0] == 700 and rows["inside"][1] + rows["outside"][1] == 1200
    design = found["compared"]["designs"][0]
    assert (design["expected"], design["found"]) == ("F", "F")
    # The same calculation, on the figures entered and on the data: close to each other.
    assert 0.6 < design["smallest_found"] / design["smallest"]["low"] < 1.6
    assert found["compared"]["locked"] is False

    # The plan starts from the analyses of the protocol. The analyst may change it, and the report says so.
    proposed = analyst.get(f"/api/runs/{run}/plan").json()["entries"]
    assert [(e["question"], e["method"], e["dataset"]) for e in proposed] == [
        ("EQ1", "impact.experiment", "trial_register")]
    entry = {**proposed[0], "subgroups": ["trade"]}
    assert analyst.post(f"/api/runs/{run}/plan", json={"entries": [entry]}).is_success
    assert run_next(db)
    changed = {(c["what"], c["question"]): c["fields"] for c in reviewer.get(
        f"/api/runs/{run}/protocol").json()["compared"]["analyses"]}
    assert changed == {("changed", "EQ1"): ["subgroups"]}
    folder = office["root"] / "home" / "runs" / f"study-{study}" / f"run-{run}"
    for name, words in (("report_en.html", ["What changed since the protocol", "more offices", "changed: "
                                                                                               "groups"]),
                        ("report_fr.html", ["Ce qui a changé depuis le protocole", "modifiée : groupes"])):
        said = (folder / "exports" / name).read_text(encoding="utf-8")
        assert [w for w in words if w not in said] == []
    kept = json.loads((folder / "evaluation" / "protocol.json").read_text(encoding="utf-8"))
    kept["content"]["written_on"] = "2020-01-01"
    (folder / "evaluation" / "protocol.json").write_text(json.dumps(kept), encoding="utf-8")
    with pytest.raises(PlanningError, match="changed after"):
        of_run(folder)


def test_a_study_without_a_protocol_is_unchanged(office: dict[str, Any], tmp_path: Path) -> None:
    analyst, db = office["analyst"], office["db"]
    data = generate("clean_air_regulation", tmp_path / "air", n_units=24, seed=42).out_dir
    study = analyst.post("/api/studies", json={"title": "Air", "pack": "clean_air_regulation",
                                               "data_dir": str(data)}).json()["id"]
    run = analyst.post(f"/api/studies/{study}/runs", json={}).json()["run"]
    assert run_next(db)
    assert analyst.get(f"/api/runs/{run}/protocol").json() == {"seal": None}
    folder = office["root"] / "home" / "runs" / f"study-{study}" / f"run-{run}"
    assert "since the protocol" not in (folder / "exports" / "report_en.html").read_text(encoding="utf-8")


def test_errors_name_the_field_and_not_what_was_typed() -> None:
    content = letters()
    content["planning"]["versions"][0]["sizes"][0]["level"] = {"value": 0.62, "source": " "}
    with pytest.raises(PlanningError, match="says where it comes from") as refused:
        planned(content, "x")
    assert "0.62" not in str(refused.value)
    content = letters()
    content["planning"]["versions"][0]["sizes"][0]["indicator"] = "IND9"
    with pytest.raises(PlanningError, match="no indicator is named IND9"):
        planned(content, "x")
    content = letters()
    content["planning"]["versions"] = [{"id": f"V{i}"} for i in range(1, 6)]
    with pytest.raises(PlanningError, match=r"planning\.versions"):
        planned(content, "x")


def test_nothing_of_the_planning_reads_a_file_or_makes_a_finding() -> None:
    for path in sorted((REPO / "src" / "polisight" / "planning").glob("*.py")):
        source = path.read_text(encoding="utf-8")
        assert not any(w in source for w in ("read_csv", "read_excel", "polisight.findings", "llm")), path
