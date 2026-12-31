"""Files of other tools, and results taken away (docs/SPEC_PHASE4.md, section 7).

The same invented study is saved in each format: the run is the one that CSV gives. What a file declares as
missing is counted, a damaged file stops its reader and nothing else.
"""

from __future__ import annotations

import base64
import datetime as dt
import io
import json
import os
import shutil
import subprocess
import sys
import zipfile
import zlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
import yaml
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from polisight.api.app import Settings, create_app
from polisight.builder.columns import ColumnsError, describe, frequent, sheets
from polisight.builder.files import UploadError, store
from polisight.core.datasets import DatasetSpec
from polisight.core.pack import load_pack
from polisight.disclosure.gate import scan
from polisight.disclosure.scan import _rule
from polisight.prep.formats import FormatError, load
from polisight.prep.ingest import SourceError
from polisight.prep.pipeline import prepare
from polisight.qualitative.corpus import read_contributions
from polisight.reports.workbook import About, csv_of, workbook
from polisight.store.db import Run as RunRow
from polisight.store.db import Study, create_user
from polisight.synth import generate
from polisight.validation.checklist import CHECKLIST
from polisight.validation.review import record_review, reviewed_findings, sign_off
from tests.conftest import REPO
from tests.test_web import HEADERS

pytestmark = pytest.mark.formats
pyreadstat = pytest.importorskip("pyreadstat")
fastparquet = pytest.importorskip("fastparquet")
xlwt = pytest.importorskip("xlwt")
TRIAL = "reminder_letter_trial"
# Stata and SPSS do not allow spaces nor signs in the name of a column: the header becomes its label.
SHORT = {"Taxpayer number": "numero", "Name": "nom", "Tax office": "office", "Trade": "trade",
         "Years registered": "years", "Turnover declared last year": "turnover",
         "Filed late last year (1/0)": "late", "Drawn for the letter (1/0)": "drawn",
         "Letter delivered (1/0)": "delivered", "Filed on time (1/0)": "ontime",
         "Days after the deadline": "days"}


# Sixty invented rows as pyarrow 27 writes them: several pages by column, and cells left empty. The common way
# to write Parquet is not that of the library that reads it here.
WRITTEN_BY_PYARROW = (
    "eNqVVm1MG2Uc/931ej1K2crR59aDspSXluJ4n7COEK2RmRmRkM25OPuBhlZYxFFacOgHcjglWdSF1W1Rs0RjxG8YXWb8YmRj"
    "hjGiZp/0CxHExegHAzE6TBDjc3dce12LL+Tenv/z/P6//3vpeehIM+HJjwwZDBMv4egNukaxxy3shv7nFrY/IHGBPNLiYvqw"
    "bmwGPmnc8saPMahmAQYsOFjBwwYBBSiEA0XYBQNe9AQLC0OpvmHIgErNm6n3pkmcBjUfyCPVqbfGNeqBQww41gkRJXCBQMIe"
    "yChFGTwohwF2GMR5fW5MU3hNPudKdeLZZZPPXlSgElWohg81CKAW92Ef6tCAxnt9/oAhJ8LETandGer2NEmTiTpXqlOv2TTq"
    "niIGt5vQjBbsRyvacABBHISBKtAZOdJOurpUIhHQcOU/g6YH6B5KRC30fXQ0aqevQ8mROu+NDwdjSXpYJKIRH6eG9bRxAQs9"
    "6bZnzhnJZ63R1GE2g+JNKH4H1NY4az0fTeH/cc0us9ZUZ6rAQOlh/DfUmo21Vqc46IlXmJzM6wHbFUrXtaKGP1eaXe3TNPzA"
    "7Qexsv7bH38ixPKC3REyUA54CxdsLZanlAnv/inrHctbM+/jlxVIet2/xOQUvo7cm+ZzhtTCz5VmF/4Mg5+MHYglLiLtkUvL"
    "POUhA1hoGBJ6YEpeYH+d+PLJI1dXBD0YF3YIhlKTJvSG0sHIkma3we8M7meNLSioUFCp0IZQ4FPgrwkZeBqWqgXHa/wVWK73"
    "KkKTM8o/8vSjkYkqvTVezGkNXWd9mjiQMSdLmt0arzNYN3aoNbUK7UcFdUpdyEAK6PWqhkwicf3axag0ZaGMqwx5j0YkROz0"
    "Bn2qJnCrh2kPcl/Qp2QPmFYaZcHG5nYqBstZzM3vlj862R4tunXplZnIiWfXPn4n4p6MMG9Un02xxw8uPt6dOH9m6QfPt8H5"
    "+u7hsw8vfe84Hpwr6o5PWJaSX7feXBJVxxcZ8jY1I0gEeqfN+EsjvqOaIQRMK92M2eVt33u36Pyd3yVf62/v7HxMvRbq7363"
    "yaiZ6Tk23W3fCN5sPTf86tHwqvN08AY5Fz9TEl7BxuXkV82fXk7cqmBUE1zEZVQGr7eXm2HcjDqXtLfRCuoAsc64Mgg+B8Gb"
    "EVvjGmIf+c8cs8sa4mKpgdAL5B8QazYNMc0STh5shZtP9g3EnosQOwjnY93WvqHRUyMgDvrNJ2L9J4dO+dDloRBipyIuERmJ"
    "gbD00xKNvOBzdA2qW1BPR/oTsVgU0pjskcN+eCiBj4e8rZI4pDFp3S7N2fxCh3mop39DxUAeKTVa9tA0gwjoqOVlv/gMlara"
    "HXIreKdsWKnpn+SkNzn/FcG/aPO0ifkmnlxHA0QdUDU6VZ3SHCeb1dp1ozVHNZ137dLngn+1sCO33egoFAN5pDsbzera1dhp"
    "yl+2Shc4/7uuDqOCtUYSA6ZVRhl3jzLIhJeNuGvqpiz08l91d2xnXkxnXlPBZ9kjKZXSmF+QPitDwBuPJIZHYyP1ffF4fSSR"
    "GDrtfT6WSNK4elsONDQ1NMlhWgPmi450oIf+l/Q3C8h+Dw==")


