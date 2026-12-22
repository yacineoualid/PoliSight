"""Milestone 12: rules as data, simulation of a rule change, value for money, surveys.

docs/SPEC_PHASE2.md, sections 10 and 23. Figures are compared with ones worked out here from the
raw synthetic files, or by hand; never with the engine's own intermediate results.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from polisight.advisor.advise import advise
from polisight.cli import main
from polisight.core.economics import EconomicsSpec, Uncertain
from polisight.core.pack import Pack
from polisight.core.policy import Costs
from polisight.core.rules import Amount, Rule, RuleError, amounts, describe, evaluate
from polisight.disclosure.scan import scan_exports
from polisight.economics.costs import cost_table
from polisight.economics.effects import UnitEffect
from polisight.evaluation.plan import PlanError, draft_plan, lock_plan, pack_entries
from polisight.llm.evidence import build_evidence, render
from polisight.llm.guardrails import Rules, check_item
from polisight.llm.schema import InsightItem, RecommendationItem
from polisight.methods.context import MethodError
from polisight.methods.runner import run_methods
from polisight.prep.datasets import DatasetError
from polisight.prep.pipeline import prepare
from polisight.reports import write_reports
from polisight.validation.review import ReviewError, record_review, reviewed_findings
from tests.test_impact import YES, _copy, _pack_variant, _ready, _run, _value

REPO = Path(__file__).resolve().parents[1]
GRANT, MEALS = REPO / "packs" / "study_grant_threshold", REPO / "packs" / "school_meals_rollout"
AIR = REPO / "packs" / "clean_air_regulation"
SIMULATE, CE, CB = "simulation.rule_change", "economics.cost_effectiveness", "economics.cost_benefit"
INCOME = "Household income (yearly)"
Change = Callable[[pd.DataFrame], pd.DataFrame]
RECOMMENDATION = {
    "horizon": 1,
    "actor": "the ministry",
    "cost_and_legal_feasibility": "unknown",
    "robustness_of_finding": "conditional",
    "equity_incidence": "unknown",
    "status_note": "informed orientation",
}


def _all(run: Path, family: str) -> list[dict[str, Any]]:
    doc = json.loads((run / "findings.json").read_text(encoding="utf-8"))
    return [f for f in doc["findings"] if f.get("family") == family]


def _planned(
    ready: dict[str, Any], run: Path, method: str, pack: Pack | None = None, **changes: Any
) -> list[dict[str, Any]]:
    _run(ready, run, method, pack, **changes)
    return _all(run, "simulation" if method == SIMULATE else "cost")


def _checks(finding: dict[str, Any]) -> dict[str, str]:
    block = finding.get("simulation") or finding["cost"]
    return {d["id"]: d["verdict"] for d in block["diagnostics"]}


def _changed(
    ready: dict[str, Any], tmp_path: Path, change: Change, pack: Pack | None = None
) -> dict[str, Any]:
    """The grant study with its file of applications changed, prepared again."""
    folder = tmp_path / "data"
    folder.mkdir(parents=True)
    change(pd.read_csv(ready["data"] / "grant_applications.csv")).to_csv(
        folder / "grant_applications.csv", index=False
    )
    pack = pack or ready["pack"]
    prepare(pack, folder, tmp_path / "run", tmp_path / "vault")
    return {**ready, "pack": pack, "data": folder, "run": tmp_path / "run"}


@pytest.fixture(scope="module")
def grant(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    return _ready(tmp_path_factory.mktemp("grant"), GRANT, 2000, 42, analysed=False)


@pytest.fixture(scope="module")
def meals(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """The school study with its effect estimated, released and accepted, before any cost analysis."""
    ready = _ready(tmp_path_factory.mktemp("meals"), MEALS, 300, 42, analysed=False)
    lock = lock_plan(draft_plan(ready["pack"], pack_entries(ready["pack"])), "analyst")
    run_methods(ready["run"], ready["pack"], ["impact.staggered"], lock=lock)
    write_reports(ready["run"], ready["pack"])
    ready["lock"], ready["pending"] = lock, _copy(ready, tmp_path_factory.mktemp("meals-pending"))
    ready["effect"] = _all(ready["run"], "impact")[0]
    record_review(ready["run"], ready["effect"]["id"], "accepted", "reviewer", checklist=YES)
    return ready


def _costs(
    ready: dict[str, Any], tmp_path: Path, methods: tuple[str, ...] = (CE, CB)
) -> list[dict[str, Any]]:
    run = _copy(ready, tmp_path)
    run_methods(run, ready["pack"], list(methods))
    return _all(run, "cost")


# ------------------------------------------------------------------ rules and amounts


@pytest.mark.simulation
def test_rules_are_read_as_data_and_missing_values_stay_undecided() -> None:
    table = pd.DataFrame(
        {"income": [8, 12, 15, None, None], "size": [2, None, 5, 1, 5], "region": ["n", "s", None, "n", "s"]}
    )
    low, large = {"var": "income", "op": "<=", "value": 12}, {"var": "size", "op": ">=", "value": 4}

    def read(raw: dict[str, Any]) -> tuple[list[bool], list[bool]]:
        found = evaluate(Rule.model_validate(raw), table)
        return found.yes.tolist(), found.unknown.tolist()

    assert read(low) == ([True, True, False, False, False], [False, False, False, True, True])
    # One refusal settles `all`, one agreement settles `any`; otherwise a missing value leaves it open.
    assert read({"all": [low, large]}) == ([False] * 5, [False, True, False, False, True])
    assert read({"any": [low, large]}) == (
        [True, True, True, False, True],
        [False, False, False, True, False],
    )
    assert read({"not": low}) == ([False, False, True, False, False], [False, False, False, True, True])
    assert read({"var": "income", "op": "is_missing"}) == ([False, False, False, True, True], [False] * 5)
    assert read({"var": "region", "op": "in", "value": ["n", "w"]})[0] == [True, False, False, True, False]
    assert read({"var": "region", "op": "!=", "value": "n"}) == (
        [False, True, False, False, True],
        [False, False, True, False, False],
    )
    assert read({"var": "income", "op": "between", "value": [8, 12]})[0] == [True, True, False, False, False]
    rule = Rule.model_validate(
        {"any": [low, {"all": [large, {"not": {"var": "region", "op": "==", "value": "s"}}]}]}
    )
    assert rule.variables() == ["income", "size", "region"]
    assert describe(rule) == "income ≤ 12 or (size ≥ 4 and not (region = s))"
    assert describe(rule, "fr") == "income ≤ 12 ou (size ≥ 4 et non (region = s))"
    with pytest.raises(RuleError, match="`wealth`, which the data do not record"):
        evaluate(Rule.model_validate({"var": "wealth", "op": ">", "value": 1}), table)
    with pytest.raises(RuleError, match="does not hold numbers"):
        evaluate(Rule.model_validate({"var": "region", "op": ">", "value": 1}), table)
    for raw in (
        {},
        {"var": "income"},
        {"var": "income", "op": "<=", "value": "12"},
        {"all": []},
        {"var": "income", "op": "__import__", "value": 1},
        {"all": [low], "any": [low]},
        {"var": "income", "op": "between", "value": [12, 8]},
        {"var": "x", "op": "is_missing", "value": 1},
        {"expression": "income <= 12"},
    ):
        with pytest.raises(ValidationError):
            Rule.model_validate(raw)


@pytest.mark.simulation
def test_amounts() -> None:
    table = pd.DataFrame({"fees": [100.0, 1000.0, None], "income": [5, 6, 12.0]})
    assert amounts(Amount(kind="fixed", value=7), table).tolist() == [7, 7, 7]
    half = amounts(Amount(kind="rate", of="fees", share=0.5, cap=300), table)
    assert half[:2].tolist() == [50, 300] and np.isnan(half[2])
    steps = [{"up_to": 5, "value": 40}, {"up_to": 10, "value": 20}]
    assert amounts(
        Amount.model_validate({"kind": "bracket", "of": "income", "steps": steps}), table
    ).tolist() == [40, 20, 0]
    for raw in (
        {"kind": "fixed"},
        {"kind": "rate", "share": 0.5},
        {"kind": "fixed", "value": -1},
        {"kind": "bracket", "of": "income", "steps": list(reversed(steps))},
    ):
        with pytest.raises(ValidationError):
            Amount.model_validate(raw)


# ------------------------------------------------------------------ simulation


@pytest.mark.simulation
def test_the_simulator_finds_who_enters_who_leaves_and_the_cost(
    grant: dict[str, Any], tmp_path: Path
) -> None:
    run = _copy(grant, tmp_path)
    moved, large = _planned(grant, run, SIMULATE)
    raw = pd.read_csv(grant["data"] / "grant_applications.csv")
    income, paid = raw[INCOME], raw["Grant paid (1/0)"] == 1
    now, then = income <= 12000, income <= 14000
    take_up = paid[now].mean()
    assert _value(moved, "entitled_now") == now.sum() and _value(moved, "entitled_then") == then.sum()
    assert _value(moved, "entrants") == (then & ~now).sum() and _value(moved, "leavers") == 0
    assert _value(moved, "cost_now") == pytest.approx(6000 * paid[now].sum(), abs=1)
    assert _value(moved, "cost_difference") == pytest.approx(6000 * take_up * (then & ~now).sum(), abs=1)
    half = 1.96 * 6000 * (then & ~now).sum() * np.sqrt(take_up * (1 - take_up) / now.sum())
    assert _value(moved, "cost_difference_high") - _value(moved, "cost_difference") == pytest.approx(
        half, rel=0.01
    )
    # The second rule moves units both ways and pays two amounts.
    other = (income <= 10000) | ((income <= 14000) & (raw["Household size"] >= 4))
    pays = np.where(income <= 8000, 7000, 5000)
    assert (_value(large, "entrants"), _value(large, "leavers"), _value(large, "unchanged")) == (
        (other & ~now).sum(),
        (now & ~other).sum(),
        (now & other).sum(),
    )
    assert _value(large, "cost_then") == pytest.approx(take_up * pays[other].sum(), abs=1)
    for found in (moved, large):
        assert found["status"] == "candidate" and "fail" not in _checks(found).values()
        assert "Static simulation: no change in behaviour is modelled" in found["statement"]["text"]["en"]
        assert "Simulation statique" in found["statement"]["text"]["fr"]
        assert found["simulation"]["coverage"] == "wider" and found["plan"]["status"] == "prespecified"
    # Composition of those who would enter, and nothing about any unit.
    mix = pd.read_csv(run / "results" / SIMULATE / "composition_eq3.csv")
    women = mix[(mix.alternative == "threshold_14000") & (mix.group == "entrants") & (mix.category == "F")]
    assert women["cell_n"].item() == ((then & ~now) & (raw["Sex"] == "F")).sum()
    write_reports(run, grant["pack"])
    assert scan_exports(run / "exports") == []
    written = "".join(p.read_text(encoding="utf-8") for p in (run / "results" / SIMULATE).iterdir())
    written += (run / "findings.json").read_text(encoding="utf-8")
    assert not re.search(r"AP\d{5}|G202\d-\d{5}", written)
    report = (run / "exports" / "report_en.html").read_text(encoding="utf-8")
    assert "Nobody changes what they do" in report and "what was simulated" in report


@pytest.mark.simulation
@pytest.mark.disclosure
def test_a_small_group_that_would_enter_is_withheld_with_all_that_reveals_it(
    grant: dict[str, Any], tmp_path: Path
) -> None:
    incomes = np.sort(pd.read_csv(grant["data"] / "grant_applications.csv")[INCOME])
    just_above = int(incomes[incomes > 12000][2])  # three units enter
    run = _copy(grant, tmp_path)
    found = _planned(
        grant,
        run,
        SIMULATE,
        parameters={
            "alternatives": [
                {
                    "id": "little",
                    "label": {"en": "a little higher"},
                    "rule": {"var": "household_income", "op": "<=", "value": just_above},
                }
            ]
        },
    )[0]
    for name in (
        "entrants",
        "entitled_then",
        "unchanged",
        "cost_then",
        "cost_difference",
        "cost_difference_low",
    ):
        assert _value(found, name) is None, name
    assert _value(found, "entitled_now") == (incomes <= 12000).sum()
    text = found["statement"]["text"]["en"]
    assert "a number that is withheld would enter" in text and "would reveal a small group" in text
    write_reports(run, grant["pack"])
    assert scan_exports(run / "exports") == []
    table = pd.read_csv(run / "exports" / "tables" / "simulation_composition_eq3.csv")
    assert table.loc[table["group"] == "entrants", "share_pct"].isna().all()


@pytest.mark.simulation
def test_what_the_data_cover_decides_what_can_be_answered(grant: dict[str, Any], tmp_path: Path) -> None:
    ready = _changed(grant, tmp_path, lambda t: t[(t["Grant paid (1/0)"] == 1) & (t[INCOME] <= 12000)])
    verdicts = {d["design"]: d["row"] for d in advise(ready["pack"], ready["run"])["designs"]}
    assert verdicts[SIMULATE] == "X2c"
    lower = {
        "id": "lower",
        "label": {"en": "threshold at 9 000"},
        "rule": {"var": "household_income", "op": "<=", "value": 9000},
    }
    found = _planned(ready, ready["run"], SIMULATE, parameters={"alternatives": [lower]})[0]
    assert found["simulation"]["coverage"] == "beneficiaries"
    names = {s["name"] for s in found["statistics"]}
    assert "leavers" in names and not names & {"entrants", "entitled_then"}
    assert "Who would enter cannot be answered" in found["statement"]["text"]["en"]
    left = (pd.read_csv(ready["data"] / "grant_applications.csv")[INCOME] > 9000).sum()
    assert _value(found, "leavers") == left and _value(found, "cost_difference") == -6000 * left


@pytest.mark.simulation
@pytest.mark.diagnostics
def test_a_rule_that_is_not_the_one_applied_is_not_credible(grant: dict[str, Any], tmp_path: Path) -> None:
    def wrong(raw: dict[str, Any]) -> None:
        raw["policy"]["applies_to"]["eligibility"]["rule"] = {
            "var": "household_income",
            "op": "<=",
            "value": 7000,
        }

    pack = _pack_variant(tmp_path, GRANT, wrong)
    ready = _changed(grant, tmp_path / "wrong", lambda t: t, pack)
    found = _planned(ready, ready["run"], SIMULATE, pack)[0]
    assert found["status"] == "not_credible" and _checks(found)["rule_matches_least"] == "fail"

    def holes(share: float) -> Change:
        def change(table: pd.DataFrame) -> pd.DataFrame:
            gone = np.random.default_rng(1).random(len(table)) < share
            table[INCOME] = table[INCOME].astype(float).mask(gone)
            return table

        return change

    for share, status, verdict in ((0.10, "candidate", "pass"), (0.30, "not_credible", "fail")):
        ready = _changed(grant, tmp_path / str(share), holes(share))
        found = _planned(ready, ready["run"], SIMULATE)[0]
        assert found["status"] == status and _checks(found)["undecided_most"] == verdict
        assert _checks(found)["undecided"] == "fail"
        assert _value(found, "units_undecided") == pytest.approx(2000 * share, rel=0.2)


@pytest.mark.simulation
def test_take_up_and_refusals(grant: dict[str, Any], tmp_path: Path) -> None:
    def run(name: str, **parameters: Any) -> dict[str, Any]:
        return _planned(grant, _copy(grant, tmp_path / name), SIMULATE, parameters=parameters)[0]

    entrants = _value(run("full", take_up={"source": "full"}), "entrants")
    assert _value(run("full2", take_up={"source": "full"}), "cost_difference") == 6000 * entrants
    guess = {
        "source": "assumed",
        "rate": {"kind": "triangular", "low": 0.5, "value": 0.6, "high": 0.7},
        "origin": "survey of applicants",
    }
    assumed = run("assumed", take_up=guess)
    assert _value(assumed, "cost_difference") == pytest.approx(0.6 * 6000 * entrants)
    assert 0.5 * 6000 * entrants < _value(assumed, "cost_difference_low") < _value(assumed, "cost_difference")
    assert any("survey of applicants" in a["en"] for a in assumed["simulation"]["assumptions"])
    by = run("by", take_up={"source": "observed", "by": "sex"})
    raw = pd.read_csv(grant["data"] / "grant_applications.csv")
    now, enter = raw[INCOME] <= 12000, raw[INCOME].between(12001, 14000)
    rate = raw[now].groupby("Sex")["Grant paid (1/0)"].mean()
    assert _value(by, "cost_difference") == pytest.approx(6000 * raw.loc[enter, "Sex"].map(rate).sum(), abs=1)
    rule = {"id": "a", "label": {"en": "a"}}
    for name, variable, message in (
        ("late", "enrolled_next_year", "measured after entry"),
        ("none", "wealth", "without a role"),
    ):
        with pytest.raises(MethodError, match=message):
            run(name, alternatives=[{**rule, "rule": {"var": variable, "op": ">", "value": 0}}])
    with pytest.raises(PlanError, match="only under a locked analysis plan"):
        run_methods(_copy(grant, tmp_path / "nolock"), grant["pack"], [SIMULATE])
    with pytest.raises(ValidationError, match="says where it comes from"):
        run("nosource", take_up={**guess, "origin": ""})


@pytest.mark.simulation
@pytest.mark.disclosure
def test_a_survey_is_weighted_and_its_sampling_error_is_reported(
    grant: dict[str, Any], tmp_path: Path
) -> None:
    """Households drawn by cluster in two regions: totals stand for the population."""
    rng = np.random.default_rng(5)
    size = 1200
    cluster = rng.integers(0, 60, size)
    survey = pd.DataFrame(
        {
            "Person": [f"P-{i:05d}" for i in range(size)],
            "Weight": np.round(rng.uniform(50, 150, size), 1),
            "Village": [f"v{c}" for c in cluster],
            "Region": np.where(cluster < 20, "north", "south"),
            "Income": np.round(rng.lognormal(np.log(12500), 0.4, size) * (1 + 0.1 * (cluster % 3))),
            "Sex": rng.choice(["F", "M"], size),
        }
    )
    survey.loc[:6, "Weight"] = np.array([0, np.nan, -3, 0, 0, 0, 0])

    def declare(raw: dict[str, Any]) -> None:
        for name in (
            "population",
            "blocks",
            "cohort",
            "equity_dimensions",
            "study_table",
            "representation",
            "spaces",
            "dictionary",
            "unit",
        ):
            raw.pop(name, None)
        raw["sources"] = {
            "households": {
                "file": {"patterns": ["survey.csv"]},
                "columns": {
                    "person": {"source": "Person", "identifier": "direct"},
                    "w": {"source": "Weight"},
                    "village": {"source": "Village"},
                    "region": {"source": "Region"},
                    "household_income": {"source": "Income"},
                    "sex": {"source": "Sex"},
                },
            }
        }
        raw["datasets"] = {
            "households": {
                "shape": "survey",
                "source": "households",
                "entity": {"id": "household", "kind": "person"},
                "roles": {
                    "unit_id": "person",
                    "weight": "w",
                    "cluster": "village",
                    "stratum": "region",
                    "covariate": ["household_income"],
                    "equity_dimension": ["sex"],
                },
            }
        }
        raw["evaluation"] = {"questions": [q for q in raw["evaluation"]["questions"] if q["id"] == "EQ3"]}
        raw["economics"], raw["privacy"]["correspondence"] = {}, []
        plan = next(d for d in raw["designs"] if d["method"] == SIMULATE)
        plan["dataset"] = "households"
        plan["parameters"]["alternatives"] = plan["parameters"]["alternatives"][:1]
        plan["parameters"]["take_up"] = {
            "source": "assumed",
            "rate": {"value": 0.8},
            "origin": "agency report",
        }
        raw["designs"] = [plan]

    pack = _pack_variant(tmp_path, GRANT, declare)
    data = tmp_path / "data"
    data.mkdir()
    survey.to_csv(data / "survey.csv", index=False)
    with pytest.raises(DatasetError, match="vault"):
        prepare(pack, data, tmp_path / "novault", None)
    prepare(pack, data, tmp_path / "run", tmp_path / "vault")
    stored = (tmp_path / "run" / "store" / "datasets" / "households.csv").read_text(encoding="utf-8")
    assert "P-0" not in stored and len(stored.splitlines()) == 1 + size - 7
    summary = json.loads((tmp_path / "run" / "results" / "datasets" / "summary.json").read_text())[
        "households"
    ]
    assert summary["rows_without_weight"] == 7 and summary["clusters"] == 60 and summary["strata"] == 2
    found = _planned({"pack": pack, "data": data}, tmp_path / "run", SIMULATE, pack)[0]
    kept = survey[7:]
    enter = kept["Income"].between(12001, 14000)
    total = float((kept["Weight"] * enter).sum())
    assert _value(found, "entrants") == pytest.approx(total, rel=1e-6)
    variance = 0.0
    for _, part in (kept["Weight"] * enter).groupby(kept["Region"]):
        t = part.groupby(kept.loc[part.index, "Village"]).sum()
        variance += len(t) / (len(t) - 1) * ((t - t.mean()) ** 2).sum()
    assert _value(found, "entrants_high") - total == pytest.approx(1.959964 * np.sqrt(variance), rel=1e-4)
    assert _value(found, "cost_difference") == pytest.approx(0.8 * 6000 * total, rel=1e-6)
    assert "about" in found["statement"]["text"]["en"] and found["simulation"]["coverage"] == "wider"
    survey.assign(Person="same").to_csv(data / "survey.csv", index=False)
    with pytest.raises(DatasetError, match="repeated"):
        prepare(pack, data, tmp_path / "again", tmp_path / "vault2")


# ------------------------------------------------------------------ costs by hand


@pytest.mark.economics
def test_prices_discounting_and_perspective_by_hand() -> None:
    costs = Costs.model_validate(
        {
            "currency": "u",
            "price_year": 2020,
            "items": [
                {
                    "id": "a",
                    "label": {"en": "a"},
                    "prices": "current",
                    "by_year": {2020: 100, 2021: 110},
                    "source": {"text": "s"},
                    "factor": {"kind": "uniform", "low": 0.9, "high": 1.1},
                },
                {
                    "id": "b",
                    "label": {"en": "b"},
                    "kind": "opportunity",
                    "by_year": {2021: 50},
                    "source": {"text": "s"},
                },
            ],
        }
    )
    economics = EconomicsSpec.model_validate(
        {"deflator": {"by_year": {2020: 100, 2021: 110}, "publication": {"text": "index"}}}
    )
    public = cost_table(costs, economics, [2020, 2021, 2022], 2020, 0.05, "public_budget")
    assert public.constant.tolist() == [[100, 100, 0]]  # 110 of 2021 are worth 100 of 2020
    assert public.discounted[0] == pytest.approx(100 + 100 / 1.05)
    society = cost_table(costs, economics, [2020, 2021], 2021, 0.05, "society")
    assert society.discounted.tolist() == pytest.approx([100 * 1.05 + 100, 50])  # base year 2021
    drawn = society.draw(np.random.default_rng(0), 20000)
    assert drawn.min() >= 0.9 * 205 + 50 and drawn.max() <= 1.1 * 205 + 50
    assert drawn.mean() == pytest.approx(255, rel=0.005)
    with pytest.raises(MethodError, match="no price index"):
        cost_table(costs, EconomicsSpec(), [2020], 2020, 0, "society")
    with pytest.raises(MethodError, match="no figure for \\[2021\\]"):
        cost_table(
            costs,
            EconomicsSpec.model_validate(
                {"deflator": {"by_year": {2020: 100}, "publication": {"text": "index"}}}
            ),
            [2021],
            2020,
            0,
            "society",
        )
    # Draws of an effect keep the estimate in the middle and the interval at 95 %, even when lopsided.
    drawn = UnitEffect(2.0, 1.0, 5.0, "", None, None).draw(np.random.default_rng(0), 200000)
    assert np.quantile(drawn, [0.025, 0.5, 0.975]) == pytest.approx([1.0, 2.0, 5.0], abs=0.03)
    for raw in (
        {"kind": "uniform", "low": 2, "high": 1},
        {"kind": "normal", "value": 1},
        {"kind": "fixed"},
        {"kind": "triangular", "low": 0, "value": 3, "high": 2},
    ):
        with pytest.raises(ValidationError):
            Uncertain.model_validate(raw)


@pytest.mark.economics
def test_cost_effectiveness_and_cost_benefit_against_the_raw_files(
    meals: dict[str, Any], tmp_path: Path
) -> None:
    ratio, net = _costs(meals, tmp_path)
    raw = pd.read_csv(meals["data"] / "school_year_records.csv")
    index = {2019: 100.0, 2020: 101.5, 2021: 104.0, 2022: 110.0, 2023: 115.0, 2024: 117.5}
    paid = {2019: 900000, 2020: 950000, 2021: 1900000, 2022: 1950000, 2023: 2900000, 2024: 2950000}
    time = {2019: 150000, 2020: 150000, 2021: 300000, 2022: 300000, 2023: 450000, 2024: 450000}
    year, served = raw["School year (start)"], raw["School year (start)"] >= raw["First year with meals"]
    cost = sum(paid[y] / index[y] * 100 / 1.03 ** (y - 2019) for y in paid)
    others = sum(time[y] / 1.03 ** (y - 2019) for y in time)
    weight = sum((served & (year == y)).sum() / 1.03 ** (y - 2019) for y in paid)
    effect = _value(meals["effect"], "effect")  # points of attendance: a rate stays a rate
    assert _value(ratio, "cost") == pytest.approx(cost, rel=1e-6)
    assert _value(ratio, "units_reached") == served.sum()
    assert _value(ratio, "outcome_gained") == pytest.approx(effect * weight, rel=1e-3)
    assert _value(ratio, "cost_per_unit") == pytest.approx(cost / (effect * weight), rel=1e-3)
    assert (
        _value(ratio, "cost_per_unit_low")
        < _value(ratio, "cost_per_unit")
        < _value(ratio, "cost_per_unit_high")
    )
    assert _value(ratio, "break_even_effect") == pytest.approx(cost / (8000 * weight), rel=1e-3)
    # Society also counts teachers' time; the value of a point is 10,000.
    assert _value(net, "cost") == pytest.approx(cost + others, rel=1e-6)
    assert _value(net, "net_present_value") == pytest.approx(
        10000 * effect * weight - cost - others, rel=1e-3
    )
    assert _value(net, "benefit_cost_ratio") == pytest.approx(
        10000 * effect * weight / (cost + others), rel=1e-2
    )
    assert _value(net, "break_even_value") == pytest.approx((cost + others) / (effect * weight), rel=1e-3)
    text = net["statement"]["text"]
    assert "Not valued, and not zero: what pupils eat and their health" in text["en"]
    for found in (ratio, net):
        assert found["cost"]["basis"] == "finding" and found["cost"]["rests_on"] == [meals["effect"]["id"]]
        assert all(e["source"] for e in found["cost"]["entered"]) and found["status"] == "candidate"
        assert "The effect is that of F-0001" in found["statement"]["text"]["en"]
        assert "discounted at 3 % to 2019" in found["statement"]["text"]["en"]
    assert _costs(meals, tmp_path / "again") == [ratio, net]  # seeded


@pytest.mark.economics
def test_only_an_accepted_effect_is_used_and_the_result_falls_with_it(
    meals: dict[str, Any], tmp_path: Path
) -> None:
    pack, name = meals["pack"], meals["effect"]["id"]
    waiting = _copy({"run": meals["pending"]}, tmp_path / "waiting")
    with pytest.raises(MethodError, match=f"{name} is candidate; it awaits a decision"):
        run_methods(waiting, pack, [CE])
    assert run_methods(waiting, pack, [CE], may_wait=True)[0]["status"] == "waiting"
    assert not _all(waiting, "cost")
    record_review(waiting, name, "rejected", "reviewer", comment="not what happened")
    with pytest.raises(MethodError, match=f"{name} is rejected; it cannot be used"):
        run_methods(waiting, pack, [CE])
    run = _copy(meals, tmp_path / "falls")
    run_methods(run, pack, [CE])
    write_reports(run, pack)
    cost = _all(run, "cost")[0]["id"]
    with pytest.raises(ReviewError, match="not renamed"):
        record_review(run, cost, "amended", "reviewer", name="cheap")
    record_review(run, cost, "accepted", "reviewer")
    status = lambda: {f["id"]: f["status"] for f in reviewed_findings(run)["findings"]}  # noqa: E731
    assert status()[cost] == "validated"
    record_review(run, name, "rejected", "reviewer", comment="second thoughts")
    assert status()[cost] == "not_credible"
    fallen = next(f for f in reviewed_findings(run)["findings"] if f["id"] == cost)
    assert fallen["reason"] == f"the effect it rests on is not validated: {name}"


@pytest.mark.economics
def test_an_effect_that_is_not_detected_gives_no_cost_per_unit(grant: dict[str, Any], tmp_path: Path) -> None:
    run = _copy(grant, tmp_path)
    lock = lock_plan(draft_plan(grant["pack"], pack_entries(grant["pack"])), "analyst")
    run_methods(run, grant["pack"], ["impact.rd"], lock=lock)
    write_reports(run, grant["pack"])
    record_review(run, "F-0001", "accepted", "reviewer", checklist=YES)
    run_methods(run, grant["pack"], [CE])
    found = _all(run, "cost")[0]
    names = {s["name"] for s in found["statistics"]}
    assert "cost_per_unit" not in names and {"cost", "break_even_effect", "share_under_threshold"} <= names
    assert "includes zero: no cost per additional student" in found["statement"]["text"]["en"]
    # An effect near a threshold is applied to every grant: said, with the population it was read on.
    assert "units close to the cut-off" in found["cost"]["assumptions"][0]["en"]
    assert _checks(found)["cost_matches"] == "pass"  # 400 and 417 grants of 6,000
    # Break-even: 60,000 x effect x grants = cost, grants and costs discounted alike.
    weight = 400 + 417 / 1.03
    assert _value(found, "break_even_effect") == pytest.approx(
        (2400000 + 2500000 / 1.03) / (60000 * weight), rel=1e-3
    )


# ------------------------------------------------------------------ scenarios and checks


def _scenario(
    meals: dict[str, Any], tmp_path: Path, method: str = CE, pack: Pack | None = None, **parameters: Any
) -> dict[str, Any]:
    effect = parameters.pop(
        "effect",
        {"assumed": {"kind": "normal", "value": 2.0, "sd": 0.25}, "origin": "review of the literature"},
    )
    ready, run = meals, tmp_path / "run"
    if pack is None:
        run = _copy({"run": meals["pending"]}, tmp_path)
    else:
        prepare(pack, meals["data"], run, tmp_path / "vault")
    entry = {
        "question": "EQ4",
        "method": method,
        "dataset": "schools_by_year",
        "primary_outcome": "IND1",
        "parameters": {"effect": effect, **parameters},
    }
    chosen = pack or ready["pack"]
    (run / "evaluation" / "plan.lock.json").unlink(missing_ok=True)
    run_methods(run, chosen, [method], lock=lock_plan(draft_plan(chosen, [entry]), "analyst"))
    return _all(run, "cost")[0]


@pytest.mark.economics
@pytest.mark.guardrails
def test_a_scenario_is_labelled_and_supports_nothing(meals: dict[str, Any], tmp_path: Path) -> None:
    found = _scenario(meals, tmp_path)
    assert found["cost"]["basis"] == "assumption" and found["cost"]["rests_on"] == []
    assert found["statement"]["text"]["en"].startswith("Scenario, not a finding of this evaluation")
    assert found["statement"]["text"]["fr"].startswith("Scénario, et non un constat")
    run = tmp_path / "run"
    write_reports(run, meals["pack"])
    report = (run / "exports" / "report_en.html").read_text(encoding="utf-8")
    assert "Scenarios, not findings of this evaluation" in report and ">Value for money<" not in report
    record_review(run, found["id"], "accepted", "reviewer")
    doc = reviewed_findings(run)
    evidence = build_evidence(doc, meals["pack"], "recommendations")[0]
    assert "CONDITION" in render(evidence) and '"scenario"' in render(evidence)
    rules = Rules.from_pack(evidence)
    claim = {
        "text": "In a scenario, the cost stays under the declared threshold.",
        "cites": [found["id"]],
        "figures": [],
    }
    item = RecommendationItem.model_validate(
        {
            "title": "Keep the scheme under review",
            "claims": [claim],
            "recommendation": RECOMMENDATION | {"rests_on": [found["id"]]},
        }
    )
    assert ["a scenario cannot support a recommendation" in v.message for v in check_item(item, rules)] == [
        True
    ]
    claim["text"] = "The cost stays under the declared threshold."
    said = InsightItem.model_validate({"title": "Cost", "claims": [claim]})
    assert "condition" in [v.check for v in check_item(said, rules)]


@pytest.mark.simulation
@pytest.mark.guardrails
def test_text_that_quotes_a_simulation_says_that_it_is_static(grant: dict[str, Any], tmp_path: Path) -> None:
    run = _copy(grant, tmp_path)
    found = _planned(grant, run, SIMULATE)[0]
    write_reports(run, grant["pack"])
    with_candidates = build_evidence(
        reviewed_findings(run), grant["pack"], "narration", include_candidates=True
    )
    assert not with_candidates  # nothing is sent before a reviewer accepts
    record_review(run, found["id"], "accepted", "reviewer")
    rules = Rules.from_pack(build_evidence(reviewed_findings(run), grant["pack"], "narration")[0])
    entrants = f"{_value(found, 'entrants'):.0f}"

    def problems(text: str) -> list[str]:
        item = InsightItem.model_validate(
            {
                "title": "Moving the threshold",
                "claims": [{"text": text, "cites": [found["id"]], "figures": []}],
            }
        )
        return [v.check for v in check_item(item, rules)]

    assert problems(f"With a threshold at 14 000, {entrants} units would enter.") == ["condition"]
    assert problems(f"In a static simulation of a threshold at 14 000, {entrants} units would enter.") == []


@pytest.mark.economics
@pytest.mark.diagnostics
def test_checks_of_a_cost_result(meals: dict[str, Any], grant: dict[str, Any], tmp_path: Path) -> None:
    plain = _scenario(meals, tmp_path / "plain")
    weight = _value(plain, "outcome_gained") / 2.0
    assert "pass" == _checks(plain)["unsourced"] == _checks(plain)["uncosted_years"]
    longer = _scenario(
        meals,
        tmp_path / "long",
        horizon=[2019, 2026],
        reached={y: 200 for y in range(2019, 2027)},
        reached_origin="plan of the authority",
    )
    assert _checks(longer)["uncosted_years"] == "fail" and longer["status"] == "not_credible"
    kept = _scenario(
        meals,
        tmp_path / "kept",
        persistence={"years": 1, "share": 0.5, "origin": "assumed"},
        reached={2019: 100},
        reached_origin="report",
        discount_outcomes=False,
    )
    assert _value(kept, "outcome_gained") == pytest.approx(2.0 * (100 + 50))
    assert any("Part of the effect remains" in a["en"] for a in kept["cost"]["assumptions"])
    against = _scenario(meals, tmp_path / "against", effect={"assumed": {"value": -1.0}, "origin": "x"})
    assert "goes against the objective" in against["statement"]["text"]["en"]
    assert "cost_per_unit" not in {s["name"] for s in against["statistics"]}
    assert _value(against, "outcome_gained") == pytest.approx(-weight, rel=1e-3)

    def bare(raw: dict[str, Any]) -> None:
        raw["policy"]["costs"]["items"][0]["source"] = {}

    unsourced = _scenario(meals, tmp_path / "bare", pack=_pack_variant(tmp_path, MEALS, bare))
    assert _checks(unsourced)["unsourced"] == "fail" and unsourced["status"] == "not_credible"
    # The budget of 817 grants set against 2,000: the figures do not describe the same thing.
    entry = {
        "question": "EQ4",
        "method": CE,
        "dataset": "study",
        "primary_outcome": "IND1",
        "parameters": {
            "effect": {"assumed": {"value": 0.1}, "origin": "x"},
            "reached": {2022: 1000, 2023: 1000},
            "reached_origin": "x",
        },
    }
    run = _copy(grant, tmp_path / "grant")
    run_methods(run, grant["pack"], [CE], lock=lock_plan(draft_plan(grant["pack"], [entry]), "analyst"))
    found = _all(run, "cost")[0]
    assert _checks(found)["cost_matches_least"] == "fail" and found["status"] == "not_credible"


@pytest.mark.economics
def test_less_is_better_for_some_outcomes(tmp_path: Path) -> None:
    """The effect of a regulation is a fall: the gain is counted with its sign turned."""

    def declare(raw: dict[str, Any]) -> None:
        raw["evaluation"]["questions"].append(
            {
                "id": "EQ9",
                "criterion": "efficiency",
                "type": "value_for_money",
                "primary_outcome": "IND1",
                "text": {"en": "What does one unit less cost?"},
            }
        )
        raw["economics"] = {
            "discount_rate": {"value": 0, "source": {"text": "none"}},
            "outcomes": [{"outcome": "IND1", "unit": {"en": "unit less in one district for one year"}}],
        }
        raw["designs"] = [
            {
                "question": "EQ9",
                "method": CE,
                "dataset": "air_by_district",
                "primary_outcome": "IND1",
                "parameters": {
                    "effect": {
                        "assumed": {"kind": "normal", "value": -4.0, "sd": 0.5},
                        "origin": "another country",
                    }
                },
            }
        ]

    pack = _pack_variant(tmp_path, AIR, declare)
    ready = _ready(tmp_path, Path(pack.root), 40, 42, analysed=False)
    found = _planned(ready, ready["run"], CE)[0]
    assert _value(found, "units_reached") == 6 * 4  # districts and years: places, not units
    assert _value(found, "outcome_gained") == 4.0 * 24
    assert _value(found, "cost_per_unit") == pytest.approx((1800000 + 3 * 1200000) / 96, rel=1e-6)


# ------------------------------------------------------------------ commands and routes


@pytest.mark.economics
def test_commands_from_effect_to_cost(
    meals: dict[str, Any], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run = _copy({"run": meals["pending"]}, tmp_path)
    where = ["--pack", str(MEALS), "--run", str(run)]
    assert main(["cost", *where]) == 2 and "a reviewer has accepted" in capsys.readouterr().err
    assert main(["simulate", *where]) == 2 and "holds no analysis" in capsys.readouterr().err
    assert (
        main(
            ["review", "--run", str(run), "--finding", "F-0001", "--decision", "accepted", "--reviewer", "R"]
        )
        == 2
    )
    assert "checklist" in capsys.readouterr().err
    assert (
        main(
            [
                "review",
                "--run",
                str(run),
                "--finding",
                "F-0001",
                "--decision",
                "accepted",
                "--reviewer",
                "R",
                "--answer",
                *(f"{item}=yes" for item in YES),
            ]
        )
        == 0
    )
    assert re.search(r"F-0001\s+impact_estimate\s+validated", capsys.readouterr().out)
    assert main(["cost", *where]) == 0
    out = capsys.readouterr().out
    assert "Cost-effectiveness (2019-2024" in out and "net present value" in out


@pytest.mark.economics
def test_costs_wait_for_the_review_in_the_web_application(meals: dict[str, Any], tmp_path: Path) -> None:
    from polisight.api.app import Settings, create_app
    from polisight.jobs.queue import run_next
    from polisight.store.db import create_user

    app = create_app(
        Settings(
            home=tmp_path / "home",
            packs_dirs=[REPO / "packs"],
            data_roots=[meals["data"]],
            start_worker=False,
            static_dir=tmp_path / "none",
        )
    )
    people = {}
    for name, role in (("analyst", "analyst"), ("reviewer", "reviewer"), ("decider", "decision_maker")):
        create_user(app.state.db, name, role, "synthetic-password-1")
        people[name] = TestClient(app, headers={"X-Requested-With": "polisight"})
        people[name].post("/api/auth/login", json={"username": name, "password": "synthetic-password-1"})
    analyst, reviewer, decider = people.values()
    study = analyst.post(
        "/api/studies",
        json={"title": "Meals", "pack": "school_meals_rollout", "data_dir": str(meals["data"])},
    ).json()["id"]
    run = analyst.post(f"/api/studies/{study}/runs", json={"seed": None}).json()["run"]
    assert run_next(app.state.db)
    path = f"/api/runs/{run}"
    assert analyst.post(f"{path}/plan/continue").status_code == 400
    analyst.post(f"{path}/plan")
    assert run_next(app.state.db)
    assert analyst.get(f"{path}/plan").json()["waiting"] == [CE, CB]
    # The effect is accepted, then the analyses that waited run; the decision is kept.
    assert (
        reviewer.post(
            f"{path}/findings/F-0001/review", json={"decision": "accepted", "checklist": YES}
        ).status_code
        == 200
    )
    assert reviewer.post(f"{path}/plan/continue").status_code == 403
    job = analyst.post(f"{path}/plan/continue").json()["job"]
    assert run_next(app.state.db)
    assert analyst.get(f"/api/jobs/{job}").json()["status"] == "done"
    assert analyst.get(f"{path}/plan").json()["waiting"] == []
    findings = reviewer.get(f"{path}/findings").json()["findings"]
    assert next(f for f in findings if f["id"] == "F-0001")["status"] == "validated"
    costs = [f for f in findings if f["kind"] == "cost_result"]
    assert [f["status"] for f in costs] == ["candidate", "candidate"]
    for f in findings:
        if f["status"] == "candidate":
            decision = "accepted" if f in costs else "rejected"
            assert (
                reviewer.post(f"{path}/findings/{f['id']}/review", json={"decision": decision}).status_code
                == 200
            )
    assert reviewer.post(f"{path}/signoff").status_code == 200
    seen = decider.get(f"{path}/findings").json()["findings"]
    assert {f["id"] for f in seen} == {"F-0001", *(f["id"] for f in costs)}
    app.state.db.engine.dispose()
