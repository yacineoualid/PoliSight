"""Creation of a study from the browser: files, columns, drafts, packs (sections 14.1 and 26)."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from polisight.advisor.advise import advise
from polisight.analysis.pipeline import analyse
from polisight.builder.columns import ColumnsError, describe, dialect, frequent, sheets
from polisight.builder.draft import Draft, DraftError, check, study_identifier, to_pack, write_pack
from polisight.builder.files import UploadError, delete, listed, safe_name, store
from polisight.core.pack import load_pack
from polisight.evaluation.plan import check_plan, draft_plan, lock_plan
from polisight.methods.registry import load_registry
from polisight.methods.runner import run_methods
from polisight.prep.pipeline import prepare
from polisight.synth import generate
from tests.conftest import REPO

LETTERS = REPO / "packs" / "reminder_letter_trial"


def column(header: str, name: str, kind: str = "number", **more: Any) -> dict[str, Any]:
    return {"header": header, "name": name, "type": kind, "when": "before", **more}


def trial(file: str) -> dict[str, Any]:
    """The trial of the reminder letter, as an analyst declares it on screen."""
    return {
        "id": "my_trial", "title": {"en": "My trial"}, "unit": {"en": "taxpayer"},
        "policy": {"title": {"en": "Reminder letter"}, "kind": "information",
                   "timing": {"start": "2024-03-01"},
                   "assignment": {"mechanism": "randomised", "randomisation": {
                       "level": "unit", "stratified_by": ["tax_office"], "compliance": "partial"}}},
        "tables": [{"id": "trial_register", "file": file, "shape": "register", "columns": [
            column("Taxpayer number", "taxpayer_number", "label", identifier="direct"),
            column("Name", "taxpayer_name", "label", identifier="direct"),
            column("Tax office", "tax_office", "label", role="stratum"),
            column("Trade", "trade", "label", role="equity_dimension"),
            column("Years registered", "years_registered", role="covariate"),
            column("Turnover declared last year", "declared_turnover", role="covariate"),
            column("Filed late last year (1/0)", "late_last_year", "yes_no", role="covariate"),
            column("Drawn for the letter (1/0)", "letter_drawn", "yes_no", role="treatment", when="policy"),
            column("Letter delivered (1/0)", "letter_delivered", "yes_no", role="treatment_received",
                   when="policy"),
            column("Filed on time (1/0)", "filed_on_time", "yes_no", role="outcome", when="after"),
            column("Days after the deadline", "days_after_deadline", role="outcome", when="after")]}],
        "evaluation": {
            "indicators": [{"id": "IND1", "label": {"en": "filed on time"}, "dataset": "trial_register",
                            "variable": "filed_on_time", "unit": "%", "direction": "increase"}],
            "questions": [{"id": "EQ1", "criterion": "effectiveness", "type": "effect_on_outcome",
                           "text": {"en": "Does the letter help?"}, "primary_outcome": "IND1"}]}}


@pytest.fixture(scope="module")
def letters(tmp_path_factory: pytest.TempPathFactory) -> Path:
    folder = tmp_path_factory.mktemp("letters")
    return generate("reminder_letter_trial", folder, n_units=1200, seed=42).out_dir


# ------------------------------------------------------------------ files


def test_an_uploaded_file_is_stored_safely(tmp_path: Path) -> None:
    folder = tmp_path / "uploads" / "study"
    done = store(folder, "../../Fichier été (1).CSV", [b"a,b\n", b"1,2\n"])
    assert done["name"] == "Fichier_ete_1.csv" and (folder / done["name"]).read_bytes() == b"a,b\n1,2\n"
    if os.name == "posix":                    # on Windows, the rights are those of the user's profile
        assert stat.S_IMODE((folder / done["name"]).stat().st_mode) == 0o600
        assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    for name in ("run.exe", "no_extension", ".csv", "a.csv.sh", "é"):
        with pytest.raises(UploadError):
            safe_name(name)
    for name, content, why in (("Fichier_ete_1.csv", b"x", "already there"), ("empty.csv", b"", "is empty"),
                               ("book.xlsx", b"a,b", "not that of"), ("law.pdf", b"hello", "not that of"),
                               ("bin.csv", b"a\x00b", "not that of")):
        with pytest.raises(UploadError, match=why):
            store(folder, name, [content])
    with pytest.raises(UploadError, match="larger than 1 MB"):
        store(folder, "big.csv", [b"a" * 600_000, b"a" * 600_000], limit=1_000_000)
    assert [f["name"] for f in listed(folder)] == ["Fichier_ete_1.csv"]      # nothing half-written stays
    delete(folder, "Fichier_ete_1.csv")
    assert listed(folder) == [] and listed(tmp_path / "nowhere") == []
    with pytest.raises(UploadError, match="no file"):
        delete(folder, "other.csv")


# ------------------------------------------------------------------ columns


@pytest.mark.disclosure
def test_columns_are_described_without_a_value(letters: Path) -> None:
    path = next(letters.glob("*.csv"))
    found = describe(path)
    by_name = {c["header"]: c for c in found["columns"]}
    assert found["rows"] == 1200 and found["complete"]
    assert by_name["Taxpayer number"]["identifier"] == by_name["Name"]["identifier"] == "direct"
    assert by_name["Trade"]["type"] == "label" and by_name["Trade"]["identifier"] == "none"
    assert by_name["Filed on time (1/0)"]["type"] == "yes_no"
    assert by_name["Years registered"]["type"] == "number"
    said, raw = json.dumps(found), pd.read_csv(path)
    for name in (*raw["Name"].head(50), *raw["Taxpayer number"].head(50), *raw["Trade"].unique()):
        assert str(name) not in said                               # neither a person nor a label
    shown = frequent(path, None, ["Trade", "Name", "Years registered"], 5)
    assert shown["Name"] == {"shown": False}                       # whatever the analyst declares
    assert shown["Trade"]["values"] and min(v["rows"] for v in shown["Trade"]["values"]) >= 5
    assert len(shown["Years registered"]["quartiles"]) == 3
    with pytest.raises(ColumnsError, match="no column"):
        frequent(path, None, ["Nothing"], 5)


@pytest.mark.disclosure
def test_a_rare_value_is_counted_and_not_shown(tmp_path: Path) -> None:
    path = tmp_path / "a.csv"
    pd.DataFrame({"Town": ["A"] * 30 + ["Tiny village"] * 3, "Contact": ["x@example.org"] * 33}).to_csv(
        path, index=False)
    shown = frequent(path, None, ["Town", "Contact"], 5)
    assert shown["Town"]["values"] == [{"value": "A", "rows": 30}] and shown["Town"]["others"] == 1
    assert shown["Contact"] == {"shown": False} and "Tiny" not in json.dumps(shown)


def test_types_periods_and_the_way_a_csv_is_written(tmp_path: Path) -> None:
    path = tmp_path / "export.csv"
    path.write_bytes("Année;Région;Taux;Aidé;Début;Avis;Vide\n".encode("cp1252") + b"".join(
        f"{2015 + i % 5};Région {i % 3};{i / 7:.2f}".replace(".", ",").encode("cp1252")
        + f";{'oui' if i % 2 else 'non'};{i % 27 + 1:02d}/03/2020;Je pense que ce service nous aide "
          f"beaucoup {i};\n".encode("cp1252") for i in range(40)))
    assert dialect(path) == {"separator": ";", "decimal": ",", "encoding": "cp1252"}
    found = {c["header"]: c for c in describe(path)["columns"]}
    assert [found[h]["type"] for h in ("Année", "Région", "Taux", "Aidé", "Début", "Avis", "Vide")] == [
        "number", "label", "number", "yes_no", "date", "text", "empty"]
    assert found["Année"]["period"] and not found["Taux"]["period"]
    assert (found["Année"]["name"], found["Aidé"]["name"]) == ("annee", "aide")
    plain = tmp_path / "plain.csv"
    plain.write_text("a,b\n1.5,x\n", encoding="utf-8")
    assert dialect(plain) == {"separator": ",", "decimal": ".", "encoding": "utf-8"}
    with pd.ExcelWriter(tmp_path / "book.xlsx") as book:
        pd.DataFrame({"a": [1]}).to_excel(book, sheet_name="One", index=False)
        pd.DataFrame({"b": [1, 2]}).to_excel(book, sheet_name="Two", index=False)
    assert sheets(tmp_path / "book.xlsx") == ["One", "Two"]
    titled = tmp_path / "titled.csv"
    titled.write_text("Export of the ministry\n\nTown,Date,Amount\n" + "".join(
        f"T{i % 4},2020-01-{i % 27 + 1:02d},{123456789 + i}\n" for i in range(30)), encoding="utf-8")
    found = {c["header"]: c for c in describe(titled, skip_rows=2)["columns"]}
    assert set(found) == {"Town", "Date", "Amount"}
    assert {c["identifier"] for c in found.values()} == {"none"}   # neither a date nor an amount is a phone
    assert describe(tmp_path / "book.xlsx", "Two")["rows"] == 2
    (tmp_path / "broken.xlsx").write_bytes(b"PK\x03\x04 nothing")
    with pytest.raises(ColumnsError, match="cannot be read"):
        sheets(tmp_path / "broken.xlsx")


# ------------------------------------------------------------------ from a draft to a study


def test_a_declared_trial_gives_the_same_units_and_effect_as_the_written_pack(letters: Path, tmp_path: Path
                                                                              ) -> None:
    file = next(letters.glob("*.csv")).name
    pack = write_pack(Draft.model_validate(trial(file)), tmp_path / "my_trial")
    assert pack.has_registry and pack.privacy.correspondence == ["taxpayer_number", "taxpayer_name"]
    entry = {"question": "EQ1", "method": "impact.experiment", "primary_outcome": "IND1",
             "parameters": {"covariates": ["years_registered"]}}
    effects = []
    for number, (mine, dataset) in enumerate(((pack, "trial_register"), (load_pack(LETTERS), "study"))):
        run = tmp_path / f"run{number}"
        prepare(mine, letters, run, tmp_path / f"vault{number}")
        analyse(run, mine)
        verdicts = {d["design"]: d["verdict"] for d in advise(mine, run)["designs"]}
        assert verdicts["impact.experiment"] != "N"
        plan = draft_plan(mine, [{**entry, "dataset": dataset}])
        check_plan(plan, mine, load_registry(entry_points=[]))
        run_methods(run, mine, ["impact.experiment"], lock=lock_plan(plan, "analyst"))
        found = json.loads((run / "findings.json").read_text("utf-8"))["findings"]
        effects.append(next([s["value"] for s in f["statistics"]] for f in found if f.get("impact")))
    assert effects[0] == effects[1]
    table = pd.read_csv(tmp_path / "run0" / "store" / "study_table.csv")
    assert "taxpayer_name" not in table and len(table) == 1200


def test_a_panel_with_contributions_and_a_place_panel_with_documents(tmp_path: Path) -> None:
    meals = generate("school_meals_rollout", tmp_path / "meals", n_units=30, seed=42).out_dir
    draft = Draft.model_validate({
        "id": "meals", "title": {"en": "Meals"}, "names": "names_to_remove.txt", "tables": [
            {"id": "years", "file": "school_year_records.csv", "shape": "unit_panel", "frequency": "year",
             "entity": {"en": "school"}, "columns": [
                 column("School code", "school", "label", role="unit_id", identifier="direct"),
                 column("School year (start)", "year", role="period"),
                 column("District", "district", "label", role="cluster"),
                 column("First year with meals", "first_year", role="treatment_start"),
                 column("Attendance rate (%)", "attendance", role="outcome", when="after"),
                 column("Rural (1/0)", "rural", "yes_no", role="covariate"),
                 column("Pupils enrolled", "pupils", use=False)]},
            {"id": "voices", "file": "consultation_answers.csv", "shape": "contributions", "columns": [
                column("Answer number", "number", "label", role="contribution_id"),
                column("Respondent", "who", "label", role="respondent_group"),
                column("Language", "spoken", "label", role="language"),
                column("Answer", "answer", "text", role="text")]}]})
    done = check(draft, meals)
    assert done["datasets"]["years"]["rows"] == 600 and done["datasets"]["voices"]["contributions"] == 240
    assert "S0001" not in json.dumps(done) and any(e["operation"] == "corpus" for e in done["journal"])

    air = generate("clean_air_regulation", tmp_path / "air", n_units=14, seed=42).out_dir
    places = {"id": "districts", "file": "air_quality_yearbook.csv", "shape": "place_panel",
              "frequency": "year", "entity": {"en": "district"}, "columns": [
                  column("District", "district", "label", role="place_id"),
                  column("Year", "year", role="period"),
                  column("PM10 annual mean (µg/m³)", "pm10", role="outcome", when="after")]}
    plan = {"id": "air", "title": {"en": "Air"}, "tables": [places], "documents": ["decree_2021_14.txt"]}
    with pytest.raises(DraftError, match="Say where they were published"):
        check(Draft.model_validate(plan), air)
    places["publication"] = "Yearbook"
    done = check(Draft.model_validate(plan), air)
    assert done["datasets"]["documents"]["documents"] == 1 and done["datasets"]["districts"]["places"] == 14


def test_files_are_attached_by_key_or_by_name(tmp_path: Path) -> None:
    pd.DataFrame({"Company": [f"SARL Société {i}" for i in range(40)], "No": range(100, 140),
                  "Size": [i % 9 for i in range(40)], "Sector": ["A", "B"] * 20}).to_csv(
        tmp_path / "firms.csv", index=False)
    pd.DataFrame({"Name": [f"societe {i}" for i in range(38)] + ["Sosiete 39"], "Aid": range(39)}).to_csv(
        tmp_path / "aid.csv", index=False)
    pd.DataFrame({"Firm number": range(100, 130), "Alive": ["Oui", "Non"] * 15}).to_csv(
        tmp_path / "alive.csv", index=False)
    register = {"id": "firms", "file": "firms.csv", "shape": "register", "columns": [
        column("Company", "company", "label", identifier="direct"), column("No", "number", "label"),
        column("Size", "size"), column("Sector", "sector", "label")]}
    aid = {"id": "aid", "file": "aid.csv", "shape": "linked", "columns": [
        column("Name", "holder", "label", identifier="direct"), column("Aid", "aid", when="policy")],
        "link": {"left": "company", "right": "holder", "method": "normalised_name", "ignore_words": ["SARL"]}}
    alive = {"id": "alive", "file": "alive.csv", "shape": "linked", "columns": [
        column("Firm number", "firm", "label"),
        column("Alive", "active", "yes_no", yes="Oui", no="Non", when="after", role="outcome")],
        "link": {"left": "number", "right": "firm"}}
    draft = {"id": "firms_study", "title": {"en": "Firms"}, "tables": [register, aid, alive]}
    pack = write_pack(Draft.model_validate(draft), tmp_path / "pack")
    result = prepare(pack, tmp_path, tmp_path / "run", tmp_path / "vault")
    table = result.study_table
    assert int(table["aid"].notna().sum()) == 38 and result.summary["review_queue"] == 1
    assert table["active"].sum() == 15 and int(table["active"].notna().sum()) == 30
    # What does not hold together is said in words that name the file.
    for change, why in (({"tables": [register, {**aid, "link": None}]}, "how this file is attached"),
                        ({"tables": [aid]}, "no file is that register"),
                        ({"tables": [register, {**alive, "link": {"left": "nothing", "right": "firm"}}]},
                         "the link names `nothing`"),
                        ({"tables": []}, "no data yet"),
                        ({"tables": [{**register, "columns": register["columns"][:2]}]},
                         "two characteristics")):
        with pytest.raises(DraftError, match=why):
            to_pack(Draft.model_validate({**draft, **change}))
    with pytest.raises(DraftError, match="preparation step"):
        write_pack(Draft.model_validate({**draft, "tables": [{**register, "steps": [{"op": "erase"}]}]}),
                   tmp_path / "bad")
    with pytest.raises(DraftError, match="could not be prepared"):
        check(Draft.model_validate({**draft, "tables": [
            {**register, "columns": [*register["columns"], column("Absent", "absent")]}]}), tmp_path)


def test_a_draft_refuses_what_a_pack_would_refuse() -> None:
    good = trial("a.csv")
    for change, why in (({"min_cell": 3}, "greater than or equal to 5"), ({"id": "No Spaces"}, "pattern"),
                        ({"tables": good["tables"] * 2}, "same study name"), ({"other": 1}, "Extra inputs")):
        with pytest.raises(ValueError, match=why):
            Draft.model_validate({**good, **change})
    twice = trial("a.csv")
    twice["tables"][0]["columns"][3]["name"] = "tax_office"
    with pytest.raises(ValueError, match="two columns are named"):
        Draft.model_validate(twice)
    assert study_identifier("Évaluation 2024 : l'aide") == "evaluation_2024_l_aide"
    assert study_identifier("2024") == "s_2024" and study_identifier("تقييم") == "study"


def test_costs_and_rules_are_declared_without_a_file(letters: Path, tmp_path: Path) -> None:
    raw = trial(next(letters.glob("*.csv")).name)
    raw["policy"] |= {
        "applies_to": {"level": "unit", "eligibility": {"rule": {"var": "years_registered", "op": ">=",
                                                                 "value": 2}}},
        "costs": {"currency": "EUR", "price_year": 2024, "items": [
            {"id": "c1", "label": {"en": "Letters"}, "by_year": {"2024": 900},
             "source": {"text": "Invoice"}}]}}
    raw["economics"] = {"discount_rate": {"value": 0.03, "source": {"text": "Ministry of finance"}},
                        "outcomes": [{"outcome": "IND1", "unit": {"en": "declaration on time"}}]}
    pack = write_pack(Draft.model_validate(raw), tmp_path / "pack")
    assert pack.policy.costs is not None and pack.policy.costs.items[0].by_year == {2024: 900.0}
    assert pack.economics.discount_rate is not None and pack.economics.discount_rate.value == 0.03
    assert "costs" not in pack.policy.undeclared() and "applies_to" not in pack.policy.undeclared()


@pytest.mark.parametrize(("name", "change", "why"), [
    ("years_registered", {"when": ""}, "say when each column was recorded"),
    ("years_registered", {"when": "after"}, "may be a consequence of it"),
    ("letter_drawn", {"when": "before"}, "recorded by the policy itself")])
def test_when_a_column_was_recorded_is_said_and_makes_sense(
        letters: Path, tmp_path: Path, name: str, change: dict[str, str], why: str) -> None:
    """A result taken for a characteristic would distort the description and every comparison."""
    raw = trial(next(letters.glob("*.csv")).name)
    raw["tables"][0]["columns"] = [{**c, **change} if c["name"] == name else c
                                   for c in raw["tables"][0]["columns"]]
    with pytest.raises(DraftError, match=why):
        write_pack(Draft.model_validate(raw), tmp_path / "pack")
