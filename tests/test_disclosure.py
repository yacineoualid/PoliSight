"""Disclosure control (SPEC rows PV-1, PV-2; section 8.2; check "Disclosure" of section 10.1)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from polisight.analysis.pipeline import WITHHELD_STATEMENT
from polisight.core.pack import Pack
from polisight.disclosure.export import (
    TABLES,
    DisclosureError,
    ExportBundle,
    build_exports,
    release_findings,
)
from polisight.disclosure.gate import OTHER, Merge, Partition, TableRule, is_small, protect, scan
from polisight.disclosure.scan import scan_exports
from tests.conftest import Run

pytestmark = pytest.mark.disclosure


def _table() -> pd.DataFrame:
    table = pd.DataFrame({
        "group": ["all"] * 4 + ["a"] * 4 + ["b"] * 4,
        "category": list("wxyz") * 3,
        "n": [5, 13, 50, 7, 3, 10, 20, 0, 2, 3, 30, 7],
        "total": [75] * 4 + [33] * 4 + [42] * 4,
    })
    table["share"] = 100 * table["n"] / table["total"]
    return table


RULE = TableRule(counts=("n", "total"), complements=(("n", "total"),),
                 partitions=(Partition("n", ("group",)), Partition("n", ("category",), ("group", "all"))),
                 statistics={"n": ("share",)})


# ---------------------------------------------------------------------- the gate


def test_small_counts_are_withheld_with_their_statistics() -> None:
    protected, report = protect(_table(), RULE, 5)
    hidden = protected["n"].isna()
    assert hidden.sum() == 4 and report.primary == 3 and report.secondary == 1
    assert protected.loc[hidden, "share"].isna().all()           # the share goes with its count
    assert (protected.loc[hidden, "withheld"] == "n;share").all()  # and the reader is told
    assert protected.loc[~hidden, "share"].notna().all()
    assert scan(protected, RULE, 5) == []
    assert len(scan(_table(), RULE, 5)) == 3  # the scan sees the unprotected table


def test_zero_is_published_and_threshold_is_exclusive() -> None:
    assert not is_small(0, 5) and not is_small(5, 5) and is_small(4, 5) and is_small(1, 5)
    assert not is_small(None, 5) and not is_small("x", 5) and not is_small(float("nan"), 5)
    protected, _ = protect(_table(), RULE, 5)
    assert protected.loc[(protected["group"] == "a") & (protected["category"] == "z"), "n"].item() == 0


def test_one_withheld_cell_is_never_left_alone() -> None:
    """A single empty cell next to a published total can be found by subtraction."""
    table = pd.DataFrame({"group": ["a"] * 3, "category": list("xyz"), "n": [3, 12, 20],
                          "total": [35] * 3})
    rule = TableRule(counts=("n",), partitions=(Partition("n", ("group",)),))
    protected, report = protect(table, rule, 5)
    assert protected["n"].isna().tolist() == [True, True, False]  # the smallest other cell goes too
    assert report.secondary == 1
    left_alone = table.assign(n=[None, 12, 20])
    assert any("subtraction" in p for p in scan(left_alone, rule, 5))


def test_secondary_suppression_in_both_directions() -> None:
    """Rows add up to the row total and columns to the column total."""
    table = pd.DataFrame({"row": ["r1"] * 3 + ["r2"] * 3 + ["r3"] * 3, "col": list("abc") * 3,
                          "n": [2, 20, 30, 15, 25, 35, 18, 28, 38]})
    rule = TableRule(counts=("n",), partitions=(Partition("n", ("row",)), Partition("n", ("col",))))
    protected, _ = protect(table, rule, 5)
    hidden = protected["n"].isna().to_numpy().reshape(3, 3)
    assert hidden[0, 0]
    assert (hidden.sum(axis=0) != 1).all() and (hidden.sum(axis=1) != 1).all()
    assert scan(protected, rule, 5) == []


def test_complement_of_a_total_is_protected() -> None:
    table = pd.DataFrame({"n": [47, 30], "total": [49, 49]})  # 49 - 47 names two units
    rule = TableRule(counts=("n", "total"), complements=(("n", "total"),), statistics={"n": ()})
    protected, report = protect(table, rule, 5)
    assert protected["n"].isna().tolist() == [True, False] and report.complement == 1


def test_quantile_needs_units_on_each_side() -> None:
    table = pd.DataFrame({"n": [9, 10, 40], "median": [3.0, 4.0, 5.0], "maximum": [90.0, 80.0, 70.0]})
    rule = TableRule(counts=("n",), quantiles=(("n", ("median",)),), drop=("maximum",))
    protected, report = protect(table, rule, 5)
    assert protected["median"].isna().tolist() == [True, False, False] and report.quantile == 1
    assert "maximum" not in protected.columns  # extremes never leave
    assert any("must not be exported" in p for p in scan(table, rule, 5))


def test_quasi_identifiers_aggregated() -> None:
    """Small categories are merged before anything is withheld (PV-2)."""
    rule = TableRule(
        counts=("n", "total"),
        merges=(Merge("category", "n", ("group",), (), (("share", "total", 100.0),)),),
        partitions=RULE.partitions, statistics={"n": ("share",)})
    protected, report = protect(_table(), rule, 5)
    assert report.merged_categories == 2 and report.withheld_cells == 0
    other = protected[protected["category"] == OTHER].set_index("group")
    assert other["n"].to_dict() == {"all": 18, "a": 13, "b": 5}
    assert np.isclose(other.loc["a", "share"], 100 * 13 / 33)  # the share is recomputed
    # The same categories are merged in every group: no difference between groups gives one back.
    for _, part in protected.groupby("group"):
        assert set(part["category"]) == {"y", "z", OTHER}
    assert part["n"].sum() == 42  # nothing is lost
    assert scan(protected, rule, 5) == []


def test_merge_grows_until_the_merged_cell_is_large_enough() -> None:
    table = pd.DataFrame({"group": ["a"] * 4, "category": list("wxyz"), "n": [1, 2, 6, 40],
                          "total": [49] * 4})
    rule = TableRule(counts=("n",), merges=(Merge("category", "n", ("group",)),))
    protected, _ = protect(table, rule, 5)
    assert protected.set_index("category")["n"].to_dict() == {"z": 40, OTHER: 9}


@pytest.mark.parametrize("seed", range(25))
def test_gate_on_random_tables(seed: int) -> None:
    """Whatever the counts, the protected table passes the independent scan."""
    rng = np.random.default_rng(seed)
    groups, categories = int(rng.integers(2, 6)), int(rng.integers(2, 7))
    cells = rng.choice([0, 1, 2, 3, 4, 5, 6, 9, 20, 60], size=(groups, categories))
    table = pd.DataFrame({"group": np.repeat([f"g{i}" for i in range(groups)], categories),
                          "category": [f"c{j}" for j in range(categories)] * groups,
                          "n": cells.ravel()})
    table["total"] = table.groupby("group")["n"].transform("sum")
    table["share"] = 100 * table["n"] / table["total"].where(table["total"] > 0)
    rule = TableRule(counts=("n", "total"), complements=(("n", "total"),),
                     partitions=(Partition("n", ("group",)), Partition("n", ("category",))),
                     statistics={"n": ("share",), "total": ("n", "share")})
    for chosen in (rule, TableRule(counts=rule.counts, partitions=rule.partitions,
                                   statistics=rule.statistics,
                                   merges=(Merge("category", "n", ("group",), (),
                                                 (("share", "total", 100.0),)),))):
        protected, _ = protect(table, chosen, 5)
        assert scan(protected, chosen, 5) == []
        shown = pd.to_numeric(protected["n"], errors="coerce").dropna()
        assert not shown.between(1, 4).any()


# ------------------------------------------------------------------- the exports


def test_no_cell_below_threshold_in_exports(product_exports: ExportBundle,
                                            small_exports: ExportBundle) -> None:
    for bundle in (product_exports, small_exports):
        assert scan_exports(bundle.run_dir / "exports") == []
        for name, item in bundle.tables.items():
            written = pd.read_csv(bundle.run_dir / "exports" / "tables" / f"{name}.csv")
            for column in item.rule.counts:
                values = pd.to_numeric(written[column], errors="coerce").dropna()
                assert not values.between(1, bundle.min_cell - 1).any(), (name, column)
    assert small_exports.withheld_cells > product_exports.withheld_cells > 0


def test_scan_catches_a_tampered_export(product_exports: ExportBundle, tmp_path: Path) -> None:
    """The scan reads the files: a small cell put back by hand is found."""
    import shutil

    copy = tmp_path / "exports"
    shutil.copytree(product_exports.run_dir / "exports", copy)
    assert scan_exports(copy) == []
    path = copy / "tables" / "cohort_composition.csv"
    table = pd.read_csv(path)
    table.loc[0, "n"] = 3
    table.to_csv(path, index=False)
    html = copy / "report_en.html"
    html.write_text(re.sub(r'(<td class="num">)\d[\d ]*(</td>)', r"\g<1>2\g<2>",
                           html.read_text(encoding="utf-8")), encoding="utf-8")
    (copy / "tables" / "extra.csv").write_text("n\n1\n", encoding="utf-8")
    problems = scan_exports(copy)
    assert any(p.startswith("cohort_composition.csv") for p in problems)
    assert any(p.startswith("report_en.html") for p in problems)
    assert any("not in the manifest" in p for p in problems)
    assert scan_exports(tmp_path / "absent") != []


def test_unit_level_data_never_exported(product_exports: ExportBundle, product_run: Run) -> None:
    exports = product_exports.run_dir / "exports"
    identifier = re.compile(r"SU\d{4}")
    names = pd.read_csv(product_run.out / "store" / "segments.csv")["study_id"]
    assert identifier.match(names.iloc[0])
    for path in exports.rglob("*"):
        if path.suffix in {".csv", ".json", ".html"}:
            content = path.read_text(encoding="utf-8")
            assert not identifier.search(content), path.name
            assert "exemple-synthetique" not in content
    assert not {p.name for p in (exports / "tables").iterdir()} & {
        "segments.csv", "projection.csv", "document_topics.csv", "study_table.csv"}


def test_manifest_lists_every_file_with_its_hash(product_exports: ExportBundle) -> None:
    import hashlib

    exports = product_exports.run_dir / "exports"
    manifest = json.loads((exports / "manifest.json").read_text(encoding="utf-8"))
    on_disk = {p.relative_to(exports).as_posix() for p in exports.rglob("*") if p.is_file()}
    assert on_disk == set(manifest["files"]) | {"manifest.json"}
    for name, digest in manifest["files"].items():
        assert hashlib.sha256((exports / name).read_bytes()).hexdigest() == digest
    assert manifest["min_cell"] == 5 and manifest["withheld_cells"] == product_exports.withheld_cells
    assert all("rule" in entry and "gate" in entry for entry in manifest["tables"].values())


def test_no_cell_below_threshold_in_llm_input(product_exports: ExportBundle,
                                              small_exports: ExportBundle) -> None:
    """Released findings are the only input a language model will receive (milestone 4)."""
    for bundle in (product_exports, small_exports):
        stored = json.loads((bundle.run_dir / "exports" / "findings.json").read_text(encoding="utf-8"))
        for finding in stored["findings"]:
            for s in finding["statistics"]:
                assert not is_small(s["numerator_n"], 5) and not is_small(s["denominator_n"], 5)
                if s["numerator_n"] is not None and s["denominator_n"] is not None:
                    assert not is_small(s["denominator_n"] - s["numerator_n"], 5)
                assert not (s["suppressed"] and s["value"] is not None)


def test_release_refuses_an_unprotected_finding(product_exports: ExportBundle) -> None:
    finding = json.loads(json.dumps(product_exports.findings[0]))
    finding["statistics"][0].update(numerator_n=3, denominator_n=40, suppressed=False, value=7.5)
    with pytest.raises(DisclosureError, match="not withheld"):
        release_findings([finding], 5)
    finding = json.loads(json.dumps(product_exports.findings[0]))
    finding["disclosure"]["checked"] = False
    with pytest.raises(DisclosureError, match="not applied"):
        release_findings([finding], 5)


def test_sentence_is_withheld_with_its_figures(small_exports: ExportBundle,
                                               product_exports: ExportBundle) -> None:
    """A sentence never states a figure that the minimum cell rule withholds."""
    for bundle in (small_exports, product_exports):
        for finding in bundle.findings:
            quoted_small = re.search(r"(?<![\w.,])[1-4] (units|unités)\b",
                                     finding["statement"]["text"]["en"])
            assert not quoted_small, finding["id"]
            if finding["statement"]["withheld"]:
                assert finding["statement"]["text"]["en"] == WITHHELD_STATEMENT[0]
                assert finding["statement"]["text"]["fr"] == WITHHELD_STATEMENT[1]


def test_segments_not_exported_without_a_retained_structure(small_exports: ExportBundle) -> None:
    assert not small_exports.structure_retained
    assert not {"profile_shares", "cohort_composition", "segment_stock"} & set(small_exports.tables)
    assert {"k_selection", "stability"} <= set(small_exports.tables)


def test_export_needs_findings(pack: Pack, tmp_path: Path) -> None:
    with pytest.raises(DisclosureError, match="analyse"):
        build_exports(tmp_path, pack)


def test_every_count_column_of_a_rule_is_protected() -> None:
    """A rule that names a statistic's count must list that count among the counts."""
    for spec in TABLES:
        for count in spec.rule.statistics:
            assert count in spec.rule.counts or not spec.rule.counts, spec.name
        for _, total in spec.rule.complements:
            assert total in spec.rule.counts, spec.name
