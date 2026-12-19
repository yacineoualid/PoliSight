from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from polisight.analysis.pipeline import AnalysisResult, analyse
from polisight.core.journal import Journal
from polisight.core.pack import Pack, load_pack
from polisight.disclosure.export import ExportBundle
from polisight.prep.ops import Context
from polisight.prep.pipeline import PrepareResult, prepare
from polisight.reports import write_reports
from polisight.synth.dz_startup_label import SyntheticStudy, generate

REPO = Path(__file__).resolve().parents[1]
PACK_DIR = REPO / "packs" / "dz_startup_label"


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
