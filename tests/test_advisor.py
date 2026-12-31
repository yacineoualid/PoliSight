"""Milestone 9: the design advisor (docs/SPEC_PHASE2.md, section 8).

One test per row of the decision table, named after the row; the verdicts expected on
the five shipped packs; the minimum detectable effect against a simulation.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from polisight.advisor.advise import advise, write_advice
from polisight.advisor.facts import Facts, dataset_facts
from polisight.advisor.mde import design_effect, intra_cluster_correlation, multiplier, two_groups
from polisight.advisor.table import DESIGNS, judge, rows
from polisight.advisor.thresholds import Thresholds
from polisight.analysis.pipeline import analyse
from polisight.cli import main
from polisight.core.pack import load_pack
from polisight.prep.datasets import DatasetError
from polisight.prep.pipeline import prepare
from polisight.prep.privacy import Vault
from polisight.synth import generate

pytestmark = pytest.mark.advisor

REPO = Path(__file__).resolve().parents[1]
BY_ID = {design.id: design for design in DESIGNS}

# ---------------------------------------------------------------- the decision table

EXPERIMENT = Facts(mechanism="randomised", comparison_units=True, outcome_after=True, n_treated=100,
                   n_comparison=100, shape="unit_cross_section")
MATCHING = Facts(mechanism="application_and_selection", criteria_recorded=True, comparison_units=True,
                 covariates_before=3, outcome_after=True, n_treated=100, n_comparison=100,
                 shape="unit_cross_section")
DID = Facts(mechanism="place_based", comparison_units=True, outcome_before=True, outcome_after=True,
            pre_periods=4, post_periods=3, entry_dates=1, n_treated=200, n_comparison=300,
            shape="unit_panel")
STAGGERED = Facts(mechanism="phased_rollout", rollout_order="criteria", shape="unit_panel", entry_dates=3,
                  never_treated=50, untreated_while_others_treated=True, comparison_units=True,
                  outcome_before=True, outcome_after=True, pre_periods=4, post_periods=6)
DISCONTINUITY = Facts(mechanism="threshold", running_variable=True, n_each_side=200,
                      running_values_each_side=150, compliance="full", shape="unit_cross_section")
SYNTHETIC = Facts(mechanism="place_based", shape="place_panel", treated_places=1, donor_places=25,
                  pre_periods=12, post_periods=4)
SERIES = Facts(shape="time_series", start_declared=True, series_points_before=40, series_points_after=12,
               seasonal=True, full_cycles_before=3)
REGISTRY = Facts(unit_registry=True, shape="unit_cross_section")
RULE = Facts(rule_variables_recorded=True, covers_non_beneficiaries=True)
COSTS = Facts(costs_declared=True, validated_impact_finding=True, outcome_value_declared=True)
THEMES = Facts(contributions=50, codebook_approved=True, agreement_sample_coded=True)

# row -> (design, facts, verdict of the design, whether the row decides it)
CASES: dict[str, tuple[str, Facts, str, bool]] = {
    "E1": ("impact.experiment", replace(EXPERIMENT, mechanism="phased_rollout"), "N", True),
    "E2": ("impact.experiment", replace(EXPERIMENT, outcome_after=False), "N", True),
    "E3": ("impact.experiment", replace(EXPERIMENT, randomisation_level="cluster", clusters_treated=6,
                                        clusters_comparison=6), "C", True),
    "E4": ("impact.experiment", replace(EXPERIMENT, n_treated=20), "N", True),
    "E5": ("impact.experiment", replace(EXPERIMENT, compliance="partial"), "C", True),
    "E6": ("impact.experiment", EXPERIMENT, "F", True),
    "M1": ("impact.matching", replace(MATCHING, comparison_units=False), "N", True),
    "M2": ("impact.matching", replace(MATCHING, covariates_before=0), "N", True),
    "M3": ("impact.matching", replace(MATCHING, outcome_after=False), "N", True),
    "M4": ("impact.matching", replace(MATCHING, n_comparison=10), "N", True),
    "M5": ("impact.matching", replace(MATCHING, mechanism="threshold", running_variable=True), "C", True),
    "M6": ("impact.matching", replace(MATCHING, criteria_recorded=False), "C", True),
    "M7": ("impact.matching", MATCHING, "C", True),
    "D1": ("impact.did", replace(DID, comparison_units=False), "N", True),
    "D2": ("impact.did", replace(DID, outcome_before=False), "N", True),
    "D3": ("impact.did", replace(DID, reversals=2), "N", True),
    "D4": ("impact.did", replace(DID, entry_dates=3), "N", True),
    "D5": ("impact.did", replace(DID, pre_periods=1), "C", True),
    "D6": ("impact.did", replace(DID, cluster_role=True, clusters_treated=4, clusters_comparison=40), "C",
           True),
    "D7": ("impact.did", replace(DID, shape="place_panel", treated_places=1), "N", True),
    "D8": ("impact.did", replace(DID, announced_before_start=True), "C", True),
    "D9": ("impact.did", DID, "C", True),
    "G1": ("impact.staggered", replace(STAGGERED, entry_dates=1), "N", True),
    "G2": ("impact.staggered", replace(STAGGERED, shape="unit_cross_section"), "N", True),
    "G3": ("impact.staggered", replace(STAGGERED, reversals=1), "N", True),
    "G4": ("impact.staggered", replace(STAGGERED, untreated_while_others_treated=False), "N", True),
    "G5": ("impact.staggered", replace(STAGGERED, never_treated=0), "C", True),
    "G6": ("impact.staggered", replace(STAGGERED, rollout_order="lottery"), "C", True),
    "G7": ("impact.staggered", STAGGERED, "C", True),
    "G8": ("impact.staggered", STAGGERED, "C", False),
    "R1": ("impact.rd", replace(DISCONTINUITY, mechanism="application_and_selection"), "N", True),
    "R2": ("impact.rd", replace(DISCONTINUITY, n_each_side=10), "N", True),
    "R3": ("impact.rd", DISCONTINUITY, "C", True),
    "R4": ("impact.rd", replace(DISCONTINUITY, compliance="partial", treatment_received_recorded=True), "C",
           True),
    "R5": ("impact.rd", replace(DISCONTINUITY, compliance="partial"), "C", True),
    "R6": ("impact.rd", replace(DISCONTINUITY, running_values_each_side=8), "C", False),
    "R7": ("impact.rd", replace(DISCONTINUITY, shared_cutoff=True), "C", False),
    "S1": ("impact.synthetic_control", replace(SYNTHETIC, shape="time_series"), "N", True),
    "S2": ("impact.synthetic_control", replace(SYNTHETIC, treated_places=0), "N", True),
    "S2d": ("impact.synthetic_control", replace(SYNTHETIC, entry_dates=2), "N", True),
    "S3": ("impact.synthetic_control", replace(SYNTHETIC, donor_places=3), "N", True),
    "S4": ("impact.synthetic_control", replace(SYNTHETIC, pre_periods=5), "N", True),
    "S5": ("impact.synthetic_control", replace(SYNTHETIC, donor_places=10), "C", True),
    "S6": ("impact.synthetic_control", replace(SYNTHETIC, treated_places=8), "C", True),
    "S7": ("impact.synthetic_control", SYNTHETIC, "C", True),
    "I1": ("impact.its", replace(SERIES, start_declared=False), "N", True),
    "I2": ("impact.its", replace(SERIES, series_points_before=8), "N", True),
    "I2p": ("impact.its", Facts(shape="place_panel", start_declared=True, pre_periods=5, post_periods=2),
            "N", True),
    "I3": ("impact.its", replace(SERIES, full_cycles_before=1), "C", True),
    "I4": ("impact.its", replace(SERIES, concurrent_events=1), "C", True),
    "I5": ("impact.its", replace(SERIES, comparison_series=True), "C", True),
    "I6": ("impact.its", SERIES, "C", True),
    "X1n": ("structure.exploratory", replace(REGISTRY, unit_registry=False), "N", True),
    "X1": ("structure.exploratory", REGISTRY, "F", True),
    "X2n": ("simulation.rule_change", replace(RULE, rule_variables_recorded=False), "N", True),
    "X2c": ("simulation.rule_change", replace(RULE, covers_non_beneficiaries=False), "C", True),
    "X2": ("simulation.rule_change", RULE, "F", True),
    "X3n": ("economics.cost_effectiveness", replace(COSTS, costs_declared=False), "N", True),
    "X3c": ("economics.cost_effectiveness", replace(COSTS, validated_impact_finding=False), "C", True),
    "X3": ("economics.cost_effectiveness", COSTS, "F", True),
    "X4n": ("economics.cost_benefit", replace(COSTS, outcome_value_declared=False), "N", True),
    "X5n": ("library.documents", Facts(documents=0), "N", True),
    "X5": ("library.documents", Facts(documents=2), "F", True),
    "X6n": ("qualitative.themes", replace(THEMES, codebook_approved=False), "N", True),
    "X6c": ("qualitative.themes", replace(THEMES, agreement_sample_coded=False), "C", True),
    "X6": ("qualitative.themes", THEMES, "F", True),
}


def test_every_row_of_the_table_has_its_test() -> None:
    assert set(CASES) == set(rows())
    assert len(rows()) == 66
    for _, row in rows().values():                         # every row is worded in both languages
        assert row.reason["en"] and row.reason["fr"]
        assert not row.remedy or (row.remedy["en"] and row.remedy["fr"])


@pytest.mark.parametrize("row", sorted(CASES))
def test_row(row: str) -> None:
    design, facts, verdict, decides = CASES[row]
    found = judge(BY_ID[design], facts)
    matched = {found.row, *(identifier for identifier, _ in found.conditions)}
    assert found.verdict == verdict, (row, found)
    assert row in matched, (row, found)
    assert (found.row == row) == decides, (row, found)


def test_the_most_severe_row_decides_and_the_others_are_listed() -> None:
    # Two reasons block the design: both are given, and no condition is listed beside them.
    found = judge(BY_ID["impact.did"], replace(DID, comparison_units=False, reversals=1, pre_periods=1))
    assert found.verdict == "N" and found.row == "D1"
    assert [identifier for identifier, _ in found.conditions] == ["D3"]
    # A feasible design lists every condition that applies to it.
    found = judge(BY_ID["impact.did"], replace(DID, pre_periods=1, announced_before_start=True))
    assert found.verdict == "C" and found.row == "D5"
    assert [identifier for identifier, _ in found.conditions] == ["D8", "D9"]
    # A row that states plain feasibility is not added to conditions.
    found = judge(BY_ID["impact.experiment"], replace(EXPERIMENT, compliance="partial"))
    assert found.row == "E5" and found.conditions == ()
    # An undeclared assignment is read as unknown: no design that needs to know it is offered.
    unknown = Facts(comparison_units=True, outcome_after=True, n_treated=100, n_comparison=100,
                    running_variable=True, n_each_side=100)
    assert judge(BY_ID["impact.experiment"], unknown).row == "E1"
    assert judge(BY_ID["impact.rd"], unknown).row == "R1"


def test_thresholds_are_conventions_that_a_pack_can_override() -> None:
    facts = replace(SYNTHETIC, donor_places=4)
    assert judge(BY_ID["impact.synthetic_control"], facts).row == "S3"
    relaxed = Thresholds(min_donors=3)
    assert judge(BY_ID["impact.synthetic_control"], facts, relaxed).verdict == "C"
    with pytest.raises(ValueError):
        Thresholds.model_validate({"min_doners": 3})


# -------------------------------------------------------- minimum detectable effect


def test_minimum_detectable_effect_has_the_stated_power() -> None:
    rng = np.random.default_rng(11)
    n1, n0 = 120, 200
    effect = two_groups(n1, n0)
    assert effect == pytest.approx(multiplier(0.05, 0.80) * np.sqrt(1 / n1 + 1 / n0))
    reps, rejected = 4000, 0
    for _ in range(reps):
        a, b = rng.normal(effect, 1, n1), rng.normal(0, 1, n0)
        z = (a.mean() - b.mean()) / np.sqrt(a.var(ddof=1) / n1 + b.var(ddof=1) / n0)
        rejected += abs(z) > 1.96
    assert 0.77 < rejected / reps < 0.83
    assert two_groups(n1, n0, design_effect=4) == pytest.approx(2 * effect)
    assert two_groups(n1, n0, r_squared=0.75) == pytest.approx(effect / 2)
    assert np.isnan(two_groups(1, 50))


def test_intra_cluster_correlation_and_design_effect() -> None:
    rng = np.random.default_rng(5)
    clusters = np.repeat(np.arange(60), 25)
    values = rng.normal(0, 1, 60)[clusters] * np.sqrt(0.2) + rng.normal(0, 1, len(clusters)) * np.sqrt(0.8)
    icc = intra_cluster_correlation(pd.Series(values), pd.Series(clusters))
    assert 0.12 < icc < 0.28                               # planted 0.20
    assert design_effect(25, 0.2) == pytest.approx(5.8)
    assert intra_cluster_correlation(pd.Series([1.0, 2.0]), pd.Series([1, 1])) == 0.0


# --------------------------------------------------------------- the shipped packs


@pytest.fixture(scope="module")
def studies(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, Any]]:
    root = tmp_path_factory.mktemp("advisor")
    out: dict[str, dict[str, Any]] = {}
    for name, units, analysed in (("clean_air_regulation", 40, False), ("study_grant_threshold", 1500, False),
                                  ("school_meals_rollout", 240, False), ("training_jobseekers", 600, True),
                                  ("dz_startup_label", 500, False)):
        pack = load_pack(REPO / "packs" / name)
        study = generate(name, root / name / "data", n_units=units, seed=5)
        run = root / name / "run"
        prepare(pack, study.out_dir, run, root / name / "vault")
        if analysed:
            analyse(run, pack)
        out[name] = {"pack": pack, "run": run, "data": study.out_dir, "study": study,
                     "vault": root / name / "vault",
                     "advice": advise(pack, run, study.out_dir)}
    return out


def _verdicts(advice: dict[str, Any]) -> dict[str, str]:
    return {entry["design"]: f"{entry['verdict']} {entry['row']}" for entry in advice["designs"]}


def test_regulation_on_places(studies: dict[str, dict[str, Any]]) -> None:
    advice = studies["clean_air_regulation"]["advice"]
    verdicts = _verdicts(advice)
    assert verdicts["impact.did"] == "C D6"                # six treated places: resampling inference
    assert verdicts["impact.synthetic_control"] == "C S6"  # more than five treated places
    assert verdicts["impact.its"] == "C I6"
    assert verdicts["impact.experiment"] == "N E1" and verdicts["impact.rd"] == "N R1"
    assert verdicts["impact.staggered"] == "N G1" and verdicts["impact.matching"].startswith("N")
    assert verdicts["structure.exploratory"] == "N X1n" and verdicts["library.documents"] == "F X5"
    did = next(e for e in advice["designs"] if e["design"] == "impact.did")
    assert [c["row"] for c in did["conditions"]] == ["D8", "D9"]   # announced before the start
    assert did["dataset"] == "air_by_district"
    facts = advice["facts"]["air_by_district"]
    assert facts["treated_places"] == 6 and facts["donor_places"] == 34 and facts["pre_periods"] == 9
    assert advice["facts"]["national_air"]["series_points_before"] == 72
    questions = {q["question"]: q for q in advice["questions"]}
    assert questions["EQ2"]["preferred"] == "impact.did"
    # A design answers a question only on the data that hold its outcome: districts, then the country.
    assert [d["design"] for d in questions["EQ2"]["feasible"]] == ["impact.did", "impact.synthetic_control"]
    assert next(d for d in questions["EQ2"]["not_feasible"] if d["design"] == "impact.its")["row"] == "I2p"
    assert [d["design"] for d in questions["EQ4"]["feasible"]] == ["impact.its"]
    assert advice["unanswerable"] == ["EQ3"]
    assert questions["EQ3"]["not_feasible"][0]["row"] == "X1n"
    assert questions["EQ3"]["not_feasible"][0]["remedy"]["en"].startswith("A list of the units reached")


def test_rule_with_a_threshold(studies: dict[str, dict[str, Any]]) -> None:
    advice = studies["study_grant_threshold"]["advice"]
    verdicts = _verdicts(advice)
    assert verdicts["impact.rd"] == "C R4"                 # partial take-up, receipt recorded: fuzzy
    assert verdicts["impact.matching"] == "C M5"           # feasible, and the discontinuity is preferred
    assert verdicts["impact.did"] == "N D2" and verdicts["impact.experiment"] == "N E1"
    assert verdicts["simulation.rule_change"] == "F X2"    # applicants above the threshold are recorded
    assert verdicts["economics.cost_effectiveness"] == "C X3c"
    assert verdicts["economics.cost_benefit"] == "N X4n"
    questions = {q["question"]: q for q in advice["questions"]}
    assert questions["EQ2"]["preferred"] == "impact.rd" and advice["unanswerable"] == []
    facts = advice["facts"]["study"]
    assert facts["n_each_side"] > 300 and 0.7 < facts["treatment_jump"] < 0.9      # planted 0.85 - 0.03
    rd = next(e for e in advice["designs"] if e["design"] == "impact.rd")["minimum_detectable_effect"]
    assert rd["variance_from"] == "pooled outcome, treatment column not read"
    assert rd["inputs"]["jump_in_share_treated"] == facts["treatment_jump"]
    # Dividing by the jump in treatment makes the fuzzy design less precise than the count suggests.
    assert 30 < facts["n_in_bandwidth"] < facts["n_each_side"]
    sharp = multiplier(0.05, 0.80) * np.sqrt(2 * 72 / 7 / facts["n_in_bandwidth"])
    assert rd["in_standard_deviations"] == pytest.approx(sharp / facts["treatment_jump"], abs=0.002)


def test_phased_roll_out(studies: dict[str, dict[str, Any]]) -> None:
    study = studies["school_meals_rollout"]
    advice = study["advice"]
    verdicts = _verdicts(advice)
    assert verdicts["impact.staggered"] == "C G7"          # the order of entry was not random
    assert verdicts["impact.did"] == "N D4"                # several entry dates
    assert verdicts["impact.experiment"] == "N E1" and verdicts["qualitative.themes"] == "N X6n"
    facts = advice["facts"]["schools_by_year"]
    truth = study["study"].truth
    assert facts["entry_dates"] == 3 and facts["pre_periods"] == 4 and facts["post_periods"] == 6
    assert facts["never_treated"] == int(truth["wave"].isna().sum()) > 0
    assert facts["n_treated"] == int(truth["wave"].notna().sum())
    assert facts["cluster_role"] and facts["clusters_treated"] + facts["clusters_comparison"] == 24
    effect = next(e for e in advice["designs"] if e["design"] == "impact.staggered")[
        "minimum_detectable_effect"]
    assert effect["inputs"]["design_effect"] >= 1 and effect["inputs"]["clusters"] == 24
    assert effect["variance_from"] == "drift of the outcome over the periods before the start"
    assert effect["inputs"]["periods_before"] == 4 and 0 <= effect["inputs"]["left_after_one_period"] < 1
    questions = {q["question"]: q for q in advice["questions"]}
    assert questions["EQ1"]["preferred"] == questions["EQ2"]["preferred"] == "impact.staggered"
    assert advice["unanswerable"] == ["EQ3"]


def test_second_pack_reproduces_the_readiness_conditions(studies: dict[str, dict[str, Any]]) -> None:
    study = studies["training_jobseekers"]
    advice = study["advice"]
    assert {c["id"]: c["status"] for c in advice["readiness"]["conditions"]} == {
        "stratification": "met", "calendar": "met", "comparison": "met", "outcome": "met", "baseline": "met",
        "support": "partial"}                              # some participants have no counterpart
    verdicts = _verdicts(advice)
    assert verdicts["impact.matching"] == "C M6"           # a waiting list; selection criteria unrecorded
    assert verdicts["impact.did"] == "C D5"                # one period before entry
    assert verdicts["structure.exploratory"] == "F X1"
    assert advice["unanswerable"] == [] and advice["intake_undeclared"] == ["costs"]
    # Without the data directory the pool cannot be read: nothing is assumed about it.
    alone = _verdicts(advise(study["pack"], study["run"]))
    assert alone["impact.matching"] == "N M1" and alone["impact.did"] == "N D1"


def test_first_pack_has_no_comparison_and_says_so(studies: dict[str, dict[str, Any]]) -> None:
    advice = studies["dz_startup_label"]["advice"]
    verdicts = _verdicts(advice)
    assert verdicts["structure.exploratory"] == "F X1"
    assert all(verdict.startswith("N") for design, verdict in verdicts.items()
               if design.startswith("impact."))
    assert verdicts["impact.matching"] == "N M1"
    assert {c["id"]: c["status"] for c in advice["readiness"]["conditions"]}["comparison"] == "not_met"
    assert studies["clean_air_regulation"]["advice"]["readiness"] is None
    matching = next(e for e in advice["designs"] if e["design"] == "impact.matching")
    assert "waiting list" in matching["remedy"]["en"] and "liste d'attente" in matching["remedy"]["fr"]


def test_advice_is_written_once_per_run_and_is_deterministic(studies: dict[str, dict[str, Any]],
                                                            capsys: pytest.CaptureFixture[str]) -> None:
    study = studies["school_meals_rollout"]
    first = write_advice(study["pack"], study["run"])
    path = study["run"] / "evaluation" / "advice.json"
    content = path.read_text(encoding="utf-8")
    write_advice(study["pack"], study["run"])
    assert path.read_text(encoding="utf-8") == content and json.loads(content) == first
    assert first["thresholds"]["min_arm"] == 30 and "conventions" in first["note"]
    assert main(["advise", "--pack", str(REPO / "packs" / "school_meals_rollout"), "--run",
                 str(study["run"]), "--lang", "fr"]) == 0
    out = capsys.readouterr().out
    assert "C  impact.staggered on `schools_by_year`  row G7: L'ordre d'entrée n'était pas aléatoire" in out
    assert main(["advise", "--pack", str(REPO / "packs" / "clean_air_regulation"), "--run",
                 str(studies["clean_air_regulation"]["run"])]) == 0
    assert "[method not yet available]" not in capsys.readouterr().out     # every design has its method
    assert "questions that cannot be answered with the data declared: EQ3" in out
    for value in (*study["study"].truth["school"].head(50), *study["study"].truth["district"].unique()):
        assert value not in out                            # counts and names of designs only
    assert main(["advise", "--pack", str(REPO / "packs" / "school_meals_rollout"), "--run",
                 str(study["run"].parent)]) == 2


def test_unit_panel_is_pseudonymised(studies: dict[str, dict[str, Any]], tmp_path: Path) -> None:
    study = studies["school_meals_rollout"]
    pack, run = study["pack"], study["run"]
    table = pd.read_csv(run / "store" / "datasets" / "schools_by_year.csv")
    codes = set(study["study"].truth["school"])
    assert not codes & set(table["school_code"]) and table["school_code"].str.startswith("SC").all()
    assert table["school_code"].nunique() == len(codes) and len(table) == len(codes) * 10
    assert not (run / "results" / "datasets" / "schools_by_year.csv").exists()   # zone A, not results
    correspondence = Vault(study["vault"], run).read_table("correspondence_schools_by_year")
    assert set(correspondence["school_code"]) == codes
    assert set(correspondence["study_id"]) == set(table["school_code"])
    summary = json.loads((run / "results" / "datasets" / "summary.json").read_text())["schools_by_year"]
    assert summary["entity"] == "unit" and summary["places"] == len(codes)
    with pytest.raises(DatasetError, match="a vault directory is needed"):
        prepare(pack, study["data"], tmp_path / "run", None)
    facts = dataset_facts(pack, run, "schools_by_year")
    assert facts.shape == "unit_panel" and facts.reversals == 0


# ------------------------------------------------- the language model in the advisor


def _client(server: Any, model: str = "stub") -> Any:
    from polisight.llm.client import Client, LLMConfig

    return Client(LLMConfig(base_url=server.base_url, model=model))


@pytest.mark.guardrails
def test_intake_proposals_must_quote_the_text(studies: dict[str, dict[str, Any]]) -> None:
    from polisight.llm.assist import extract_intake
    from polisight.llm.stub import StubServer

    text = (studies["clean_air_regulation"]["data"] / "decree_2021_14.txt").read_text(encoding="utf-8")
    with StubServer() as server:
        result = extract_intake(_client(server), text)
        proposals = {p["field"]: p for p in result["proposals"]}
        assert result["source"] == "model" and result["rejected"] == 0
        assert proposals["timing.start"]["value"] == "2021-01-01"
        assert proposals["timing.start"]["span"] == "1 January 2021"
        assert proposals["kind"]["value"] == "regulation"
        assert proposals["assignment.mechanism"]["value"] == "place_based"
        assert all(" ".join(p["span"].split()) in " ".join(text.split()) for p in result["proposals"])
        # A proposal whose words are not in the text is dropped, and counted.
        faulty = extract_intake(_client(server, "stub:uncited"), text)
        assert faulty["rejected"] == 1 and "timing.end" not in {p["field"] for p in faulty["proposals"]}
        assert len(faulty["proposals"]) == len(result["proposals"])
        broken = extract_intake(_client(server, "stub:invalid-json"), text)
        assert broken == {"source": "none", "proposals": [], "rejected": 0,
                          "reason": "the answer was not valid"}
    # The intake of the pack is what its author declared: the proposals change nothing by themselves.
    assert studies["clean_air_regulation"]["pack"].policy.timing.start.isoformat() == "2021-01-01"


@pytest.mark.guardrails
def test_explanation_cannot_change_a_verdict(studies: dict[str, dict[str, Any]]) -> None:
    from polisight.llm.assist import explain_advice, explanation_problems, table_text
    from polisight.llm.stub import StubServer

    advice = studies["school_meals_rollout"]["advice"]
    with StubServer() as server:
        for language in ("en", "fr"):
            result = explain_advice(_client(server), advice, language)
            assert result["source"] == "model" and result["problems"] == []
            assert len(result["paragraphs"]) == len(advice["designs"])
        # An answer that cites no row is replaced by the text of the table.
        uncited = explain_advice(_client(server, "stub:uncited"), advice)
        assert uncited["source"] == "table" and "no row of the table is cited" in uncited["problems"][0]
        assert uncited["paragraphs"] == table_text(advice, "en")
        assert explain_advice(_client(server, "stub:invalid-json"), advice)["source"] == "table"
    staggered = next(e for e in advice["designs"] if e["design"] == "impact.staggered")
    did = next(e for e in advice["designs"] if e["design"] == "impact.did")
    assert staggered["verdict"] == "C" and did["verdict"] == "N"
    good = [{"text": "Staggered entry is feasible on conditions: the order was not random.", "rows": ["G7"]}]
    assert explanation_problems(good, advice, "en") == []
    for paragraphs, message in [
        ([{"text": "Staggered entry is feasible.", "rows": ["G7"]}], "verdict of the table"),
        ([{"text": "Difference in differences is feasible on conditions.", "rows": ["D4"]}], "verdict"),
        ([{"text": "Staggered entry is feasible on conditions.", "rows": ["Z9"]}], "does not hold"),
        ([{"text": "Staggered entry looks fine.", "rows": ["G7"]}], "verdict of the table"),
        ([], "no paragraph"),
    ]:
        assert message in explanation_problems(paragraphs, advice, "en")[0]
    text = table_text(advice, "fr")
    assert text[0]["text"].startswith("Expérience randomisée: impossible.") and text[0]["rows"][0] == "E1"
    assert any("impossible" in paragraph["text"] for paragraph in text)


@pytest.mark.no_egress
def test_advisor_tasks_go_through_the_egress_guard() -> None:
    """Both tasks take a `Client`, and a client for an address outside the network cannot be built."""
    from polisight.llm.client import Client, LLMConfig
    from polisight.llm.egress import EgressError

    with pytest.raises(EgressError):
        Client(LLMConfig(base_url="https://8.8.8.8/v1", model="any")).models()


def test_evaluation_matrix_carries_the_verdicts(studies: dict[str, dict[str, Any]]) -> None:
    from polisight.evaluation.matrix import NO_PLAN_NEEDED, PENDING, UNANSWERABLE, build_matrix
    from polisight.methods.registry import Registry, builtin_methods

    study = studies["clean_air_regulation"]
    write_advice(study["pack"], study["run"])
    matrix = json.loads((study["run"] / "evaluation" / "matrix.json").read_text(encoding="utf-8"))
    rows = {row["question"]: row for row in matrix["rows"]}
    assert rows["EQ2"]["status"] == rows["EQ4"]["status"] == "not planned"
    assert rows["EQ2"]["designs_feasible"] == "impact.did (C); impact.synthetic_control (C)"
    assert rows["EQ1"]["status"] == NO_PLAN_NEEDED
    assert rows["EQ1"]["designs_feasible"] == "library.documents (F)"
    # A design is feasible and its method is not installed: said as such, not as a data problem.
    fewer = Registry()
    for method in builtin_methods():
        if method.spec.family != "document":
            fewer.register(method)
    again = {row["question"]: row for row in build_matrix(study["pack"], fewer, study["run"])}
    assert again["EQ1"]["status"] == PENDING
    assert rows["EQ3"]["status"] == UNANSWERABLE and "row X1n" in rows["EQ3"]["reason"]
    assert matrix["unanswerable"] == ["EQ3"] and matrix["without_method"] == []
