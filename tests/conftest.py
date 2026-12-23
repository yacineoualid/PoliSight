from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from polisight.advisor.advise import write_advice
from polisight.analysis.pipeline import AnalysisResult, analyse
from polisight.core.journal import Journal
from polisight.core.pack import Pack, load_pack
from polisight.disclosure.export import ExportBundle
from polisight.evaluation.plan import draft_plan, lock_plan, pack_entries
from polisight.methods.runner import run_methods
from polisight.prep.ops import Context
from polisight.prep.pipeline import PrepareResult, prepare
from polisight.reports import write_reports
from polisight.reports.build import build_report
from polisight.synth import generate as generate_study
from polisight.synth.dz_startup_label import SyntheticStudy, generate

REPO = Path(__file__).resolve().parents[1]
PACK_DIR = REPO / "packs" / "dz_startup_label"
STUDIES = {"training_jobseekers": 700, "reminder_letter_trial": 1200, "clean_air_regulation": 40}


@dataclass
class Run:
    result: PrepareResult
    out: Path
    vault: Path


@pytest.fixture(scope="session")
def pack() -> Pack:
    return load_pack(PACK_DIR)


@pytest.fixture(scope="session")
def synthetic(tmp_path_factory: pytest.TempPathFactory) -> SyntheticStudy:
    return generate(tmp_path_factory.mktemp("synthetic"), n_units=700, seed=7)


def _run(pack: Pack, synthetic: SyntheticStudy, root: Path, mode: str) -> Run:
    out, vault = root / "run", root / "vault"
    return Run(prepare(pack, synthetic.out_dir, out, vault, mode=mode), out, vault)  # type: ignore[arg-type]


@pytest.fixture(scope="session")
def product_run(pack: Pack, synthetic: SyntheticStudy,
                tmp_path_factory: pytest.TempPathFactory) -> Run:
    return _run(pack, synthetic, tmp_path_factory.mktemp("product"), "product")


@pytest.fixture(scope="session")
def replication_run(pack: Pack, synthetic: SyntheticStudy,
                    tmp_path_factory: pytest.TempPathFactory) -> Run:
    return _run(pack, synthetic, tmp_path_factory.mktemp("replication"), "replication")


@pytest.fixture()
def ctx(pack: Pack) -> Context:
    return Context(pack=pack, journal=Journal(), mode="product", source="t")


@pytest.fixture(scope="session")
def product_analysis(pack: Pack, product_run: Run) -> AnalysisResult:
    return analyse(product_run.out, pack)


@pytest.fixture(scope="session")
def replication_analysis(pack: Pack, replication_run: Run) -> AnalysisResult:
    return analyse(replication_run.out, pack)


@pytest.fixture(scope="session")
def product_exports(pack: Pack, product_run: Run, product_analysis: AnalysisResult) -> ExportBundle:
    return write_reports(product_run.out, pack)


@pytest.fixture(scope="session")
def small_exports(pack: Pack, tmp_path_factory: pytest.TempPathFactory) -> ExportBundle:
    """A population of 120 units: most cells are small, and no segmentation is stable."""
    root = tmp_path_factory.mktemp("small")
    study = generate(root / "data", n_units=120, seed=3)
    prepare(pack, study.out_dir, root / "run", root / "vault", mode="product")
    analyse(root / "run", pack)
    return write_reports(root / "run", pack)


@pytest.fixture(scope="session")
def studies(tmp_path_factory: pytest.TempPathFactory) -> dict[str, dict[str, Any]]:
    """Three packs from data to report: a register, a trial, and places without a register. Tests that
    decide on results work on a copy."""
    out = {}
    for name, units in STUDIES.items():
        root, pack = tmp_path_factory.mktemp(name), load_pack(REPO / "packs" / name)
        data = generate_study(name, root / "data", n_units=units, seed=42).out_dir
        run = root / "run"
        prepare(pack, data, run, root / "vault" if pack.has_registry else None)
        if pack.has_registry:
            analyse(run, pack)
        write_advice(pack, run, data)
        entries = pack_entries(pack)
        lock = lock_plan(draft_plan(pack, entries), "analyst")
        run_methods(run, pack, list(dict.fromkeys(e["method"] for e in entries)), lock=lock, data_dir=data)
        bundle = write_reports(run, pack, formats=["html", "docx"])
        out[name] = {"pack": pack, "run": run, "data": data, "bundle": bundle,
                     "report": build_report(bundle, pack, "en")}
    return out
