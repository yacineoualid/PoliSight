"""Replication mode against the original thesis script, on synthetic data (SPEC section 7)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from polisight.core.pack import Pack
from polisight.synth.dz_startup_label import SyntheticStudy
from tests.conftest import Run
from tests.oracle import run_original_pipeline

pytestmark = pytest.mark.oracle


@pytest.fixture(scope="module")
def original(synthetic: SyntheticStudy, tmp_path_factory: pytest.TempPathFactory) -> Path:
    return run_original_pipeline(synthetic.out_dir, tmp_path_factory.mktemp("original"))


@pytest.mark.parametrize(("theirs", "ours"), [("espace1", "full"), ("espace2", "documented")])
def test_matrices_identical(original: Path, replication_run: Run, theirs: str, ours: str) -> None:
    expected = pd.read_csv(original / f"matrice_analyse_{theirs}.csv", index_col=0)
    obtained = pd.read_csv(replication_run.out / "store" / f"space_{ours}.csv", index_col=0)
    expected.index.name = obtained.index.name
    pd.testing.assert_frame_equal(obtained, expected, check_exact=True)


def test_study_table_identical(original: Path, replication_run: Run) -> None:
    expected = pd.read_csv(original / "base_etude_enrichie_pseudonymisee.csv")
    obtained = pd.read_csv(replication_run.out / "store" / "study_table.csv").rename(
        columns={"study_id": "id_etude"})
    pd.testing.assert_frame_equal(obtained, expected, check_exact=True, check_dtype=False)


def test_corpus_identical(original: Path, replication_run: Run) -> None:
    expected = pd.read_csv(original / "corpus_descriptions.csv")
    obtained = pd.read_csv(replication_run.out / "store" / "corpus.csv").rename(
        columns={"study_id": "id_etude"})
    pd.testing.assert_frame_equal(obtained, expected, check_exact=True)


def test_audit_identical(original: Path, replication_run: Run, pack: Pack) -> None:
    expected = pd.read_csv(original / "audit_qualite.csv")
    assert pack.replication is not None
    mapped = {(m.base, m.point): m.checkpoint for m in pack.replication.audit_map}
    assert len(expected) == len(mapped) == 24
    checkpoints = replication_run.result.journal.checkpoints
    for row in expected.itertuples():
        assert checkpoints[mapped[(row.base, row.point_de_controle)]] == row.valeur, (
            row.point_de_controle)


def test_dictionary_coverage_identical(original: Path, replication_run: Run) -> None:
    expected = pd.read_csv(original / "dictionnaire_variables.csv").set_index("variable")
    obtained = replication_run.result.dictionary.set_index("variable")
    assert list(expected.index) == list(obtained.index)
    assert list(expected["bloc"]) == list(obtained["block"])
    theirs = expected["couverture"].str.replace(" %", "").astype(int)
    assert theirs.tolist() == obtained["coverage_pct"].astype(int).tolist()
