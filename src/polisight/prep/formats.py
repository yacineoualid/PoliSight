"""Files of Stata (.dta), SPSS (.sav) and Parquet, read in a process of their own (docs/SPEC_PHASE4.md, 7.1).

These readers are compiled code: a damaged file can stop them short. They run in another process, with a
limit of time and of memory, which gives back what a CSV file of the same data would hold. From there on,
nothing knows which tool wrote the file.

- A code that has a label is replaced by it. A column of numbers where only a few codes have one keeps its
  numbers.
- A value declared as missing in the file becomes missing, and is counted.
- A period of Stata or SPSS is written as a period: 2021-03, 2021-Q1.
- A Parquet column is compared with the counts and the bounds that its writer left in the file. One that
  cannot be read, or does not agree, is named: it is never given with wrong values.
"""

from __future__ import annotations

import datetime as dt
import io
import json
import os
import re
import subprocess
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

FORMATS = {".dta": "Stata", ".sav": "SPSS", ".parquet": "Parquet"}
SECONDS, MEMORY = 300, 4 << 30
_WHOLE = 2**53                 # above it, a number with decimals no longer tells two whole numbers apart
_STATA_PERIODS = {"tm": 12, "tq": 4}
_SPSS_PERIODS = [f"{name}{width}" for name in ("MOYR", "QYR", "WKYR") for width in ("", *range(5, 41))]


class FormatError(ValueError):
    """A file cannot be read. The message names the file and its columns, never a value."""


@dataclass
class Loaded:
    """What a file holds, as a CSV file would give it, and what was done to it. By header."""

    table: pd.DataFrame
    labels: dict[str, str] = field(default_factory=dict)          # the column in words
    missing: dict[str, int] = field(default_factory=dict)         # values declared as missing in the file
    replaced: list[str] = field(default_factory=list)             # codes replaced by their label
    codes_left: dict[str, int] = field(default_factory=dict)      # codes with a label, left among numbers
    unread: dict[str, str] = field(default_factory=dict)          # columns that cannot be read, and why
    rows: int = 0                                                 # of the whole file


# ---- in the other process ----------------------------------------------------------------------------------


def _limit_memory(limit: int) -> None:
    if sys.platform != "win32":
        import resource

        _, hard = resource.getrlimit(resource.RLIMIT_AS)
        resource.setrlimit(resource.RLIMIT_AS, (limit if hard < 0 else min(limit, hard), hard))
        return
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_longlong), ("b", ctypes.c_longlong), ("flags", wintypes.DWORD),
                    ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", wintypes.DWORD),
                    ("f", ctypes.c_size_t), ("g", wintypes.DWORD), ("h", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_ulonglong * 6), ("process", ctypes.c_size_t),
                    ("job", ctypes.c_size_t), ("k", ctypes.c_size_t), ("l", ctypes.c_size_t)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job, limits = kernel.CreateJobObjectW(None, None), Extended()
    limits.basic.flags = 0x100                                  # memory of a process of the job
    limits.process = limit
    kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
    kernel.AssignProcessToJobObject(job, kernel.GetCurrentProcess())


def _whole(values: pd.Series) -> pd.Series:
    """Numbers without decimals are written without a point, as they are in a CSV file."""
    if values.dtype.kind == "f":
        filled = values.dropna()
        if len(filled) and (filled % 1 == 0).all() and filled.abs().max() < _WHOLE:
            return values.astype("Int64")
    return values


def _moments(values: pd.Series) -> pd.Series:
    """A date is written as a date, and with its time when it has one."""
    moments = pd.to_datetime(values, errors="coerce")
    if getattr(moments.dt, "tz", None) is not None:
        moments = moments.dt.tz_localize(None)
    filled = moments.dropna()
    day = "%Y-%m-%d" if (filled == filled.dt.normalize()).all() else "%Y-%m-%d %H:%M:%S"
    return moments.dt.strftime(day)


def _is_moment(values: pd.Series) -> bool:
    if values.dtype.kind == "M" or isinstance(values.dtype, pd.DatetimeTZDtype):
        return True
    filled = values.dropna()
    return bool(values.dtype == object and len(filled) and filled.map(lambda v: isinstance(v, dt.date)).all())


def _apply_labels(values: pd.Series, labels: dict[Any, str], header: str, out: Loaded) -> pd.Series:
    present = values.dropna().unique().tolist()
    known = [v for v in present if v in labels]
    if not known:
        return values
    if values.dtype.kind in "fiu" and 2 * len(known) < len(present):
        out.codes_left[header] = len(known)
        return values
    said: dict[Any, str] = {}
    for code, label in labels.items():                      # two codes with one label stay apart
        twice = sum(other.strip() == label.strip() for other in labels.values()) > 1
        said[code] = f"{label.strip()} ({_plain(code)})" if twice else label.strip()
    out.replaced.append(header)
    return values.map(lambda v: v if pd.isna(v) else said.get(v, _plain(v))).astype(object)


