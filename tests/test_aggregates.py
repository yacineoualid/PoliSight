"""Milestone 11: synthetic control, interrupted time series, designs on places.

docs/SPEC_PHASE2.md, sections 9.7, 9.8 and 22. The numerical cores are compared here with
independent calculations; `tests/test_oracle_impact.py` compares them with published packages.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from scipy.optimize import minimize
from scipy.stats import t as student

from polisight.advisor.advise import advise
from polisight.core.pack import Pack
from polisight.disclosure.scan import scan_exports
from polisight.impact import segmented
from polisight.impact.panel import group_time, pre_trend_redrawn, pre_trend_test
from polisight.impact.segmented import Design, fit_series, season_terms
from polisight.impact.synthetic import (
    best_match,
    placebo_test,
    simplex_weights,
    synthetic_gaps,
)
from polisight.methods.context import MethodError
from polisight.prep.pipeline import prepare
from polisight.reports import write_reports
from polisight.synth import clean_air_regulation
from tests.test_impact import _copy, _pack_variant, _ready, _run, _value, _verdicts

REPO = Path(__file__).resolve().parents[1]
AIR = REPO / "packs" / "clean_air_regulation"
YEARBOOK, BULLETIN = "air_quality_yearbook.csv", "national_bulletin.csv"
DISTRICTS, FIRST = "PM10 annual mean (µg/m³)", "First year under the regulation"
METHODS = ("impact.did", "impact.synthetic_control", "impact.its")
Change = Callable[[pd.DataFrame], pd.DataFrame]


def _from_data(ready: dict[str, Any], tmp_path: Path, name: str, change: Change, pack: Pack | None = None
               ) -> dict[str, Any]:
    """The same study with one file changed, prepared again."""
    folder = tmp_path / "data"
    folder.mkdir(parents=True)
    for path in ready["data"].iterdir():
        if path.name == name:
            change(pd.read_csv(path)).to_csv(folder / path.name, index=False)
        else:
            (folder / path.name).write_bytes(path.read_bytes())
    pack = pack or ready["pack"]
    prepare(pack, folder, tmp_path / "run", None)
    return {**ready, "pack": pack, "data": folder, "run": tmp_path / "run"}


@pytest.fixture(scope="module")
def air(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    ready = _ready(tmp_path_factory.mktemp("air"), AIR, 40, 42, analysed=False)
    ready["unplanned"] = _copy(ready, tmp_path_factory.mktemp("air-unplanned"))
    found = [_run(ready, _copy(ready, tmp_path_factory.mktemp(m.split(".")[1])), m)[0] for m in METHODS]
    ready["effects"] = dict(zip(METHODS, found, strict=True))
    return ready


def _places(rng: np.random.Generator, places: int, treated: int, periods: int = 13, start: int = 9,
            effect: float = 0.0) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    """Places x periods with a common shock that places follow to different extents."""
    y = (rng.normal(0, 1.5, places)[:, None]
         + rng.normal(1, 0.3, places)[:, None] * np.cumsum(rng.normal(0, 0.7, periods))
         + rng.normal(0, 0.4, (places, periods)))
    y[:treated, start:] += effect
    return y, np.arange(treated), np.arange(treated, places)


# ------------------------------------------------------------------ numerical cores


@pytest.mark.recovery
def test_weights_are_the_best_ones_on_the_simplex() -> None:
    rng = np.random.default_rng(0)
    donors, target = rng.normal(size=(9, 20)), rng.normal(size=9)
    found = simplex_weights(donors, target)
    assert found.min() >= 0 and found.sum() == pytest.approx(1)
    general = minimize(lambda w: float(((target - donors @ w) ** 2).sum()), np.full(20, 1 / 20),
                       bounds=[(0, 1)] * 20, constraints={"type": "eq", "fun": lambda w: w.sum() - 1},
                       method="SLSQP", options={"maxiter": 2000, "ftol": 1e-14})
    assert float(((target - donors @ found) ** 2).sum()) == pytest.approx(general.fun, rel=1e-6)
    # A place that is a mixture of two others is recognised as such.
    planted = np.zeros(20)
    planted[[3, 7]] = 0.3, 0.7
    assert simplex_weights(donors, donors @ planted) == pytest.approx(planted, abs=1e-9)
    # With characteristics, their importance is chosen so that the earlier outcome is matched.
    x = np.vstack([rng.normal(size=20), donors[[0, 4, 8]]])
    outcome = np.column_stack([donors @ planted, donors])
    match = best_match(np.column_stack([x @ planted, x]), outcome, 0, np.arange(1, 21))
    assert match.weights(outcome, 0, np.arange(1, 21)) == pytest.approx(planted, abs=0.02)


@pytest.mark.recovery
def test_the_placebo_interval_ends_where_the_test_rejects() -> None:
    before, after = np.arange(9), np.arange(9, 13)
    for treated in (1, 4):
        y, own, others = _places(np.random.default_rng(3), 34, treated, effect=2.0)
        found = placebo_test(synthetic_gaps(y, own, others, before, after), seed=1).effect
        assert found.low < 2.0 < found.high and found.se is None and found.p_value < 0.05
        for bound in (found.low, found.high):
            moved = y.copy()
            moved[np.ix_(own, after)] -= bound
            p = placebo_test(synthetic_gaps(moved, own, others, before, after), seed=1).effect.p_value
            assert p == pytest.approx(0.05, abs=0.04)
    # Ten untreated places can never reject at 5 %: the interval is open, and not cut short.
    y, own, others = _places(np.random.default_rng(4), 11, 1, effect=50.0)
    few = placebo_test(synthetic_gaps(y, own, others, before, after), seed=1).effect
    assert few.p_value == pytest.approx(1 / 11) and np.isinf(few.low) and np.isinf(few.high)


@pytest.mark.recovery
def test_the_series_model_agrees_with_generalised_least_squares() -> None:
    """At one autocorrelation of the grid, with a gap in the series, against the full covariance."""
    rng = np.random.default_rng(5)
    ordinal = np.r_[100:130, 134:160]
    design = Design.build(ordinal, 140, season_terms(ordinal, "quarter"))
    y = rng.normal(size=len(ordinal)) + 2.0 * (ordinal >= 140)
    fit = fit_series(y, design.x, ordinal)
    g = 200
    r1, r2 = segmented.FIRST[g], segmented.SECOND[g]
    related = [1.0, r1]
    while len(related) < 30:
        related.append(r1 * (1 - r2) * related[-1] + r2 * related[-2])
    apart = np.abs(np.subtract.outer(ordinal, ordinal))
    same = np.equal.outer(ordinal < 132, ordinal < 132)
    inverse = np.linalg.inv(np.where(same, np.array(related)[np.minimum(apart, 29)], 0.0))
    information = design.x.T @ inverse @ design.x
    assert fit.beta[g] == pytest.approx(np.linalg.solve(information, design.x.T @ inverse @ y), abs=1e-9)
    left = y - design.x @ fit.beta[g]
    variance = float(left @ inverse @ left) / (len(y) - design.x.shape[1])
    assert fit.cov[g] == pytest.approx(np.linalg.inv(information) * variance, rel=1e-7)
    # The interval holds 95 % of the averaged distribution.
    c = design.average_effect()
    e = fit.effect(c, 0.05)
    spread = np.sqrt(np.einsum("i,gij,j->g", c, fit.cov, c))
    for bound, share in ((e.low, 0.025), (e.high, 0.975)):
        below = float(fit.weight @ student.cdf((bound - fit.beta @ c) / spread, fit.df))
        assert below == pytest.approx(share)
    assert e.low < 2.0 < e.high


@pytest.mark.recovery
def test_the_test_of_earlier_trends_with_three_treated_places() -> None:
    """Clustered errors reject far too often here; drawing the treated places again does not."""
    usual, redrawn, seen = [], [], []
    codes = np.arange(40)
    for seed in range(150):
        rng = np.random.default_rng([6, seed])
        y, own, _ = _places(rng, 40, 3)
        treated = np.zeros(40)
        treated[own] = 1
        by = group_time(y, np.where(treated == 1, 9.0, np.inf), codes, min_units=1)
        lead = [i for i, k in enumerate(by.relative) if k < -1]
        part = replace(by.by_period, value=by.by_period.value[lead], scores=by.by_period.scores[:, lead])
        usual.append(pre_trend_test(np.array([by.relative[i] + 1.0 for i in lead]), part) < 0.05)
        redrawn.append(pre_trend_redrawn(y[:, :9], treated, codes, 8, seed=seed, draws=499) < 0.05)
        y[own] += 0.4 * np.arange(13)
        seen.append(pre_trend_redrawn(y[:, :9], treated, codes, 8, seed=seed, draws=499) < 0.05)
    assert np.mean(usual) > 0.15 and np.mean(redrawn) < 0.10 and np.mean(seen) > 0.8


# ------------------------------------------------------------------ the regulation, from plan to report


@pytest.mark.recovery
def test_the_planted_effects_of_the_regulation_are_recovered(air: dict[str, Any]) -> None:
    truth = air["study"].truth
    effects = truth.loc[truth["regulated"], [c for c in truth if c.startswith("effect_")]]
    local = float(effects.to_numpy().mean())
    national = clean_air_regulation.NATIONAL_EFFECT_SHARE * local
    for method, planted, tolerance in (("impact.did", local, 0.5), ("impact.synthetic_control", local, 0.5),
                                       ("impact.its", national, 0.5)):
        found = air["effects"][method]
        assert found["status"] == "candidate" and found["impact"]["detected"], method
        assert _value(found, "interval_low") < planted < _value(found, "interval_high"), method
        assert abs(_value(found, "effect") - planted) < tolerance, method
        assert "fail" not in _verdicts(found).values(), method
    # Places and periods are counted as such: the minimum cell protects units, not places.
    synthetic, series = air["effects"]["impact.synthetic_control"], air["effects"]["impact.its"]
    assert (_value(synthetic, "treated_places"), _value(synthetic, "comparison_places")) == (6, 34)
    assert (_value(series, "periods_after"), _value(series, "periods_before")) == (48, 68)
    assert sum(w["weight"] for w in synthetic["robustness"]["weights"]) == pytest.approx(1, abs=0.01)
    low, high = _value(synthetic, "leave_one_out_low"), _value(synthetic, "leave_one_out_high")
    assert low <= _value(synthetic, "effect") <= high < 0
    used = [p["used"] for p in synthetic["robustness"]["series"]["points"]]
    assert used == ["before"] * 8 + ["left_out"] + ["after"] * 4        # announced in 2020, started in 2021


@pytest.mark.recovery
def test_few_treated_places(air: dict[str, Any], tmp_path: Path) -> None:
    """One place: a synthetic control and no difference in differences. Three: treated places redrawn."""
    def keep(n: int) -> Change:
        def change(table: pd.DataFrame) -> pd.DataFrame:
            regulated = sorted(table.loc[table[FIRST].notna(), "District"].unique())
            return table[~table["District"].isin(regulated[n:])]
        return change

    one = _from_data(air, tmp_path / "1", YEARBOOK, keep(1))
    found = _run(one, _copy(one, tmp_path / "1s"), "impact.synthetic_control")[0]
    assert "placebo test over 34 untreated places" in found["impact"]["uncertainty"]["inference"]["method"]
    assert _value(found, "interval_low") < -4.125 < _value(found, "interval_high")
    assert "the treated place," in found["statement"]["text"]["en"]
    with pytest.raises(MethodError, match="not feasible \\(row D7\\)"):
        _run(one, _copy(one, tmp_path / "1d"), "impact.did")
    three = _from_data(air, tmp_path / "3", YEARBOOK, keep(3))
    found = _run(three, three["run"], "impact.did")[0]
    inference = found["impact"]["uncertainty"]["inference"]
    assert inference["method"].startswith("randomisation test") and "drawing again" in inference["note"]["en"]
    assert _value(found, "treated_places") == 3 and found["status"] == "candidate"
    assert _value(found, "interval_low") < -4.125 < _value(found, "interval_high")


@pytest.mark.recovery
def test_places_that_start_at_several_dates(air: dict[str, Any], tmp_path: Path) -> None:
    def later(table: pd.DataFrame) -> pd.DataFrame:
        """Half of the regulated districts start in 2023, when their fall begins."""
        regulated = sorted(table.loc[table[FIRST].notna(), "District"].unique())
        moved = table["District"].isin(regulated[::2])
        table.loc[moved, FIRST] = 2023
        waiting = moved & table["Year"].isin([2021, 2022])
        table.loc[waiting, DISTRICTS] += table.loc[waiting, "Year"].map(clean_air_regulation.EFFECT).abs()
        return table

    ready = _from_data(air, tmp_path, YEARBOOK, later)
    with pytest.raises(MethodError, match="not feasible \\(row S2d\\)"):
        _run(ready, _copy(ready, tmp_path / "s"), "impact.synthetic_control")
    found = _run(ready, _copy(ready, tmp_path / "g"), "impact.did", method="impact.staggered")[0]
    planted = (3 * (-3.0 - 3 * 4.5) + 3 * (-2 * 4.5)) / 18
    assert _value(found, "treated_places") == 6 and "places treated" in found["statement"]["text"]["en"]
    assert _value(found, "interval_low") < planted < _value(found, "interval_high")


@pytest.mark.recovery
def test_a_series_of_places_and_a_comparison_series(air: dict[str, Any], tmp_path: Path,
                                                    monkeypatch: pytest.MonkeyPatch) -> None:
    """With enough years, the mean of the treated districts is a series; the others absorb the shocks."""
    monkeypatch.setattr(clean_air_regulation, "YEARS", list(range(2000, 2025)))
    ready = _ready(tmp_path, AIR, 40, 42, analysed=False)
    plan = {"dataset": "air_by_district", "primary_outcome": "IND1", "question": "EQ2"}
    alone = _run(ready, _copy(ready, tmp_path / "a"), "impact.its", **plan)[0]
    both = _run(ready, _copy(ready, tmp_path / "b"), "impact.its", **plan,
                parameters={"comparison": "untreated_places"})[0]
    width = lambda f: _value(f, "interval_high") - _value(f, "interval_low")  # noqa: E731
    assert _value(both, "interval_low") < -4.125 < _value(both, "interval_high")
    assert width(both) < width(alone) / 1.5
    assert {a["id"] for a in both["impact"]["assumptions"]} - {a["id"] for a in alone["impact"]["assumptions"]
                                                              } == {"comparison_unaffected"}
    assert "L-its-no-comparison" in alone["limits"] and "L-its-no-comparison" not in both["limits"]
    with pytest.raises(MethodError, match="untreated_places"):
        _run(ready, _copy(ready, tmp_path / "c"), "impact.its", **plan,
             parameters={"comparison": "pm10_mean"})

    # A covariate of a national series, as a difference or as a regressor.
    def declare(raw: dict[str, Any]) -> None:
        raw["sources"]["bulletin"]["columns"]["pm10_abroad"] = {"source": "Abroad"}
        raw["datasets"]["national_air"]["roles"]["covariate"] = ["pm10_abroad"]

    shock = np.cumsum(np.random.default_rng(1).normal(0, 1.0, 120))

    def abroad(table: pd.DataFrame) -> pd.DataFrame:
        table["PM10 national mean (µg/m³)"] += shock
        return table.assign(Abroad=np.round(20 + shock, 2))

    pack = _pack_variant(tmp_path, AIR, declare)
    series = _from_data(air, tmp_path / "abroad", BULLETIN, abroad, pack)
    assert advise(pack, series["run"])["facts"]["national_air"]["comparison_series"]
    alone = _run(series, _copy(series, tmp_path / "d"), "impact.its")[0]
    for how in ("difference", "regressor"):
        found = _run(series, _copy(series, tmp_path / how), "impact.its",
                     parameters={"comparison": "pm10_abroad", "comparison_as": how})[0]
        assert _value(found, "interval_low") < -1.03 < _value(found, "interval_high")
        assert width(found) < width(alone) / 2, how
        assert "comparison series" in found["impact"]["design"]["label"]["en"]


# ------------------------------------------------------------------ planted violations


@pytest.mark.diagnostics
def test_a_poor_fit_makes_a_synthetic_control_not_credible(air: dict[str, Any], tmp_path: Path) -> None:
    def alone(table: pd.DataFrame) -> pd.DataFrame:
        """Regulated districts swing every other year, as no other district does."""
        table.loc[table[FIRST].notna() & (table["Year"] % 2 == 0), DISTRICTS] += 6
        return table

    ready = _from_data(air, tmp_path, YEARBOOK, alone)
    found = _run(ready, ready["run"], "impact.synthetic_control")[0]
    assert found["status"] == "not_credible" and _verdicts(found)["fit"] == "fail"
    assert "Not credible" in found["statement"]["text"]["en"]


@pytest.mark.diagnostics
def test_an_effect_before_the_start_is_caught(air: dict[str, Any], tmp_path: Path) -> None:
    def early(table: pd.DataFrame) -> pd.DataFrame:
        table.loc[table[FIRST].notna() & (table["Year"] >= 2016), DISTRICTS] -= 4
        return table

    ready = _from_data(air, tmp_path / "places", YEARBOOK, early)
    found = _run(ready, _copy(ready, tmp_path / "s"), "impact.synthetic_control")[0]
    assert _verdicts(found)["placebo_in_time"] == "fail" and found["status"] == "not_credible"
    found = _run(ready, _copy(ready, tmp_path / "d"), "impact.did")[0]
    assert _verdicts(found)["pre_trend"] == "fail" and found["status"] == "not_credible"

    def broken(table: pd.DataFrame) -> pd.DataFrame:
        table.loc[table["Month"] >= "2017-11", "PM10 national mean (µg/m³)"] += 4
        return table

    ready = _from_data(air, tmp_path / "series", BULLETIN, broken)
    found = _run(ready, ready["run"], "impact.its")[0]
    assert _verdicts(found)["placebo_break"] == "fail" and found["status"] == "not_credible"


@pytest.mark.diagnostics
def test_notices_of_a_series(air: dict[str, Any], tmp_path: Path) -> None:
    """A month far from the others is flagged and kept; a declared event is a limit, by date and text."""
    def odd(table: pd.DataFrame) -> pd.DataFrame:
        table.loc[table["Month"] == "2018-03", "PM10 national mean (µg/m³)"] += 9
        return table

    def event(raw: dict[str, Any]) -> None:
        raw["policy"]["concurrent_events"] = [
            {"date": "2021-03-01", "text": {"en": "Fuel tax raised.", "fr": "Taxe relevée."}},
            {"date": "2035-01-01", "text": {"en": "Outside the window."}}]

    pack = _pack_variant(tmp_path, AIR, event)
    ready = _from_data(air, tmp_path / "odd", BULLETIN, odd, pack)
    found = _run(ready, ready["run"], "impact.its")[0]
    flagged = next(d for d in found["impact"]["diagnostics"] if d["id"] == "outliers")
    assert flagged["value"] >= 1 and flagged["verdict"] == "fail" and flagged["on_fail"] == "warning"
    assert found["status"] == "candidate" and _value(found, "periods_before") == 68
    assert "L-event-1" in found["limits"] and "L-event-2" not in found["limits"]
    doc = json.loads((ready["run"] / "findings.json").read_text(encoding="utf-8"))
    limit = next(x for x in doc["limits"] if x["id"] == "L-event-1")
    assert "2021-03-01: Fuel tax raised." in limit["limit"] and "Taxe" in limit["limit_fr"]


# ------------------------------------------------------------------ parameters and refusals


@pytest.mark.impact
def test_the_pool_and_the_window_follow_the_plan(air: dict[str, Any], tmp_path: Path) -> None:
    method, places = "impact.synthetic_control", air["study"].truth
    regulated, others = (places.loc[places["regulated"] == flag, "district"].tolist()
                         for flag in (True, False))

    def run(name: str, chosen: str = method, **parameters: Any) -> dict[str, Any]:
        return _run(air, _copy(air, tmp_path / name), chosen, parameters=parameters)[0]

    fewer = run("fewer", exclude_places=others[:4], donor_range={"vehicles_per_1000": [300, 470]})
    assert _value(fewer, "comparison_places") < 30
    assert not {w["place"] for w in fewer["robustness"]["weights"]} & set(others[:4])
    journal = (tmp_path / "fewer" / "run").rglob("journal*.jsonl")
    kept = [json.loads(line) for path in journal for line in path.read_text().splitlines()]
    counts = next(e["counts"] for e in kept if e["operation"] == "comparison_places")
    assert counts["untreated"] == 34 and counts["not_excluded"] == 30 > counts["in_range"]
    matched = run("matched", covariates=["vehicles_per_1000"], outcome_periods=["2012", "2016", "2019"])
    assert "vehicles_per_1000" in matched["impact"]["uncertainty"]["inference"]["note"]["en"]
    assert _value(matched, "interval_low") < -4.125 < _value(matched, "interval_high")
    announced = run("announced", no_anticipation=True)
    assert [p["used"] for p in announced["robustness"]["series"]["points"]].count("before") == 9
    phased = run("phased", "impact.its", transition=["2021-01", "2021-06"], no_anticipation=True)
    assert (_value(phased, "periods_after"), _value(phased, "periods_before")) == (42, 72)
    for name, chosen, parameters, message in (
            ("r1", method, {"exclude_places": [regulated[0]]}, "not untreated places"),
            ("r2", method, {"covariates": ["pm10_mean"]}, "measured before entry|not a characteristic"),
            ("r3", method, {"covariates": ["vehicles_per_1000"], "outcome_periods": ["2023"]}, "not before"),
            ("r4", "impact.its", {"comparison": "nothing"}, "not a covariate"),
            ("r5", "impact.its", {"transition": ["spring", "summer"]}, "not a pair of periods")):
        with pytest.raises(MethodError, match=message):
            run(name, chosen, **parameters)
    for chosen in (method, "impact.its"):
        with pytest.raises(MethodError, match="no subgroups"):
            _run(air, _copy(air, tmp_path / f"g{chosen}"), chosen, subgroups=["vehicles_per_1000"])


@pytest.mark.impact
def test_too_few_places_or_periods_say_so(air: dict[str, Any], tmp_path: Path) -> None:
    def twelve(table: pd.DataFrame) -> pd.DataFrame:
        free = sorted(table.loc[table[FIRST].isna(), "District"].unique())
        treated = sorted(table.loc[table[FIRST].notna(), "District"].unique())
        return table[table["District"].isin([*free[:12], treated[0]])]

    ready = _from_data(air, tmp_path / "places", YEARBOOK, twelve)
    found = _run(ready, ready["run"], "impact.synthetic_control")[0]
    assert _value(found, "interval_low") is None and not found["impact"]["detected"]
    text = found["statement"]["text"]["en"]
    assert "∞" in text and "No effect was detected" in text
    assert _verdicts(found)["placebo_in_time"] == "not_applicable"      # it could never have rejected
    short = _from_data(air, tmp_path / "series", BULLETIN, lambda t: t[t["Month"] >= "2020-03"])
    with pytest.raises(MethodError, match="not feasible \\(row I2\\)"):
        _run(short, short["run"], "impact.its")
    # One cycle before the start: the seasons are left out, and that is a limit.
    year = _from_data(air, tmp_path / "year", BULLETIN, lambda t: t[t["Month"] >= "2019-08"])
    found = _run(year, year["run"], "impact.its")[0]
    assert "L-its-season" in found["limits"]


# ------------------------------------------------------------------ advisor, disclosure, determinism, reports


@pytest.mark.advisor
def test_detectable_effects_never_read_an_outcome_after_the_start(air: dict[str, Any], tmp_path: Path
                                                                  ) -> None:
    def scrambled(table: pd.DataFrame) -> pd.DataFrame:
        column = next(c for c in table if c.startswith("PM10"))
        late = table["Year"] >= 2021 if "Year" in table else table["Month"] >= "2021-01"
        table.loc[late, column] = np.random.default_rng(0).normal(500, 100, int(late.sum()))
        return table

    def detectable(ready: dict[str, Any]) -> dict[str, dict[str, Any]]:
        found = advise(ready["pack"], ready["run"])["designs"]
        return {d["design"]: d["minimum_detectable_effect"] for d in found
                if d.get("minimum_detectable_effect")}

    plain = detectable({**air, "run": air["unplanned"]})
    for name in (YEARBOOK, BULLETIN):
        assert detectable(_from_data(air, tmp_path / name, name, scrambled)) == plain
    for method in ("impact.synthetic_control", "impact.its"):
        found = air["effects"][method]
        spread = _value(found, "interval_high") - _value(found, "interval_low")
        achieved = 2.8 * spread / (2 * 1.96)
        assert 0.5 < plain[method]["in_outcome_units"] / achieved < 2, method


@pytest.mark.disclosure
@pytest.mark.determinism
def test_reports_of_the_regulation(air: dict[str, Any], tmp_path: Path) -> None:
    from polisight.evaluation.plan import draft_plan, lock_plan, pack_entries
    from polisight.methods.runner import run_methods

    lock = lock_plan(draft_plan(air["pack"], pack_entries(air["pack"])), "analyst")
    texts = []
    for name in ("first", "second"):
        run = _copy({"run": air["unplanned"]}, tmp_path / name)
        run_methods(run, air["pack"], list(METHODS), lock=lock, data_dir=air["data"])
        write_reports(run, air["pack"])
        assert scan_exports(run / "exports") == []
        texts.append([(run / p).read_text(encoding="utf-8") for p in (
            "findings.json", "exports/report_en.html", "exports/report_fr.html")])
    assert texts[0] == texts[1]
    _, english, french = texts[0]
    for words in ("weighted average of comparison places", "projection from the earlier trend",
                  "Treated places", "Periods after the start", "autoregressive errors"):
        assert words in english, words
    for words in ("moyenne pondérée des lieux de comparaison", "projection selon la tendance antérieure",
                  "Lieux traités", "tirages de 6 lieux parmi 40", "erreurs autorégressives"):
        assert words in french, words
    assert len(re.findall(r"<svg", english)) == 4       # the theory of change, and one figure by design
    assert "means by year" in english                   # 116 months are not printed one by one
