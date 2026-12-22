"""Generality (GN-1): a second study pack, with individuals as units, runs end to end with
the same engine, and the engine holds no name that belongs to a study pack."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
import yaml

from polisight.analysis import anomalies
from polisight.analysis.pipeline import analyse
from polisight.core.pack import AnomalySpec, load_pack
from polisight.disclosure.scan import scan_exports
from polisight.prep.pipeline import prepare
from polisight.reports import write_reports
from polisight.synth import generate, generators
from tests.conftest import REPO

pytestmark = pytest.mark.generality

SECOND = REPO / "packs" / "training_jobseekers"
# Words that a pack may also use as a name and that are ordinary vocabulary of the engine.
ORDINARY = {"cohort", "cohorte", "description", "documented", "field", "followed", "full", "hours"}


@pytest.fixture(scope="module")
def second_run(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    root = tmp_path_factory.mktemp("second")
    pack = load_pack(SECOND)
    study = generate("training_jobseekers", root / "data", n_units=600, seed=5)
    prepared = prepare(pack, study.out_dir, root / "run", root / "vault", mode="product")
    analysed = analyse(root / "run", pack)
    bundle = write_reports(root / "run", pack)
    return {"root": root, "pack": pack, "study": study, "prepared": prepared, "analysed": analysed,
            "bundle": bundle}


def test_second_pack_end_to_end(second_run: dict[str, Any]) -> None:
    root: Path = second_run["root"]
    assert second_run["prepared"].summary["units"] == 600
    summary = second_run["analysed"].summary
    assert summary["k"] in (3, 4, 5) and sum(summary["findings"].values()) >= 10
    exports = root / "run" / "exports"
    for name in ("report_en.html", "report_fr.html", "report_en.docx", "report_fr.docx", "findings.json"):
        assert (exports / name).is_file(), name
    assert scan_exports(exports) == []          # minimum cell on every export
    doc = json.loads((exports / "findings.json").read_text(encoding="utf-8"))
    kinds = {finding["kind"] for finding in doc["findings"]}
    assert {"segment_structure", "segment_profile", "exposure_asymmetry", "anomaly_profile",
            "cohort_dynamic", "survival_signal", "selection_contrast", "topic"} <= kinds
    # The text is in one language and fully modelled: no finding claims a mix of languages.
    assert "language_mix" not in kinds
    structure = next(f for f in doc["findings"] if f["kind"] == "segment_structure"
                     and f["status"] == "candidate")
    assert structure["filters"]["robustness"]["status"] == "pass"
    # Nothing of the first case leaks into the outputs of the second.
    html = (exports / "report_en.html").read_text(encoding="utf-8")
    for word in ("start-up", "startup", "label scheme", "wilaya", "Alger"):
        assert word not in html, word
    assert "trainee" in html or "Vocational training" in html


def test_second_pack_recovers_the_planted_profiles(second_run: dict[str, Any]) -> None:
    """The planted profiles are not known to the engine; the segments still follow them."""
    from sklearn.metrics import adjusted_rand_score

    from polisight.prep.privacy import Vault

    root, pack = second_run["root"], second_run["pack"]
    table = Vault(root / "vault", root / "run").read_table("correspondence")
    id_column = next(c for c in table.columns if c not in pack.privacy.correspondence)
    segments = pd.read_csv(root / "run" / "store" / "segments.csv", usecols=[0, 1])
    segments.columns = [id_column, "segment"]
    truth = second_run["study"].truth.rename(columns={"number": "trainee_id"})
    merged = table.merge(segments, on=id_column).merge(truth, on="trainee_id").drop_duplicates("trainee_id")
    assert len(merged) > 550
    assert adjusted_rand_score(merged["profile"], merged["segment"]) > 0.4


def test_synthetic_generators_cover_every_shipped_pack() -> None:
    shipped = {path.parent.name for path in (REPO / "packs").glob("*/pack.yaml")}
    assert shipped == set(generators()) and len(shipped) >= 2
    assert load_pack(SECOND).unit["id"] != load_pack(REPO / "packs" / "dz_startup_label").unit["id"]


def _declared_names(pack_dir: Path) -> set[str]:
    data = yaml.safe_load((pack_dir / "pack.yaml").read_text(encoding="utf-8"))
    # The unit registry is a dataset whose name the engine fixes; every other name is the pack's.
    datasets = {name for name, spec in data.get("datasets", {}).items() if not spec.get("registry")}
    names = {data["id"], *data["sources"], *data.get("spaces", {}), *datasets}
    if "unit" in data:
        names.add(data["unit"]["id"])
    for source in data["sources"].values():
        names.update(source.get("columns", {}))
        for step in source.get("transforms", []):
            names.update(step[key] for key in ("to", "flag", "column") if isinstance(step.get(key), str))
    names.update(step["to"] for step in data.get("features", []))
    for link in data.get("linkage", []):
        names.add(link["id"])
        if link.get("indicator"):
            names.add(link["indicator"]["name"])
    for profile in data.get("name_profiles", {}):
        names.add(profile)
    return names


def test_engine_has_no_case_specific_strings() -> None:
    """No variable, source, link or unit name of a shipped pack appears in the engine."""
    names = set().union(*(_declared_names(path.parent) for path in (REPO / "packs").glob("*/pack.yaml")))
    names -= ORDINARY
    assert len(names) > 90
    found: dict[str, list[str]] = {}
    for path in (REPO / "src" / "polisight").rglob("*.py"):
        if "synth" in path.parts:        # generators imitate the files of a case: they may name it
            continue
        text = path.read_text(encoding="utf-8")
        for name in names:
            if re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", text):
                found.setdefault(name, []).append(path.name)
    assert not found, found
    # The interface is under the same rule.
    for path in (REPO / "web" / "src").rglob("*.ts*"):
        text = path.read_text(encoding="utf-8")
        hits = [n for n in names if "_" in n and n in text]
        assert not hits, (path.name, hits)


def test_segment_too_small_for_the_detectors_is_reported_not_guessed() -> None:
    rng = np.random.default_rng(0)
    x = pd.DataFrame(rng.normal(size=(212, 4)))
    segments = pd.Series(["S1"] * 200 + ["S2"] * 12)
    flags, by_segment = anomalies.detect_by_segment(x, segments, AnomalySpec(), seed=1)
    small = by_segment.set_index("segment").loc["S2"]
    assert np.isnan(small["eps"]) and small["concordant"] == 0 and small["n"] == 12
    assert flags.loc[segments == "S2", "concordant"].sum() == 0
    assert by_segment.set_index("segment").loc["S1", "iforest"] > 0
