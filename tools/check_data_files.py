#!/usr/bin/env python3
"""Repository guard: reject data files outside the reserved directories.

Rule (docs/PROJECT_BRIEF.md, "Data you will and will not see"): the only data
files that may ever be committed are synthetic data and public aggregate
outputs. Header-only source templates are tolerated in one directory and are
checked to really be header-only.

Standard library only, so it runs before any dependency is installed.

Usage:
    python tools/check_data_files.py            # check files tracked by git
    python tools/check_data_files.py --staged   # check the staging area

Exit status 0 when clean, 1 otherwise. Prints paths only, never file content.
"""
from __future__ import annotations

import re
import subprocess
import sys
import zipfile
from pathlib import PurePosixPath

# Extensions treated as data containers.
DATA_EXTENSIONS = {
    ".csv", ".tsv", ".xlsx", ".xlsm", ".xls", ".xlsb", ".ods",
    ".parquet", ".feather", ".arrow", ".orc", ".avro",
    ".jsonl", ".ndjson",
    ".sqlite", ".sqlite3", ".db", ".duckdb",
    ".pkl", ".pickle", ".joblib", ".npy", ".npz", ".h5", ".hdf5",
    ".sav", ".dta", ".sas7bdat", ".rds", ".rdata",
}

# Directories where data files are allowed, and why.
ALLOWED_PREFIXES = {
    "reference/replication_package/": "public aggregate outputs and documentation of the thesis",
    "reference/schemas/": "header-only templates of the source files",
    "synthetic/": "synthetic data produced by the PoliSight generator",
    "tests/fixtures/synthetic/": "small synthetic fixtures used by tests",
}

# Names that must never be committed, wherever they are.
FORBIDDEN_NAME_PATTERNS = [
    re.compile(r"confidentiel", re.IGNORECASE),
    re.compile(r"correspondance|correspondence[_-]?table", re.IGNORECASE),
]

# A header-only template may hold at most this many non-empty rows per sheet.
MAX_TEMPLATE_ROWS = 6
ROW_WITH_CELL = re.compile(rb"<row\b[^>]*>(?:(?!</row>).)*?<c\b", re.DOTALL)


def tracked_files(staged: bool) -> list[str]:
    cmd = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z"] if staged \
        else ["git", "ls-files", "-z"]
    out = subprocess.run(cmd, check=True, capture_output=True).stdout
    return [p for p in out.decode("utf-8").split("\0") if p]


def template_row_count(path: str) -> int:
    """Largest number of non-empty rows found in any sheet of an xlsx file."""
    worst = 0
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if name.startswith("xl/worksheets/") and name.endswith(".xml"):
                worst = max(worst, len(ROW_WITH_CELL.findall(z.read(name))))
    return worst


def main(argv: list[str]) -> int:
    problems: list[str] = []
    for path in tracked_files("--staged" in argv):
        posix = PurePosixPath(path)
        for pattern in FORBIDDEN_NAME_PATTERNS:
            if pattern.search(posix.name):
                problems.append(f"{path}: file name matches a forbidden pattern ({pattern.pattern})")
        if posix.suffix.lower() not in DATA_EXTENSIONS:
            continue
        if not any(path.startswith(prefix) for prefix in ALLOWED_PREFIXES):
            problems.append(f"{path}: data file outside the reserved directories")
            continue
        if path.startswith("reference/schemas/"):
            if posix.suffix.lower() != ".xlsx":
                problems.append(f"{path}: only .xlsx templates are accepted in reference/schemas/")
                continue
            try:
                rows = template_row_count(path)
            except (OSError, zipfile.BadZipFile) as exc:
                problems.append(f"{path}: cannot be inspected ({exc.__class__.__name__})")
                continue
            if rows > MAX_TEMPLATE_ROWS:
                problems.append(
                    f"{path}: {rows} non-empty rows in a sheet; a header-only template "
                    f"may hold at most {MAX_TEMPLATE_ROWS}"
                )
    if problems:
        print("Data-file check: FAIL")
        for line in problems:
            print("  - " + line)
        print("Allowed locations for data files:")
        for prefix, reason in ALLOWED_PREFIXES.items():
            print(f"  - {prefix}  ({reason})")
        return 1
    print("Data-file check: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
