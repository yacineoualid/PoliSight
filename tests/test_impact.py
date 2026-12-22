"""Milestone 10a: experiment, matching and weighting, review of effects, causal wording.

docs/SPEC_PHASE2.md, sections 9, 12, 13.2 and 15. Markers: `recovery`, `coverage`,
`diagnostics` and `impact`.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm
import yaml
from fastapi.testclient import TestClient

from polisight.analysis.pipeline import analyse
from polisight.cli import main
from polisight.core.pack import Pack, load_pack
from polisight.disclosure.scan import scan_exports
from polisight.evaluation.plan import PlanError, draft_plan, lock_plan, pack_entries
from polisight.impact.randomisation import randomisation_test
from polisight.impact.sensitivity import robustness_value, sensitivity
from polisight.impact.weighting import OverlapError, effects_on_participants
from polisight.llm.evidence import build_evidence, render, scan_pack
from polisight.llm.guardrails import Rules, check_answer, check_item
from polisight.llm.schema import InsightItem, RecommendationItem
from polisight.methods.context import MethodError
from polisight.methods.runner import run_methods
from polisight.prep.pipeline import prepare
from polisight.reports import write_reports, write_reviewed_reports
from polisight.synth import generate
from polisight.validation.checklist import CHECKLIST
from polisight.validation.review import ReviewError, record_review, reviewed_findings, sign_off

REPO = Path(__file__).resolve().parents[1]
LETTERS, TRAINING = REPO / "packs" / "reminder_letter_trial", REPO / "packs" / "training_jobseekers"
YES = {item: {"answer": "yes", "comment": ""} for item in CHECKLIST}


def _ready(root: Path, folder: Path, units: int, seed: int, *, analysed: bool = True) -> dict[str, Any]:
    pack = load_pack(folder)
    study = generate(pack.id, root / "data", n_units=units, seed=seed)
    prepare(pack, study.out_dir, root / "run", root / "vault")
    if analysed:
        analyse(root / "run", pack)
    return {"pack": pack, "run": root / "run", "data": study.out_dir, "study": study}


def _run(ready: dict[str, Any], run: Path, proposed: str, pack: Pack | None = None, **changes: Any
         ) -> list[dict[str, Any]]:
    """Run the pack's proposed analysis, with changes, under a locked plan."""
    pack = pack or ready["pack"]
    entry = copy.deepcopy(next(e for e in pack_entries(pack) if e["method"] == proposed))
    entry.setdefault("parameters", {}).update(changes.pop("parameters", {}))
    entry.update(changes)
    run_methods(run, pack, [entry["method"]], lock=lock_plan(draft_plan(pack, [entry]), "analyst"),
                data_dir=ready["data"])
    doc = json.loads((run / "findings.json").read_text(encoding="utf-8"))
    return [f for f in doc["findings"] if f.get("family") == "impact"]


def _copy(ready: dict[str, Any], tmp_path: Path) -> Path:
    shutil.copytree(ready["run"], tmp_path / "run")
    return tmp_path / "run"


def _value(finding: dict[str, Any], name: str) -> Any:
    return next(s["value"] for s in finding["statistics"] if s["name"] == name)


def _verdicts(finding: dict[str, Any]) -> dict[str, str]:
    return {d["id"]: d["verdict"] for d in finding["impact"]["diagnostics"]}


