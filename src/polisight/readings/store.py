"""Texts and side notes of a run, kept next to it like the decisions on its results (`reviews.json`).

A text is tied to the results it was written from. When one of them changes, or another is accepted for the
same question, the text no longer stands: it is a draft again, and PoliSight's own sentences take its place.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from polisight.readings.template import WORDED
from polisight.validation.review import content_digest

FOLDER = "readings"
STATES = ("draft", "accepted", "edited", "rejected")
MAX_COMMENT = 1000
_LOCK = threading.Lock()        # two people, or a person and the model, may change the same file at once


class ReadingError(ValueError):
    """A text or a note cannot be recorded."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def basis(chosen: list[dict[str, Any]]) -> str:
    """Identity of the results a text was written from."""
    said = sorted((f["id"], content_digest(f)) for f in chosen)
    return hashlib.sha256(json.dumps(said).encode()).hexdigest()[:16]


def _read(run_dir: Path, name: str) -> dict[str, Any]:
    path = run_dir / FOLDER / f"{name}.json"
    found: dict[str, Any] = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return found


def _write(run_dir: Path, name: str, data: dict[str, Any]) -> None:
    (run_dir / FOLDER).mkdir(parents=True, exist_ok=True)
    path = run_dir / FOLDER / f"{name}.json"
    part = path.with_suffix(".part")
    part.write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(part, path)


def load_texts(run_dir: Path) -> dict[tuple[str, str, str], dict[str, Any]]:
    """By question, language and section: the latest text, with what was decided on it."""
    return {(t["question"], t["language"], t["section"]): t for t in _read(run_dir, "texts").get("texts", [])}


def _save(run_dir: Path, texts: dict[tuple[str, str, str], dict[str, Any]]) -> None:
    _write(run_dir, "texts", {"texts": [texts[k] for k in sorted(texts)]})


def save_drafts(run_dir: Path, drafts: list[dict[str, Any]]) -> int:
    """Keep the drafts of a model. A text that a reviewer accepted, and that still stands, is not replaced."""
    with _LOCK:
        texts, kept = load_texts(run_dir), 0
        for draft in drafts:
            key = (draft["question"], draft["language"], draft["section"])
            before = texts.get(key)
            if before and before["state"] in ("accepted", "edited") and before["basis"] == draft["basis"]:
                continue
            texts[key] = {**draft, "state": "draft", "reviewer": "", "at": _now()}
            kept += 1
        _save(run_dir, texts)
    return kept


def decide(run_dir: Path, question: str, language: str, section: str, state: str, reviewer: str, *,
           stands_on: str, claims: list[dict[str, Any]] | None = None, at: str = "",
           origin: dict[str, Any] | None = None) -> dict[str, Any]:
    """Record a reviewer's decision on one section. `claims` are those of an edited text, already checked."""
    if section not in WORDED:
        raise ReadingError("only the sections that a model may word are decided on")
    if state not in STATES[1:]:
        raise ReadingError(f"the decision is one of {STATES[1:]}")
    if not reviewer.strip():
        raise ReadingError("a reviewer is required")
    if (state == "edited") != bool(claims):
        raise ReadingError("an edited text comes with its claims, and only an edited one")
    with _LOCK:
        texts = load_texts(run_dir)
        text = texts.get((question, language, section))
        if text is None:
            raise ReadingError("there is no draft for this section")
        if state != "rejected" and text["basis"] != stands_on:
            raise ReadingError("the results changed since this text was written: draft it again")
        text.pop("from", None)
        text |= {"state": state, "reviewer": reviewer, "at": at or _now(),
                 **({"from": origin} if origin else {})}
        if claims:
            text["claims"] = claims
        _save(run_dir, texts)
    return text


def load_points(run_dir: Path) -> dict[str, dict[str, dict[str, Any]]]:
    return _read(run_dir, "points")


def note_point(run_dir: Path, question: str, point: str, by: str, *, done: bool, comment: str,
               in_report: bool) -> dict[str, Any]:
    if len(comment) > MAX_COMMENT:
        raise ReadingError(f"a comment holds {MAX_COMMENT} characters at most")
    entry = {"done": done, "comment": comment.strip(), "in_report": in_report, "by": by, "at": _now()}
    with _LOCK:
        points = load_points(run_dir)
        points.setdefault(question, {})[point] = entry
        _write(run_dir, "points", points)
    return entry


def carry_points(before: Path, run_dir: Path) -> None:
    """The notes stay with the study: a new run starts with those of the one before it."""
    points = load_points(before)
    if points and not load_points(run_dir):
        _write(run_dir, "points", points)
