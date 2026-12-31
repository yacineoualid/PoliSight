"""Zone C: the tables and findings that may leave the analysis store.

`build_exports` reads the aggregate results of a run, passes each table through the
disclosure gate with the rule declared here, checks the outcome with the independent
scan, and writes `exports/tables/*.csv`, `exports/findings.json` and
`exports/manifest.json`. A table that the scan does not clear is not written.

The rules below describe tables that the engine itself produces; nothing here depends
on a study.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from polisight.core.pack import Pack
from polisight.disclosure.gate import GateReport, Merge, Partition, TableRule, is_small, protect, scan
from polisight.evaluation.plan import deviations, run_lock


class DisclosureError(RuntimeError):
    """An export was stopped because it would have disclosed a small cell."""


@dataclass(frozen=True)
class TableSpec:
    name: str
    source: str  # file stem in results/ (or `audit`); `*` stands for a suffix
    rule: TableRule
    prepare: Callable[[pd.DataFrame], pd.DataFrame] | None = None


def _rows(statistic: str | tuple[str, ...], drop: tuple[str, ...] = ()) -> Callable[[pd.DataFrame],
                                                                                    pd.DataFrame]:
    wanted = (statistic,) if isinstance(statistic, str) else statistic

    def prepare(table: pd.DataFrame) -> pd.DataFrame:
        return table[table["statistic"].isin(wanted)].drop(columns=["statistic", *drop])
    return prepare


def _attrition_shares(table: pd.DataFrame) -> pd.DataFrame:
    """Shares of matched and unmatched units, with the count each share stands for.

    The attrition table holds shares only, already empty where the cell was small; such a
    cell is given a count of one so that the gate treats it as small.
    """
    part = table[table["statistic"] == "share"].drop(columns=["statistic"]).copy()
    part["cell_n"] = (part["value"] * part["n"]).round().fillna(1).astype(int)
    return part[["link", "group", "n", "variable", "category", "cell_n", "value"]]


def _trend_direction(table: pd.DataFrame) -> pd.DataFrame:
    out = table[["topic", "first_cohort", "last_cohort", "rank_correlation", "steady"]].copy()
    out["direction"] = ["rising" if change > 0 else "falling" if change < 0 else "flat"
                        for change in table["change_points"]]
    return out


THEMES_RULE = TableRule(
    counts=("n", "cell_n"), complements=(("cell_n", "n"),),
    partitions=(Partition("cell_n", ("theme",), ("respondent_group", "all")),
                Partition("n", ("theme",), ("respondent_group", "all"))),
    statistics={"n": ("cell_n", "share_pct"), "cell_n": ("share_pct",)})

TABLES: tuple[TableSpec, ...] = (
    TableSpec("data_quality_audit", "audit", TableRule(counts=("value",))),
    TableSpec("k_selection", "k_selection", TableRule()),
    TableSpec("stability", "stability", TableRule()),
    TableSpec("agreement_between_methods", "triangulation", TableRule(
        counts=("n",), complements=(("matched_one_to_one", "n"), ("matched_row_maxima", "n")))),
    TableSpec("profile_medians", "segment_profiles", TableRule(
        counts=("n", "cell_n"), quantiles=(("cell_n", ("value",)),),
        statistics={"n": ("cell_n", "value"), "cell_n": ("value",)}),
        _rows("median", ("category",))),
    TableSpec("profile_rates", "segment_profiles", TableRule(
        counts=("n", "cell_n"), complements=(("cell_n", "n"),),
        partitions=(Partition("cell_n", ("variable",), ("segment", "all")),),
        statistics={"n": ("cell_n", "value"), "cell_n": ("value",)}),
        _rows("rate_pct", ("category",))),
    TableSpec("profile_shares", "segment_profiles", TableRule(
        counts=("n", "cell_n"), complements=(("cell_n", "n"),),
        merges=(Merge("category", "cell_n", ("segment", "variable"), ("variable",),
                      (("value", "n", 100.0),)),),
        partitions=(Partition("cell_n", ("segment", "variable")),
                    Partition("cell_n", ("variable", "category"), ("segment", "all"))),
        statistics={"n": ("cell_n", "value"), "cell_n": ("value",)}),
        _rows("share_pct")),
    TableSpec("atypical_cases_by_segment", "anomalies_by_segment", TableRule(
        counts=("n", "dbscan", "iforest", "lof", "concordant"),
        partitions=(Partition("concordant"),))),
    TableSpec("atypical_profile_medians", "anomaly_profile", TableRule(
        counts=("n", "numerator_n"), quantiles=(("numerator_n", ("value",)),),
        statistics={"n": ("numerator_n", "value"), "numerator_n": ("value",)}),
        _rows("median")),
    TableSpec("atypical_profile_rates", "anomaly_profile", TableRule(
        counts=("n", "numerator_n"), complements=(("numerator_n", "n"),),
        partitions=(Partition("numerator_n", ("variable",)),),
        statistics={"n": ("numerator_n", "value"), "numerator_n": ("value",)}),
        _rows("rate")),
    TableSpec("cohort_composition", "cohort_composition", TableRule(
        counts=("n", "cohort_n"), complements=(("n", "cohort_n"),),
        partitions=(Partition("n", ("cohort",)), Partition("n", ("segment",))),
        statistics={"n": ("share_pct",), "cohort_n": ("n", "share_pct")})),
    # First and last cohort cells are those of `cohort_composition`: they are not repeated.
    TableSpec("segment_stock", "stock_and_flow", TableRule(
        counts=("stock_n",), partitions=(Partition("stock_n"),),
        statistics={"stock_n": ("stock_share_pct",)},
        drop=("first_cohort", "first_n", "first_share_pct", "last_cohort", "last_n",
              "last_share_pct"))),
    TableSpec("survival_signal_by_cohort", "survival_by_cohort", TableRule(
        counts=("n", "signal_n"), complements=(("signal_n", "n"),),
        statistics={"signal_n": ("rate_pct",), "n": ("signal_n", "rate_pct")})),
    TableSpec("selection_contrast_*", "selection_contrast_*", TableRule(
        counts=("n", "inside_n"), complements=(("inside_n", "n"),),
        partitions=(Partition("inside_n"),),
        statistics={"inside_n": ("coverage_pct", "share_of_subpopulation_pct"),
                    "n": ("inside_n", "coverage_pct", "share_of_population_pct")})),
    TableSpec("enrichment_medians", "attrition", TableRule(
        counts=("n",), quantiles=(("n", ("value",)),), statistics={"n": ("value",)}),
        _rows("median", ("category",))),
    TableSpec("enrichment_shares", "attrition", TableRule(
        counts=("n", "cell_n"), complements=(("cell_n", "n"),),
        partitions=(Partition("cell_n", ("link", "group", "variable")),
                    Partition("cell_n", ("link", "variable", "category"))),
        statistics={"n": ("cell_n", "value"), "cell_n": ("value",)}), _attrition_shares),
    TableSpec("topic_terms", "topic_terms", TableRule()),
    TableSpec("topics_by_cohort", "topics_by_cohort", TableRule(
        counts=("n", "cohort_n"), complements=(("n", "cohort_n"),),
        partitions=(Partition("n", ("cohort",)), Partition("n", ("topic",))),
        statistics={"n": ("share_pct",), "cohort_n": ("n", "share_pct")})),
    # Shares of the first and last cohorts are cells of `topics_by_cohort`: only the
    # direction and its regularity are given here.
    TableSpec("topic_trends", "topic_trends", TableRule(), _trend_direction),
    TableSpec("topics_and_official_categories", "topic_nomenclature", TableRule(
        counts=("n", "top_category_n"), complements=(("top_category_n", "n"),),
        statistics={"top_category_n": ("top_category_share_pct", "top_category"),
                    "n": ("top_category_n", "top_category_share_pct")})),
    # Who would enter and leave under another rule. In a survey the share is weighted and the counts are
    # those of the sample; the cells of one variable still add up to the group.
    TableSpec("simulation_composition_*", "simulation.rule_change/composition_*", TableRule(
        counts=("n", "cell_n"), complements=(("cell_n", "n"),),
        partitions=(Partition("cell_n", ("alternative", "group", "variable")),),
        statistics={"n": ("cell_n", "share_pct"), "cell_n": ("share_pct",)})),
    # Contributions by theme. A contribution can raise several themes: only the groups add up.
    TableSpec("qualitative_themes", "qualitative.themes/themes", THEMES_RULE),
    TableSpec("qualitative_cooccurrence", "qualitative.themes/cooccurrence", TableRule(
        counts=("n_first", "n_second", "cell_n"),
        complements=(("cell_n", "n_first"), ("cell_n", "n_second")),
        statistics={"n_first": ("cell_n",), "n_second": ("cell_n",)})),
)


BY_SEGMENT = {"profile_medians", "profile_rates", "profile_shares", "atypical_cases_by_segment",
              "cohort_composition", "segment_stock", "selection_contrast_*"}


@dataclass
class ExportedTable:
    name: str
    table: pd.DataFrame
    rule: TableRule
    report: GateReport


@dataclass
class ExportBundle:
    run_dir: Path
    min_cell: int
    registry: dict[str, Any]
    tables: dict[str, ExportedTable] = field(default_factory=dict)
    findings: list[dict[str, Any]] = field(default_factory=list)
    limits: list[dict[str, Any]] = field(default_factory=list)
    same_person: dict[str, Any] | None = None       # accepted results that only their analyst reviewed
    elsewhere: list[dict[str, Any]] = field(default_factory=list)  # reviewers on other computers
    journal_steps: dict[str, int] = field(default_factory=dict)
    files: dict[str, str] = field(default_factory=dict)  # relative path -> sha256
    structure_retained: bool = True
    # Set for a report written after the expert review (reports.write_reviewed_reports).
    signoff: dict[str, Any] | None = None
    accepted_texts: list[dict[str, Any]] = field(default_factory=list)
    plan: dict[str, Any] | None = None  # the locked analysis plan of the run, when it has one
    deviations: list[dict[str, Any]] = field(default_factory=list)
    matrix: list[dict[str, Any]] = field(default_factory=list)  # evaluation matrix; empty without questions

    def get(self, name: str) -> pd.DataFrame | None:
        item = self.tables.get(name)
        return None if item is None else item.table

    @property
    def withheld_cells(self) -> int:
        return sum(item.report.withheld_cells for item in self.tables.values())


def release_findings(findings: list[dict[str, Any]], min_cell: int) -> list[dict[str, Any]]:
    """Findings as they may be shown outside the analysis store, or given to a language model.

    Each statistic is checked again: a small numerator, denominator or complement must
    already be withheld. A finding that fails stops the export.
    """
    released = []
    for finding in findings:
        for statistic in finding["statistics"]:
            numerator, denominator = statistic.get("numerator_n"), statistic.get("denominator_n")
            gap = (denominator - numerator if numerator is not None and denominator is not None
                   else None)
            if is_small(numerator, min_cell) or is_small(denominator, min_cell) \
                    or is_small(gap, min_cell):
                raise DisclosureError(f"{statistic['id']}: a cell below {min_cell} is not withheld")
            if statistic["suppressed"] and statistic.get("value") is not None:
                raise DisclosureError(f"{statistic['id']}: withheld statistic still has a value")
        if not finding.get("disclosure", {}).get("checked"):
            raise DisclosureError(f"{finding['id']}: the minimum cell rule was not applied")
        released.append(finding)
    return released


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sources(run_dir: Path, spec: TableSpec) -> list[tuple[str, Path]]:
    folder = run_dir if spec.source == "audit" else run_dir / "results"
    if "*" not in spec.source:
        path = folder / f"{spec.source}.csv"
        return [(spec.name, path)] if path.is_file() else []
    prefix = spec.source.rstrip("*")
    return [(spec.name.rstrip("*") + path.stem[len(Path(prefix).name):], path)
            for path in sorted(folder.glob(f"{prefix}*.csv"))]


def build_exports(run_dir: Path, pack: Pack, *, write: bool = True) -> ExportBundle:
    """Pass every result of a run through the gate and write zone C.

    With `write=False` nothing on disk is touched: the same protected tables and released
    findings are returned in memory (used for the reports written after the expert review).
    """
    findings_path = run_dir / "findings.json"
    if not findings_path.is_file():
        raise DisclosureError("no findings in this run; run `analyse`, or a method with `run`, first")
    min_cell = pack.privacy.min_cell
    registry = json.loads((run_dir / "registry.json").read_text(encoding="utf-8"))
    bundle = ExportBundle(run_dir=run_dir, min_cell=min_cell, registry=registry)

    stored = json.loads(findings_path.read_text(encoding="utf-8"))
    # Tables that describe segments leave only when a segmentation passed its filters.
    bundle.structure_retained = any(
        f["kind"] == "segment_structure" and f["status"] in {"candidate", "validated"}
        for f in stored["findings"])
    for spec in TABLES:
        if spec.name in BY_SEGMENT and not bundle.structure_retained:
            continue
        if spec.name == "topic_terms" and pack.analysis.topics.min_df < min_cell:
            continue  # a term must appear in at least `min_cell` documents to be published
        for name, path in _sources(run_dir, spec):
            try:
                raw = pd.read_csv(path)
            except pd.errors.EmptyDataError:  # a result the analysis did not produce
                continue
            table = spec.prepare(raw) if spec.prepare else raw
            if table.empty:
                continue
            protected, report = protect(table, spec.rule, min_cell)
            problems = scan(protected, spec.rule, min_cell)
            if problems:
                raise DisclosureError(f"table `{name}` not exported: {problems[0]} "
                                      f"({len(problems)} problems)")
            bundle.tables[name] = ExportedTable(name, protected, spec.rule, report)

    bundle.findings = release_findings(stored["findings"], min_cell)
    bundle.limits = stored["limits"]
    lock = run_lock(run_dir)
    bundle.plan = lock.model_dump(mode="json") if lock is not None else None
    bundle.deviations = deviations(run_dir)
    if pack.evaluation.questions:
        # Questions, methods and identifiers of findings: no figure of the data. Written afresh, so that it
        # agrees with the findings exported next to it.
        from polisight.evaluation.matrix import build_matrix
        from polisight.methods.registry import load_registry

        bundle.matrix = build_matrix(pack, load_registry(), run_dir)
    for journal in ("journal.jsonl", "analysis_journal.jsonl"):
        path = run_dir / journal
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                step = json.loads(line)["step"]
                bundle.journal_steps[step] = bundle.journal_steps.get(step, 0) + 1
    if not write:
        return bundle

    exports = run_dir / "exports"
    (exports / "tables").mkdir(parents=True, exist_ok=True)
    for stale in [*(exports / "tables").glob("*.csv"), *exports.glob("report_*"),
                  *exports.glob("evaluation_matrix.csv")]:
        stale.unlink()  # nothing from an earlier export may stay next to the new manifest
    for name, item in bundle.tables.items():
        target = exports / "tables" / f"{name}.csv"
        item.table.to_csv(target, index=False, float_format="%.10g")
        bundle.files[f"tables/{name}.csv"] = _sha256(target)
    if bundle.matrix:
        target = exports / "evaluation_matrix.csv"
        pd.DataFrame(bundle.matrix).to_csv(target, index=False, lineterminator="\n")
        bundle.files[target.name] = _sha256(target)
    target = exports / "findings.json"
    doc = {"study_id": stored["study_id"], "run_id": stored["run_id"], "min_cell": min_cell,
           "findings": bundle.findings, "limits": bundle.limits}
    if pack.review.impact_signatures > 1:
        doc["impact_signatures"] = pack.review.impact_signatures
    target.write_text(json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                      encoding="utf-8")
    bundle.files["findings.json"] = _sha256(target)
    write_manifest(bundle)
    return bundle


def _rule_dict(rule: TableRule) -> dict[str, Any]:
    return {
        "counts": list(rule.counts),
        "complements": [list(pair) for pair in rule.complements],
        "partitions": [{"count": p.count, "by": list(p.by),
                        "total": list(p.total) if p.total else None} for p in rule.partitions],
        "statistics": {k: list(v) for k, v in rule.statistics.items()},
        "quantiles": [[count, list(columns)] for count, columns in rule.quantiles],
        "drop": list(rule.drop),
    }


def write_manifest(bundle: ExportBundle) -> Path:
    """Record what was exported: each file with its hash, each table with what was withheld."""
    manifest = {
        "run_id": bundle.registry["run_id"],
        "study_id": bundle.registry["pack"]["id"],
        "min_cell": bundle.min_cell,
        "files": dict(sorted(bundle.files.items())),
        "tables": {name: {"rule": _rule_dict(item.rule), "gate": item.report.as_dict()}
                   for name, item in sorted(bundle.tables.items())},
        "withheld_cells": bundle.withheld_cells,
    }
    path = bundle.run_dir / "exports" / "manifest.json"
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                    encoding="utf-8")
    return path