def write_xls(table: pd.DataFrame, path: Path, sheet: str = "Feuille") -> None:
    book = xlwt.Workbook(encoding="utf-8")
    page, day = book.add_sheet(sheet), xlwt.easyxf(num_format_str="YYYY-MM-DD")
    for j, header in enumerate(table.columns):
        page.write(0, j, header)
        for i, value in enumerate(table[header], start=1):
            if not pd.isna(value):
                value = value.item() if hasattr(value, "item") else value
                page.write(i, j, value, *([day] if isinstance(value, dt.date) else []))
    book.save(str(path))


def save(table: pd.DataFrame, path: Path) -> None:
    """The same table in the format that the name announces. The trade is a code with a label, and an unknown
    turnover is 9999999, declared as missing, wherever the format allows it."""
    kind, trades = path.suffix, sorted(table["trade"].dropna().unique())
    if kind == ".csv":
        table.to_csv(path, index=False)
    elif kind == ".xls":
        write_xls(table, path)
    elif kind == ".parquet":
        fastparquet.write(str(path), table)
    else:
        coded = table.assign(trade=table["trade"].map({t: float(i) for i, t in enumerate(trades, start=1)}))
        words = {v: k for k, v in SHORT.items()}
        said: dict[str, Any] = {"column_labels": [words[c] for c in table.columns],
                                "variable_value_labels": {"trade": dict(enumerate(trades, start=1))}}
        if kind == ".sav":
            coded["turnover"] = coded["turnover"].fillna(9_999_999)
            pyreadstat.write_sav(coded, str(path), missing_ranges={"turnover": [9_999_999]}, **said)
        else:
            coded["turnover"] = coded["turnover"].astype(object).where(coded["turnover"].notna(), "a")
            pyreadstat.write_dta(coded, str(path), missing_user_values={"turnover": ["a"]}, **said)


@pytest.fixture(scope="module")
def register(tmp_path_factory: pytest.TempPathFactory) -> pd.DataFrame:
    folder = generate(TRIAL, tmp_path_factory.mktemp("trial"), n_units=300, seed=5).out_dir
    table = pd.read_csv(next(folder.glob("*.csv"))).rename(columns=SHORT)
    table["turnover"] = table["turnover"].astype(float).mask(table.index % 40 == 7)     # eight unknown
    return table


