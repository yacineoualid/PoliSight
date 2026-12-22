"""Milestone 10b: difference in differences, staggered entry, regression discontinuity.

docs/SPEC_PHASE2.md, sections 9.4 to 9.6 and 21. The estimators are compared here with
plain least squares; `tests/test_oracle_impact.py` compares them with published packages.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm

from polisight.core.pack import Pack
from polisight.disclosure.scan import scan_exports
from polisight.impact.local_linear import adjacent_counts_test, bandwidth, density_test, fuzzy, jump
from polisight.impact.panel import group_time, pre_trend_test, two_stage, two_way, wild_bootstrap
from polisight.impact.randomisation import randomisation_test
from polisight.impact.weighting import Effect
from polisight.methods.context import MethodError
from polisight.prep.pipeline import prepare
from polisight.reports import write_reports
from polisight.synth import generate
from tests.test_impact import TRAINING, _copy, _pack_variant, _ready, _run, _value, _verdicts

REPO = Path(__file__).resolve().parents[1]
MEALS, GRANT = REPO / "packs" / "school_meals_rollout", REPO / "packs" / "study_grant_threshold"
Change = Callable[[pd.DataFrame], pd.DataFrame]


def _from_data(ready: dict[str, Any], tmp_path: Path, name: str, change: Change, pack: Pack | None = None
               ) -> dict[str, Any]:
    """The same study with its data file changed, prepared again."""
    folder = tmp_path / "data"
    folder.mkdir(parents=True)
    for path in ready["data"].iterdir():
        table = pd.read_csv(path)
        (change(table) if path.name == name else table).to_csv(folder / path.name, index=False)
    pack = pack or ready["pack"]
    prepare(pack, folder, tmp_path / "run", tmp_path / "vault")
    return {**ready, "pack": pack, "data": folder, "run": tmp_path / "run"}


@pytest.fixture(scope="module")
def meals(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    ready = _ready(tmp_path_factory.mktemp("meals"), MEALS, 300, 42, analysed=False)
    ready["unplanned"] = _copy(ready, tmp_path_factory.mktemp("meals-unplanned"))
    ready["effects"] = _run(ready, ready["run"], "impact.staggered")
    write_reports(ready["run"], ready["pack"])
    return ready


@pytest.fixture(scope="module")
def grant(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    ready = _ready(tmp_path_factory.mktemp("grant"), GRANT, 12000, 7, analysed=False)
    ready["unplanned"] = _copy(ready, tmp_path_factory.mktemp("grant-unplanned"))
    ready["effects"] = _run(ready, ready["run"], "impact.rd")
    write_reports(ready["run"], ready["pack"])
    return ready


@pytest.fixture(scope="module")
def training(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    return _ready(tmp_path_factory.mktemp("training"), TRAINING, 900, 42, analysed=False)


def _one_date(table: pd.DataFrame) -> pd.DataFrame:
    """Schools that started in 2021, and those that never did."""
    start = table["First year with meals"]
    return table[start.isna() | (start == 2021)]


def _panel(rng: np.random.Generator, starts: list[float], per: int = 20, periods: int = 8,
           effect: float = 1.0) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    """Units x periods, entry of each unit and its cluster (four units each)."""
    entry = np.repeat(starts, per)
    cluster = np.arange(len(entry)) // 4
    since = np.arange(periods)[None, :] - entry[:, None]
    y = (rng.normal(size=len(entry))[:, None] + rng.normal(size=periods)[None, :]
         + 0.4 * rng.normal(size=(cluster.max() + 1, periods))[cluster] + rng.normal(size=since.shape) * 0.5
         + effect * (since >= 0) * (1 + 0.2 * np.clip(since, 0, 10)))
    return y, entry, cluster.astype(np.int64)


# ------------------------------------------------------------------ estimators


@pytest.mark.recovery
def test_panel_estimators_agree_with_least_squares() -> None:
    y, entry, cluster = _panel(np.random.default_rng(0), [3.0, 5.0, np.inf])
    unit, period = (v.ravel() for v in np.indices(y.shape))
    d = (period >= entry[unit]).astype(float)
    dummies = np.column_stack([pd.get_dummies(unit).to_numpy(dtype=float),
                               pd.get_dummies(period).to_numpy(dtype=float)[:, 1:]])
    fit = two_way(y.ravel(), d[:, None], unit, period, cluster[unit])
    ols = sm.OLS(y.ravel(), np.column_stack([d, dummies])).fit()
    assert fit.beta[0] == pytest.approx(ols.params[0], abs=1e-9)
    # Two stages: unit and period effects from untreated observations, then the mean of what is left.
    free = d == 0
    first = np.linalg.lstsq(dummies[free], y.ravel()[free], rcond=None)[0]
    left = y.ravel() - dummies @ first
    found = two_stage(y.ravel(), d, unit, period, cluster[unit], entry[unit])
    assert found.value[0] == pytest.approx(left[~free].mean(), abs=1e-8)
    # Cohort by period: a difference of differences computed by hand.
    by = group_time(y, entry, cluster)
    never = np.isinf(entry)
    hand = [((y[g][:, int(s) + 1] - y[g][:, int(s) - 1]).mean()
             - (y[never][:, int(s) + 1] - y[never][:, int(s) - 1]).mean())
            for s in (3.0, 5.0) for g in [entry == s]]
    assert by.by_period.value[by.relative.index(1)] == pytest.approx(np.mean(hand), abs=1e-9)
    truth = float((1 + 0.2 * (period - entry[unit]))[~free].mean())
    assert abs(found.value[0] - truth) < 0.25


@pytest.mark.recovery
def test_the_jump_at_a_cutoff_agrees_with_weighted_least_squares() -> None:
    rng = np.random.default_rng(1)
    s = rng.uniform(-1, 1, 1500)
    y = 0.5 * s + s**2 + 0.4 * (s >= 0) + rng.normal(size=1500) * 0.5
    h = bandwidth(s, y)
    found = jump(s, y, h)
    inside, side = np.abs(s) < h, (s >= 0).astype(float)
    x = np.column_stack([np.ones(1500), side, s, s * side])[inside]
    wls = sm.WLS(y[inside], x, weights=1 - np.abs(s[inside]) / h).fit()
    assert found.value == pytest.approx(wls.params[1], abs=1e-9)
    e = found.effect(0.05, "")
    assert e.low < 0.4 < e.high and (e.low + e.high) / 2 == pytest.approx(found.corrected)
    # Half of the units above the cut-off take the treatment: the ratio is twice the jump.
    d = side * (rng.random(1500) < 0.5)
    ratio, first = fuzzy(s, 0.5 * s + 1.0 * d + rng.normal(size=1500) * 0.3, d, 0.6)
    assert first.value == pytest.approx(0.5, abs=0.15) and ratio.value == pytest.approx(1.0, abs=0.25)


@pytest.mark.recovery
def test_tests_of_the_score_see_a_planted_manipulation() -> None:
    rng = np.random.default_rng(2)
    s = rng.normal(size=4000)
    assert density_test(s)[1] > 0.05
    moved = np.where((s < 0) & (s > -0.12) & (rng.random(4000) < 0.6), -s, s)
    assert density_test(moved)[1] < 0.001
    grades = np.round(rng.normal(size=4000) * 3)
    assert adjacent_counts_test(grades) > 0.01
    assert adjacent_counts_test(np.where((grades == -1) & (rng.random(4000) < 0.4), 0, grades)) < 0.001


@pytest.mark.recovery
def test_bootstrap_and_randomisation_intervals_agree_with_their_test() -> None:
    y, entry, cluster = _panel(np.random.default_rng(3), [4.0, np.inf], per=20)
    unit, period = (v.ravel() for v in np.indices(y.shape))
    d = (period >= entry[unit]).astype(float)

    def bootstrap(null: float) -> Effect:
        return wild_bootstrap(two_way(y.ravel() - null * d, d[:, None], unit, period, cluster[unit]), seed=1,
                              draws=1999)

    found = bootstrap(0.0)
    assert found.low < found.value < found.high and found.se is None and "10 clusters" in found.inference
    assert bootstrap(0.0) == found
    for bound in (found.low, found.high):                       # the interval ends where the test rejects
        assert bootstrap(bound).p_value == pytest.approx(0.05, abs=0.005)
    # Treatment that hardly follows the draw: the interval has no limit, and is not cut short.
    rng = np.random.default_rng(4)
    t = np.repeat([0.0, 1.0], 40)
    weak = randomisation_test(rng.normal(size=80), t, np.ones((80, 1)), np.arange(80.0), np.zeros(80), seed=1,
                              draws=499, received=np.where(np.arange(80) == 79, 1.0, 0.0))
    assert np.isinf(weak.low) or np.isinf(weak.high)


@pytest.mark.recovery
def test_planted_effects_are_recovered_by_each_design(meals: dict[str, Any], grant: dict[str, Any],
                                                      training: dict[str, Any], tmp_path: Path) -> None:
    truth = meals["study"].truth
    years = [c for c in truth if c.startswith("effect_")]
    planted = sum(truth.loc[truth.wave <= int(c[7:]), c].sum() for c in years) / sum(
        int((truth.wave <= int(c[7:])).sum()) for c in years)
    main = meals["effects"][0]
    assert main["status"] == "candidate" and main["impact"]["detected"]
    assert _value(main, "interval_low") < planted < _value(main, "interval_high")
    assert abs(_value(main, "effect") - planted) < 0.15 < planted - _value(main, "reference_2")
    # One entry date, estimated as a difference in differences.
    single = _from_data(meals, tmp_path / "one", "school_year_records.csv", _one_date)
    found = _run(single, single["run"], "impact.staggered", method="impact.did", subgroups=[])[0]
    late = truth[truth.wave == 2021]
    assert _value(found, "interval_low") < late[["effect_2021", "effect_2022", "effect_2023", "effect_2024"]
                                                ].to_numpy().mean() < _value(found, "interval_high")
    assert _verdicts(found)["pre_trend"] == "pass"
    # One measure before entry and one after, with a waiting list.
    before_after = _run(training, _copy(training, tmp_path), "impact.did")[0]
    real = training["study"].truth
    assert _value(before_after, "interval_low") < real[real.outcome_observed].effect.mean() < _value(
        before_after, "interval_high")
    assert _verdicts(before_after)["pre_trend"] == "not_applicable"
    assert _verdicts(before_after)["periods_before"] == "fail" and before_after["status"] == "candidate"
    # A threshold with partial take-up: effect of the grant received, not of the right to it.
    enrolled, credits = grant["effects"]
    assert _value(enrolled, "interval_low") < 12.0 < _value(enrolled, "interval_high")
    assert _value(credits, "interval_low") < 4.0 < _value(credits, "interval_high")
    assert _value(credits, "effect_of_being_entitled") < _value(credits, "effect")
    assert credits["impact"]["estimand"]["name"] == "LATE"
    assert "only_through_treatment" in {a["id"] for a in credits["impact"]["assumptions"]}


# ------------------------------------------------------------------ diagnostics


@pytest.mark.diagnostics
@pytest.mark.parametrize("design", ["impact.staggered", "impact.did"])
def test_trends_that_already_differ_are_not_credible(meals: dict[str, Any], tmp_path: Path, design: str
                                                     ) -> None:
    def drift(table: pd.DataFrame) -> pd.DataFrame:
        table = _one_date(table) if design == "impact.did" else table
        entered = table["First year with meals"].notna()
        year = table["School year (start)"]
        return table.assign(**{"Attendance rate (%)": table["Attendance rate (%)"]
                               + entered * 0.5 * (year - year.min())})

    changed = _from_data(meals, tmp_path, "school_year_records.csv", drift)
    found = _run(changed, changed["run"], "impact.staggered", method=design, subgroups=[])[0]
    assert _verdicts(found)["pre_trend"] == "fail" and found["status"] == "not_credible"
    assert "already show different trends" in found["statement"]["text"]["en"]
    assert "Not credible" in found["statement"]["text"]["en"]


def _grant_data(change: Change) -> Change:
    return lambda table: change(table.copy())


@pytest.mark.diagnostics
def test_violations_at_a_cutoff_are_not_credible(grant: dict[str, Any], tmp_path: Path) -> None:
    income = "Household income (yearly)"

    def declared_lower(table: pd.DataFrame) -> pd.DataFrame:
        rng = np.random.default_rng(0)
        near = table[income].between(12001, 12900) & (rng.random(len(table)) < 0.6)
        table.loc[near, income] = 24000 - table.loc[near, income]
        return table

    def better_grades(table: pd.DataFrame) -> pd.DataFrame:
        table["Upper-secondary final grade"] += 1.5 * (table[income] <= 12000)
        return table

    def nobody_follows(table: pd.DataFrame) -> pd.DataFrame:
        table["Grant paid (1/0)"] = (np.random.default_rng(0).random(len(table)) < np.where(
            table[income] <= 12000, 0.33, 0.30)).astype(int)
        return table

    for change, diagnostic in ((declared_lower, "density"), (better_grades, "continuity"),
                               (nobody_follows, "first_stage")):
        try:
            changed = _from_data(grant, tmp_path / diagnostic, "grant_applications.csv", _grant_data(change))
            found = _run(changed, changed["run"], "impact.rd", secondary_outcomes=[])[0]
        except MethodError as refused:              # the advisor's table already refuses the design
            assert diagnostic == "first_stage" and "not feasible" in str(refused)
            continue
        assert _verdicts(found)[diagnostic] == "fail" and found["status"] == "not_credible", diagnostic


# ------------------------------------------------------------------ what each design does and refuses


@pytest.mark.impact
def test_what_the_designs_refuse(meals: dict[str, Any], grant: dict[str, Any], training: dict[str, Any],
                                 tmp_path: Path) -> None:
    meals, grant = {**meals, "run": meals["unplanned"]}, {**grant, "run": grant["unplanned"]}
    with pytest.raises(MethodError, match="not feasible"):      # several entry dates
        _run(meals, _copy(meals, tmp_path / "1"), "impact.staggered", method="impact.did", subgroups=[])
    single = _from_data(meals, tmp_path / "one", "school_year_records.csv", _one_date)
    with pytest.raises(MethodError, match="not feasible"):      # a single one
        _run(single, single["run"], "impact.staggered")
    with pytest.raises(MethodError, match="names no measure before entry"):
        _run(training, _copy(training, tmp_path / "2"), "impact.did", parameters={"earlier": {}})

    def full(raw: dict[str, Any]) -> None:
        raw["policy"]["assignment"]["threshold"]["compliance"] = "full"

    strict = _from_data(grant, tmp_path / "3", "grant_applications.csv", lambda table: table,
                        _pack_variant(tmp_path, GRANT, full))
    with pytest.raises(MethodError, match="declare `compliance: partial`"):
        _run(strict, strict["run"], "impact.rd")
    with pytest.raises(MethodError, match="the score itself"):
        _run(grant, _copy(grant, tmp_path / "4"), "impact.rd",
             parameters={"covariates": ["household_income"]})


@pytest.mark.impact
def test_few_districts_use_the_bootstrap_and_very_few_get_no_estimate(meals: dict[str, Any], tmp_path: Path
                                                                      ) -> None:
    def keep(per_group: int) -> Change:
        def change(table: pd.DataFrame) -> pd.DataFrame:
            table = _one_date(table)
            by = table.groupby(["District", table["First year with meals"].notna()]).size().reset_index()
            kept = by.groupby("First year with meals").head(per_group)["District"]
            return table[table["District"].isin(kept)]
        return change

    few = _from_data(meals, tmp_path / "a", "school_year_records.csv", keep(5))
    found = _run(few, few["run"], "impact.staggered", method="impact.did", subgroups=[])
    assert "wild cluster bootstrap" in found[0]["impact"]["uncertainty"]["inference"]["method"]
    assert found[0]["impact"]["uncertainty"]["standard_error"] is None
    very_few = _from_data(meals, tmp_path / "b", "school_year_records.csv", keep(2))
    try:
        assert _run(very_few, very_few["run"], "impact.staggered", method="impact.did", subgroups=[]) == []
    except MethodError as refused:
        assert "not feasible" in str(refused)


@pytest.mark.impact
def test_the_time_between_announcement_and_start_is_left_out(meals: dict[str, Any], tmp_path: Path) -> None:
    def announced(raw: dict[str, Any]) -> None:
        raw["policy"]["timing"] = {"announced": "2019-06-01", "start": "2021-09-01"}

    pack = _pack_variant(tmp_path, MEALS, announced)

    def rush(table: pd.DataFrame) -> pd.DataFrame:              # attendance dips once it is announced
        table = _one_date(table)
        dip = table["First year with meals"].notna() & table["School year (start)"].isin([2019, 2020])
        return table.assign(**{"Attendance rate (%)": table["Attendance rate (%)"] - 3.0 * dip})

    changed = _from_data(meals, tmp_path / "one", "school_year_records.csv", rush, pack)
    run = lambda name, **p: _run(changed, _copy(changed, tmp_path / name), "impact.staggered",  # noqa: E731
                                 method="impact.did", subgroups=[], parameters=p)[0]
    left_out, kept = run("a"), run("b", no_anticipation=True)
    assert abs(_value(left_out, "effect") - 1.58) < 0.5 < _value(kept, "effect") - _value(left_out, "effect")
    assert {r["period"] for r in left_out["robustness"]["event_study"]}.isdisjoint({-1, -2})


@pytest.mark.impact
def test_a_score_with_few_values_is_read_in_a_window(grant: dict[str, Any], tmp_path: Path) -> None:
    def steps(table: pd.DataFrame) -> pd.DataFrame:
        income = "Household income (yearly)"
        table[income] = np.ceil(table[income] / 1000).clip(4, 24) * 1000
        return table

    changed = _from_data(grant, tmp_path, "grant_applications.csv", _grant_data(steps))
    found = _run(changed, changed["run"], "impact.rd")
    assert found and all("local randomisation" in f["statement"]["text"]["en"] for f in found)
    credits = found[1]
    assert "randomisation test" in credits["impact"]["uncertainty"]["inference"]["method"]
    assert _value(credits, "effect") == pytest.approx(4.0, abs=1.5)
    assert "drawn by lot" in credits["impact"]["uncertainty"]["inference"]["note"]["en"]


@pytest.mark.impact
def test_an_open_interval_is_written_as_such(meals: dict[str, Any]) -> None:
    from polisight.impact import common

    assert common.bounded(float("inf")) is None and common.fmt(float("-inf")) == "−∞"
    result = common.Result(meals["pack"].evaluation.indicator("IND1"), "primary",
                           Effect(1.0, None, float("-inf"), 4.0, 0.4, ""), 50, 50, [],
                           {"en": "units", "fr": "unités"}, {}, "points", {}, "LATE",
                           {"en": "a design", "fr": "un plan"})
    for lang, end in (("en", "No effect was detected."), ("fr", "Aucun effet n'a été détecté.")):
        text = common.statement(result, float("inf"), {"en": "x", "fr": "x"}, [], False, lang)
        assert "−∞" in text and text.endswith(end)


@pytest.mark.impact
def test_the_pre_trend_test_is_reported_without_claiming_proof(meals: dict[str, Any]) -> None:
    text = meals["effects"][0]["statement"]["text"]
    assert "does not prove that trends would have stayed parallel" in text["en"]
    assert "ne prouve pas que les tendances seraient restées parallèles" in text["fr"]
    rng = np.random.default_rng(5)
    y, entry, cluster = _panel(rng, [5.0, np.inf], per=60, effect=0.0)
    y += np.isfinite(entry)[:, None] * 0.4 * np.arange(8)[None, :]
    found = group_time(y, entry, cluster)
    before = [i for i, k in enumerate(found.relative) if k < -1]
    part = replace(found.by_period, value=found.by_period.value[before],
                   scores=found.by_period.scores[:, before])
    assert pre_trend_test(np.array([found.relative[i] + 1.0 for i in before]), part) < 0.001


# ------------------------------------------------------------------ outputs


@pytest.mark.disclosure
@pytest.mark.parametrize("study", ["meals", "grant"])
def test_figures_hold_the_minimum_cell_and_reach_the_reports(study: str, request: pytest.FixtureRequest
                                                             ) -> None:
    ready = request.getfixturevalue(study)
    exports = ready["run"] / "exports"
    assert scan_exports(exports) == []
    main = ready["effects"][0]["robustness"]
    rows = main["event_study"] if study == "meals" else main["plot"]["points"]
    counts = [r["treated_units" if study == "meals" else "units"] for r in rows]
    assert len(rows) > 6 and all(n is None or n >= ready["pack"].privacy.min_cell for n in counts)
    expected = {"meals": ("estimate by period since entry", "estimation par période"),
                "grant": ("around the cut-off", "autour du seuil")}[study]
    for lang, words in zip(("en", "fr"), expected, strict=True):
        page = (exports / f"report_{lang}.html").read_text(encoding="utf-8")
        assert words in page and page.count("<svg") >= len(ready["effects"])
    assert "fixes unité et période, biaisé" in (exports / "report_fr.html").read_text(
        encoding="utf-8") or study == "grant"
    json.loads((ready["run"] / "findings.json").read_text(encoding="utf-8"),
               parse_constant=lambda name: pytest.fail(f"{name} is not JSON"))


@pytest.mark.determinism
@pytest.mark.parametrize("study,method", [("meals", "impact.staggered"), ("grant", "impact.rd"),
                                          ("training", "impact.did")])
def test_designs_are_deterministic(study: str, method: str, request: pytest.FixtureRequest, tmp_path: Path
                                   ) -> None:
    ready = request.getfixturevalue(study)
    pack, units = ready["pack"], {"meals": 300, "grant": 12000, "training": 900}[study]
    again = generate(pack.id, tmp_path / "data", n_units=units, seed=7 if study == "grant" else 42)
    found = []
    for name in ("a", "b"):
        prepare(pack, again.out_dir, tmp_path / name, tmp_path / f"vault-{name}")
        found.append(json.dumps(_run({**ready, "data": again.out_dir}, tmp_path / name, method)))
    assert found[0] == found[1]
