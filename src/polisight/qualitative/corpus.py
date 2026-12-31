"""Contributions: answers to an open question, interviews, submissions.

Zone A. Contact details and declared names are removed when they are read; this does not make free text
anonymous, so the text never leaves this directory: only codes and counts do.

    qualitative/contributions.jsonl    number, respondent group, language, text
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from polisight.core.datasets import DatasetSpec
from polisight.library.extract import KINDS, DocumentError, read_document
from polisight.prep.formats import FORMATS, FormatError, load
from polisight.prep.text import ORDER, strip_contact_details, strip_names

DIRECTORY = "qualitative"
TABLES = {".csv", ".xlsx", ".xls", *FORMATS}
MAX_GROUPS = 30


class QualitativeError(ValueError):
    """Messages hold counts and names of variables, never a text."""


@dataclass(frozen=True)
class Contribution:
    id: str  # C-00001: rank in the corpus, not the identifier of the source file
    dataset: str
    group: str
    language: str
    text: str


def folder(run_dir: Path) -> Path:
    return run_dir / DIRECTORY


def _table(path: Path, spec: DatasetSpec) -> pd.DataFrame:
    kind = path.suffix.lower()
    if kind in FORMATS:
        try:
            table = load(path).table.astype("string").fillna("")
        except FormatError as exc:
            raise QualitativeError(str(exc)) from exc
    else:
        read = pd.read_csv if kind == ".csv" else pd.read_excel
        table = read(path, dtype=str, keep_default_na=False)
    missing = sorted(set(spec.columns.values()) - set(table.columns))
    if missing:
        raise QualitativeError(f"{path.name}: no column {missing}")
    return table.rename(columns={header: name for name, header in spec.columns.items()})


def read_contributions(name: str, spec: DatasetSpec, files: list[Path], data_dir: Path,
                       ) -> tuple[list[Contribution], dict[str, int]]:
    """Contributions of a declared corpus, contact details and names removed, and what was removed."""
    listed = sorted({p for pattern in spec.names for p in data_dir.glob(pattern) if p.is_file()})
    if spec.names and not listed:
        raise QualitativeError(f"dataset `{name}`: the list of names it declares is not in the data "
                               "directory")
    names = [line.strip() for path in listed for line in path.read_text(encoding="utf-8").splitlines()]
    raw: list[tuple[str, str, str, str]] = []  # identifier, group, language, text
    key, text = spec.one("contribution_id"), spec.one("text")
    if text is not None:
        wrong = [p.name for p in files if p.suffix.lower() not in TABLES]
        if wrong:
            raise QualitativeError(f"dataset `{name}`: {len(wrong)} files are not tables "
                                   f"({', '.join(sorted(TABLES))})")
        for path in files:
            for row in _table(path, spec).to_dict("records"):
                group, language = (str(row[v]).strip() if (v := spec.one(role)) else ""
                                   for role in ("respondent_group", "language"))
                raw.append((str(row[key]), group, language, str(row[text])))
        identifiers = [r[0] for r in raw]
        if len(set(identifiers)) != len(identifiers):
            raise QualitativeError(f"dataset `{name}`: two contributions have the same identifier")
    else:
        for path in files:
            if path.suffix.lower() not in KINDS:
                raise QualitativeError(f"dataset `{name}` declares no `text` column, and {path.name} is not "
                                       "a document")
            try:
                raw.append((path.stem, "", "", "\n".join(b.text for b in read_document(path).blocks)))
            except DocumentError as exc:
                raise QualitativeError(str(exc)) from exc
    counts = {"files": len(files), "contributions": 0, "empty": 0, "contact_details_removed": 0,
              "names_removed": 0}
    out: list[Contribution] = []
    for _, group, language, body in sorted(raw, key=lambda r: r[0]):
        paragraphs = []
        for part in body.split("\n"):
            clean, removed = strip_contact_details(part, ORDER)
            clean, renamed = strip_names(clean, names)
            counts["contact_details_removed"] += removed
            counts["names_removed"] += renamed
            if clean:
                paragraphs.append(clean)
        if not paragraphs:
            counts["empty"] += 1
            continue
        out.append(Contribution(f"C-{len(out) + 1:05d}", name, re.sub(r"\s+", " ", group),
                                language.lower(), "\n".join(paragraphs)))
    counts["contributions"] = len(out)
    for label, values in (("respondent_group", {c.group for c in out}),
                          ("language", {c.language for c in out})):
        if len(values) > MAX_GROUPS:
            raise QualitativeError(f"dataset `{name}`: `{label}` has {len(values)} values: this is not a "
                                   "grouping, and it could identify people")
    return out, counts


def write_contributions(run_dir: Path, contributions: list[Contribution]) -> None:
    folder(run_dir).mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(asdict(c), ensure_ascii=False, sort_keys=True) for c in contributions]
    (folder(run_dir) / "contributions.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_contributions(run_dir: Path) -> list[Contribution]:
    path = folder(run_dir) / "contributions.jsonl"
    if not path.is_file():
        return []
    return [Contribution(**json.loads(line)) for line in path.read_text(encoding="utf-8").splitlines()]


def corpus_hash(run_dir: Path) -> str:
    path = folder(run_dir) / "contributions.jsonl"
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""


def read_json(path: Path) -> dict[str, Any]:
    return dict(json.loads(path.read_text(encoding="utf-8"))) if path.is_file() else {}


def write_json(path: Path, content: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(content, ensure_ascii=False, indent=1, sort_keys=True)
    path.write_text(body + "\n", encoding="utf-8")