def _prepared(table: pd.DataFrame, kind: str, root: Path, vault: Path | None = None) -> Path:
    """A run on the table saved in this format. With the vault of another run, units keep their names."""
    raw = (REPO / "packs" / TRIAL / "pack.yaml").read_text("utf-8")
    pack = yaml.safe_load(raw)
    source = next(iter(pack["sources"].values()))
    source["file"] = {"patterns": ["register.*"]}
    for column in source["columns"].values():
        column["source"] = SHORT[column["source"]]
    for folder in ("pack", "data"):
        (root / folder).mkdir(parents=True)
    (root / "pack" / "pack.yaml").write_text(yaml.safe_dump(pack, allow_unicode=True), encoding="utf-8")
    save(table, root / "data" / f"register{kind}")
    if vault is not None:
        shutil.copytree(vault, root / "vault")
    prepare(load_pack(root / "pack"), root / "data", root / "run", root / "vault")
    return root / "run"


@pytest.fixture(scope="module")
def reference(register: pd.DataFrame, tmp_path_factory: pytest.TempPathFactory) -> Path:
    return _prepared(register, ".csv", tmp_path_factory.mktemp("csv"))


@pytest.mark.parametrize("kind", [".dta", ".sav", ".xls", ".parquet"])
def test_each_format_gives_the_run_of_csv(register: pd.DataFrame, reference: Path, kind: str,
                                          tmp_path: Path) -> None:
    run = _prepared(register, kind, tmp_path, reference.parent / "vault")
    files = sorted(p.relative_to(reference) for folder in ("store", "results")
                   for p in (reference / folder).rglob("*.csv"))
    assert len(files) >= 3
    for name in files:
        assert (run / name).read_bytes() == (reference / name).read_bytes(), name
    journal = [json.loads(line) for line in (run / "journal.jsonl").read_text("utf-8").splitlines()]
    declared = [e["counts"] for e in journal if e["operation"] == "declared_missing"]
    assert declared == ([{"declared_turnover_raw": 8}] if kind in (".dta", ".sav") else
                        [] if kind == ".xls" else [{}])
    labels = [e["counts"] for e in journal if e["operation"] == "value_labels"]
    assert not labels or labels[0]["columns_replaced"] == (1 if kind in (".dta", ".sav") else 0)
    audit = pd.read_csv(run / "audit.csv")
    counted = audit[audit.iloc[:, 0].str.endswith("declared_missing")]
    assert len(counted) == (1 if kind in (".dta", ".sav") else 0)


# ---------------------------------------------------------------------------------- what each format carries


def test_labels_missing_values_and_dates_of_spss(tmp_path: Path) -> None:
    table = pd.DataFrame({
        "code": ["0012", "0450", "NA", ""], "sexe": [1.0, 2.0, 9.0, 1.0], "autre": [1.0, 2.0, 3.0, 7.0],
        "revenu": [1200.5, 99999.0, -1.0, 800.0], "age": [31.0, None, 98.0, 47.0],
        "jour": [dt.date(2021, 3, 1), None, dt.date(2020, 12, 31), dt.date(2022, 1, 5)],
        "nom": ["Amina", "محمد", "Zoé", "Ana"], "groupe": ["m", "f", "x", "m"]})
    pyreadstat.write_sav(
        table, str(tmp_path / "t.sav"), column_labels=["Code", "Sexe", "", "Revenu mensuel", "", "", "", ""],
        variable_value_labels={"sexe": {1: "Homme", 2: "Femme", 9: "Refus"}, "age": {98: "98 et plus"},
                               "autre": {1: "Autre", 2: "Autre"}, "groupe": {"m": "Matin", "f": "Fin"}},
        missing_ranges={"sexe": [9], "revenu": [{"lo": 99990, "hi": 99999}, -1], "groupe": ["x"]})
    found = load(tmp_path / "t.sav")
    said = {name: found.table[name].astype(object).where(found.table[name].notna(), None).tolist()
            for name in found.table}
    assert said["code"] == ["0012", "0450", "NA", None]                 # a text stays what it is
    assert said["sexe"] == ["Homme", "Femme", None, "Homme"]
    assert said["autre"] == ["Autre (1)", "Autre (2)", "3", "7"]        # one label for two codes, kept apart
    assert said["revenu"] == [1200.5, None, None, 800.0]
    assert said["age"] == [31.0, None, 98.0, 47.0] and found.codes_left == {"age": 1}
    assert said["jour"] == ["2021-03-01", None, "2020-12-31", "2022-01-05"]
    assert said["nom"] == ["Amina", "محمد", "Zoé", "Ana"]
    assert said["groupe"] == ["Matin", "Fin", None, "Matin"]
    assert found.missing == {"sexe": 1, "revenu": 2, "groupe": 1}
    assert found.labels == {"code": "Code", "sexe": "Sexe", "revenu": "Revenu mensuel"}