def _plain(code: Any) -> str:
    return str(int(code)) if isinstance(code, float) and code.is_integer() else str(code)


def _in_ranges(values: pd.Series, ranges: list[Any]) -> pd.Series:
    found = pd.Series(False, index=values.index)
    for item in ranges:
        low, high = (item["lo"], item["hi"]) if isinstance(item, dict) else (item, item)
        found |= values == low if low == high else (values >= low) & (values <= high)
    return found


def _read_labelled(path: Path, out: Loaded) -> pd.DataFrame:
    """Stata and SPSS: one library reads both, with their labels and their declared missing values."""
    import pyreadstat

    spss = path.suffix.lower() == ".sav"
    options: dict[str, Any] = {"user_missing": True}
    if spss:
        options["extra_date_formats"] = _SPSS_PERIODS
    read = pyreadstat.read_sav if spss else pyreadstat.read_dta
    try:
        table, about = read(str(path), **options)
    except UnicodeDecodeError:                              # an old file that does not say its alphabet
        table, about = read(str(path), encoding="WINDOWS-1252", **options)
    ranges = about.missing_ranges if spss else about.missing_user_values
    done: dict[str, pd.Series] = {}
    for header in table.columns:
        values = table[header]
        if ranges.get(header):
            declared = _in_ranges(values, ranges[header])
            out.missing[header] = int(declared.sum())
            values = values.mask(declared)
            if values.dtype == object and not _is_moment(values):
                values = pd.to_numeric(values)              # the letters of Stata made it a column of text
        values = _apply_labels(values, about.variable_value_labels.get(header) or {}, header, out)
        kind = str(about.original_variable_types.get(header, ""))
        done[header] = _period(values, kind)
        if about.column_names_to_labels.get(header):
            out.labels[header] = str(about.column_names_to_labels[header]).strip()[:300]
    return pd.DataFrame(done, index=table.index)


