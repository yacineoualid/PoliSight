"""End-to-end preparation on synthetic data (SPEC rows PR-1, PR-2, DP-1, DP-2, DP-9 to DP-17)."""

from __future__ import annotations

import json
import os
import stat
import zipfile

import numpy as np
import pandas as pd
import pytest
from cryptography.fernet import InvalidToken

from polisight.core.pack import Pack, RepresentationSpec
from polisight.prep import encode as encode_module
from polisight.prep.encode import ENCODERS, Encoded, encode, register_encoder, robust_scale
from polisight.prep.pipeline import PipelineError, prepare
from polisight.prep.privacy import Vault, VaultError
from polisight.prep.text import strip_contact_details
from polisight.synth.dz_startup_label import SyntheticStudy
from tests.conftest import Run


def test_journal_covers_every_step(pack: Pack, product_run: Run) -> None:
    journal = product_run.result.journal
    steps = {e.step for e in journal.entries}
    assert {"ingest", "clean", "map", "check", "link", "feature", "privacy", "encode", "space",
            "text", "audit"} <= steps
    for source, spec in pack.sources.items():
        logged = [e.operation for e in journal.entries if e.source == source]
        for step in spec.transforms:
            assert step["op"] in logged, f"{source}: {step['op']} not journaled"
    assert [e.seq for e in journal.entries] == list(range(1, len(journal.entries) + 1))


def test_journal_holds_no_row_value(product_run: Run, synthetic: SyntheticStudy) -> None:
    text = (product_run.out / "journal.jsonl").read_text(encoding="utf-8")
    assert "exemple-synthetique" not in text and "Nom0" not in text


def test_run_registry_complete(product_run: Run) -> None:
    registry = json.loads((product_run.out / "registry.json").read_text())
    for key in ("run_id", "data_hash", "code_version", "seed", "mode", "libraries", "python",
                "platform", "pack", "created_at"):
        assert registry[key] not in (None, "", {}), key
    assert registry["pack"]["hash"] and registry["libraries"]["pandas"]


def test_audit_checkpoints(pack: Pack, product_run: Run) -> None:
    checkpoints = product_run.result.journal.checkpoints
    assert pack.replication is not None
    for item in pack.replication.audit_map:
        assert item.checkpoint in checkpoints, item.checkpoint
    assert (product_run.out / "audit.csv").read_text().startswith("checkpoint,value\n")


def test_ghost_columns_purged(product_run: Run) -> None:
    checkpoints = product_run.result.journal.checkpoints
    assert checkpoints["b1.ghost_columns"] == 120
    assert checkpoints["b1.raw_columns"] - checkpoints["b1.ghost_columns"] == 49
    assert checkpoints["b1.rows"] == 700  # rows left empty by the purge are dropped
    entry = next(e for e in product_run.result.journal.entries
                 if e.operation == "drop_unnamed_columns")
    assert entry.counts["non_empty_cells_in_ghost_columns"] > 0


def test_positional_headers(product_run: Run) -> None:
    entry = next(e for e in product_run.result.journal.entries
                 if e.source == "b4" and e.operation == "whitelist")
    assert entry.counts["header_mode_positional"] == 1
    assert entry.counts["columns_kept"] == 6
    documented = product_run.result.study_table["ca_n"].notna().sum()
    assert documented == product_run.result.spaces["documented"].shape[0] > 0


def test_attrition_report(pack: Pack, product_run: Run) -> None:
    report = pd.read_csv(product_run.out / "results" / "attrition.csv")
    with_indicator = {link.id for link in pack.linkage if link.indicator}
    assert set(report["link"]) == with_indicator
    assert set(report["group"]) == {"matched", "unmatched"}
    shown = report.dropna(subset=["n"])
    assert (shown["n"] >= pack.privacy.min_cell).all()


def test_dictionary_complete(pack: Pack, product_run: Run) -> None:
    dictionary = product_run.result.dictionary
    documented = set(dictionary["variable"])
    for block in pack.blocks.values():
        assert set(block) <= documented
    assert dictionary["coverage_pct"].notna().all()
    assert dictionary[["source", "transformation"]].notna().all().all()


def test_no_direct_identifier_in_store(pack: Pack, product_run: Run,
                                       synthetic: SyntheticStudy) -> None:
    names = pd.read_excel(synthetic.files["b1"], sheet_name="liste des startups",
                          usecols=[2]).iloc[:, 0].dropna().astype(str)
    study_columns = set(product_run.result.study_table.columns)
    direct = {name for spec in pack.sources.values() for name, c in spec.columns.items()
              if c.identifier == "direct"}
    assert not direct & study_columns
    assert "cle" not in study_columns and "num_label_key" not in study_columns
    files = [p for p in product_run.out.rglob("*") if p.is_file()]
    assert files
    for path in files:
        if path.suffix == ".docx":  # a Word report: read the text of its parts
            with zipfile.ZipFile(path) as archive:
                content = "".join(archive.read(name).decode("utf-8", errors="ignore")
                                  for name in archive.namelist() if name.endswith(".xml"))
        else:
            content = path.read_text(encoding="utf-8")
        assert "@exemple-synthetique" not in content, path.name
        assert "Prenom0" not in content and "rue Synthétique" not in content, path.name
        for name in names.head(60):
            assert name not in content, f"a firm name is in {path.name}"


