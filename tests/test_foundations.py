"""Milestone 8: study model, method registry, findings of phase 2, analysis plan.

docs/SPEC_PHASE2.md, sections 3 to 7. Markers: `migration` (version 1 packs are
unchanged), `registry` (method declarations, plug-ins, the wrapped exploratory
analysis), `plan` (lock, refusals, deviations).
"""

from __future__ import annotations

import copy
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
import yaml
from pydantic import BaseModel

from polisight.analysis.pipeline import analyse
from polisight.cli import main
from polisight.core.datasets import DatasetSpec
from polisight.core.evaluation import EvaluationSpec, TheoryOfChange
from polisight.core.migrate import upgrade_pack
from polisight.core.pack import Pack, PackError, load_pack
from polisight.evaluation.matrix import NO_METHOD, NO_PLAN_NEEDED, UNANSWERABLE, build_matrix
from polisight.evaluation.plan import (
    PlanError,
    check_plan,
    deviations,
    diff_plans,
    draft_plan,
    lock_plan,
    plan_hash,
    read_lock,
    write_lock,
)
from polisight.findings.model import (
    PHASE1_KINDS,
    AssumptionRef,
    Diagnostic,
    Estimand,
    FilterResult,
    Filters,
    Finding,
    ImpactBlock,
    Uncertainty,
    resolve_status,
)
from polisight.llm.evidence import _statuses
from polisight.methods.context import MethodContext, MethodError
from polisight.methods.registry import (
    Registry,
    RegistryError,
    applicable,
    builtin_methods,
    check_spec,
    load_registry,
)
from polisight.methods.runner import run_methods
from polisight.methods.spec import Assumption, DiagnosticSpec, MethodResult, MethodSpec, Requirement
from polisight.prep.datasets import DatasetError
from polisight.prep.pipeline import PipelineError, prepare
from polisight.synth import generate, generators, registry_packs
from polisight.validation.filters import filters_from_diagnostics

REPO = Path(__file__).resolve().parents[1]
AIR = REPO / "packs" / "clean_air_regulation"
BUILT_IN = ["economics.cost_benefit", "economics.cost_effectiveness", "impact.did", "impact.experiment",
            "impact.its", "impact.matching", "impact.rd", "impact.staggered", "impact.synthetic_control",
            "library.documents", "qualitative.themes", "simulation.rule_change", "structure.exploratory"]


def version_1_of_the_second_pack(root: Path) -> Path:
    """The second pack as phase 1 shipped it: without the sections that version 2 added."""
    target = root / "training_v1"
    shutil.copytree(REPO / "packs" / "training_jobseekers", target)
    raw = yaml.safe_load((target / "pack.yaml").read_text(encoding="utf-8"))
    for section in ("policy", "datasets", "evaluation", "designs"):
        raw.pop(section)
    raw["schema_version"] = 1
    (target / "pack.yaml").write_text(yaml.safe_dump(raw, sort_keys=False, allow_unicode=True),
                                      encoding="utf-8")
    return target

# The regression baseline of phase 2: replication mode and the files of the oracle tests.
# A change to one of them is a decision to take in review, never a side effect.
ORACLE_FILES = {
    "tests/oracle.py": "364b2a59907c7071761df89481949d29a1fac0b6b7bbd5d6e2b7820726bc4724",
    "tests/test_oracle.py": "7c19f6f4650c3473e399c861fd680eaff1f71cd3bc059e18522ff6face5fcd90",
    "tests/test_oracle_analysis.py": "811a41fe55185ae19a094e136bd482f99acf3240c9aa3e896512501a1d8102a6",
    "src/polisight/replicate.py": "8fed583207e2decd6c33366c9078891b9e417401889923902883bf98e56adea3",
}
REPLICATION_PACKAGE = "5160864efeb9b80ee0ba929362fb29d3326f9c726b7e3a5c3fc57fd343e4fe2e"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree(root: Path, skip: tuple[str, ...] = ("registry.json",)) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): _sha(p) for p in sorted(root.rglob("*"))
            if p.is_file() and p.name not in skip}


# ----------------------------------------------------------------- test methods


class _Params(BaseModel):
    model_config = {"extra": "forbid"}
    reference_period: int = -1


def _impact_spec(**changes: Any) -> MethodSpec:
    base: dict[str, Any] = dict(
        id="impact.test_contrast", version="0.1.0", family="impact",
        title={"en": "Test contrast of places (not an estimator of the product)"},
        answers=frozenset({"effect_on_outcome"}),
        requires=(Requirement(shape="place_panel",
                              roles=frozenset({"place_id", "period", "outcome", "treatment_start"})),),
        finding_kinds=frozenset({"impact_estimate", "design_diagnostic"}),
        needs_locked_plan=True, assignment=frozenset({"place_based"}),
        estimand={"en": "difference in the change of the outcome, regulated minus other places"},
        assumptions=(Assumption("parallel_trends", {"en": "trends would have stayed parallel"},
                                "partly", ("pre_trend",)),),
        diagnostics=(DiagnosticSpec("pre_trend", {"en": "difference in earlier trends"},
                                    {"p_value_min": 0.05}, "not_credible", "statistical"),),
        parameters=_Params,
    )
    base.update(changes)
    return MethodSpec(**base)