def _period(values: pd.Series, kind: str) -> pd.Series:
    stata = re.match(r"%-?(tm|tq)", kind)
    if stata and values.dtype.kind in "fiu":
        by_year = _STATA_PERIODS[stata[1]]                  # counted from January 1960
        return values.map(lambda v: v if pd.isna(v) else _named(
            1960 + int(v) // by_year, int(v) % by_year + 1, by_year)).astype(object)
    spss = re.match(r"(MOYR|QYR)", kind)
    if spss and _is_moment(values):
        by_year = 12 if spss[1] == "MOYR" else 4
        return values.map(lambda v: v if pd.isna(v) else _named(
            v.year, (v.month - 1) * by_year // 12 + 1, by_year)).astype(object)
    return values


def _named(year: int, rank: int, by_year: int) -> str:
    return f"{year}-{rank:02d}" if by_year == 12 else f"{year}-Q{rank}"


def _read_parquet(path: Path, out: Loaded) -> pd.DataFrame:
    import fastparquet

    book = fastparquet.ParquetFile(str(path), pandas_nulls=False)
    done: dict[str, pd.Series] = {}
    kept = book.statistics
    for header in book.columns:
        try:
            values = fastparquet.ParquetFile(str(path), pandas_nulls=False).to_pandas(
                columns=[header], index=False)[header]
        except (MemoryError, KeyboardInterrupt):
            raise
        except Exception:                                   # of many types, from the reader
            out.unread[header] = "written in a way that this version cannot read"
            continue
        if isinstance(values.dtype, pd.CategoricalDtype):
            values = values.astype(object)
        filled = values.dropna()
        if len(filled) and filled.map(lambda v: isinstance(v, (list, dict, tuple, set))).any():
            out.unread[header] = "a list in each cell, and not one value"
            continue
        if len(filled) and filled.map(lambda v: isinstance(v, bytes)).all():
            try:
                values = values.map(lambda v: v if pd.isna(v) else v.decode("utf-8"))
            except UnicodeDecodeError:
                out.unread[header] = "bytes, and not text"
                continue
        if not _agrees(values, header, kept):
            out.unread[header] = "what was read does not agree with the counts written in the file"
            continue
        done[header] = values
    return pd.DataFrame(done)


def _agrees(values: pd.Series, header: str, kept: dict[str, dict[str, list[Any]]]) -> bool:
    """Compare a column with what its writer recorded: cells left empty, lowest and highest value."""
    counts = kept.get("null_count", {}).get(header) or [None]
    if all(isinstance(n, int) for n in counts) and int(values.isna().sum()) != sum(counts):
        return False
    if values.dtype.kind not in "biufM" or not values.notna().any():
        return True
    for name, found in (("min", values.min()), ("max", values.max())):
        said = [v for v in kept.get(name, {}).get(header) or [] if v is not None and not pd.isna(v)]
        if not said:
            continue
        bound = min(said) if name == "min" else max(said)
        if values.dtype.kind == "M":
            same = abs(pd.Timestamp(found).tz_localize(None) - pd.Timestamp(bound).tz_localize(None)) \
                < pd.Timedelta(seconds=1)
        else:
            same = abs(float(found) - float(bound)) <= 1e-6 * max(1.0, abs(float(bound)))
        if not same:
            return False
    return True


def _convert(path: Path, rows: int | None) -> tuple[dict[str, Any], pd.DataFrame]:
    out = Loaded(pd.DataFrame())
    table = (_read_parquet if path.suffix.lower() == ".parquet" else _read_labelled)(path, out)
    out.rows = len(table)
    text = []
    for header in list(table.columns):
        values = table[header]
        if _is_moment(values):
            values = _moments(values)
        elif values.dtype.kind in "fiu":
            values = _whole(values)
        elif values.dtype.kind != "b" and not _yes_no(values):
            values = values.map(lambda v: None if pd.isna(v) or str(v) == "" else str(v)).astype(object)
            text.append(str(header))
        table[header] = values
    about = {k: v for k, v in asdict(out).items() if k != "table"}
    about |= {"text": text, "headers": [str(c) for c in table.columns]}
    return about, table.head(rows) if rows else table


def _yes_no(values: pd.Series) -> bool:
    filled = values.dropna()
    return bool(len(filled)) and bool(filled.map(lambda v: isinstance(v, bool)).all())


def main(arguments: list[str]) -> int:
    path, rows = Path(arguments[0]), int(arguments[1])
    _limit_memory(int(arguments[2]))
    try:
        about, table = _convert(path, rows or None)
    except ImportError as exc:
        about, table = {"error": f"the library `{exc.name}` is not installed"}, pd.DataFrame()
    except MemoryError:
        about, table = {"error": "it needs more memory than a file may take"}, pd.DataFrame()
    except Exception as exc:                                # its message could hold a value of the file
        about, table = {"error": f"its content is damaged, or of another kind ({type(exc).__name__})"}, \
            pd.DataFrame()
    sys.stdout.buffer.write(json.dumps(about).encode("utf-8") + b"\n")
    if "error" not in about:
        table.to_csv(sys.stdout.buffer, index=False, lineterminator="\n")
    sys.stdout.buffer.flush()
    return 0


# ---- in PoliSight ------------------------------------------------------------------------------------------


def load(path: Path, *, rows: int | None = None, seconds: int = SECONDS, memory: int = MEMORY) -> Loaded:
    """Read a file in a process of its own. `rows` keeps the first ones; what is counted covers the file."""
    kind = FORMATS[path.suffix.lower()]
    command = [sys.executable, "-I", "-c", "import sys; from polisight.prep.formats import main; "
               "sys.exit(main(sys.argv[1:]))", str(path.resolve()), str(rows or 0), str(memory)]
    quiet: dict[str, Any] = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
    try:
        done = subprocess.run(command, capture_output=True, timeout=seconds, check=False, env={
            **os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1", "PYTHONWARNINGS": "ignore"},
            **quiet)
    except subprocess.TimeoutExpired as exc:
        raise FormatError(f"{path.name} takes more than {seconds} seconds to read: save it as CSV") from exc
    head, _, body = done.stdout.partition(b"\n")
    try:
        about = json.loads(head)
    except ValueError as exc:
        raise FormatError(f"{path.name} cannot be read as a {kind} file: its reader stopped") from exc
    if "error" in about:
        raise FormatError(f"{path.name} cannot be read as a {kind} file: {about['error']}")
    if done.returncode != 0:
        raise FormatError(f"{path.name} cannot be read as a {kind} file: its reader stopped")
    text, headers = about.pop("text"), about.pop("headers")
    if not headers:
        return Loaded(pd.DataFrame(), **about)
    table = pd.read_csv(io.BytesIO(body), header=0, names=headers, dtype=dict.fromkeys(text, "str"),
                        keep_default_na=False, na_values=[""])
    return Loaded(table, **about)


