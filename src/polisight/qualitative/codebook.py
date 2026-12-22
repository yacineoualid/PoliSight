"""Codebook: a closed list of codes, each defined, approved by a person before any coding.

    qualitative/codebook_draft.yaml    what the model proposed, for a person to rewrite
    qualitative/codebook.json          the version in force: codes, hash, who approved it and when
    qualitative/codebooks/<hash>.json  every version that was approved
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from polisight.library.passages import normal
from polisight.qualitative.corpus import QualitativeError, folder, load_contributions, read_json, write_json

QUOTED_WORDS = 6  # words in a row shared with a contribution: a quotation, not a definition


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Code(_Model):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]{1,39}$")
    label: dict[str, str]
    definition: str = Field(min_length=10, max_length=600)
    include: str = Field(default="", max_length=600)
    exclude: str = Field(default="", max_length=600)
    # Stay with the contributions (zone A): they may be quotations. The model reads them, no report does.
    examples: list[str] = Field(default=[], max_length=5)

    @field_validator("label")
    @classmethod
    def _named(cls, value: dict[str, str]) -> dict[str, str]:
        if not value.get("en", "").strip() or any(len(v) > 80 for v in value.values()):
            raise ValueError("a label has an English form, of 80 characters at most")
        return value


class Codebook(_Model):
    codes: list[Code] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def _unique(self) -> Codebook:
        ids = [c.id for c in self.codes]
        if len(set(ids)) != len(ids):
            raise ValueError("two codes have the same identifier")
        return self

    @property
    def hash(self) -> str:
        body = json.dumps(self.model_dump(), ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(body.encode("utf-8")).hexdigest()


def read_codebook(path: Path) -> Codebook:
    try:
        return Codebook.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (yaml.YAMLError, ValidationError, OSError) as exc:
        detail = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:4]) \
            if isinstance(exc, ValidationError) else type(exc).__name__
        raise QualitativeError(f"{path.name} is not a codebook: {detail}") from exc


def _runs(text: str) -> set[tuple[str, ...]]:
    words = re.findall(r"\w+", normal(text))
    return {tuple(words[i:i + QUOTED_WORDS]) for i in range(len(words) - QUOTED_WORDS + 1)}


def approve(run_dir: Path, path: Path, by: str) -> dict[str, Any]:
    """Approve a codebook written or corrected by a person. Labels and definitions are printed in
    reports, so they may not repeat a contribution; the notes and the examples stay in zone A."""
    if not by.strip():
        raise QualitativeError("say who approves the codebook")
    contributions = load_contributions(run_dir)
    if not contributions:
        raise QualitativeError("this run holds no contribution")
    codebook = read_codebook(path)
    said: set[tuple[str, ...]] = set().union(*(_runs(c.text) for c in contributions))
    for code in codebook.codes:
        for name, text in (("label", " / ".join(code.label.values())), ("definition", code.definition)):
            if _runs(text) & said:
                raise QualitativeError(
                    f"code `{code.id}`: its {name} repeats {QUOTED_WORDS} words in a row of a contribution; "
                    "write it in your own words (a quotation can stand in `examples`)")
    entry = {"hash": codebook.hash, "approved_by": by.strip(),
             "at": datetime.now(UTC).isoformat(timespec="seconds"), **codebook.model_dump()}
    write_json(folder(run_dir) / "codebooks" / f"{codebook.hash[:16]}.json", entry)
    write_json(folder(run_dir) / "codebook.json", entry)
    return entry


def approved(run_dir: Path) -> tuple[Codebook, dict[str, Any]] | None:
    """The codebook in force and its approval; None when no person has approved one."""
    entry = read_json(folder(run_dir) / "codebook.json")
    if not entry.get("approved_by"):
        return None
    codebook = Codebook(codes=entry["codes"])
    if codebook.hash != entry["hash"]:
        raise QualitativeError("the codebook was changed after its approval: approve it again")
    return codebook, entry