def test_periods_of_stata_are_written_as_periods(tmp_path: Path) -> None:
    table = pd.DataFrame({"mois": [734, 0, 743], "trim": [245, 0, -1], "an": [2021, 1960, 1999],
                          "moment": pd.to_datetime(["2021-03-01 10:02:03", "2021-03-02 00:00:00", None])})
    pyreadstat.write_dta(table, str(tmp_path / "t.dta"), variable_format={"mois": "%tm", "trim": "%tq"})
    found = load(tmp_path / "t.dta").table
    assert found["mois"].tolist() == ["2021-03", "1960-01", "2021-12"]
    assert found["trim"].tolist() == ["2021-Q2", "1960-Q1", "1959-Q4"]
    assert found["an"].tolist() == [2021, 1960, 1999]
    assert found["moment"].tolist()[:2] == ["2021-03-01 10:02:03", "2021-03-02 00:00:00"]


def test_a_parquet_column_is_never_given_with_wrong_values(tmp_path: Path, monkeypatch: Any) -> None:
    from polisight.prep import formats

    table = pd.DataFrame({"n": [1.0, None, 3.0], "x": [0.5, 1.5, None], "s": ["a", None, "é"],
                          "d": pd.to_datetime(["2021-01-01", None, "2022-05-06"])})
    fastparquet.write(str(tmp_path / "t.parquet"), table, stats=True)
    whole = formats.Loaded(pd.DataFrame())
    assert list(formats._read_parquet(tmp_path / "t.parquet", whole).columns) == ["n", "x", "s", "d"]
    assert whole.unread == {}
    # A reader that gives other values than the writer counted: shifted, or with a hole filled.
    read = fastparquet.ParquetFile.to_pandas

    def wrong(self: Any, columns: list[str], index: bool) -> pd.DataFrame:
        found = read(self, columns=columns, index=index)
        return found.fillna({"x": 1.0, "n": 1.0}) if columns != ["d"] else found + pd.Timedelta(days=30)

    monkeypatch.setattr(fastparquet.ParquetFile, "to_pandas", wrong)
    found = formats.Loaded(pd.DataFrame())
    assert list(formats._read_parquet(tmp_path / "t.parquet", found).columns) == ["s"]
    assert set(found.unread) == {"n", "x", "d"} and "does not agree" in found.unread["x"]


def test_a_parquet_file_of_the_most_common_tool(tmp_path: Path) -> None:
    """Whole numbers with empty cells are read. Yes and no with empty cells are not, and it is said."""
    (tmp_path / "t.parquet").write_bytes(zlib.decompress(base64.b64decode(WRITTEN_BY_PYARROW)))
    found = load(tmp_path / "t.parquet")
    kept = [i for i in range(60) if i % 7 != 3]
    said = {name: [None if pd.isna(v) else v for v in found.table[name]] for name in found.table}
    assert [said["count"][i] for i in kept] == kept and said["count"][3] is None
    assert [said["rate"][i] for i in kept] == [i / 4 for i in kept]
    assert [said["region"][i] for i in kept] == [["Nord", "Sud", "Est, îles"][i % 3] for i in kept]
    assert said["day"][0] == "2021-01-01" and said["day"][58] == "2021-02-28" and said["day"][3] is None
    assert found.unread == {"agreed": "written in a way that this version cannot read"}


# ---------------------------------------------------------------------------------- a file that is damaged


