"""Counterfactual-readiness module (CF-1): separate from the findings, labelled, and
estimates only when a comparison pool and an outcome after entry exist."""

from __future__ import annotations

import ast
import hashlib
import html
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
from polisight.analysis.pipeline import analyse
from polisight.core.pack import Pack, load_pack
from polisight.counterfactual import DIRECTORY, assess, texts, write_design
from polisight.counterfactual import estimate as est
from polisight.counterfactual.design import MIN_ARM, _mask
from polisight.llm.evidence import build_evidence
from polisight.llm.generate import released_findings
from polisight.llm.schema import TASKS
from polisight.prep.pipeline import prepare
from polisight.reports import write_reports
from polisight.synth import generate
from tests.conftest import REPO

pytestmark = pytest.mark.counterfactual

SECOND = REPO / "packs" / "training_jobseekers"
FIRST = REPO / "packs" / "dz_startup_label"
LIBRARY = REPO / "src" / "polisight"


def _hashes(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file() and DIRECTORY not in p.relative_to(root).parts}


@pytest.fixture(scope="module")
def trained(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    root = tmp_path_factory.mktemp("cf")
    pack = load_pack(SECOND)
    study = generate("training_jobseekers", root / "data", n_units=900, seed=11)
    prepare(pack, study.out_dir, root / "run", root / "vault", mode="product")
    analyse(root / "run", pack)
    write_reports(root / "run", pack, formats=["html"])
    before = _hashes(root / "run")
    design = write_design(root / "run", pack, study.out_dir)
    return {"root": root, "pack": pack, "study": study, "before": before, "design": design}


def _counts(node: Any, key: str = "") -> list[tuple[str, Any]]:
    """Every value of the design that counts units."""
    found = []
    if isinstance(node, dict):
        for name, value in node.items():
            found += _counts(value, name)
    elif isinstance(node, list):
        for value in node:
            found += _counts(value, key)
    elif re.search(r"participants|comparison|^n_|_used$|_matched$|_with_outcome$", key) and not key.endswith(
            ("_before", "_after", "_pct")):
        found.append((key, node))
    return found


def test_counterfactual_outputs_never_in_findings(trained: dict[str, Any]) -> None:
    run: Path = trained["root"] / "run"
    # Writing the design touches nothing else in the run: findings, exports and reports are
    # byte for byte what they were.
    assert _hashes(run) == trained["before"]
    assert sorted(p.name for p in (run / DIRECTORY).iterdir()) == [
        "design.json", "design_note_en.html", "design_note_fr.html", "manifest.json"]
    exported = json.loads((run / "exports" / "manifest.json").read_text(encoding="utf-8"))
    assert DIRECTORY not in json.dumps(exported)
    findings = (run / "findings.json").read_text(encoding="utf-8")
    assert "counterfactual_design" not in findings
    # What a language model would receive holds none of the estimates.
    doc = released_findings(run)
    evidence = json.dumps([build_evidence(doc, trained["pack"], task, include_candidates=True,
                                          question="what changed?") for task in TASKS[:3]], default=str)
    assert "months_worked" not in evidence and "waiting" not in evidence
    for word in ("counterfactual_design", "matched", "difference in differences", "comparison pool"):
        assert word not in evidence.lower(), word
    design = trained["design"]
    assert design["kind"] == "counterfactual_design" and design["separate_from_findings"] is True


def test_only_this_module_and_its_callers_import_it() -> None:
    callers = {"cli.py", "queue.py", "app.py"}
    for path in LIBRARY.rglob("*.py"):
        if path.parent.name == "counterfactual" or path.name in callers:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            module = node.module if isinstance(node, ast.ImportFrom) else None
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else []
            for name in [module, *names]:
                assert not (name or "").startswith("polisight.counterfactual"), (
                    f"{path.name} imports the counterfactual module")


def test_notes_are_labelled_and_state_the_assumptions(trained: dict[str, Any]) -> None:
    run: Path = trained["root"] / "run"
    design = trained["design"]
    for lang in ("en", "fr"):
        page = (run / DIRECTORY / f"design_note_{lang}.html").read_text(encoding="utf-8")
        text = html.unescape(page)
        assert texts.LABEL[lang] in text
        assert text.index(texts.LABEL[lang]) < text.index("<table")       # the label comes first
        for name, wording in design["assumptions"].items():
            assert wording[lang] in text, name
        assert "<script" not in page and "http://" not in page and "https://" not in page
    for outcome in design["outcomes"]:
        for row in outcome["estimates"]:
            assert row["assumptions"] and set(row["assumptions"]) <= set(design["assumptions"])
            assert row["ci_low"] < row["estimate"] < row["ci_high"]
    assert "segments_descriptive" in design["assumptions"]


def test_planted_effect_is_recovered_by_the_design_that_fits(trained: dict[str, Any]) -> None:
    """The generator plants a gain, a selection on recorded characteristics and a gap that no
    file records. The raw difference overstates the gain; matching removes the recorded part;
    the difference in differences also removes the unrecorded gap."""
    truth = trained["study"].truth
    planted = float(truth.loc[truth["outcome_observed"], "effect"].mean())
    rows = {row["id"]: row for row in trained["design"]["outcomes"][0]["estimates"]}
    assert set(rows) == {"raw_difference", "matched", "did", "matched_did"}
    assert abs(rows["did"]["estimate"] - planted) < 0.3
    assert abs(rows["matched_did"]["estimate"] - planted) < 0.3
    assert rows["raw_difference"]["estimate"] > rows["matched"]["estimate"] > rows["did"]["estimate"]
    balance = {b["variable"]: b for b in trained["design"]["outcomes"][0]["balance"]}
    assert abs(balance["age_at_entry"]["after"]) < abs(balance["age_at_entry"]["before"])
    # The outcome before entry stays unbalanced after matching: the page shows the warning sign.
    assert abs(balance["months_worked_before"]["after"]) > 0.1


def test_no_estimate_without_comparison_pool_or_outcome(trained: dict[str, Any], tmp_path: Path) -> None:
    run, pack = trained["root"] / "run", trained["pack"]

    def state(design: dict[str, Any]) -> dict[str, str]:
        return {c["id"]: c["status"] for c in design["conditions"]}

    # No data directory, then a data directory without the file of the pool.
    for data_dir in (None, tmp_path):
        design = assess(run, pack, data_dir)
        assert design["estimates_produced"] is False and design["outcomes"] == []
        assert state(design)["comparison"] == "not_met" and state(design)["stratification"] == "met"
        assert design["stratification"] and design["calendar"]            # readiness is still described
    # A pool whose outcome after entry is empty.
    data = tmp_path / "data"
    shutil.copytree(trained["study"].out_dir, data)
    pool = pd.read_csv(data / "waiting_list.csv")
    pool["Months in work, 12 months after"] = np.nan
    pool.to_csv(data / "waiting_list.csv", index=False)
    design = assess(run, pack, data)
    assert state(design)["comparison"] == "met" and state(design)["outcome"] == "not_met"
    assert design["estimates_produced"] is False
    # A pool too small to compare.
    pd.read_csv(trained["study"].out_dir / "waiting_list.csv").head(MIN_ARM - 1).to_csv(
        data / "waiting_list.csv", index=False)
    assert assess(run, pack, data)["estimates_produced"] is False


def test_pack_without_the_section_gets_readiness_only(tmp_path: Path) -> None:
    pack = load_pack(FIRST)
    assert pack.counterfactual.comparison is None and not pack.counterfactual.outcomes
    study = generate("dz_startup_label", tmp_path / "data", n_units=400, seed=3)
    prepare(pack, study.out_dir, tmp_path / "run", tmp_path / "vault", mode="product")
    analyse(tmp_path / "run", pack)
    design = write_design(tmp_path / "run", pack, study.out_dir)
    assert design["estimates_produced"] is False and design["assumptions"] == {}
    states = {c["id"]: c["status"] for c in design["conditions"]}
    assert states["calendar"] == "met" and states["comparison"] == states["outcome"] == "not_met"
    page = (tmp_path / "run" / DIRECTORY / "design_note_en.html").read_text(encoding="utf-8")
    assert "No estimate is produced" in page


def test_minimum_cell_and_determinism(trained: dict[str, Any], tmp_path: Path) -> None:
    run, pack = trained["root"] / "run", trained["pack"]
    minimum = pack.privacy.min_cell
    counts = _counts(trained["design"])
    assert len(counts) > 30
    for key, value in counts:
        assert value is None or value == 0 or value >= minimum, (key, value)
    first = {p.name: p.read_bytes() for p in (run / DIRECTORY).iterdir()}
    write_design(run, pack, trained["study"].out_dir)
    assert {p.name: p.read_bytes() for p in (run / DIRECTORY).iterdir()} == first
    assert _mask([40, 3, 12, 0], 5) == [40, None, None, 0]                # complementary withholding
    assert _mask([40, 3, 2, 12], 5) == [40, None, None, 12]


def test_matched_estimator_on_a_known_table() -> None:
    rng = np.random.default_rng(0)
    n = 4000
    group = rng.integers(0, 2, n)                        # a characteristic that drives both
    treated = rng.random(n) < np.where(group == 1, 0.7, 0.3)
    y = 2.0 * group + 1.0 * treated + rng.normal(0, 1, n)
    frame = pd.DataFrame({"g": group, "y": y})
    t, c = frame[treated].reset_index(drop=True), frame[~treated].reset_index(drop=True)
    cell_t, cell_c = est.cells(t, c, ["g"], {})
    kept = est.supported_cells(cell_t, cell_c, 5)
    raw = est.difference("raw_difference", t["y"], c["y"])
    matched = est.matched("matched", t["y"], c["y"], cell_t, cell_c, kept)
    assert raw.value is not None and matched.value is not None and matched.se is not None
    assert raw.value > 1.5                               # confounded
    assert abs(matched.value - 1.0) < 3 * matched.se and matched.se < 0.05
    weights = est.comparison_weights(cell_t, cell_c, kept)
    assert abs(float(weights.sum()) - 1.0) < 1e-9
    assert est.standardised_difference(t["g"], c["g"], weights) == 0.0


def test_pack_rules_of_the_section() -> None:
    raw = yaml.safe_load((SECOND / "pack.yaml").read_text(encoding="utf-8"))
    bad = json.loads(json.dumps(raw))
    bad["counterfactual"]["comparison"]["source"]["columns"]["name"] = {
        "source": "Full name", "identifier": "direct"}
    with pytest.raises(ValueError, match="direct identifiers"):
        Pack.model_validate(bad)
    bad = json.loads(json.dumps(raw))
    bad["counterfactual"]["matching"]["exact"] = ["field"]
    with pytest.raises(ValueError, match="not declared covariates"):
        Pack.model_validate(bad)
    bad = json.loads(json.dumps(raw))
    bad["counterfactual"]["outcomes"][0]["post"] = "unknown_column"
    with pytest.raises(ValueError, match="does not keep"):
        Pack.model_validate(bad)


def test_command_prints_aggregates_and_the_label(trained: dict[str, Any],
                                                 capsys: pytest.CaptureFixture[str]) -> None:
    run = trained["root"] / "run"
    assert cli.main(["counterfactual", "--pack", str(SECOND), "--run", str(run),
                     "--data", str(trained["study"].out_dir)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Preparation of an impact evaluation. Separate from the findings")
    assert "none is an established effect" in out and "matched_did" in out
    assert not re.search(r"TR\d{5}", out)                                 # no unit identifier
    assert cli.main(["counterfactual", "--pack", str(SECOND), "--run", str(run / "missing")]) == 2