class _Contrast:
    """A method written for these tests: change after against before, treated minus others."""

    spec = _impact_spec()

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    def run(self, ctx: MethodContext, params: BaseModel) -> MethodResult:
        table = ctx.dataset("air_by_district", ["place_id", "period", "outcome", "treatment_start"])
        place, period, start, outcome = table.columns[0], table.columns[1], table.columns[3], table.columns[2]
        after = table[period] >= 2021
        change = table[after].groupby(place)[outcome].mean() - table[~after].groupby(place)[outcome].mean()
        treated = table.groupby(place)[start].first().notna()
        estimate = float(change[treated].mean() - change[~treated].mean())
        stats = ctx.findings.stats()
        s_est = stats.add("effect", estimate, unit="µg/m³")
        low, high = stats.add("interval_low", estimate - 1.0), stats.add("interval_high", estimate + 1.0)
        stats.add("treated_places", float(treated.sum()))
        check = Diagnostic(id="pre_trend", value=0.01 if self.fail else 0.6,
                           threshold={"p_value_min": 0.05}, verdict="fail" if self.fail else "pass")
        impact = ImpactBlock(
            estimand=Estimand(name="ATT", text={"en": "effect on regulated places"},
                              population={"en": "regulated places"}, period={"from": "2021", "to": "2024"},
                              outcome="IND1", unit_of_effect="µg/m³"),
            design={"id": self.spec.id, "label": {"en": "test contrast"}},
            estimate=s_est.id,
            uncertainty=Uncertainty(interval=[low.id, high.id], inference={"method": "none (test)"}),
            assumptions=[AssumptionRef(id="parallel_trends", testable="partly", probed_by=["pre_trend"])],
            diagnostics=[check])
        filters = filters_from_diagnostics([check], {"pre_trend": "statistical"})
        ctx.findings.add("impact_estimate", "Effect: test.", "Effet : test.", stats, filters,
                         questions=["EQ2"], impact=impact, role="primary")
        (ctx.directory / "note.txt").write_text("written in the method's own directory\n", encoding="utf-8")
        return MethodResult(findings=ctx.findings.findings)


def _registry(fail: bool = False) -> Registry:
    registry = load_registry(entry_points=[])
    registry.register(_Contrast(fail), provider="tests")
    return registry


