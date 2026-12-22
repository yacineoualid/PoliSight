"""Source audit and restructuring (§5.3.1 and §5.3.2, step 1).

Sources are read-only. Only the columns that the pack names are kept: every
other column is dropped here and counted in the journal.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from polisight.core.pack import SourceSpec
from polisight.prep.ops import Context


class SourceError(ValueError):
    """A source file is missing or does not have the declared structure."""


class Workbooks:
    """Opens each workbook once, even when several sources read its sheets."""

    def __init__(self) -> None:
        self._open: dict[Path, pd.ExcelFile] = {}

    def get(self, path: Path) -> pd.ExcelFile:
        if path not in self._open:
            self._open[path] = pd.ExcelFile(path)
        return self._open[path]

    def close(self) -> None:
        for book in self._open.values():
            book.close()
        self._open.clear()


def find_source_file(spec: SourceSpec, data_dir: Path) -> Path:
    matches = sorted({p for pattern in spec.file.patterns for p in data_dir.glob(pattern)})
    if len(matches) != 1:
        raise SourceError(
            f"expected exactly one file matching {spec.file.patterns} in the data directory, "
            f"found {len(matches)}"
        )
    return matches[0]


def _read_raw(spec: SourceSpec, path: Path, books: Workbooks) -> pd.DataFrame:
    positional = spec.header.mode == "positional"
    if path.suffix.lower() == ".csv":
        try:
            return pd.read_csv(path, header=None if positional else 0, skiprows=spec.header.skip_rows,
                               sep=spec.file.separator, decimal=spec.file.decimal,
                               encoding=spec.file.encoding)
        except UnicodeDecodeError as exc:
            raise SourceError(f"{path.name} is not written in {spec.file.encoding}: declare its "
                              "`encoding` in the pack") from exc
    book = books.get(path)
    sheet = spec.file.sheet if spec.file.sheet is not None else 0
    if isinstance(sheet, str) and sheet not in book.sheet_names:
        raise SourceError(f"sheet `{sheet}` not found in the workbook of a declared source")
    if positional:
        return pd.read_excel(book, sheet_name=sheet, header=None, skiprows=spec.header.skip_rows)
    return pd.read_excel(book, sheet_name=sheet, skiprows=spec.header.skip_rows)


def read_source(spec: SourceSpec, data_dir: Path, books: Workbooks, ctx: Context) -> pd.DataFrame:
    """Read one source, audit it, and keep the whitelisted columns under their study names."""
    path = find_source_file(spec, data_dir)
    raw = _read_raw(spec, path, books)
    ctx.audit("raw_columns", int(raw.shape[1]))

    if spec.drop_unnamed_columns:
        ghost = [c for c in raw.columns if str(c).startswith("Unnamed")]
        cells = int(raw[ghost].notna().sum().sum()) if ghost else 0
        raw = raw.drop(columns=ghost)
        ctx.audit("ghost_columns", len(ghost))
        ctx.log(
            "ingest",
            "drop_unnamed_columns",
            "unnamed columns purged after counting their non-empty cells",
            ghost_columns=len(ghost),
            non_empty_cells_in_ghost_columns=cells,
            columns_after=int(raw.shape[1]),
        )
    if spec.drop_empty_rows:
        before = len(raw)
        raw = raw.dropna(how="all").reset_index(drop=True)
        ctx.log("ingest", "drop_empty_rows", "empty rows dropped",
                rows_before=before, rows_after=len(raw))
    ctx.audit("rows", len(raw))

    out = pd.DataFrame(index=raw.index)
    for name, column in spec.columns.items():
        if column.position is not None:
            if column.position >= raw.shape[1]:
                raise SourceError(f"column position {column.position} is beyond the sheet width")
            out[name] = raw.iloc[:, column.position]
        else:
            if column.source not in raw.columns:
                raise SourceError(f"declared header not found for study column `{name}`")
            out[name] = raw[column.source]
    for group, presence in spec.presence_groups.items():
        found = [
            header
            for header in raw.columns
            if str(header) not in presence.exclude
            and any(
                (m.contains in str(header))
                if m.case_sensitive
                else (m.contains.lower() in str(header).lower())
                for m in presence.match
            )
        ]
        for i, header in enumerate(found):
            out[f"{group}__{i}"] = raw[header].notna()
    ctx.log(
        "ingest",
        "whitelist",
        "declared columns kept, all others dropped at ingestion",
        columns_in_source=int(raw.shape[1]),
        columns_kept=int(out.shape[1]),
        rows=len(out),
        header_mode_positional=int(spec.header.mode == "positional"),
    )
    return out
