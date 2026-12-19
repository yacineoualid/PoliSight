"""Replication table: published values against values obtained on the author's data.

Prints aggregates only. Counts under the minimum cell are shown as "<5"; their
comparison is still made on the exact values.
"""

from __future__ import annotations

import csv
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from polisight.core.pack import Pack
from polisight.prep.pipeline import PipelineError, prepare


@dataclass
class Row:
    target: str
    published: Any
    obtained: Any
    status: str  # PASS, FAIL or INFO


def _row(target: str, published: Any, obtained: Any) -> Row:
    return Row(target, published, obtained, "PASS" if published == obtained else "FAIL")


def mask(value: Any, min_cell: int) -> str:
    """Text of a count for display: small non-zero counts are not shown."""
    if isinstance(value, int | float) and not isinstance(value, bool) and 0 < value < min_cell:
        return f"<{min_cell}"
    return "n/a" if value is None else str(value)


def replication_rows(pack: Pack, data_dir: Path) -> list[Row]:
    """Run the preparation in replication mode in a temporary directory and compare."""
    if pack.replication is None or pack.replication.targets is None:
        raise PipelineError("this pack has no replication targets")
    with pack.resolve(pack.replication.targets).open(encoding="utf-8") as fh:
        targets = yaml.safe_load(fh)
    with tempfile.TemporaryDirectory(prefix="polisight-replicate-") as tmp:
        result = prepare(pack, data_dir, Path(tmp) / "run", Path(tmp) / "vault", mode="replication")
    checkpoints = result.journal.checkpoints
    rows: list[Row] = []

    published_spaces = [targets["matrices"]["space1"], targets["matrices"]["space2"]]
    for (name, matrix), published in zip(result.spaces.items(), published_spaces, strict=False):
        rows.append(_row(f"space `{name}`: rows", published["rows"], int(matrix.shape[0])))
        rows.append(_row(f"space `{name}`: columns", published["cols"], int(matrix.shape[1])))
    rows.append(_row("cells set to the neutral value",
                     targets["matrices"]["neutralised_cells"]["value"],
                     result.summary["neutralised_cells"]))
    rows.append(_row("study table columns after whitelist",
                     targets["matrices"]["whitelist_columns"]["after"],
                     result.summary["study_table_columns"]))
    rows.append(_row("documents in the text corpus", targets["text"]["documents"]["value"],
                     result.summary["documents"]))

    if pack.replication.audit_file:
        with pack.resolve(pack.replication.audit_file).open(encoding="utf-8", newline="") as fh:
            published_audit = {(r["base"], r["point_de_controle"]): int(r["valeur"])
                               for r in csv.DictReader(fh)}
        for item in pack.replication.audit_map:
            rows.append(_row(f"audit: {item.base} / {item.point}",
                             published_audit.get((item.base, item.point)),
                             checkpoints.get(item.checkpoint)))

    # Cohort counts: the published ones sum to one unit less than the population
    # (docs/SPEC.md, D7 and Q9), so they are reported and not judged.
    if pack.cohort is not None and "population" in targets:
        found = result.study_table[pack.cohort.variable].value_counts()
        for year, published in targets["population"]["cohorts"].items():
            rows.append(Row(f"cohort {year}: units", published, int(found.get(year, 0)), "INFO"))
        rows.append(Row("units without a cohort", None,
                        int(result.study_table[pack.cohort.variable].isna().sum()), "INFO"))
    return rows


def format_table(rows: list[Row], min_cell: int) -> str:
    width = max(len(r.target) for r in rows)
    lines = [f"{'target':<{width}}  {'published':>10}  {'obtained':>10}  status",
             "-" * (width + 32)]
    for r in rows:
        lines.append(f"{r.target:<{width}}  {mask(r.published, min_cell):>10}  "
                     f"{mask(r.obtained, min_cell):>10}  {r.status}")
    judged = [r for r in rows if r.status != "INFO"]
    passed = sum(r.status == "PASS" for r in judged)
    lines.append("-" * (width + 32))
    informative = len(rows) - len(judged)
    lines.append(f"{passed} of {len(judged)} targets pass"
                 + (f"; {informative} reported for information" if informative else ""))
    return "\n".join(lines)
