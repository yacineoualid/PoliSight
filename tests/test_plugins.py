"""The example plug-in: found, listed, advised and run without a change to the engine (section 4.2)."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import yaml

from polisight.advisor.plugins import plugin_designs
from polisight.analysis.pipeline import analyse
from polisight.core.pack import load_pack
from polisight.methods.context import MethodError
from polisight.methods.registry import Registry, RegistryError, builtin_methods, load_registry
from polisight.methods.runner import run_methods
from polisight.prep.pipeline import prepare
from polisight.synth import generate
from tests.test_impact import _pack_variant

pytestmark = pytest.mark.registry
REPO = Path(__file__).resolve().parents[1]
EXAMPLE, LETTERS = REPO / "examples" / "plugin_method", REPO / "packs" / "reminder_letter_trial"
SOURCE = EXAMPLE / "src" / "polisight_permutation"


def module() -> Any:
    spec = importlib.util.spec_from_file_location("polisight_permutation", SOURCE / "__init__.py")
    assert spec is not None and spec.loader is not None
    loaded = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = loaded
    spec.loader.exec_module(loaded)
    return loaded


def install(folder: Path) -> dict[str, str]:
    """What `pip install` leaves behind, without a network or a build tool. Returns the environment."""
    project = tomllib.loads((EXAMPLE / "pyproject.toml").read_text("utf-8"))["project"]
    (folder / "polisight_permutation").mkdir(parents=True)
    (folder / "polisight_permutation" / "__init__.py").write_text(
        (SOURCE / "__init__.py").read_text("utf-8"), encoding="utf-8")
    info = folder / f"polisight_permutation-{project['version']}.dist-info"
    info.mkdir()
    (info / "METADATA").write_text(
        f"Metadata-Version: 2.1\nName: {project['name']}\nVersion: {project['version']}\n", encoding="utf-8")
    points = project["entry-points"]["polisight.methods"]
    (info / "entry_points.txt").write_text(
        "[polisight.methods]\n" + "".join(f"{k} = {v}\n" for k, v in points.items()), encoding="utf-8")
    return {**os.environ, "PYTHONPATH": os.pathsep.join([str(folder), str(REPO / "src")])}


@pytest.fixture(scope="module")
def letters(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    root, pack = tmp_path_factory.mktemp("letters"), load_pack(LETTERS)
    study = generate(pack.id, root / "data", n_units=1500, seed=42)
    prepare(pack, study.out_dir, root / "run", root / "vault")
    analyse(root / "run", pack)
    return {"root": root, "run": root / "run"}


def test_an_installed_plug_in_is_listed_advised_and_run(letters: dict[str, Any], tmp_path: Path) -> None:
    environment = install(tmp_path / "site")

    def polisight(*words: str) -> str:
        done = subprocess.run([sys.executable, "-m", "polisight.cli", *words], env=environment, cwd=tmp_path,
                              capture_output=True, text=True)
        assert done.returncode == 0, done.stderr[-2000:]
        return done.stdout

    pack, run = str(LETTERS), str(letters["run"])
    listed = polisight("methods", "list", "--pack", pack)
    assert "permutation.trial  1.0.0  impact  provider polisight-permutation  plan required" in listed
    advised = polisight("advise", "--pack", pack, "--run", run)
    assert "C  permutation.trial on `study`  row P3" in advised and "comes from a plug-in" in advised
    entry = {"question": "EQ1", "dataset": "study", "primary_outcome": "IND1"}
    (tmp_path / "plan.yaml").write_text(yaml.safe_dump({"entries": [
        {**entry, "method": "permutation.trial", "parameters": {"draws": 1000}},
        {**entry, "method": "impact.experiment"}]}), encoding="utf-8")
    polisight("plan", "lock", "--pack", pack, "--plan", "plan.yaml", "--out", "lock.json", "--by", "analyst")
    polisight("run", "--pack", pack, "--run", run, "--plan-lock", "lock.json", "--method",
              "permutation.trial", "impact.experiment")
    polisight("report", "--pack", pack, "--run", run, "--format", "html")

    methods = json.loads((letters["run"] / "results" / "methods.json").read_text("utf-8"))
    record = {r["id"]: r for r in methods}
    assert record["permutation.trial"]["provider"] == "polisight-permutation"
    findings = json.loads((letters["run"] / "exports" / "findings.json").read_text("utf-8"))["findings"]
    mine, theirs = (next(f for f in findings if (f.get("method") or {}).get("id") == name
                         and f["plan"]["role"] == "primary") for name in ("permutation.trial",
                                                                          "impact.experiment"))
    assert mine["status"] == "candidate" and mine["plan"]["status"] == "prespecified"
    value = {name: next(s["value"] for s in f["statistics"] if s["id"] == f["impact"]["estimate"])
             for name, f in (("mine", mine), ("theirs", theirs))}
    # The shipped design counts a 0/1 outcome in points, and adjusts for strata.
    assert 100 * value["mine"] == pytest.approx(value["theirs"], abs=1.5)
    report = (letters["run"] / "exports" / "report_fr.html").read_text("utf-8")
    assert "Test de randomisation" in report and "un test de randomisation" in report


def test_a_plug_in_is_held_to_what_it_declares(letters: dict[str, Any], tmp_path: Path) -> None:
    registry = Registry()
    for method in builtin_methods():
        registry.register(method)
    registry.register(module().Permutation(), provider="polisight-permutation")
    assert [(d["design"], d["row"]) for d in plugin_designs(load_pack(LETTERS), registry)] == [
        ("permutation.trial", "P3")]

    class Broken:
        name = "broken"

        def load(self) -> None:
            raise ImportError("no module named `missing`")

    with pytest.raises(RegistryError, match="plug-in `broken` cannot be loaded"):
        load_registry(entry_points=[Broken()])
    air = plugin_designs(load_pack(REPO / "packs" / "clean_air_regulation"), registry)
    assert [(d["verdict"], d["row"]) for d in air] == [("N", "P1")]

    def chosen(raw: dict[str, Any]) -> None:
        raw["policy"]["assignment"] = {"mechanism": "application_and_selection"}

    pack = _pack_variant(tmp_path, LETTERS, chosen)
    refused = plugin_designs(pack, registry)
    assert [(d["verdict"], d["row"]) for d in refused] == [("N", "P2")] and "randomised" in refused[0][
        "reason"]["fr"]
    study = generate("reminder_letter_trial", tmp_path / "data", n_units=300, seed=1)
    prepare(pack, study.out_dir, tmp_path / "run", tmp_path / "vault")
    with pytest.raises(MethodError, match="row P2"):
        run_methods(tmp_path / "run", pack, ["permutation.trial"], registry=registry)
    assert plugin_designs(pack, load_registry(entry_points=[])) == []      # nothing to say without a plug-in


@pytest.mark.recovery
@pytest.mark.coverage
def test_the_example_recovers_a_planted_effect_and_its_interval_holds() -> None:
    """What docs/PLUGINS.md asks of an author, done for the example: 200 simulated trials."""
    interval = module().randomisation_interval
    rng = np.random.default_rng(7)
    held = detected = 0
    values = []
    for i in range(200):
        strata = rng.integers(0, 3, size=160).astype(str)
        t = np.zeros(160)
        for name in np.unique(strata):
            places = np.flatnonzero(strata == name)
            t[rng.permutation(places)[: len(places) // 2]] = 1
        noise = strata.astype(float) + rng.standard_t(4, size=160)
        value, low, high, _ = interval(noise + 0.8 * t, t, strata, 500, 0.05, i)
        values.append(value)
        held += low <= 0.8 <= high
        _, _, _, p = interval(noise, t, strata, 500, 0.05, i)
        detected += p < 0.05
    assert np.mean(values) == pytest.approx(0.8, abs=0.06)
    assert 0.90 <= held / 200 <= 0.99 and 0.01 <= detected / 200 <= 0.10


def test_the_guide_names_what_exists() -> None:
    guide = (REPO / "docs" / "PLUGINS.md").read_text("utf-8")
    fields = {"id", "version", "family", "title", "answers", "requires", "finding_kinds", "needs_locked_plan",
              "assignment", "estimand", "assumptions", "diagnostics", "parameters"}
    declared = set(type(module().Permutation.spec).__dataclass_fields__)
    assert fields <= declared and all(f"`{name}`" in guide for name in fields)
    assert "PoliSight does not sandbox it" in guide