@pytest.fixture(scope="module")
def air(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    root = tmp_path_factory.mktemp("air")
    study = generate("clean_air_regulation", root / "data", n_units=40, seed=3)
    pack = load_pack(AIR)
    result = prepare(pack, study.out_dir, root / "run", None)
    return {"root": root, "pack": pack, "study": study, "run": root / "run", "result": result}


def _fresh_run(air: dict[str, Any], tmp_path: Path) -> Path:
    target = tmp_path / "run"
    shutil.copytree(air["run"], target)
    return target


def _plan_entries(**changes: Any) -> list[dict[str, Any]]:
    entry = {"question": "EQ2", "method": "impact.test_contrast", "dataset": "air_by_district",
             "primary_outcome": "IND1", "secondary_outcomes": ["IND2"]}
    entry.update(changes)
    return [entry]


def _variant(tmp_path: Path, change: Any) -> Path:
    """A copy of the clean-air pack with its document edited."""
    target = tmp_path / "pack"
    shutil.copytree(AIR, target)
    raw = yaml.safe_load((target / "pack.yaml").read_text(encoding="utf-8"))
    change(raw)
    (target / "pack.yaml").write_text(yaml.safe_dump(raw, sort_keys=False, allow_unicode=True),
                                      encoding="utf-8")
    return target


# -------------------------------------------------------------------- migration


@pytest.mark.migration
def test_oracle_baseline_files_are_untouched() -> None:
    for name, digest in ORACLE_FILES.items():
        assert _sha(REPO / name) == digest, f"{name} changed: the regression baseline of phase 2"
    package = hashlib.sha256()
    # By the parts of the path: Windows would sort paths without regard to capitals.
    for path in sorted((REPO / "reference" / "replication_package").rglob("*"), key=lambda p: p.parts):
        if path.is_file():
            package.update(f"{_sha(path)}  {path.relative_to(REPO).as_posix()}\n".encode())
    assert package.hexdigest() == REPLICATION_PACKAGE


@pytest.mark.migration
@pytest.mark.parametrize("name", ["dz_startup_label", "training_jobseekers"])
def test_version_1_packs_load_unchanged(name: str, tmp_path: Path) -> None:
    folder = REPO / "packs" / name if name == "dz_startup_label" else version_1_of_the_second_pack(tmp_path)
    path = folder / "pack.yaml"
    before = _sha(path)
    pack = load_pack(path.parent)
    assert _sha(path) == before                       # upgraded in memory, never rewritten
    assert pack.file_schema_version == 1 and pack.schema_version == 2
    assert pack.has_registry and pack.registry_dataset() == "study"
    study = pack.datasets["study"]
    assert study.shape == "unit_cross_section" and study.registry
    assert pack.cohort is not None and study.one("entry_period") == pack.cohort.variable
    assert not pack.evaluation.questions and pack.policy.assignment.mechanism == "undeclared"
    assert "assignment.mechanism" in pack.policy.undeclared()
    # The exploratory analysis is applicable, and nothing else is needed.
    usable, _, datasets = applicable(load_registry(entry_points=[]).get("structure.exploratory").spec, pack)
    assert usable and datasets == ["study"]


@pytest.mark.migration
def test_version_1_pack_may_not_use_phase_2_sections(tmp_path: Path) -> None:
    second = version_1_of_the_second_pack(tmp_path) / "pack.yaml"
    raw = yaml.safe_load(second.read_text(encoding="utf-8"))
    raw["evaluation"] = {"questions": []}
    with pytest.raises(ValueError, match="schema_version 2"):
        Pack.model_validate(raw)
    air_raw = yaml.safe_load((AIR / "pack.yaml").read_text(encoding="utf-8"))
    assert upgrade_pack(air_raw)["schema_version"] == 2
    with pytest.raises(ValueError, match="unsupported"):
        upgrade_pack({"schema_version": 3})


@pytest.mark.migration
def test_pack_upgrade_writes_a_version_2_pack_and_leaves_the_original(
        tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = version_1_of_the_second_pack(tmp_path)
    before = _tree(source, skip=())
    assert main(["pack", "upgrade", "--pack", str(source), "--out", str(tmp_path / "v2")]) == 0
    assert _tree(source, skip=()) == before
    upgraded = load_pack(tmp_path / "v2")
    original = load_pack(source)
    assert upgraded.file_schema_version == 2 and upgraded.content_hash != original.content_hash
    assert upgraded.datasets["study"].roles == original.datasets["study"].roles
    assert upgraded.study_table == original.study_table and upgraded.spaces == original.spaces
    assert "schema version 1 -> 2" in capsys.readouterr().out


@pytest.mark.migration
def test_shipped_generators_and_web_demonstration() -> None:
    assert set(registry_packs()) < set(generators())
    for name in generators():
        assert load_pack(REPO / "packs" / name).has_registry == (name in registry_packs())


# ------------------------------------------------------ datasets and disclosure


def test_study_without_a_unit_registry_prepares(air: dict[str, Any]) -> None:
    pack, run, summary = air["pack"], air["run"], air["result"].summary
    assert not pack.has_registry and pack.registry_dataset() is None
    outcomes = summary["datasets"]["air_by_district"]
    assert outcomes["places"] == 40 and outcomes["periods"] == 13 and outcomes["missing_periods"] == 0
    assert outcomes["treated_places"] == int(air["study"].truth["regulated"].sum()) == 6
    assert outcomes["places_with_every_period"] == 40 and outcomes["treatment_reversals"] == 0
    series = summary["datasets"]["national_air"]
    assert series["periods"] == 120 and series["first_period"] == "2015-01"
    assert summary["datasets"]["decree_texts"] == {
        "shape": "document_corpus", "disclosure": "unit_records", "files": 1, "prepared": True,
        "documents": 1, "passages": 6, "unread_pages": 0}
    # No unit was read: no study table, no vault, nothing in zone A.
    assert not list((run / "store").iterdir()) and summary["units"] == 0
    table = pd.read_csv(run / "results" / "datasets" / "air_by_district.csv")
    assert list(table.columns) == pack.datasets["air_by_district"].variables()   # whitelist of declared roles
    journal = [json.loads(line) for line in (run / "journal.jsonl").read_text().splitlines()]
    assert {entry["operation"] for entry in journal} >= {"whitelist", "shape", "corpus"}


@pytest.mark.determinism
def test_registry_less_preparation_is_deterministic(air: dict[str, Any], tmp_path: Path) -> None:
    again = prepare(air["pack"], air["study"].out_dir, tmp_path / "run", None)
    assert again.run_id == air["result"].run_id
    assert _tree(tmp_path / "run") == _tree(air["run"])


def test_registry_less_study_refuses_what_needs_units(air: dict[str, Any], tmp_path: Path,
                                                      capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(PipelineError, match="replication"):
        prepare(air["pack"], air["study"].out_dir, tmp_path / "r", None, mode="replication")
    assert main(["report", "--pack", str(AIR), "--run", str(air["run"])]) == 2
    assert "no findings in this run" in capsys.readouterr().err    # nothing was analysed yet
    with pytest.raises(PipelineError, match="vault"):
        prepare(load_pack(REPO / "packs" / "training_jobseekers"), air["study"].out_dir, tmp_path / "t", None)


@pytest.mark.disclosure
def test_derived_aggregate_rows_under_the_minimum_cell_are_dropped(air: dict[str, Any],
                                                                   tmp_path: Path) -> None:
    def derived(raw: dict[str, Any]) -> None:
        raw["sources"]["yearbook"]["columns"]["stations"] = {"source": "Stations"}
        outcomes = raw["datasets"]["air_by_district"]
        outcomes["disclosure"] = "derived_aggregate"
        outcomes.pop("publication")
        outcomes["roles"]["cell_count"] = "stations"

    data = tmp_path / "data"
    shutil.copytree(air["study"].out_dir, data)
    book = pd.read_csv(data / "air_quality_yearbook.csv")
    places = sorted(book["District"].unique())
    book["Stations"] = book["District"].map({name: (3 if i < 4 else 9) for i, name in enumerate(places)})
    book.to_csv(data / "air_quality_yearbook.csv", index=False)
    pack = load_pack(_variant(tmp_path, derived))
    result = prepare(pack, data, tmp_path / "run", None)
    summary = result.summary["datasets"]["air_by_district"]
    assert summary["rows_dropped_under_min_cell"] == 4 * 13 and summary["places"] == 36
    written = pd.read_csv(tmp_path / "run" / "results" / "datasets" / "air_by_district.csv")
    assert written["stations"].min() >= pack.privacy.min_cell and len(written) == 36 * 13
    assert any(e.operation == "min_cell_rows" and e.counts["rows_dropped"] == 52
               for e in result.journal.entries)


@pytest.mark.disclosure
def test_small_places_are_removed_when_the_pack_sets_a_minimum_population(air: dict[str, Any],
                                                                         tmp_path: Path) -> None:
    def floor(raw: dict[str, Any]) -> None:
        raw["privacy"]["min_place_population"] = 60000

    pack = load_pack(_variant(tmp_path, floor))
    result = prepare(pack, air["study"].out_dir, tmp_path / "run", None)
    summary = result.summary["datasets"]["air_by_district"]
    book = pd.read_csv(air["study"].out_dir / "air_quality_yearbook.csv")
    small = int((book.groupby("District")["Inhabitants"].min() < 60000).sum())
    assert 0 < small < 40 and summary["places_removed_under_min_population"] == small
    assert summary["places"] == 40 - small


@pytest.mark.disclosure
def test_disclosure_declarations_are_checked() -> None:
    base = yaml.safe_load((AIR / "pack.yaml").read_text(encoding="utf-8"))["datasets"]["air_by_district"]

    def spec(**changes: Any) -> DatasetSpec:
        raw = copy.deepcopy(base)
        for key, value in changes.items():
            if value is None:
                raw.pop(key, None)
            else:
                raw[key] = value
        return DatasetSpec.model_validate(raw)

    assert spec().disclosure == "public_aggregate"
    with pytest.raises(ValueError, match="cites its publication"):
        spec(publication=None)
    with pytest.raises(ValueError, match="cell_count"):
        spec(disclosure="derived_aggregate")
    with pytest.raises(ValueError, match="places"):
        spec(entity={"id": "school", "kind": "organisation"})
    with pytest.raises(ValueError, match="unit records"):
        spec(shape="unit_panel", roles={"unit_id": "district", "period": "obs_year"},
             entity={"id": "school", "kind": "organisation"})
    with pytest.raises(ValueError, match="needs the roles"):
        spec(roles={"period": "obs_year"})
    with pytest.raises(ValueError, match="one role per dataset"):
        spec(roles={"place_id": "district", "period": "district"})
    with pytest.raises(ValueError, match="frequency"):
        spec(period=None)
    with pytest.raises(ValueError, match="unknown roles"):
        spec(roles={"place_id": "district", "period": "obs_year", "colour": "x"})


def test_dataset_shape_is_checked_at_preparation(air: dict[str, Any], tmp_path: Path) -> None:
    data = tmp_path / "data"
    shutil.copytree(air["study"].out_dir, data)
    book = pd.read_csv(data / "air_quality_yearbook.csv")
    pd.concat([book, book.head(3)]).to_csv(data / "air_quality_yearbook.csv", index=False)
    with pytest.raises(DatasetError, match="3 rows repeat a place and period"):
        prepare(air["pack"], data, tmp_path / "dup", None)
    first = book["District"].iloc[0]
    book[~((book["District"] == first) & (book["Year"].isin([2015, 2016])))].to_csv(
        data / "air_quality_yearbook.csv", index=False)
    summary = prepare(air["pack"], data, tmp_path / "gap", None).summary["datasets"]["air_by_district"]
    assert summary["missing_periods"] == 2 and summary["places_with_every_period"] == 39
    book.assign(Year="spring").to_csv(data / "air_quality_yearbook.csv", index=False)
    with pytest.raises(DatasetError, match="do not parse"):
        prepare(air["pack"], data, tmp_path / "bad", None)

    def event_log(raw: dict[str, Any]) -> None:
        raw["datasets"]["air_by_district"].update(
            shape="event_log", disclosure="unit_records", entity={"id": "household", "kind": "person"},
            roles={"unit_id": "district", "timestamp": "obs_year", "event_type": "pm10_mean"})
        raw["datasets"]["air_by_district"].pop("publication")
        raw["evaluation"] = {}

    # Event logs are declared and validated; no method reads them yet, so they are not prepared.
    with pytest.raises(DatasetError, match="not available yet"):
        prepare(load_pack(_variant(tmp_path, event_log)), air["study"].out_dir, tmp_path / "unit", None)


def test_pack_errors_are_reported_without_a_traceback(tmp_path: Path) -> None:
    target = tmp_path / "pack"
    shutil.copytree(AIR, target)
    (target / "pack.yaml").write_text("id: {broken", encoding="utf-8")
    with pytest.raises(PackError, match="not valid YAML"):
        load_pack(target)

    def no_data(raw: dict[str, Any]) -> None:
        raw["datasets"] = {}
        raw["evaluation"] = {}

    with pytest.raises(PackError, match=r"unit registry .* or at least one dataset"):
        load_pack(_variant(tmp_path / "a", no_data))

    def stray_indicator(raw: dict[str, Any]) -> None:
        raw["evaluation"]["indicators"][0]["variable"] = "not_there"

    with pytest.raises(PackError, match="has no role"):
        load_pack(_variant(tmp_path / "b", stray_indicator))


# ---------------------------------------------------------- evaluation framework


def test_theory_of_change_is_a_layered_acyclic_graph() -> None:
    nodes = [{"id": "A", "level": "activity", "text": {"en": "a"}},
             {"id": "B", "level": "output", "text": {"en": "b"}},
             {"id": "C", "level": "output", "text": {"en": "c"}}]
    TheoryOfChange.model_validate({"nodes": nodes, "links": [{"source": "A", "target": "B"}]})
    with pytest.raises(ValueError, match="goes back a level"):
        TheoryOfChange.model_validate({"nodes": nodes, "links": [{"source": "B", "target": "A"}]})
    with pytest.raises(ValueError, match="cycle"):
        TheoryOfChange.model_validate({"nodes": nodes, "links": [{"source": "B", "target": "C"},
                                                                 {"source": "C", "target": "B"}]})
    with pytest.raises(ValueError, match="undeclared node"):
        TheoryOfChange.model_validate({"nodes": nodes, "links": [{"source": "A", "target": "Z"}]})
    with pytest.raises(ValueError, match="undeclared indicators"):
        EvaluationSpec.model_validate({"questions": [
            {"id": "Q", "criterion": "impact", "type": "effect_on_outcome", "text": {"en": "?"},
             "primary_outcome": "IND9"}]})


def test_evaluation_matrix_says_what_cannot_be_answered_and_why(air: dict[str, Any]) -> None:
    pack = air["pack"]
    rows = build_matrix(pack, load_registry(entry_points=[]))
    by_question = {row["question"]: row for row in rows}
    assert [row["criterion"] for row in rows] == ["relevance", "coherence", "effectiveness", "effectiveness"]
    # A method exists for this type of question, and the data do not allow it.
    assert by_question["EQ3"]["status"] == UNANSWERABLE and "unit registry" in by_question["EQ3"]["reason"]
    assert by_question["EQ1"]["status"] == NO_PLAN_NEEDED      # the documents can be asked at any time
    # No method exists: a limit of the tool, said as such.
    older = Registry()
    for method in builtin_methods():
        if method.spec.family != "document":
            older.register(method)
    assert {row["question"]: row for row in build_matrix(pack, older)}["EQ1"]["status"] == NO_METHOD
    assert by_question["EQ2"]["status"] == by_question["EQ4"]["status"] == "not planned"
    with_method = {row["question"]: row for row in build_matrix(pack, _registry())}
    assert with_method["EQ2"]["status"] == "not planned"
    assert "impact.test_contrast" in with_method["EQ2"]["methods_possible"].split("; ")
    assert [(r["indicator"], r["role"]) for r in rows if r["question"] == "EQ2"] == [
        ("IND1", "primary")]


def test_commands_print_counts_and_names_only(air: dict[str, Any], tmp_path: Path,
                                              capsys: pytest.CaptureFixture[str]) -> None:
    run = _fresh_run(air, tmp_path)
    assert main(["intake", "check", "--pack", str(AIR)]) == 0
    assert main(["methods", "list", "--pack", str(AIR)]) == 0
    assert main(["run", "--pack", str(AIR), "--run", str(run), "--method", "structure.exploratory"]) == 0
    out = capsys.readouterr().out
    assert "intake fields left undeclared: none" in out
    assert "structure.exploratory 1.0.0: not applicable (needs the unit registry" in out
    assert "questions that cannot be answered with the data declared: EQ3" in out
    assert "questions that no method available in this version answers: none\n" in out
    for place in air["study"].truth["district"]:          # no value of a row is printed
        assert place not in out
    record = json.loads((run / "results" / "methods.json").read_text())
    assert record == [{"id": "structure.exploratory", "version": "1.0.0", "family": "descriptive",
                       "provider": "polisight", "status": "not_applicable",
                       "reason": "needs the unit registry; the pack declares none"}]
    assert main(["run", "--pack", str(AIR), "--run", str(run), "--method", "no.such"]) == 2


# --------------------------------------------------------------------- registry


@pytest.mark.registry
def test_incomplete_or_inconsistent_declarations_are_refused() -> None:
    check_spec(_impact_spec())
    for changes, message in [
        ({"estimand": None}, "estimand"),
        ({"assumptions": ()}, "estimand"),
        ({"diagnostics": ()}, "undeclared diagnostics"),
        ({"needs_locked_plan": False}, "locked plan"),
        ({"finding_kinds": frozenset({"impact_estimate", "league_table"})}, "closed list"),
        ({"finding_kinds": frozenset({"cost_result"})}, "cannot produce"),
        ({"answers": frozenset({"anything"})}, "question types"),
        ({"id": "Impact"}, "family.name"),
        ({"requires": (Requirement(shape="spreadsheet"),)}, "unknown dataset shape"),
        ({"requires": (Requirement(shape="place_panel", roles=frozenset({"colour"})),)}, "unknown roles"),
        ({"requires": ()}, "declares the data"),
    ]:
        with pytest.raises(RegistryError, match=message):
            check_spec(_impact_spec(**changes))
    with pytest.raises(RegistryError, match="locked plan"):
        check_spec(_impact_spec(family="cost", finding_kinds=frozenset({"cost_result"}), estimand=None,
                                needs_locked_plan=False))
    registry = _registry()
    with pytest.raises(RegistryError, match="already registered by tests"):
        registry.register(_Contrast())
    with pytest.raises(RegistryError, match="`spec` and a `run`"):
        registry.register(object())  # type: ignore[arg-type]
    assert list(registry) == sorted([*BUILT_IN, "impact.test_contrast"])


@pytest.mark.registry
def test_plug_ins_are_discovered_through_entry_points() -> None:
    class Point:
        name = "contrast"
        dist = type("Dist", (), {"name": "polisight-example-plugin"})()

        @staticmethod
        def load() -> Any:
            return _Contrast

    registry = load_registry(entry_points=[Point()])
    assert registry.provider("impact.test_contrast") == "polisight-example-plugin"
    assert registry.provider("structure.exploratory") == "polisight"

    class Clash(Point):
        @staticmethod
        def load() -> Any:
            return type("Copy", (), {"spec": load_registry(entry_points=[]).get("structure.exploratory").spec,
                                     "run": lambda self, ctx, params: MethodResult()})

    with pytest.raises(RegistryError, match="already registered"):
        load_registry(entry_points=[Clash()])
    # Nothing is installed in the test environment: only the built-in methods are found.
    assert list(load_registry()) == BUILT_IN


@pytest.mark.registry
def test_exploratory_method_gives_the_artefacts_of_the_direct_call(product_run: Any, pack: Pack,
                                                                   tmp_path: Path) -> None:
    direct, wrapped = tmp_path / "direct", tmp_path / "wrapped"
    shutil.copytree(product_run.out, direct)
    shutil.copytree(product_run.out, wrapped)
    analyse(direct, pack)
    records = run_methods(wrapped, pack, ["structure.exploratory"], registry=load_registry(entry_points=[]))
    assert records[0]["status"] == "run" and records[0]["datasets"] == ["study"]
    a, b = _tree(direct), _tree(wrapped)
    assert set(b) - set(a) == {"results/methods.json"} and all(a[name] == b[name] for name in a)
    doc = json.loads((wrapped / "findings.json").read_text(encoding="utf-8"))
    assert doc["schema_version"] == 1 and records[0]["findings"] == len(doc["findings"])
    # Findings of phase 1 keep their exact shape: none of the phase 2 fields is written.
    assert not {"family", "method", "questions", "plan", "impact"} & set(doc["findings"][0])
    assert {f["kind"] for f in doc["findings"]} <= set(PHASE1_KINDS)
    assert not (wrapped / "evaluation").exists()          # a pack without questions has no matrix


@pytest.mark.registry
def test_a_method_reaches_data_only_through_its_context(air: dict[str, Any], tmp_path: Path) -> None:
    run = _fresh_run(air, tmp_path)
    pack = air["pack"]
    registry = json.loads((run / "registry.json").read_text())
    ctx = MethodContext(pack=pack, run_dir=run, spec=_Contrast.spec, registry=registry)
    with pytest.raises(MethodError, match="did not declare the roles \\['covariate'\\]"):
        ctx.dataset("air_by_district", ["place_id", "covariate"])
    with pytest.raises(MethodError, match="not declared"):
        ctx.dataset("elsewhere", ["period"])
    with pytest.raises(MethodError, match="`time_series` datasets"):
        ctx.dataset("national_air", ["period"])
    table = ctx.dataset("air_by_district", ["place_id", "period"])
    assert list(table.columns) == [pack.datasets["air_by_district"].one("place_id"),
                                   pack.datasets["air_by_district"].one("period")]
    assert ctx.directory == run / "results" / "impact.test_contrast"
    with pytest.raises(MethodError, match="did not declare findings of kind"):
        ctx.findings.add("cost_result", "x", "x", ctx.findings.stats(), filters_from_diagnostics([], {}))
    stats = ctx.findings.stats()
    small = stats.add("share", 40.0, unit="%", numerator_n=2, denominator_n=5)
    assert small.suppressed and small.value is None       # the minimum cell rule cannot be skipped


# ------------------------------------------------------------- findings, phase 2


def _filters(expert: str = "pending") -> Filters:
    ok = FilterResult(status="pass")
    return Filters(statistical=ok, robustness=ok, interpretability=ok,
                   expert=FilterResult(status=expert, decided_by="reviewer"))  # type: ignore[arg-type]


def test_an_effect_must_state_estimand_design_assumptions_diagnostics_and_interval() -> None:
    block: dict[str, Any] = {
        "estimand": {"name": "ATT", "text": {"en": "x"}, "population": {"en": "p"},
                     "period": {"from": "2021", "to": "2024"}, "outcome": "IND1"},
        "design": {"id": "impact.x", "label": {"en": "x"}}, "estimate": "F-0001.s1",
        "uncertainty": {"interval": ["F-0001.s2", "F-0001.s3"], "inference": {"method": "m"}},
        "assumptions": [{"id": "a", "testable": "partly"}],
        "diagnostics": [{"id": "d", "verdict": "pass"}]}
    ImpactBlock.model_validate(block)
    for path, value, message in [
        (("assumptions",), [], "at least one assumption"),
        (("diagnostics",), [], "at least one diagnostic"),
        (("uncertainty", "interval"), ["F-0001.s2"], "two bounds"),
        (("design",), {"id": "impact.x"}, "names its design"),
        (("assumptions",), [{"id": "a", "testable": "yes"}], "testable"),
    ]:
        broken = copy.deepcopy(block)
        target = broken
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        with pytest.raises(ValueError, match=message):
            ImpactBlock.model_validate(broken)
    stats = [{"id": f"F-0001.s{i}", "name": "n", "value": 1.0} for i in (1, 2, 3)]
    common: dict[str, Any] = dict(id="F-0001", study_id="s", run_id="r", functions=[], statement={},
                                  filters=_filters(), statistics=stats)
    Finding(schema_version=2, kind="impact_estimate", family="impact", status="candidate", impact=block,
            **common)
    with pytest.raises(ValueError, match="states its estimand"):
        Finding(schema_version=2, kind="impact_estimate", family="impact", status="candidate", **common)
    with pytest.raises(ValueError, match="only an impact finding"):
        Finding(kind="topic", status="candidate", impact=block, **common)
    with pytest.raises(ValueError, match="not statistics of the finding"):
        Finding(schema_version=2, kind="impact_estimate", family="impact", status="candidate", impact=block,
                **{**common, "statistics": stats[:2]})
    with pytest.raises(ValueError, match="`impact` family"):
        Finding(schema_version=2, kind="impact_estimate", family="cost", status="candidate", **common)
    with pytest.raises(ValueError, match="schema_version 2"):
        Finding(kind="design_diagnostic", family="diagnostic", status="candidate", **common)
    with pytest.raises(ValueError, match="carries a `qualitative` block"):
        Finding(schema_version=2, kind="qualitative_theme", family="qualitative", status="candidate",
                **common)
    with pytest.raises(ValueError, match="carries a `document` block"):
        Finding(schema_version=2, kind="document_evidence", family="document", status="candidate", **common)
    with pytest.raises(ValueError, match="rejected, not"):
        Finding(kind="topic", status="not_credible", **common)
    failed = {**block, "diagnostics": [{"id": "d", "verdict": "fail"}]}
    with pytest.raises(ValueError, match="cannot be validated"):
        Finding(schema_version=2, kind="impact_estimate", family="impact", status="validated", impact=failed,
                **common)


def test_a_result_that_fails_its_diagnostics_is_not_credible_whatever_the_reviewer_says() -> None:
    decisive = [Diagnostic(id="pre_trend", verdict="fail")]
    warning = [Diagnostic(id="balance", verdict="fail", on_fail="warning")]
    assert resolve_status("impact_estimate", _filters(), decisive) == "not_credible"
    assert resolve_status("impact_estimate", _filters("accepted"), decisive) == "not_credible"
    assert resolve_status("impact_estimate", _filters("rejected"), decisive) == "rejected"
    assert resolve_status("impact_estimate", _filters("accepted"), warning) == "validated"
    assert resolve_status("impact_estimate", _filters(), []) == "candidate"
    assert resolve_status("impact_estimate", _filters("rejected"), []) == "rejected"
    # Descriptive findings keep the rule of phase 1.
    bad = Filters(statistical=FilterResult(status="fail"), robustness=FilterResult(status="pass"),
                  interpretability=FilterResult(status="pass"))
    assert resolve_status("segment_structure", bad) == "rejected"
    assert resolve_status("cost_result", bad) == "not_credible"
    feeds = {"pre_trend": "statistical", "balance": "robustness"}
    built = filters_from_diagnostics(decisive + warning, feeds)
    assert built.statistical.status == "fail" and built.robustness.status == "pass"
    assert "warning" in built.robustness.evidence[0]
    assert filters_from_diagnostics([], feeds).robustness.status == "not_assessed"
    # Neither the language layer nor a released list takes a result that is not credible.
    assert "not_credible" not in _statuses(True) and _statuses(False) == {"validated"}


# ------------------------------------------------------------------------- plan


@pytest.mark.plan
def test_a_locked_plan_is_hashed_verified_and_never_overwritten(air: dict[str, Any], tmp_path: Path) -> None:
    pack = air["pack"]
    plan = draft_plan(pack, _plan_entries())
    check_plan(plan, pack, _registry())
    locked = lock_plan(plan, "analyst-1")
    assert locked.lock.hash == plan_hash(plan) == plan_hash(draft_plan(pack, _plan_entries()))
    assert plan_hash(draft_plan(pack, _plan_entries(alpha=0.1))) != locked.lock.hash
    path = tmp_path / "plan.lock.json"
    write_lock(locked, path)
    assert read_lock(path) == locked
    with pytest.raises(PlanError, match="never overwritten"):
        write_lock(locked, path)
    doc = json.loads(path.read_text())
    doc["plan"]["entries"][0]["primary_outcome"] = "IND2"       # edited after the lock
    doc["plan"]["entries"][0]["secondary_outcomes"] = []
    path.write_text(json.dumps(doc))
    with pytest.raises(PlanError, match="edited after it was locked"):
        read_lock(path)
    with pytest.raises(PlanError, match="names its author"):
        lock_plan(plan, " ")
    with pytest.raises(PlanError, match="states its reason"):
        draft_plan(pack, _plan_entries(), parent=locked.lock.hash)
    amended = draft_plan(pack, _plan_entries(secondary_outcomes=[]), parent=locked.lock.hash,
                         reason="the national series was revised by its publisher")
    assert diff_plans(plan, amended) == ["changed  EQ2 / impact.test_contrast: secondary_outcomes"]
    assert diff_plans(plan, draft_plan(pack, [])) == ["removed  EQ2 / impact.test_contrast"]


@pytest.mark.plan
def test_a_plan_must_fit_the_pack_and_the_methods(air: dict[str, Any]) -> None:
    pack, registry = air["pack"], _registry()
    for changes, message in [
        ({"question": "EQ9"}, "no such question"),
        ({"method": "impact.unknown"}, "no such method"),
        ({"question": "EQ1", "primary_outcome": None, "secondary_outcomes": []}, "does not answer"),
        ({"dataset": "elsewhere"}, "not declared"),
        ({"dataset": "national_air"}, "shape and roles"),
        ({"primary_outcome": "IND2", "secondary_outcomes": []}, "primary outcome of the question is IND1"),
        ({"secondary_outcomes": ["IND7"]}, "undeclared indicators"),
        ({"parameters": {"bandwidth": 3}}, "invalid parameters"),
    ]:
        with pytest.raises(PlanError, match=message):
            check_plan(draft_plan(pack, _plan_entries(**changes)), pack, registry)
    with pytest.raises(PlanError, match="once per method"):
        draft_plan(pack, _plan_entries() + _plan_entries())
    with pytest.raises(PlanError, match="also listed as secondary"):
        draft_plan(pack, _plan_entries(secondary_outcomes=["IND1"]))
    other = load_pack(REPO / "packs" / "training_jobseekers")
    with pytest.raises(PlanError, match="another content of the pack"):
        check_plan(draft_plan(other, []), pack, registry)


@pytest.mark.plan
def test_impact_methods_run_only_under_a_locked_plan(air: dict[str, Any], tmp_path: Path) -> None:
    run, pack, registry = _fresh_run(air, tmp_path), air["pack"], _registry()
    with pytest.raises(PlanError, match="only under a locked analysis plan"):
        run_methods(run, pack, ["impact.test_contrast"], registry=registry)
    assert not (run / "findings.json").exists()
    locked = lock_plan(draft_plan(pack, _plan_entries()), "analyst-1")
    records = run_methods(run, pack, ["impact.test_contrast"], lock=locked, registry=registry)
    assert records[0] == {"id": "impact.test_contrast", "version": "0.1.0", "family": "impact",
                          "provider": "tests", "status": "run", "datasets": ["air_by_district"],
                          "plan": "prespecified", "findings": 1}
    doc = json.loads((run / "findings.json").read_text(encoding="utf-8"))
    finding = doc["findings"][0]
    assert doc["schema_version"] == 2 and finding["family"] == "impact" and finding["status"] == "candidate"
    assert finding["plan"] == {"status": "prespecified", "role": "primary",
                               "plan_hash": locked.lock.hash, "deviation": None}
    assert finding["method"] == {"id": "impact.test_contrast", "version": "0.1.0"}
    assert (run / "results" / "impact.test_contrast" / "note.txt").exists()
    assert read_lock(run / "evaluation" / "plan.lock.json").lock.hash == locked.lock.hash
    matrix = json.loads((run / "evaluation" / "matrix.json").read_text())
    row = next(r for r in matrix["rows"] if r["question"] == "EQ2")
    assert row["status"] == "findings produced" and row["findings"] == finding["id"]
    assert row["method_planned"] == "impact.test_contrast"
    # The planted effect is about -4.1 on average: the test method is only a carrier.
    assert -6 < finding["statistics"][0]["value"] < -2
    # A run holds one plan. An amended plan needs another run.
    other = lock_plan(draft_plan(pack, _plan_entries(alpha=0.1), parent=locked.lock.hash, reason="r"), "a")
    with pytest.raises(PlanError, match="already holds another locked plan"):
        run_methods(run, pack, ["impact.test_contrast"], lock=other, registry=registry)
    # Running again replaces the findings of the method instead of adding to them.
    run_methods(run, pack, ["impact.test_contrast"], registry=registry)
    assert len(json.loads((run / "findings.json").read_text())["findings"]) == 1


@pytest.mark.plan
def test_work_outside_the_plan_is_recorded_as_a_deviation(air: dict[str, Any], tmp_path: Path) -> None:
    run, pack, registry = _fresh_run(air, tmp_path), air["pack"], _registry()
    empty = lock_plan(draft_plan(pack, []), "analyst-1")
    with pytest.raises(PlanError, match="not in the locked plan"):
        run_methods(run, pack, ["impact.test_contrast"], lock=empty, registry=registry)
    assert deviations(run) == []
    records = run_methods(run, pack, ["impact.test_contrast"], registry=registry, by="analyst-2",
                          deviation_reason="asked by the steering committee after the lock")
    assert records[0]["plan"] == "deviation"
    logged = deviations(run)
    assert len(logged) == 1 and logged[0]["id"] == "DV-001" and logged[0]["by"] == "analyst-2"
    assert logged[0]["why"] == "asked by the steering committee after the lock"
    finding = json.loads((run / "findings.json").read_text())["findings"][0]
    assert finding["plan"]["status"] == "deviation" and finding["plan"]["deviation"] == "DV-001"
    assert finding["plan"]["role"] == "none"              # a deviation is never a primary result
    # The same deviation is not recorded twice.
    run_methods(run, pack, ["impact.test_contrast"], registry=registry, by="analyst-2",
                deviation_reason="asked by the steering committee after the lock")
    assert len(deviations(run)) == 1


@pytest.mark.plan
def test_later_outcomes_are_not_served_before_the_lock(air: dict[str, Any], tmp_path: Path) -> None:
    run, pack = _fresh_run(air, tmp_path), air["pack"]
    registry = json.loads((run / "registry.json").read_text())
    roles = ["place_id", "period", "outcome"]
    unlocked = MethodContext(pack=pack, run_dir=run, spec=_Contrast.spec, registry=registry)
    with pytest.raises(PlanError, match="only under a locked analysis plan"):
        unlocked.dataset("air_by_district", roles)
    # Without a lock, a method may read counts and covariates, and outcomes before the start.
    assert len(unlocked.dataset("air_by_district", ["place_id", "period"])) == 40 * 13
    earlier = unlocked.dataset("air_by_district", roles, outcomes="before")
    assert earlier[pack.datasets["air_by_district"].one("period")].max() == 2020 and len(earlier) == 40 * 9
    locked = lock_plan(draft_plan(pack, _plan_entries()), "analyst-1")
    with_lock = MethodContext(pack=pack, run_dir=run, spec=_Contrast.spec, registry=registry, lock=locked)
    assert len(with_lock.dataset("air_by_district", roles)) == 40 * 13

    def no_start(raw: dict[str, Any]) -> None:
        raw["policy"]["timing"] = {}

    undated = load_pack(_variant(tmp_path, no_start))
    ctx = MethodContext(pack=undated, run_dir=run, spec=_Contrast.spec, registry=registry)
    with pytest.raises(PlanError, match="does not say when the policy started"):
        ctx.dataset("air_by_district", roles, outcomes="before")


@pytest.mark.plan
def test_a_failed_diagnostic_is_kept_and_shown_as_not_credible(air: dict[str, Any], tmp_path: Path) -> None:
    run, pack = _fresh_run(air, tmp_path), air["pack"]
    locked = lock_plan(draft_plan(pack, _plan_entries()), "analyst-1")
    run_methods(run, pack, ["impact.test_contrast"], lock=locked, registry=_registry(fail=True))
    finding = json.loads((run / "findings.json").read_text())["findings"][0]
    assert finding["status"] == "not_credible"            # kept in the findings, never hidden
    assert finding["filters"]["statistical"]["status"] == "fail"
    assert finding["impact"]["diagnostics"][0]["verdict"] == "fail"


@pytest.mark.plan
def test_plan_commands(air: dict[str, Any], tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    plan = tmp_path / "plan.yaml"
    plan.write_text(yaml.safe_dump({"entries": []}), encoding="utf-8")
    lock = tmp_path / "plan.lock.json"
    assert main(["plan", "lock", "--pack", str(AIR), "--plan", str(plan), "--out", str(lock),
                 "--by", "analyst-1"]) == 0
    assert main(["plan", "show", "--lock", str(lock)]) == 0
    assert main(["plan", "lock", "--pack", str(AIR), "--plan", str(plan), "--out", str(lock),
                 "--by", "analyst-1"]) == 2
    captured = capsys.readouterr()
    assert "plan locked: 0 entries" in captured.out and read_lock(lock).lock.hash in captured.out
    assert "never overwritten" in captured.err
    plan.write_text(yaml.safe_dump({"entries": _plan_entries()}), encoding="utf-8")
    assert main(["plan", "lock", "--pack", str(AIR), "--plan", str(plan), "--out", str(tmp_path / "b.json"),
                 "--by", "analyst-1"]) == 2               # the method of that entry is not registered
    assert "no such method" in capsys.readouterr().err
    run = _fresh_run(air, tmp_path)
    assert main(["run", "--pack", str(AIR), "--run", str(run), "--method", "structure.exploratory",
                 "--plan-lock", str(lock)]) == 0
    assert main(["plan", "diff", str(lock), str(run / "evaluation" / "plan.lock.json")]) == 0
    assert "0 differences" in capsys.readouterr().out
