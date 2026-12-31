"""What a source file holds, column by column, without showing a row.

Before the analyst says which columns identify people, only counts and types are given. Frequent values are
given afterwards, for the other columns, at or above the minimum cell. Suggestions are rules that anybody
can read; the analyst decides.
"""

from __future__ import annotations

import csv
import re
import unicodedata
from pathlib import Path
from typing import Any

import pandas as pd

from polisight.prep.formats import FORMATS, FormatError, Loaded, load
from polisight.prep.text import PATTERNS

WORKBOOKS = (".xlsx", ".xls")
SAMPLE = 50_000  # rows read to describe a file
MANY = 0.95  # share of distinct values above which a column may identify a row
TYPES = ("number", "yes_no", "date", "label", "text", "empty")
# Words of a header that announce something personal, in English, French and Arabic.
PERSONAL = re.compile(
    r"\b(?:names?|surnames?|noms?|prenoms?|raison sociale|denomin\w*|phones?|mobiles?|tel(?:ephones?)?"
    r"|e ?mails?|courriels?|address(?:es)?|adresses?|passports?|passeports?|nin|nif|iban|rib|ssn|cin)\b"
    r"|الاسم|اللقب|الهاتف|العنوان", re.IGNORECASE)
# Words that announce a number given to a row: an identifier when nearly every value is different.
NUMBERING = re.compile(r"\b(?:number|numero|identifiant|identifier|matricule|id|code|no)\b|رقم",
                       re.IGNORECASE)
YES, NO = {"yes", "y", "oui", "o", "true", "vrai", "نعم", "1"}, {"no", "n", "non", "false", "faux", "لا", "0"}
PERIOD = re.compile(r"^(?:19|20)\d{2}(?:[-/](?:0?[1-9]|1[0-2]|Q[1-4]|T[1-4]))?$")


class ColumnsError(ValueError):
    """A file cannot be described. Messages hold names and counts, never a value."""


