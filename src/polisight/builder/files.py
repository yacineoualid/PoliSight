"""Uploaded source files: raw data, with identifiers.

They are written under a directory of the instance that the web server never serves, readable by its owner
only. A name is made safe, a type is checked on the content, and nothing is opened but to be read.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from polisight.core.files import create_private

TABLES = {".csv", ".xlsx", ".xls", ".dta", ".sav", ".parquet"}
TEXTS = {".pdf", ".docx", ".html", ".htm", ".txt"}
MAX_BYTES = 200_000_000
# First bytes of the binary formats. Stata: the versions before 13 begin with their number.
_FIRST = {".xls": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",), ".sav": (b"$FL2", b"$FL3"),
          ".parquet": (b"PAR1",),
          ".dta": (b"<stata_dta>", *(bytes([number]) for number in (104, 105, 108, 110, 111, 113, 114, 115)))}
MAX_FILES = 40


class UploadError(ValueError):
    """A file is refused. The message names the file, never its content."""


def safe_name(name: str) -> str:
    """A plain file name: no directory, no accent, no character with a meaning for a shell or a pattern."""
    base = re.split(r"[\\/]", name)[-1]
    stem, dot, suffix = base.rpartition(".")
    plain = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode()
    plain = re.sub(r"[^A-Za-z0-9]+", "_", plain).strip("_")[:80]
    suffix = re.sub(r"[^a-z0-9]", "", suffix.lower())
    if not dot or not plain or f".{suffix}" not in TABLES | TEXTS:
        raise UploadError(f"only {', '.join(sorted(TABLES | TEXTS))} files are accepted")
    return f"{plain}.{suffix}"


def _agrees(suffix: str, start: bytes) -> bool:
    """Whether the first bytes are those of the announced type."""
    if suffix in {".xlsx", ".docx"}:
        return start.startswith(b"PK\x03\x04")
    if suffix == ".pdf":
        return b"%PDF-" in start[:1024]
    if suffix in _FIRST:
        return start.startswith(_FIRST[suffix])
    return b"\x00" not in start


def store(folder: Path, name: str, chunks: Iterable[bytes], *, limit: int = MAX_BYTES) -> dict[str, Any]:
    """Write a file as it was sent. An existing name is refused: a source is never silently replaced."""
    target = folder / safe_name(name)
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    if target.exists():
        raise UploadError(f"{target.name} is already there: delete it first")
    if len([p for p in folder.iterdir() if p.is_file()]) >= MAX_FILES:
        raise UploadError(f"a study holds at most {MAX_FILES} files")
    partial, digest, size, start = target.with_suffix(".part"), hashlib.sha256(), 0, b""
    try:
        with create_private(partial) as out:
            for chunk in chunks:
                size += len(chunk)
                if size > limit:
                    raise UploadError(f"{target.name} is larger than {limit // 1_000_000} MB")
                start = start or chunk
                digest.update(chunk)
                out.write(chunk)
        if size == 0:
            raise UploadError(f"{target.name} is empty")
        if not _agrees(target.suffix, start):
            raise UploadError(f"{target.name}: the content is not that of a {target.suffix} file")
        partial.rename(target)
    finally:
        partial.unlink(missing_ok=True)
    return {"name": target.name, "size": size, "sha256": digest.hexdigest()}


def listed(folder: Path) -> list[dict[str, Any]]:
    """Files with their size and the day they came: what an administrator needs to know of them."""
    if not folder.is_dir():
        return []
    out = []
    for path in sorted(p for p in folder.iterdir() if p.is_file() and not p.name.endswith(".part")):
        stat = path.stat()
        out.append({"name": path.name, "size": stat.st_size,
                    "kind": "table" if path.suffix in TABLES else "text",
                    "at": datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(timespec="seconds")})
    return out


def delete(folder: Path, name: str) -> None:
    """Remove a source file. What a prepared run needs of it is in the run and in its vault."""
    path = folder / safe_name(name)
    if not path.is_file():
        raise UploadError(f"no file {path.name}")
    path.unlink()
