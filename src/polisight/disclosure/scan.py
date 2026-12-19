"""Independent scan of the finished exports (docs/SPEC.md, section 10.1, "Disclosure").

It reads what was written, not what was meant: the CSV tables against the rules of the
manifest, the findings file, and every table of the HTML and Word reports. An empty list
means that no cell below the minimum cell size was found.
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

import pandas as pd

from polisight.disclosure.export import DisclosureError, release_findings
from polisight.disclosure.gate import Partition, TableRule, scan

NUMBER = re.compile(r"^\d[\d\s]*$")


def _rule(spec: dict[str, Any]) -> TableRule:
    return TableRule(
        counts=tuple(spec["counts"]),
        complements=tuple((a, b) for a, b in spec["complements"]),
        partitions=tuple(Partition(p["count"], tuple(p["by"]),
                                   tuple(p["total"]) if p["total"] else None)
                         for p in spec["partitions"]),
        statistics={k: tuple(v) for k, v in spec["statistics"].items()},
        quantiles=tuple((c, tuple(columns)) for c, columns in spec["quantiles"]),
        drop=tuple(spec["drop"]),
    )


class _Tables(HTMLParser):
    """Tables of an HTML report: rows of cell texts, and the columns marked as counts."""

    def __init__(self) -> None:
        super().__init__()
        self.tables: list[tuple[list[int], list[list[str]]]] = []
        self._cell: list[str] | None = None
        self._column = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            self.tables.append(([], []))
        elif tag == "tr" and self.tables:
            self.tables[-1][1].append([])
            self._column = 0
        elif tag in {"td", "th"} and self.tables:
            self._cell = []
            if tag == "th" and ("data-kind", "count") in attrs:
                self.tables[-1][0].append(self._column)

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"} and self._cell is not None and self.tables:
            self.tables[-1][1][-1].append("".join(self._cell).strip())
            self._cell = None
            self._column += 1


def _small_counts(rows: list[list[str]], count_columns: list[int], min_cell: int,
                  where: str) -> list[str]:
    problems = []
    for r, row in enumerate(rows[1:], start=1):
        for column in count_columns:
            cell = row[column] if column < len(row) else ""
            if NUMBER.match(cell) and 0 < int(re.sub(r"\s", "", cell)) < min_cell:
                problems.append(f"{where}, row {r}, column {column}: count below {min_cell}")
    return problems


def scan_exports(exports: Path) -> list[str]:
    """Problems found in an `exports/` directory; empty when it may be handed over."""
    manifest_path = exports / "manifest.json"
    if not manifest_path.is_file():
        return ["no manifest: the export was not produced by the disclosure gate"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    min_cell = int(manifest["min_cell"])
    problems: list[str] = []

    listed = {f"tables/{name}.csv" for name in manifest["tables"]}
    for path in sorted((exports / "tables").glob("*.csv")):
        if f"tables/{path.name}" not in listed:
            problems.append(f"{path.name}: a table that is not in the manifest")
    for name, entry in manifest["tables"].items():
        table = pd.read_csv(exports / "tables" / f"{name}.csv")
        problems += [f"{name}.csv: {p}" for p in scan(table, _rule(entry["rule"]), min_cell)]

    try:
        stored = json.loads((exports / "findings.json").read_text(encoding="utf-8"))
        release_findings(stored["findings"], min_cell)
    except DisclosureError as exc:
        problems.append(f"findings.json: {exc}")

    for html_path in sorted(exports.glob("report_*.html")):
        parser = _Tables()
        parser.feed(html_path.read_text(encoding="utf-8"))
        for i, (count_columns, rows) in enumerate(parser.tables):
            problems += _small_counts(rows, count_columns, min_cell, f"{html_path.name} table {i}")
        docx_path = html_path.with_suffix(".docx")
        if docx_path.is_file():
            from docx import Document

            tables = Document(str(docx_path)).tables
            if len(tables) != len(parser.tables):
                problems.append(f"{docx_path.name}: not the same tables as {html_path.name}")
                continue
            for i, (table, (count_columns, _)) in enumerate(zip(tables, parser.tables, strict=True)):
                rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
                problems += _small_counts(rows, count_columns, min_cell,
                                          f"{docx_path.name} table {i}")
    return problems