def plain(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", str(text)) if not unicodedata.combining(c))


def variable_name(header: str, taken: set[str]) -> str:
    """A study name from a header: letters, digits and underscores, unique in the file."""
    base = re.sub(r"[^a-z0-9]+", "_", plain(header).lower()).strip("_")[:40] or "column"
    base = f"v_{base}" if base[0].isdigit() else base
    name, number = base, 2
    while name in taken:
        name, number = f"{base}_{number}", number + 1
    taken.add(name)
    return name


def dialect(path: Path) -> dict[str, str]:
    """Separator, decimal mark and encoding of a CSV file."""
    raw = path.read_bytes()[:200_000]
    try:
        text, encoding = raw.decode("utf-8-sig", errors="strict"), "utf-8"
    except UnicodeDecodeError as exc:
        if exc.start > len(raw) - 4:                       # a character cut at the end of the extract
            text, encoding = raw[:exc.start].decode("utf-8-sig"), "utf-8"
        else:
            text, encoding = raw.decode("cp1252", errors="replace"), "cp1252"
    lines = [line for line in text.splitlines()[:50] if line.strip()]
    if not lines:
        raise ColumnsError(f"{path.name} holds no line")
    counts = {sep: len(next(csv.reader([lines[0]], delimiter=sep))) for sep in (",", ";", "\t", "|")}
    separator = max(counts, key=lambda s: counts[s])
    body = "\n".join(lines[1:])
    comma = separator != "," and bool(re.search(r"(?<![\d,])\d+,\d+(?![\d,])", body)) \
        and not re.search(r"(?<![\d.])\d+\.\d+(?![\d.])", body)
    return {"separator": separator, "decimal": "," if comma else ".", "encoding": encoding}


def sheets(path: Path) -> list[str]:
    if path.suffix not in WORKBOOKS:
        return []
    try:
        with pd.ExcelFile(path) as book:
            return [str(name) for name in book.sheet_names]
    except Exception as exc:  # the reader lets errors of zip and XML through, of many types
        raise ColumnsError(f"{path.name} cannot be read as a workbook ({type(exc).__name__})") from exc


def read(path: Path, sheet: str | None = None, skip_rows: int = 0) -> pd.DataFrame:
    """The beginning of a table, as the preparation will read it."""
    return _read(path, sheet, skip_rows)[0]


def _read(path: Path, sheet: str | None, skip_rows: int) -> tuple[pd.DataFrame, Loaded | None]:
    if path.suffix not in FORMATS:
        return _plain_table(path, sheet, skip_rows), None
    if skip_rows:
        raise ColumnsError(f"{path.name} has no line above its headers")
    try:
        loaded = load(path, rows=SAMPLE)
    except FormatError as exc:
        raise ColumnsError(str(exc)) from exc
    return loaded.table, loaded


def _plain_table(path: Path, sheet: str | None, skip_rows: int) -> pd.DataFrame:
    try:
        if path.suffix in WORKBOOKS:
            return pd.read_excel(path, sheet_name=sheet or 0, nrows=SAMPLE, skiprows=skip_rows)
        how = dialect(path)
        return pd.read_csv(path, sep=how["separator"], decimal=how["decimal"], encoding=how["encoding"],
                           nrows=SAMPLE, skiprows=skip_rows)
    except ColumnsError:
        raise
    except Exception as exc:
        raise ColumnsError(f"{path.name} cannot be read as a table ({type(exc).__name__})") from exc


def _type(values: pd.Series) -> str:
    filled = values.dropna()
    if filled.empty:
        return "empty"
    words = {str(v).strip().lower().removesuffix(".0") for v in filled.unique()[:50]}
    if len(words) <= 2 and words <= YES | NO and filled.nunique() <= 2:
        return "yes_no"
    if pd.to_numeric(filled, errors="coerce").notna().mean() > 0.95:
        return "number"
    if pd.api.types.is_datetime64_any_dtype(filled):
        return "date"
    sample = filled.astype(str).head(500)
    if sample.str.match(r"^\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}(?:[ T].*)?$").mean() > 0.95:
        return "date"
    return "text" if sample.str.split().str.len().mean() > 6 else "label"


def _words(filled: pd.Series) -> dict[str, str]:
    """How yes and no are written, when it is not 1 and 0. Both come from a closed list of words."""
    said = {str(v).strip() for v in filled.unique()}
    yes = [w for w in said if w.lower() in YES - {"1"}]
    no = [w for w in said if w.lower() in NO - {"0"}]
    return {"yes": yes[0], "no": no[0]} if len(yes) == len(no) == 1 else {}


def describe(path: Path, sheet: str | None = None, skip_rows: int = 0) -> dict[str, Any]:
    """Columns of a file: type, share of empty cells, number of distinct values, and what each may be. A file
    of Stata, SPSS or Parquet also gives its columns in words, and what was done to their values."""
    return _describe(*_read(path, sheet, skip_rows), path, sheet, skip_rows)


def _describe(table: pd.DataFrame, loaded: Loaded | None, path: Path, sheet: str | None, skip_rows: int
              ) -> dict[str, Any]:
    if table.empty or not len(table.columns):
        if loaded is not None and loaded.unread:
            raise ColumnsError(f"{path.name}: this version can read none of its columns. Save it as CSV")
        raise ColumnsError(f"{path.name} holds no row")
    rows, taken, out = len(table), set[str](), []
    repeated = [str(h) for h in table.columns if str(h).startswith("Unnamed:")]
    for header in table.columns:
        if str(header) in repeated and table[header].isna().all():
            continue
        values, kind = table[header], _type(table[header])
        filled = values.dropna()
        share = filled.nunique() / len(filled) if len(filled) else 0.0
        contact = filled.astype(str).head(2000)
        # A date or a large amount has the digits of a telephone number: the header tells them apart.
        found = [name for name in ("email", "phone") if len(contact) and kind in ("label", "text")
                 and contact.str.contains(PATTERNS[name]).mean() > 0.5]
        words = re.sub(r"[_\-.()/]+", " ", plain(str(header)))
        different = share > MANY and len(filled) >= 20 and kind != "date" and not (
            kind == "number" and (pd.to_numeric(filled, errors="coerce") % 1).gt(0).any())
        personal, numbering = bool(PERSONAL.search(words)), bool(NUMBERING.search(words))
        reasons = [*found, *(["personal"] if personal else []), *(["numbering"] if numbering else []),
                   *(["unique"] if different else [])]
        direct = bool(found) or (personal and kind != "yes_no") or (
            different and (numbering or kind in ("label", "text")))
        period = kind in ("number", "label", "date") and len(filled) > 0 and bool(
            filled.astype(str).str.removesuffix(".0").head(500).str.match(PERIOD).mean() > 0.95)
        out.append({
            "header": str(header), "name": variable_name(str(header), taken), "type": kind,
            "empty_pct": round(100 * float(values.isna().mean()), 1), "distinct": int(filled.nunique()),
            "period": period, "identifier": "direct" if direct else "none", "reasons": reasons,
            **(_words(filled) if kind == "yes_no" else {}), **(_said(str(header), loaded) if loaded else {})})
    return {"file": path.name, "sheet": sheet, "skip_rows": skip_rows,
            "rows": rows, "complete": rows < SAMPLE, "columns": out,
            "unread": [{"header": h, "reason": why} for h, why in loaded.unread.items()] if loaded else [],
            **(dialect(path) if path.suffix == ".csv" else {})}


def _said(header: str, loaded: Loaded) -> dict[str, Any]:
    """What the file says of a column. Counts and the words of its author, never a value."""
    return {"label": loaded.labels.get(header, ""), "declared_missing": loaded.missing.get(header, 0),
            "labelled": header in loaded.replaced, "codes_left": loaded.codes_left.get(header, 0)}


def frequent(path: Path, sheet: str | None, headers: list[str], min_cell: int, skip_rows: int = 0,
             ) -> dict[str, dict[str, Any]]:
    """Frequent values of the columns that the analyst declared not to identify anybody: labels given to at
    least `min_cell` rows, quartiles of numbers. A column whose content looks like a contact detail, or whose
    values are nearly all different, is not shown whatever was declared."""
    table, loaded = _read(path, sheet, skip_rows)
    described = {c["header"]: c for c in _describe(table, loaded, path, sheet, skip_rows)["columns"]}
    table.columns = [str(c) for c in table.columns]
    out: dict[str, dict[str, Any]] = {}
    for header in headers:
        column = described.get(header)
        if column is None:
            raise ColumnsError(f"{path.name} has no column with this header")
        if column["identifier"] == "direct" or column["type"] in ("text", "empty"):
            out[header] = {"shown": False}
            continue
        filled = table[header].dropna()
        if column["type"] == "number" and column["distinct"] > 12:
            numbers = pd.to_numeric(filled, errors="coerce").dropna()
            quartiles = [float(q) for q in numbers.quantile([0.25, 0.5, 0.75])] if len(numbers) >= 20 else []
            out[header] = {"shown": bool(quartiles), "quartiles": [round(q, 4) for q in quartiles]}
            continue
        counts = filled.astype(str).str.strip().value_counts()
        kept = counts[counts >= min_cell].head(15)
        out[header] = {"shown": True,
                       "values": [{"value": str(k)[:80], "rows": int(v)} for k, v in kept.items()],
                       "others": int((~counts.index.isin(kept.index)).sum())}
    return out