@pytest.mark.parametrize("kind", [".dta", ".sav", ".parquet"])
def test_a_damaged_file_is_refused_in_words(register: pd.DataFrame, kind: str, tmp_path: Path) -> None:
    path = tmp_path / f"t{kind}"
    save(register, path)
    whole = path.read_bytes()
    for number, content in enumerate((whole[:len(whole) // 3], whole[:200] + os.urandom(3000), b"", b"abc",
                                      whole[:64] + b"\xff" * 400 + whole[464:])):
        broken = tmp_path / f"broken{number}{kind}"
        broken.write_bytes(content)
        if kind == ".parquet" and number == 4:              # its list of columns is at the end, and whole
            assert load(broken).unread
            continue
        with pytest.raises(FormatError, match="cannot be read as a"):
            load(broken)


def test_the_reader_is_stopped_and_not_polisight(register: pd.DataFrame, tmp_path: Path) -> None:
    path = tmp_path / "t.sav"
    save(register, path)
    with pytest.raises(FormatError, match="seconds to read"):
        load(path, seconds=0.05)  # type: ignore[arg-type]
    if sys.platform != "darwin":                            # a system that does not keep to such a limit
        large = pd.DataFrame({f"x{i}": range(400_000) for i in range(6)}).astype(float)
        pyreadstat.write_sav(large, str(tmp_path / "large.sav"))
        assert load(tmp_path / "large.sav", rows=5).rows == 400_000
        with pytest.raises(FormatError, match="cannot be read as a SPSS file"):
            load(tmp_path / "large.sav", memory=1 << 20)


def test_a_crash_of_the_reader_is_said(register: pd.DataFrame, tmp_path: Path, monkeypatch: Any) -> None:
    """The other process dies as a compiled reader would. This one says so, and lives."""
    from polisight.prep import formats

    save(register, tmp_path / "t.sav")
    real = subprocess.run

    def dies(command: list[str], **options: Any) -> Any:
        return real([sys.executable, "-c", "import os; os.abort()"], **options)

    monkeypatch.setattr(formats.subprocess, "run", dies)
    with pytest.raises(FormatError, match="its reader stopped"):
        load(tmp_path / "t.sav")


def test_a_message_never_holds_a_value(tmp_path: Path) -> None:
    (tmp_path / "t.sav").write_bytes(b"$FL2" + b"Mme Secret 0612345678" * 40)
    with pytest.raises(FormatError) as refused:
        load(tmp_path / "t.sav")
    assert "Secret" not in str(refused.value) and "0612" not in str(refused.value)


# ---------------------------------------------------------------------------------- in the browser


def test_a_file_is_accepted_on_its_first_bytes(register: pd.DataFrame, tmp_path: Path) -> None:
    for kind in (".dta", ".sav", ".xls", ".parquet"):
        path = tmp_path / f"t{kind}"
        save(register, path)
        kept = store(tmp_path / "in", f"Régistre{kind.upper()}", [path.read_bytes()])
        assert kept["name"] == f"Registre{kind}"
        with pytest.raises(UploadError, match="the content is not that of"):
            store(tmp_path / "in", f"faux{kind}", [b"PK\x03\x04 something else"])


def test_columns_are_described_without_a_value(register: pd.DataFrame, tmp_path: Path) -> None:
    save(register, tmp_path / "t.sav")
    found = describe(tmp_path / "t.sav")
    columns = {c["header"]: c for c in found["columns"]}
    assert columns["trade"]["label"] == "Trade" and columns["trade"]["labelled"]
    assert columns["turnover"]["declared_missing"] == 8 and columns["turnover"]["type"] == "number"
    assert columns["numero"]["identifier"] == "direct" and columns["nom"]["identifier"] == "direct"
    said = json.dumps(found)
    assert not any(str(v) in said for v in register["nom"].head(20)) and "Repairs" not in said
    shown = frequent(tmp_path / "t.sav", None, ["trade", "nom"], 5)
    assert {v["value"] for v in shown["trade"]["values"]} == set(register["trade"].unique())
    assert shown["nom"] == {"shown": False}
    with pytest.raises(ColumnsError, match="no line above"):
        describe(tmp_path / "t.sav", skip_rows=2)
    save(register, tmp_path / "t.xls")
    assert sheets(tmp_path / "t.xls") == ["Feuille"] and sheets(tmp_path / "t.sav") == []
    assert describe(tmp_path / "t.xls")["rows"] == 300


def test_open_answers_come_from_these_files_too(tmp_path: Path) -> None:
    table = pd.DataFrame({"num": ["A1", "A2"], "who": [1.0, 2.0], "said": ["Trop long", "Très bien"]})
    pyreadstat.write_sav(table, str(tmp_path / "t.sav"),
                         variable_value_labels={"who": {1: "parent", 2: "élève"}})
    spec = DatasetSpec.model_validate({
        "shape": "qualitative_corpus", "files": ["t.sav"], "columns": {"i": "num", "g": "who", "x": "said"},
        "roles": {"contribution_id": "i", "respondent_group": "g", "text": "x"}})
    kept, _ = read_contributions("open", spec, [tmp_path / "t.sav"], tmp_path)
    assert [(c.group, c.text) for c in kept] == [("parent", "Trop long"), ("élève", "Très bien")]


def test_a_column_that_cannot_be_read_is_named(register: pd.DataFrame, tmp_path: Path,
                                               monkeypatch: Any) -> None:
    from polisight.prep import ingest
    from polisight.prep.formats import Loaded

    whole = register.drop(columns=["trade"])
    monkeypatch.setattr(ingest, "load", lambda path: Loaded(whole, unread={"trade": "a list in each cell"}))
    with pytest.raises(SourceError, match="`trade_raw` cannot be read: a list in each cell"):
        _prepared(register, ".parquet", tmp_path)


def test_the_libraries_are_optional(register: pd.DataFrame, tmp_path: Path) -> None:
    """Without them, the message names the library, and CSV and .xlsx are read as before."""
    from polisight.prep import formats

    save(register, tmp_path / "t.sav")
    code = ("import sys; sys.modules['pyreadstat'] = None; from polisight.prep.formats import main; "
            f"sys.exit(main([{str(tmp_path / 't.sav')!r}, '0', '{formats.MEMORY}']))")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert "is not installed" in json.loads(done.stdout.splitlines()[0])["error"]
    shutil.rmtree(tmp_path, ignore_errors=True)


# ------------------------------------------------------------------------------------------ taken away


@pytest.fixture()
def office(studies: dict[str, dict[str, Any]], tmp_path: Path) -> Iterator[dict[str, Any]]:
    """The run of a study, served to each role. Its review is not signed off yet."""
    shutil.copytree(studies["training_jobseekers"]["run"], tmp_path / "run")
    app = create_app(Settings(home=tmp_path / "home", packs_dirs=[REPO / "packs"], data_roots=[tmp_path],
                              start_worker=False, static_dir=tmp_path / "none"))
    out: dict[str, Any] = {"db": app.state.db, "run": tmp_path / "run"}
    with app.state.db.session() as session:
        session.add(Study(id=1, title="=Training", pack_path=str(REPO / "packs" / "training_jobseekers"),
                          pack_id="training_jobseekers", data_dir=str(tmp_path), created_by="analyst"))
        session.flush()
        session.add(RunRow(id=1, study_id=1, directory=str(tmp_path / "run"), vault="", status="done",
                           created_by="analyst"))
    for role in ("analyst", "reviewer", "decision_maker", "administrator"):
        create_user(app.state.db, role, role, "synthetic-password-1")
        out[role] = TestClient(app, headers=HEADERS)
        assert out[role].post("/api/auth/login", json={
            "username": role, "password": "synthetic-password-1"}).is_success
    yield out
    app.state.db.engine.dispose()


def _sheets(content: bytes) -> dict[str, list[tuple[Any, ...]]]:
    book = load_workbook(io.BytesIO(content))
    return {sheet.title: list(sheet.iter_rows(values_only=True)) for sheet in book.worksheets}


@pytest.mark.disclosure
def test_the_workbook_holds_what_passed_the_gate_and_nothing_else(office: dict[str, Any]) -> None:
    found = _sheets(office["analyst"].get("/api/runs/1/workbook").content)
    manifest = json.loads((office["run"] / "exports" / "manifest.json").read_text("utf-8"))
    listed = {name.replace("_", " ")[:31]: name for name in manifest["tables"]}
    assert set(found) == {"About this file", "Results", *listed}
    hidden = 0
    for title, name in listed.items():
        header, *rows = found[title]
        table = pd.DataFrame(rows, columns=header)
        words = (table == "withheld").sum().sum()
        hidden += int(words)
        table = table.mask(table == "withheld")
        for column in table.columns:
            numbers = pd.to_numeric(table[column], errors="coerce")
            table[column] = numbers if numbers.notna().sum() == table[column].notna().sum() else table[column]
        assert scan(table, _rule(manifest["tables"][name]["rule"]), manifest["min_cell"]) == [], name
    assert hidden == manifest["withheld_cells"] > 0
    about = dict(row[:2] for row in found["About this file"] if row[0])
    assert about["Withheld cells"].startswith(f"{hidden}, ") and "fewer than 5 units" in about["Minimum cell"]
    assert about["Review"].startswith("Not reviewed") and about["Study"] == "=Training"
    assert {row[1] for row in found["Results"][1:]} >= {"not reviewed", "not credible: it failed its checks"}


def test_a_text_is_never_a_formula(tmp_path: Path) -> None:
    table = pd.DataFrame({"=name": ["=1+1", "+33 6", "-x", "@SUM(A1)", "fine", None],
                          "n": [1.5, -2.0, 3.0, 4.0, 5.0, 6.0], "bad": ["a\x07b"] * 6})
    about = About("=cmd|' /C calc'!A0", 1, "r", "2027-01-01", 5, None)
    content = workbook(about, {"a/b:c": table}, None, "en", dt.datetime(2027, 1, 2))
    book = load_workbook(io.BytesIO(content))
    page = book.worksheets[1]
    assert page.title == "a b c"
    for sheet in book.worksheets:
        for row in sheet.iter_rows():
            assert all(cell.data_type != "f" for cell in row)
    assert [c.value for c in page["A"]] == ["=name", "=1+1", "+33 6", "-x", "@SUM(A1)", "fine", None]
    assert page["A2"].quotePrefix and page["B3"].value == -2 and page["C2"].value == "ab"
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        assert not any(b"<f>" in archive.read(name) for name in archive.namelist() if "sheet" in name)
    said = csv_of(table).decode("utf-8-sig").splitlines()
    assert said[1].startswith("'=1+1,1.5") and said[2].startswith("'+33 6,-2.0")
    assert csv_of(table)[:3] == b"\xef\xbb\xbf"             # a spreadsheet reads its accents


def test_the_same_rights_as_on_screen_and_a_line_in_the_log(office: dict[str, Any]) -> None:
    analyst, reader = office["analyst"], office["decision_maker"]
    name = sorted(json.loads((office["run"] / "exports" / "manifest.json").read_text("utf-8"))["tables"])[0]
    for path in ("/workbook", f"/tables/{name}/file"):
        assert reader.get(f"/api/runs/1{path}").status_code == 403              # not signed off
        assert office["administrator"].get(f"/api/runs/1{path}").status_code == 403
    assert reader.post("/api/runs/1/pictures", json={"chart": "x", "kind": "png"}).status_code == 403
    file = analyst.get(f"/api/runs/1/tables/{name}/file?kind=csv")
    assert f'"training_jobseekers_run1_{name}_not_reviewed.csv"' in file.headers["content-disposition"]
    assert analyst.get("/api/runs/1/tables/secret/file").status_code == 404
    assert analyst.get(f"/api/runs/1/tables/{name}/file?kind=pdf").status_code == 422
    assert analyst.get("/api/runs/1/workbook?lang=de").status_code == 400
    for finding in reviewed_findings(office["run"])["findings"]:
        if finding["status"] == "candidate":
            record_review(office["run"], finding["id"], "accepted", "reviewer", checklist={
                item: {"answer": "yes"} for item in CHECKLIST} if finding.get("impact") else None)
    sign_off(office["run"], "reviewer")
    found = _sheets(reader.get("/api/runs/1/workbook?lang=fr").content)
    assert {row[1] for row in found["Résultats"][1:]} == {"accepté par un relecteur"}
    assert any("Relu. Signé par reviewer" in str(row[1]) for row in found["À propos de ce fichier"])
    broken = next(f["id"] for f in reviewed_findings(office["run"])["findings"]
                  if f["status"] == "not_credible")
    taken = {"chart": "Effect", "kind": "svg", "result": broken}
    assert reader.post("/api/runs/1/pictures", json=taken).status_code == 404   # they do not see it
    assert analyst.post("/api/runs/1/pictures", json=taken).is_success
    log = [e["detail"] for e in office["administrator"].get("/api/admin/audit").json()["events"]
           if e["action"] == "export"]
    assert {"picture.svg", "training_jobseekers_run1_tables_reviewed.xlsx"} <= {d["file"] for d in log}
