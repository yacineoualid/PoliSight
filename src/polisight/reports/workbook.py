"""Tables taken away: an Excel workbook, or one table as CSV (docs/SPEC_PHASE4.md, section 7.2).

What leaves is what the screen shows: tables that passed the disclosure gate, and the results that the reader
may see. The first sheet says what they are worth. A text is always written as a text: a cell that begins with
`=` is never a formula.
"""

from __future__ import annotations

import io
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE, Cell
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from polisight import __version__
from polisight.disclosure.gate import WITHHELD
from polisight.readings.rules import mention, pick
from polisight.reports.strings import text as said

LONGEST_CELL = 32_000
T: dict[str, tuple[str, str]] = {
    "about": ("About this file", "À propos de ce fichier"),
    "results": ("Results", "Résultats"),
    "study": ("Study", "Étude"),
    "run": ("Run", "Exécution"),
    "made": ("Date of the run", "Date de l'exécution"),
    "taken": ("Taken from PoliSight on", "Extrait de PoliSight le"),
    "review": ("Review", "Relecture"),
    "signed": ("Reviewed. Signed off by {name} on {date}", "Relu. Signé par {name} le {date}"),
    "open": ("Not reviewed: these results have not been signed off",
             "Non relu : la relecture de ces résultats n'est pas signée"),
    "min_cell": ("Minimum cell", "Effectif minimal"),
    "min_cell_is": ("No cell describes fewer than {n} units", "Aucune cellule ne décrit moins de {n} unités"),
    "withheld_cells": ("Withheld cells", "Cellules masquées"),
    "withheld_is": ("{n}, in the tables of this file. They read \"{word}\"",
                    "{n}, dans les tableaux de ce fichier. On y lit « {word} »"),
    "tables": ("Tables", "Tableaux"),
    "version": ("Version", "Version"),
    "id": ("Result", "Résultat"),
    "status": ("Status", "Statut"),
    "questions": ("Questions", "Questions"),
    "statement": ("What it says", "Ce qu'il dit"),
    "read_with": ("To be read with it", "À lire avec lui"),
    "reviewer": ("Decided by", "Décidé par"),
    "validated": ("accepted by a reviewer", "accepté par un relecteur"),
    "candidate": ("not reviewed", "non relu"),
    "not_credible": ("not credible: it failed its checks", "non crédible : il a échoué à ses vérifications"),
    "rejected": ("rejected", "rejeté"),
    "artefact": ("artefact of a method", "artefact d'une méthode"),
}


def t(key: str, lang: str, **values: object) -> str:
    return T[key][1 if lang == "fr" else 0].format(**values)


@dataclass
class About:
    """What a reader who has only this file needs to know."""

    study: str
    run: int
    run_id: str
    made: str
    min_cell: int
    signoff: dict[str, Any] | None
    notes: list[str] = field(default_factory=list)          # same person, another computer


def _write(cell: Cell, value: Any) -> None:
    """A number as a number, anything else as a text that a spreadsheet does not compute."""
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        cell.value = ILLEGAL_CHARACTERS_RE.sub("", str(value))[:LONGEST_CELL]
        cell.data_type = "s"
        cell.quotePrefix = str(cell.value)[:1] in "=+-@"    # also when somebody edits the cell
    else:
        cell.value = value


def _rows(sheet: Worksheet, rows: list[list[Any]], widths: list[int]) -> None:
    for i, row in enumerate(rows, start=1):
        for j, value in enumerate(row, start=1):
            cell = sheet.cell(row=i, column=j)
            _write(cell, value.item() if hasattr(value, "item") else value)
            cell.alignment = Alignment(vertical="top", wrap_text=j <= len(widths) and widths[j - 1] > 40)
    for j, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(j)].width = width


def _header(sheet: Worksheet) -> None:
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    sheet.freeze_panes = "A2"


def _name(wanted: str, taken: set[str]) -> str:
    """The name of a sheet: 31 characters at most, each one once."""
    base = re.sub(r"[\[\]:*?/\\']", " ", wanted).strip()[:31] or "table"
    name, number = base, 2
    while name.casefold() in taken:
        name, number = f"{base[:27]} {number}", number + 1
    taken.add(name.casefold())
    return name


def _named(cells: str) -> set[str]:
    return {name.strip() for name in cells.split(";") if name.strip()}