def test_correspondence_table_encrypted_and_separate(pack: Pack, product_run: Run,
                                                     tmp_path: object) -> None:
    assert product_run.vault.resolve() not in product_run.out.resolve().parents
    token = (product_run.vault / "correspondence.csv.enc").read_bytes()
    first_id = product_run.result.study_table["study_id"].iloc[0]
    assert first_id.encode() not in token and b"denomination" not in token
    table = Vault(product_run.vault, product_run.out).read_table("correspondence")
    assert list(table.columns) == ["study_id", *pack.privacy.correspondence]
    assert len(table) == len(product_run.result.study_table)
    if os.name == "posix":
        mode = stat.S_IMODE((product_run.vault / "vault.key").stat().st_mode)
        assert mode & 0o077 == 0
    with pytest.raises(VaultError):
        Vault(product_run.out / "vault", product_run.out)
    other = Vault(product_run.out.parent / "other-vault", product_run.out)
    with pytest.raises(InvalidToken):
        other._fernet.decrypt(token)


def test_study_identifiers_differ_between_modes(product_run: Run, replication_run: Run) -> None:
    a = product_run.result.study_table["study_id"]
    b = replication_run.result.study_table["study_id"]
    assert a.is_unique and b.is_unique
    assert not a.equals(b)  # product identifiers depend on the vault secret, not on a public seed


def test_robust_scaling_matches_reference() -> None:
    values = pd.Series([1.0, 2.0, 3.0, 4.0, 100.0, np.nan])
    scaled, params = robust_scale(values)
    assert params == {"median": 3.0, "iqr": 2.0}
    assert scaled.tolist()[:5] == [-1.0, -0.5, 0.0, 0.5, 48.5]
    constant, params = robust_scale(pd.Series([5.0, 5.0, 5.0]))
    assert params["iqr"] == 1.0 and constant.tolist() == [0.0, 0.0, 0.0]


def test_encoder_plugin_interface(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(encode_module, "ENCODERS", dict(ENCODERS))

    @register_encoder("identity_test")
    def identity(table: pd.DataFrame, spec: RepresentationSpec) -> Encoded:
        return Encoded(table[spec.binary].astype(float), 0)

    table = pd.DataFrame({"b": [1, 0]})
    out = encode(table, RepresentationSpec(encoder="identity_test", binary=["b"]))
    assert out.matrix["b"].tolist() == [1.0, 0.0]
    with pytest.raises(ValueError, match="unknown encoder"):
        encode(table, RepresentationSpec(encoder="does_not_exist"))


def test_neutral_value_strategy(product_run: Run) -> None:
    for matrix in product_run.result.spaces.values():
        assert not matrix.isna().any().any()
        assert np.isfinite(matrix.to_numpy()).all()
    study = product_run.result.study_table.set_index("study_id")
    full = product_run.result.spaces["full"]
    missing = study.index[study["asf_engagement"].isna()]
    assert (full.loc[missing, "asf_engagement_r"] == 0.0).all()
    assert (full.loc[missing, "benef_asf"] == 0.0).all()  # availability carried by the indicator
    assert product_run.result.summary["neutralised_cells"] > 0


def test_two_spaces(pack: Pack, product_run: Run, replication_run: Run) -> None:
    full, documented = (product_run.result.spaces[n] for n in ("full", "documented"))
    assert full.shape == (700, 32)  # blocks A, B, D and the renewal signal
    assert "ca_documente" not in full.columns
    assert documented.shape[1] == 35
    assert {"croissance_ca_r", "va_par_employe_r", "ca_documente"} <= set(documented.columns)
    assert set(documented.index) <= set(full.index)
    # Replication mode keeps the block C indicator in the full space (quirk P1).
    assert replication_run.result.spaces["full"].shape == (700, 33)


def test_contact_details_stripped(product_run: Run, replication_run: Run) -> None:
    text, removed = strip_contact_details(
        "Voir https://www.example.dz/a ou ecrire a nom@example.dz, tel 0550 12 34 56. Fin 2024.",
        ["url", "email", "phone"])
    assert removed == 3
    assert "example" not in text and "0550" not in text and "2024" in text
    product = " ".join(product_run.result.corpus["description"])  # type: ignore[index]
    legacy = " ".join(replication_run.result.corpus["description"])  # type: ignore[index]
    assert "exemple-synthetique" not in product and "0550" not in product
    assert "exemple-synthetique" in legacy  # the original script does not strip (quirk T3)


def test_output_directory_is_protected(pack: Pack, synthetic: SyntheticStudy,
                                       tmp_path_factory: pytest.TempPathFactory) -> None:
    root = tmp_path_factory.mktemp("protected")
    (root / "run").mkdir()
    (root / "run" / "something.txt").write_text("x")
    with pytest.raises(PipelineError):
        prepare(pack, synthetic.out_dir, root / "run", root / "vault")
    with pytest.raises(PipelineError):
        prepare(pack, synthetic.out_dir, root / "run", root / "vault", overwrite=True)
