"""What a study has for an impact evaluation: six conditions, segments and calendar, part of the
advisor since milestone 10b (docs/SPEC_PHASE2.md, section 21). Replaces the tests of the separate
module of milestone 7."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import re
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
import yaml

from polisight import cli
from polisight.advisor.advise import advise, write_advice
from polisight.advisor.readiness import MIN_ARM, assess, mask
from polisight.analysis.pipeline import analyse
from polisight.core.pack import Pack, load_pack
from polisight.impact import cells
from polisight.llm.evidence import build_evidence
from polisight.llm.generate import released_findings
from polisight.llm.schema import TASKS
from polisight.prep.pipeline import prepare
from polisight.reports import write_reports
from polisight.synth import generate
from tests.conftest import REPO

pytestmark = pytest.mark.advisor

SECOND, FIRST = REPO / "packs" / "training_jobseekers", REPO / "packs" / "dz_startup_label"


def _hashes(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file() and "evaluation" not in p.relative_to(root).parts}


def _state(design: dict[str, Any] | None) -> dict[str, str]:
    assert design is not None
    return {c["id"]: c["status"] for c in design["conditions"]}


@pytest.fixture(scope="module")
def trained(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    root = tmp_path_factory.mktemp("readiness")
    pack = load_pack(SECOND)
    study = generate("training_jobseekers", root / "data", n_units=900, seed=11)
    prepare(pack, study.out_dir, root / "run", root / "vault", mode="product")
    analyse(root / "run", pack)
    write_reports(root / "run", pack, formats=["html"])
    before = _hashes(root / "run")
    advice = write_advice(pack, root / "run", study.out_dir)
    return {"run": root / "run", "pack": pack, "study": study, "before": before, "advice": advice}


def test_readiness_changes_nothing_else_in_a_run(trained: dict[str, Any]) -> None:
    run: Path = trained["run"]
    assert _hashes(run) == trained["before"]
    assert set(_state(trained["advice"]["readiness"]).values()) <= {"met", "partial"}
    doc = released_findings(run)
    evidence = json.dumps([build_evidence(doc, trained["pack"], task, include_candidates=True,
                                          question="what changed?") for task in TASKS[:3]], default=str)
    for word in ("months_worked", "waiting", "comparison pool"):
        assert word not in evidence.lower(), word
    assert not (run / "counterfactual").exists()
    assert importlib.util.find_spec("polisight.counterfactual") is None


def test_conditions_that_are_not_met_say_what_is_missing(trained: dict[str, Any], tmp_path: Path) -> None:
    run, pack = trained["run"], trained["pack"]
    # No data directory, then a data directory without the file of the pool.
    for data_dir in (None, tmp_path):
        design = assess(run_dir=run, pack=pack, data_dir=data_dir)
        assert _state(design)["comparison"] == "not_met" and _state(design)["stratification"] == "met"
        assert design is not None and design["strata"] and design["calendar"] and design["pool_units"] == 0
        verdicts = {d["design"]: d["verdict"] for d in advise(pack, run, data_dir)["designs"]}
        assert verdicts["impact.matching"] == verdicts["impact.did"] == "N"
    # A pool whose outcome after entry is empty.
    data = tmp_path / "data"
    shutil.copytree(trained["study"].out_dir, data)
    pool = pd.read_csv(data / "waiting_list.csv")
    pool["Months in work, 12 months after"] = np.nan
    pool.to_csv(data / "waiting_list.csv", index=False)
    states = _state(assess(pack, run, data))
    assert states["comparison"] == "met" and states["outcome"] == states["support"] == "not_met"
    # A pool too small to compare.
    pd.read_csv(trained["study"].out_dir / "waiting_list.csv").head(MIN_ARM - 1).to_csv(
        data / "waiting_list.csv", index=False)
    assert _state(assess(pack, run, data))["comparison"] == "not_met"


def test_readiness_does_not_depend_on_the_values_of_an_outcome(trained: dict[str, Any], tmp_path: Path
                                                               ) -> None:
    """It can be read before a plan is locked: only whether an outcome is recorded counts."""
    data, run = tmp_path / "data", tmp_path / "run"
    shutil.copytree(trained["study"].out_dir, data)
    shutil.copytree(trained["run"], run)
    after = "Months in work, 12 months after"
    pool = pd.read_csv(data / "waiting_list.csv")
    pool[after] = pool[after].where(pool[after].isna(), 0.0)
    pool.to_csv(data / "waiting_list.csv", index=False)
    table = pd.read_csv(run / "store" / "study_table.csv")
    column = trained["pack"].counterfactual.outcomes[0].post
    table[column] = table[column].where(table[column].isna(), 12.0)
    table.to_csv(run / "store" / "study_table.csv", index=False)
    assert assess(trained["pack"], run, data) == trained["advice"]["readiness"]


def test_a_study_without_a_pool_or_without_a_registry(tmp_path: Path) -> None:
    pack = load_pack(FIRST)
    study = generate("dz_startup_label", tmp_path / "data", n_units=400, seed=3)
    prepare(pack, study.out_dir, tmp_path / "run", tmp_path / "vault", mode="product")
    states = _state(assess(pack, tmp_path / "run", study.out_dir))
    assert states["calendar"] == "met"
    assert states["stratification"] == states["comparison"] == states["outcome"] == "not_met"
    assert assess(load_pack(REPO / "packs" / "school_meals_rollout"), tmp_path / "run") is None


@pytest.mark.disclosure
def test_every_count_holds_the_minimum_cell(trained: dict[str, Any]) -> None:
    minimum, readiness = trained["pack"].privacy.min_cell, trained["advice"]["readiness"]
    counts = [row["participants"] for row in readiness["strata"]]
    counts += [v for row in readiness["calendar"] for k, v in row.items() if k not in {"cohort", "window"}]
    assert len(counts) > 20 and all(v is None or v == 0 or v >= minimum for v in counts)
    assert mask([40, 3, 12, 0], 5) == [40, None, None, 0]                # complementary withholding
    assert mask([40, 3, 2, 12], 5) == [40, None, None, 12]
    assert not re.search(r"TR\d{5}", json.dumps(trained["advice"]))       # no unit identifier


@pytest.mark.recovery
def test_matched_estimator_on_a_known_table() -> None:
    rng = np.random.default_rng(0)
    n = 4000
    group = rng.integers(0, 2, n)                        # a characteristic that drives both
    treated = rng.random(n) < np.where(group == 1, 0.7, 0.3)
    y = 2.0 * group + 1.0 * treated + rng.normal(0, 1, n)
    frame = pd.DataFrame({"g": group, "y": y})
    t, c = frame[treated].reset_index(drop=True), frame[~treated].reset_index(drop=True)
    cell_t, cell_c = cells.cells(t, c, ["g"], {})
    kept = cells.supported_cells(cell_t, cell_c, 5)
    raw = cells.difference("raw_difference", t["y"], c["y"])
    matched = cells.matched("matched", t["y"], c["y"], cell_t, cell_c, kept)
    assert raw.value is not None and matched.value is not None and matched.se is not None
    assert raw.value > 1.5                               # confounded
    assert abs(matched.value - 1.0) < 3 * matched.se and matched.se < 0.05
    weights = cells.comparison_weights(cell_t, cell_c, kept)
    assert abs(float(weights.sum()) - 1.0) < 1e-9
    assert cells.standardised_difference(t["g"], c["g"], weights) == 0.0


def test_pack_rules_of_the_section() -> None:
    raw = yaml.safe_load((SECOND / "pack.yaml").read_text(encoding="utf-8"))
    bad = copy.deepcopy(raw)
    bad["counterfactual"]["comparison"]["source"]["columns"]["name"] = {
        "source": "Full name", "identifier": "direct"}
    with pytest.raises(ValueError, match="direct identifiers"):
        Pack.model_validate(bad)
    bad = copy.deepcopy(raw)
    bad["counterfactual"]["matching"]["exact"] = ["field"]
    with pytest.raises(ValueError, match="not declared covariates"):
        Pack.model_validate(bad)
    bad = copy.deepcopy(raw)
    bad["counterfactual"]["outcomes"][0]["post"] = "unknown_column"
    with pytest.raises(ValueError, match="does not keep"):
        Pack.model_validate(bad)


def test_the_old_command_says_where_its_parts_went(trained: dict[str, Any], capsys: pytest.CaptureFixture[str]
                                                   ) -> None:
    run = str(trained["run"])
    assert cli.main(["counterfactual", "--pack", str(SECOND), "--run", run, "--data", "x"]) == 2
    said = capsys.readouterr().err
    assert "polisight advise" in said and "impact.matching" in said
    assert cli.main(["advise", "--pack", str(SECOND), "--run", run,
                     "--data", str(trained["study"].out_dir)]) == 0
    out = capsys.readouterr().out
    assert "comparison pool" in out.lower() and not re.search(r"TR\d{5}", out)