@pytest.fixture(scope="module")
def letters(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    return _ready(tmp_path_factory.mktemp("letters"), LETTERS, 2000, 42)


@pytest.fixture(scope="module")
def training(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    return _ready(tmp_path_factory.mktemp("training"), TRAINING, 900, 42, analysed=False)


@pytest.fixture(scope="module")
def reported(letters: dict[str, Any], tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """The trial with its effects estimated and its exports and reports written."""
    run = _copy(letters, tmp_path_factory.mktemp("reported"))
    findings = _run(letters, run, "impact.experiment")
    write_reports(run, letters["pack"])
    return {**letters, "run": run, "effects": findings}


# ------------------------------------------------------------------ estimators


@pytest.mark.recovery
def test_estimators_agree_with_statsmodels() -> None:
    """Same estimates and standard errors as statsmodels' effects on the treated."""
    from statsmodels.treatment.treatment_effects import TreatmentEffect

    rng = np.random.default_rng(3)
    z = rng.normal(size=(1200, 2))
    t = (rng.random(1200) < 1 / (1 + np.exp(0.3 - 0.7 * z[:, 0] + 0.4 * z[:, 1]))).astype(float)
    y = 1 + z @ [1.0, 0.5] + 0.5 * t + rng.normal(size=1200)
    x = sm.add_constant(z)
    ours = effects_on_participants(y, t, x)
    reference = TreatmentEffect(sm.OLS(y, x), t.astype(int), results_select=sm.Logit(t, x).fit(disp=0))
    for name, method in (("regression", "ra"), ("weighting", "ipw")):
        frame = getattr(reference, method)(effect_group=1).summary_frame()
        assert ours[name].value == pytest.approx(frame.iloc[0, 0], abs=1e-6), name
        assert ours[name].se == pytest.approx(frame.iloc[0, 1], abs=1e-4), name
    assert abs(ours["doubly_robust"].value - 0.5) < 3 * float(ours["doubly_robust"].se or 0)


@pytest.mark.recovery
def test_doubly_robust_needs_only_one_of_its_two_models() -> None:
    """The outcome is curved in the covariate: regression alone is biased, the doubly robust is not."""
    rng = np.random.default_rng(8)
    n = 40000
    z = rng.normal(size=n)
    t = (rng.random(n) < 1 / (1 + np.exp(0.5 - 0.8 * z))).astype(float)
    y = z**2 + 0.5 * t + rng.normal(size=n)
    found = effects_on_participants(y, t, np.column_stack([np.ones(n), z]))
    assert abs(found["regression"].value - 0.5) > 0.1
    assert abs(found["doubly_robust"].value - 0.5) < 0.06


@pytest.mark.recovery
def test_planted_effects_are_recovered(reported: dict[str, Any], training: dict[str, Any], tmp_path: Path
                                       ) -> None:
    by = {(f["subject"]["outcome"], f["impact"]["estimand"]["name"]): f for f in reported["effects"]
          if f["kind"] == "impact_estimate"}
    planted = {("IND1", "ITT"): 9.0, ("IND1", "CACE"): 10.0, ("IND2", "ITT"): -3.6}
    assert set(by) == set(planted)
    for key, truth in planted.items():
        assert _value(by[key], "interval_low") <= truth <= _value(by[key], "interval_high"), key
        assert by[key]["status"] == "candidate" and by[key]["impact"]["detected"]
    # Matching cannot see the gap that the generator plants in no file: the estimate is too high,
    # and the outcome before entry says so. The result is kept, and is not credible.
    main_effect = _run(training, _copy(training, tmp_path), "impact.matching")[0]
    truth = training["study"].truth
    effect = truth.loc[truth["outcome_observed"], "effect"].mean()
    assert _value(main_effect, "interval_low") > effect
    assert _verdicts(main_effect)["earlier_outcome"] == "fail" and main_effect["status"] == "not_credible"
    assert "Not credible" in main_effect["statement"]["text"]["en"]


@pytest.mark.coverage
def test_intervals_hold_what_they_promise() -> None:
    spec = importlib.util.spec_from_file_location("coverage_study", REPO / "tools" / "coverage_study.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    import sys

    sys.modules["coverage_study"] = module      # the worker processes import it by name
    sys.path.insert(0, str(REPO / "tools"))
    try:
        spec.loader.exec_module(module)
        table = module.study(200)
    finally:
        sys.path.remove(str(REPO / "tools"))
    assert len(table) == 20
    assert table["covered"].between(0.91, 0.99).all(), table
    assert table["rejected"].between(0.01, 0.09).all(), table
    # The mean error is judged against its own simulation error, which differs between designs.
    assert (table["error"].abs() < 4 * table["noise"]).all() and (table["noise"] < 0.03).all(), table


@pytest.mark.recovery
def test_randomisation_test_with_strata_and_its_interval() -> None:
    rng = np.random.default_rng(1)
    groups = np.repeat(np.arange(12.0), 20)
    strata = np.repeat([0.0, 1.0], 120)
    drawn = np.array([1, 0, 1, 0, 1, 0, 0, 1, 0, 1, 0, 1.0])
    t = drawn[groups.astype(int)]
    y = 2 * t + 3 * strata + rng.normal(size=240)
    z = np.column_stack([np.ones(240), strata])
    found = randomisation_test(y, t, z, groups, strata, seed=4)
    assert found.low < 2 < found.high and found.low < found.value < found.high
    assert found.p_value < 0.05 and found.se is None and "1999 draws" in found.inference
    assert randomisation_test(y, t, z, groups, strata, seed=4) == found


@pytest.mark.recovery
def test_robustness_value_matches_the_published_example() -> None:
    """Cinelli and Hazlett (2020), Darfur example: t = 4.18 on 783 degrees of freedom, 13.9 %."""
    assert robustness_value(4.18445 / np.sqrt(783)) == pytest.approx(0.139, abs=0.0005)
    rng = np.random.default_rng(0)
    z = rng.normal(size=(800, 2))
    t = (z[:, 0] + rng.normal(size=800) > 0).astype(float)
    y = 2 * z[:, 0] + 0.3 * t + rng.normal(size=800)
    found = sensitivity(y, t, sm.add_constant(z), {"strong": [1], "weak": [2]})
    assert found.strongest == "strong" and found.to_interval < found.to_zero < 1


# ----------------------------------------------------------------- diagnostics


def _altered(ready: dict[str, Any], tmp_path: Path, change: Any) -> Path:
    run = _copy(ready, tmp_path)
    path = run / "store" / "study_table.csv"
    table = pd.read_csv(path)
    change(table)
    table.to_csv(path, index=False)
    return run


@pytest.mark.diagnostics
def test_unbalanced_attrition_is_not_credible(letters: dict[str, Any], tmp_path: Path) -> None:
    def lose(table: pd.DataFrame) -> None:
        gone = table.index[(table["letter_drawn"] == 1)][:200]
        table.loc[gone, ["filed_on_time", "days_after_deadline"]] = np.nan

    found = _run(letters, _altered(letters, tmp_path, lose), "impact.experiment", subgroups=[])[0]
    assert _verdicts(found)["attrition"] == "fail" and found["status"] == "not_credible"
    assert "L-effect-missing-outcome" in found["limits"]


@pytest.mark.diagnostics
def test_an_undelivered_letter_leaves_no_effect_of_treatment_received(letters: dict[str, Any], tmp_path: Path
                                                                      ) -> None:
    def undelivered(table: pd.DataFrame) -> None:
        rng = np.random.default_rng(2)
        table["letter_delivered"] = (rng.random(len(table)) < 0.5).astype(int)

    found = _run(letters, _altered(letters, tmp_path, undelivered), "impact.experiment", subgroups=[])
    received = next(f for f in found if f["impact"]["estimand"]["name"] == "CACE")
    assert _verdicts(received)["first_stage"] == "fail" and received["status"] == "not_credible"
    assert {a["id"] for a in received["impact"]["assumptions"]} >= {"only_through_treatment"}
    assert "only_through_treatment" not in {a["id"] for a in found[0]["impact"]["assumptions"]}


@pytest.mark.diagnostics
def test_no_overlap_is_not_credible_or_refused(letters: dict[str, Any], tmp_path: Path) -> None:
    def matching(raw: dict[str, Any]) -> None:
        raw["policy"]["assignment"] = {"mechanism": "application_and_selection"}
        raw["designs"] = [{"question": "EQ1", "method": "impact.matching", "dataset": "study",
                           "primary_outcome": "IND1",
                           "parameters": {"covariates": ["years_registered", "late_last_year"]}}]

    pack = _pack_variant(tmp_path, LETTERS, matching)
    root = tmp_path / "a"
    prepare(pack, letters["data"], root / "run", root / "vault")
    ready = {**letters, "pack": pack, "run": root / "run"}

    def nearly_ruled(table: pd.DataFrame) -> None:
        rng = np.random.default_rng(0)
        ruled = table["years_registered"] >= 7
        table["letter_drawn"] = np.where(rng.random(len(table)) < 0.04, ~ruled, ruled).astype(int)

    found = _run(ready, _altered(ready, tmp_path / "b", nearly_ruled), "impact.matching")
    # Either the few comparable units are reported as such, or nothing is estimated at all.
    assert all(_verdicts(f)["support"] == "fail" and f["status"] == "not_credible" for f in found)

    def ruled(table: pd.DataFrame) -> None:
        table["letter_drawn"] = (table["years_registered"] >= 7).astype(int)

    with pytest.raises(MethodError, match="separate the two groups"):
        _run(ready, _altered(ready, tmp_path / "c", ruled), "impact.matching")
    with pytest.raises(OverlapError):
        effects_on_participants(np.arange(40.0), np.repeat([0.0, 1.0], 20),
                                np.column_stack([np.ones(40), np.arange(40.0)]))


@pytest.mark.diagnostics
def test_adjusting_for_the_earlier_outcome_reduces_the_bias(training: dict[str, Any], tmp_path: Path) -> None:
    plain = _run(training, _copy(training, tmp_path / "a"), "impact.matching", subgroups=[])[0]
    covariates = [*next(e for e in pack_entries(training["pack"]))["parameters"]["covariates"],
                  "months_worked_before"]
    adjusted = _run(training, _copy(training, tmp_path / "b"), "impact.matching", subgroups=[],
                    parameters={"covariates": covariates})[0]
    assert 1.3 < _value(adjusted, "effect") < _value(plain, "effect") < _value(plain, "raw_difference")
    assert "earlier_outcome" not in _verdicts(adjusted)     # adjusted for, so no longer a check


# ------------------------------------------------------------ rules of the methods


def _pack_variant(tmp_path: Path, folder: Path, change: Any) -> Pack:
    target = tmp_path / f"pack-{folder.name}"
    shutil.copytree(folder, target)
    raw = yaml.safe_load((target / "pack.yaml").read_text(encoding="utf-8"))
    change(raw)
    (target / "pack.yaml").write_text(yaml.safe_dump(raw, sort_keys=False, allow_unicode=True),
                                      encoding="utf-8")
    return load_pack(target)


@pytest.mark.impact
def test_what_an_impact_method_refuses(letters: dict[str, Any], training: dict[str, Any], tmp_path: Path
                                       ) -> None:
    with pytest.raises(PlanError, match="only under a locked analysis plan"):
        run_methods(_copy(letters, tmp_path / "0"), letters["pack"], ["impact.experiment"])
    late = {"parameters": {"covariates": ["days_after_deadline"]}}
    with pytest.raises(MethodError, match="measured before entry"):
        _run(letters, _copy(letters, tmp_path / "1"), "impact.experiment", **late)

    def not_random(raw: dict[str, Any]) -> None:
        raw["policy"]["assignment"] = {"mechanism": "application_and_selection"}

    pack = _pack_variant(tmp_path, LETTERS, not_random)
    prepare(pack, letters["data"], tmp_path / "2" / "run", tmp_path / "2" / "vault")
    with pytest.raises(MethodError, match="not feasible \\(row E1\\)"):
        _run({**letters, "pack": pack}, tmp_path / "2" / "run", "impact.experiment", subgroups=[])

    def late_segments(raw: dict[str, Any]) -> None:
        for entry in raw["dictionary"]:
            entry.pop("measured", None)

    pack = _pack_variant(tmp_path / "x", LETTERS, late_segments)
    prepare(pack, letters["data"], tmp_path / "3" / "run", tmp_path / "3" / "vault")
    with pytest.raises(MethodError, match="effects by segment are refused"):
        _run({**letters, "pack": pack}, tmp_path / "3" / "run", "impact.experiment")
    with pytest.raises(MethodError, match="read from the data directory"):
        _run({**training, "data": None}, _copy(training, tmp_path / "4"), "impact.matching")


@pytest.mark.impact
def test_the_comparison_pool_is_never_stored(training: dict[str, Any], tmp_path: Path) -> None:
    run = _copy(training, tmp_path)
    before = {p.relative_to(run) for p in run.rglob("*") if p.is_file()}
    _run(training, run, "impact.matching")
    added = {p.relative_to(run).as_posix() for p in run.rglob("*") if p.is_file()} - {
        p.as_posix() for p in before}
    assert added <= {"findings.json", "results/methods.json", "evaluation/plan.lock.json",
                     "evaluation/matrix.csv", "evaluation/matrix.json"}


@pytest.mark.impact
def test_secondary_outcomes_and_subgroups_are_corrected(reported: dict[str, Any]) -> None:
    primary = next(f for f in reported["effects"] if f["plan"]["role"] == "primary")
    assert primary["impact"]["uncertainty"]["adjusted_p_value"] is None
    others = [f for f in reported["effects"] if f["plan"]["role"] != "primary"]
    assert others and all(f["impact"]["uncertainty"]["adjustment"] == "holm" for f in others)
    assert all(_value(f, "adjusted_p_value") >= _value(f, "p_value") for f in others)
    groups = [f for f in others if f["kind"] == "impact_subgroup"]
    assert len({_value(f, "subgroups_differ_p_value") for f in groups}) == 1 and len(groups) >= 3
    for f in others:            # an effect that the correction removes is not announced
        text, p = f["statement"]["text"]["en"], _value(f, "adjusted_p_value")
        crosses = _value(f, "interval_low") <= 0 <= _value(f, "interval_high")
        assert f["impact"]["detected"] == (not crosses and p <= 0.05)
        assert ("no effect was detected" in text.lower()) == (not f["impact"]["detected"])


@pytest.mark.determinism
def test_impact_findings_are_deterministic(letters: dict[str, Any], reported: dict[str, Any], tmp_path: Path
                                           ) -> None:
    assert _run(letters, _copy(letters, tmp_path), "impact.experiment") == reported["effects"]


# ------------------------------------------------------- exports, reports, review


@pytest.mark.disclosure
def test_effects_are_exported_and_reported_with_what_they_rest_on(reported: dict[str, Any]) -> None:
    exports = reported["run"] / "exports"
    assert scan_exports(exports) == []
    for lang, words in (("en", ("Each effect below was estimated", "a randomised experiment", "Diagnostic",
                                "Assumptions", "Deviations from the analysis plan", "Plan locked on")),
                        ("fr", ("Chaque effet ci-dessous", "une expérience randomisée", "Hypothèses",
                                "points de pourcentage", "Écarts au plan d&#x27;analyse"))):
        text = (exports / f"report_{lang}.html").read_text(encoding="utf-8")
        assert all(word in text for word in words), lang
        assert "It measures no effect of the policy" not in text
    names = pd.read_csv(reported["run"] / "store" / "study_table.csv")["study_id"].head(200)
    content = (exports / "findings.json").read_text(encoding="utf-8")
    assert not any(name in content for name in names)


@pytest.mark.impact
def test_an_effect_is_accepted_with_its_checklist(reported: dict[str, Any], tmp_path: Path) -> None:
    run = _copy(reported, tmp_path)
    first = reported["effects"][0]["id"]
    with pytest.raises(ReviewError, match="missing: estimand"):
        record_review(run, first, "accepted", "reviewer")
    with pytest.raises(ReviewError, match="not renamed"):
        record_review(run, first, "amended", "reviewer", name="A better name", checklist=YES)
    record_review(run, first, "accepted", "reviewer", checklist={**YES, "assumptions": {
        "answer": "no", "comment": "letters may be discussed between neighbours"}})
    done = next(f for f in reviewed_findings(run)["findings"] if f["id"] == first)
    assert done["status"] == "validated" and done["review"]["checklist"]["assumptions"]["answer"] == "no"
    for f in reviewed_findings(run)["findings"]:
        if f["status"] == "candidate":
            record_review(run, f["id"], "rejected", "reviewer")
    sign_off(run, "reviewer")
    write_reviewed_reports(run, reported["pack"])
    text = (run / "reviewed" / "report_en.html").read_text(encoding="utf-8")
    assert "letters may be discussed between neighbours" in text and "Reviewer&#x27;s checklist" in text
    # New results reopen a review that was signed off.
    run_methods(run, reported["pack"], ["impact.experiment"])
    assert reviewed_findings(run)["signoff"] is None


@pytest.mark.impact
def test_a_result_that_is_not_credible_cannot_be_accepted(training: dict[str, Any], tmp_path: Path) -> None:
    analysed = _copy(training, tmp_path)
    analyse(analysed, training["pack"])
    _run(training, analysed, "impact.matching", subgroups=[])
    write_reports(analysed, training["pack"], formats=["html"])
    found = next(f for f in reviewed_findings(analysed)["findings"] if f.get("family") == "impact")
    assert found["status"] == "not_credible"
    with pytest.raises(ReviewError, match="cannot be"):
        record_review(analysed, found["id"], "accepted", "reviewer", checklist=YES)
    text = (analysed / "exports" / "report_en.html").read_text(encoding="utf-8")
    assert "These estimates fail a decisive diagnostic" in text
    assert found["id"] in text                                              # shown, never hidden


@pytest.mark.impact
def test_a_study_can_require_two_signatures(letters: dict[str, Any], tmp_path: Path) -> None:
    pack = _pack_variant(tmp_path, LETTERS, lambda raw: raw.update(review={"impact_signatures": 2}))
    run = tmp_path / "run"
    prepare(pack, letters["data"], run, tmp_path / "vault")
    analyse(run, pack)
    first = _run({**letters, "pack": pack}, run, "impact.experiment", subgroups=[])[0]["id"]
    write_reports(run, pack, formats=["html"])

    def status() -> str:
        return str(next(f for f in reviewed_findings(run)["findings"] if f["id"] == first)["status"])

    record_review(run, first, "accepted", "one", checklist=YES)
    record_review(run, first, "accepted", "one", checklist=YES)
    assert status() == "candidate"              # the same reviewer twice is one signature
    record_review(run, first, "accepted", "two", checklist=YES)
    assert status() == "validated"
    record_review(run, first, "rejected", "two")
    assert status() == "rejected"


# -------------------------------------------------------------- causal wording


@pytest.fixture(scope="module")
def evidence(reported: dict[str, Any], tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    """Evidence of a reviewed run: effects accepted but one, and descriptive findings."""
    run = _copy(reported, tmp_path_factory.mktemp("evidence"))
    kept = [f["id"] for f in reviewed_findings(run)["findings"] if f["status"] == "candidate"]
    left = next(f["id"] for f in reported["effects"] if f["impact"]["estimand"]["name"] == "CACE")
    for name in kept:
        if name != left:
            record_review(run, name, "accepted", "reviewer", checklist=YES)
    doc = reviewed_findings(run)
    packs = build_evidence(doc, reported["pack"], "narration", include_candidates=True, context_tokens=60000)
    assert len(packs) == 1
    pack = packs[0]
    effects = {f["id"]: f for f in pack["findings"] if "effect" in f}
    zero = next(i for i, f in effects.items() if not f["effect"]["detected"])
    return {"pack": pack, "rules": Rules.from_pack(pack, ("letter",)), "candidate": left, "zero": zero,
            "main": reported["effects"][0], "zero_finding": effects[zero],
            "descriptive": next(f["id"] for f in pack["findings"] if "effect" not in f)}


def _checks(evidence: dict[str, Any], text: str, cites: list[str], figures: list[str] | None = None
            ) -> list[tuple[str, str]]:
    item = InsightItem.model_validate({"claims": [{"text": text, "cites": cites, "figures": figures or []}]})
    return [(v.check, v.message) for v in check_item(item, evidence["rules"])]


@pytest.mark.guardrails
def test_causal_wording_is_licensed_claim_by_claim(evidence: dict[str, Any]) -> None:
    main_id = evidence["main"]["id"]
    refs = evidence["main"]["impact"]["uncertainty"]["interval"]
    low, high = (_value(evidence["main"], f"interval_{end}") for end in ("low", "high"))
    design = "a randomised experiment (effect of being assigned)"
    good = (f"In {design}, the letter increased the share of returns filed on time "
            f"(95 % interval {low} to {high}).")
    assert _checks(evidence, good, [main_id]) == []
    short = f"In {design}, the letter increased the share of returns filed on time."
    assert _checks(evidence, short, [main_id], refs) == []        # the bounds are cited as figures
    for text, cites, figures, reason in [
        (good, [evidence["descriptive"]], [], "cites a validated impact finding"),
        (short, [evidence["descriptive"]], [], "cites a validated impact finding"),
        (short, [main_id], [], "both bounds of the interval"),
        ("The letter increased the share of returns filed on time.", [main_id], refs, "name the design"),
        (short.replace("increased", "reduced"), [main_id], refs, "direction"),
        (short.replace("returns filed", "returns filed nationwide"), [main_id], refs, "widens"),
        (short.replace("on time.", "on time in 2030."), [main_id], refs, "outside the period"),
    ]:
        assert any(check == "causal" and reason in message
                   for check, message in _checks(evidence, text, cites, figures)), (text, reason)
    # An effect that no reviewer accepted is not sent, even when candidates are asked for; were it
    # to reach the check, it would be refused there as well.
    assert evidence["candidate"] not in {f["id"] for f in evidence["pack"]["findings"]}
    rules = copy.deepcopy(evidence["rules"])
    rules.effects[main_id]["validated"] = False
    refused = _checks({**evidence, "rules": rules}, short, [main_id], refs)
    assert any("not been validated" in message for _, message in refused)


@pytest.mark.guardrails
def test_no_effect_detected_is_not_no_effect(evidence: dict[str, Any]) -> None:
    finding = evidence["zero_finding"]
    refs, design = finding["effect"]["interval_refs"], finding["effect"]["design"]["en"]
    assert _checks(evidence, finding["statement"], [finding["id"]], refs) == []
    for text in (f"In {design}, the letter had no effect on filing.",
                 f"In {design}, the letter increased filing on time; no effect was detected."):
        assert any("no effect was detected" in message
                   for _, message in _checks(evidence, text, [finding["id"]], refs)), text


@pytest.mark.guardrails
def test_only_a_planned_and_credible_effect_supports_a_recommendation(evidence: dict[str, Any]) -> None:
    pack = copy.deepcopy(evidence["pack"])
    target = next(f for f in pack["findings"] if f["id"] == evidence["main"]["id"])

    def recommend() -> list[str]:
        item = RecommendationItem.model_validate({
            "title": "Keep the letter", "claims": [{"text": target["statement"], "cites": [target["id"]],
                                                    "figures": target["effect"]["interval_refs"]}],
            "recommendation": {"horizon": 1, "actor": "tax administration", "rests_on": [target["id"]],
                               "cost_and_legal_feasibility": "unknown", "robustness_of_finding": "bounded",
                               "equity_incidence": "unknown", "status_note": "informed orientation"}})
        return [v.message for v in check_item(item, Rules.from_pack({**pack, "task": "recommendations"}))]

    assert recommend() == []
    target["effect"]["plan"] = "deviation"
    assert any("cannot support a recommendation" in m for m in recommend())
    target["effect"]["plan"], target["status"] = "prespecified", "not_credible"
    assert any("cannot support a recommendation" in m for m in recommend())


@pytest.mark.guardrails
@pytest.mark.disclosure
def test_evidence_of_effects_and_the_prompt_that_carries_it(evidence: dict[str, Any], reported: dict[str, Any]
                                                            ) -> None:
    from polisight.llm.generate import render_messages
    from polisight.llm.stub import answer

    pack = evidence["pack"]
    assert pack["schema_version"] == 2 and pack["rules"]["causal_wording"] == "impact_findings_only"
    assert scan_pack(pack) == [] and "EFFECT design:" in render(pack)
    messages, _ = render_messages(pack)
    assert "State an effect only in a claim that cites a finding marked EFFECT" in messages[0]["content"]
    items, per_item, schema = check_answer(answer({"messages": messages, "model": "stub"}),
                                           evidence["rules"])
    assert items and not schema and not any(per_item), per_item
    # A run without effects keeps the prompt and the pack of phase 1.
    doc = reviewed_findings(reported["run"])
    doc["findings"] = [f for f in doc["findings"] if f.get("family") != "impact"]
    plain = build_evidence(doc, reported["pack"], "narration", include_candidates=True)[0]
    assert plain["schema_version"] == 1 and plain["rules"]["causal_wording"] == "forbidden"
    assert "measures no effect" in render_messages(plain)[0][0]["content"]


# ------------------------------------------------------------ commands and web


@pytest.mark.impact
def test_commands_from_the_proposed_plan_to_the_effect(letters: dict[str, Any], tmp_path: Path,
                                                       capsys: pytest.CaptureFixture[str]) -> None:
    run, plan, lock = _copy(letters, tmp_path), tmp_path / "plan.yaml", tmp_path / "plan.lock.json"
    pack = ["--pack", str(LETTERS)]
    assert main(["plan", "draft", *pack, "--out", str(plan)]) == 0
    assert main(["plan", "draft", *pack, "--out", str(plan)]) == 2          # never overwritten
    assert main(["plan", "lock", *pack, "--plan", str(plan), "--out", str(lock), "--by", "analyst"]) == 0
    assert main(["run", *pack, "--run", str(run), "--plan-lock", str(lock),
                 "--method", "impact.experiment"]) == 0
    out = capsys.readouterr().out
    assert "1 entries proposed by the pack" in out and "plan prespecified" in out
    assert "by a randomised experiment (effect of being assigned): " in out and "attrition = 0: pass" in out
    assert not any(name in out for name in pd.read_csv(run / "store" / "study_table.csv")["study_id"])


@pytest.mark.impact
def test_effects_in_the_web_application(letters: dict[str, Any], tmp_path: Path) -> None:
    from polisight.api.app import Settings, create_app
    from polisight.jobs.queue import run_next
    from polisight.store.db import create_user

    app = create_app(Settings(home=tmp_path / "home", packs_dirs=[REPO / "packs"],
                              data_roots=[letters["data"]], start_worker=False,
                              static_dir=tmp_path / "none"))
    people = {}
    for name, role in (("analyst", "analyst"), ("reviewer", "reviewer"), ("decider", "decision_maker")):
        create_user(app.state.db, name, role, "synthetic-password-1")
        people[name] = TestClient(app, headers={"X-Requested-With": "polisight"})
        assert people[name].post("/api/auth/login", json={
            "username": name, "password": "synthetic-password-1"}).status_code == 200
    analyst, reviewer, decider = people["analyst"], people["reviewer"], people["decider"]
    study = analyst.post("/api/studies", json={"title": "Letters", "pack": "reminder_letter_trial",
                                               "data_dir": str(letters["data"])}).json()["id"]
    run = analyst.post(f"/api/studies/{study}/runs", json={"seed": None}).json()["run"]
    assert run_next(app.state.db)
    plan = analyst.get(f"/api/runs/{run}/plan").json()
    assert plan["lock"] is None and plan["entries"][0]["method"] == "impact.experiment"
    assert reviewer.post(f"/api/runs/{run}/plan").status_code == 403
    job = analyst.post(f"/api/runs/{run}/plan").json()["job"]
    assert run_next(app.state.db)
    state = analyst.get(f"/api/jobs/{job}").json()
    assert state["status"] == "done", state["error"]
    assert analyst.post(f"/api/runs/{run}/plan").status_code == 409          # a run holds one plan
    assert reviewer.get(f"/api/runs/{run}/plan").json()["lock"]["by"] == "analyst"
    doc = reviewer.get(f"/api/runs/{run}/findings").json()
    assert set(doc["checklist"]) == set(CHECKLIST)
    effects = [f for f in doc["findings"] if f.get("family") == "impact"]
    path = f"/api/runs/{run}/findings/{effects[0]['id']}/review"
    assert reviewer.post(path, json={"decision": "accepted"}).status_code == 400
    assert reviewer.post(path, json={"decision": "accepted", "checklist": YES}).status_code == 200
    for f in doc["findings"]:
        if f["status"] == "candidate" and f["id"] != effects[0]["id"]:
            reviewer.post(f"/api/runs/{run}/findings/{f['id']}/review", json={"decision": "rejected"})
    assert decider.get(f"/api/runs/{run}/findings").status_code == 403
    assert reviewer.post(f"/api/runs/{run}/signoff").status_code == 200
    seen = decider.get(f"/api/runs/{run}/findings").json()["findings"]
    assert [f["id"] for f in seen] == [effects[0]["id"]]
    assert seen[0]["impact"]["design"]["label"]["en"] and seen[0]["impact"]["uncertainty"]["interval"]
    assert decider.get(f"/api/runs/{run}/plan").status_code == 403
    app.state.db.engine.dispose()