def withheld_count(table: pd.DataFrame) -> int:
    if WITHHELD not in table.columns:
        return 0
    return int(table[WITHHELD].fillna("").astype(str).map(lambda s: len(_named(s))).sum())


def _shown(table: pd.DataFrame, word: str) -> list[list[Any]]:
    """The table as on screen: a withheld cell says so, and the column that names them goes."""
    columns = [c for c in table.columns if c != WITHHELD]
    hidden = [_named(s) for s in table[WITHHELD].fillna("").astype(str)] if WITHHELD in table.columns \
        else [set[str]() for _ in range(len(table))]
    rows: list[list[Any]] = [list(columns)]
    for (_, row), gone in zip(table[columns].iterrows(), hidden, strict=True):
        rows.append([word if c in gone else row[c] for c in columns])
    return rows


def workbook(about: About, tables: dict[str, pd.DataFrame], findings: list[dict[str, Any]] | None, lang: str,
             at: datetime) -> bytes:
    """One sheet about the file, one with the results when they are given, and one by table."""
    word, taken = said("withheld", lang), set[str]()
    book = Workbook()
    first = book.active
    assert isinstance(first, Worksheet)
    first.title = _name(t("about", lang), taken)
    names = {name: _name(name.replace("_", " "), taken | {t("results", lang).casefold()}) for name in tables}
    taken |= {n.casefold() for n in names.values()}
    state = t("open", lang) if about.signoff is None else t(
        "signed", lang, name=about.signoff["reviewer"], date=str(about.signoff["at"])[:10])
    count = sum(withheld_count(table) for table in tables.values())
    _rows(first, [
        [t("study", lang), about.study], [t("run", lang), f"{about.run} ({about.run_id})"],
        [t("made", lang), about.made[:10]], [t("taken", lang), at.date().isoformat()],
        [t("review", lang), state], *[["", note] for note in about.notes],
        [t("min_cell", lang), t("min_cell_is", lang, n=about.min_cell)],
        [t("withheld_cells", lang), t("withheld_is", lang, n=count, word=word)],
        *[[t("tables", lang) if i == 0 else "", name] for i, name in enumerate(names.values())],
        [t("version", lang), f"PoliSight {__version__}"]], [26, 100])
    for row in first.iter_rows(max_col=1):
        row[0].font = Font(bold=True)
    if findings is not None:
        sheet = book.create_sheet(t("results", lang))
        heads = ("id", "status", "questions", "statement", "read_with", "reviewer")
        _rows(sheet, [[t(k, lang) for k in heads], *[_result(f, lang) for f in findings]],
              [10, 24, 12, 90, 60, 20])
        _header(sheet)
    for name, table in tables.items():
        sheet = book.create_sheet(names[name])
        rows = _shown(table, word)
        _rows(sheet, rows, [min(40, max(10, 2 + max(len(str(row[j])) for row in rows[:200])))
                            for j in range(len(rows[0]))])
        _header(sheet)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _result(finding: dict[str, Any], lang: str) -> list[Any]:
    review = finding.get("review") or {}
    return [finding["id"], t(finding["status"], lang) if finding["status"] in T else finding["status"],
            ", ".join(finding.get("questions") or []), pick(finding["statement"]["text"], lang),
            mention(finding, lang), review.get("reviewer", "")]


def csv_of(table: pd.DataFrame) -> bytes:
    """One table as CSV, with the mark that makes a spreadsheet read its accents."""
    safe = table.copy()
    for name in safe.columns:
        if safe[name].dtype.kind not in "iufb":
            safe[name] = safe[name].map(
                lambda v: f"'{v}" if isinstance(v, str) and v[:1] in tuple("=+-@\t\r") else v)
    return safe.to_csv(index=False, lineterminator="\n").encode("utf-8-sig")


def tables_of(run_dir: Path, names: list[str] | None = None) -> dict[str, pd.DataFrame]:
    """The exported tables of a run, in the order of their names."""
    listed = json.loads((run_dir / "exports" / "manifest.json").read_text(encoding="utf-8"))["tables"]
    wanted = sorted(listed) if names is None else [n for n in names if n in listed]
    return {name: pd.read_csv(run_dir / "exports" / "tables" / f"{name}.csv") for name in wanted}
