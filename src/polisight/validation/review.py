"""Expert review of findings: the fourth filter (docs/SPEC.md, sections 4.3 and 5.2).

A run is immutable. A reviewer's decisions are stored next to it, in `reviews.json`,
as an append-only history, and are applied when the findings are read. A finding is
validated only when the reviewer accepts or amends it and its first three filters hold.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from polisight.findings.model import Filters, resolve_status

DECISIONS = ("accepted", "amended", "rejected")
NOT_REVIEWABLE = {"rejected", "artefact"}   # kept and shown with their reason, never validated


class ReviewError(ValueError):
    """A review decision cannot be recorded."""


def _path(run_dir: Path) -> Path:
    return run_dir / "reviews.json"


def load_reviews(run_dir: Path) -> dict[str, Any]:
    path = _path(run_dir)
    if not path.is_file():
        return {"decisions": [], "signoff": None}
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _save(run_dir: Path, data: dict[str, Any]) -> None:
    _path(run_dir).write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                              encoding="utf-8")


def released_doc(run_dir: Path) -> dict[str, Any]:
    path = run_dir / "exports" / "findings.json"
    if not path.is_file():
        raise ReviewError(f"{path} is missing: the run has no released findings yet")
    doc: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return doc


def record_review(run_dir: Path, finding_id: str, decision: str, reviewer: str, *, comment: str = "",
                  name: str = "", now: datetime | None = None) -> dict[str, Any]:
    """Record a decision on one released finding. The history is kept; the last decision applies."""
    if decision not in DECISIONS:
        raise ReviewError(f"decision must be one of {DECISIONS}")
    if not reviewer.strip():
        raise ReviewError("a reviewer is required")
    finding = next((f for f in released_doc(run_dir)["findings"] if f["id"] == finding_id), None)
    if finding is None:
        raise ReviewError(f"no finding `{finding_id}` in this run")
    if finding["status"] in NOT_REVIEWABLE:
        raise ReviewError(f"`{finding_id}` is {finding['status']}: it is reported as such and cannot be "
                          "validated")
    if decision == "amended" and not (comment.strip() or name.strip()):
        raise ReviewError("an amendment needs a comment or a new name")
    if len(name) > 80 or len(comment) > 2000:
        raise ReviewError("name or comment too long")
    data = load_reviews(run_dir)
    entry = {"finding": finding_id, "decision": decision, "reviewer": reviewer, "comment": comment.strip(),
             "name": name.strip(), "at": (now or datetime.now(UTC)).isoformat(timespec="seconds")}
    data["decisions"].append(entry)
    data["signoff"] = None      # a new decision reopens the review
    _save(run_dir, data)
    return entry


def sign_off(run_dir: Path, reviewer: str, *, now: datetime | None = None) -> dict[str, Any]:
    """The reviewer states that the review of this run is complete."""
    data = load_reviews(run_dir)
    pending = [f["id"] for f in reviewed_findings(run_dir)["findings"]
               if f["status"] == "candidate"]
    if pending:
        raise ReviewError(f"{len(pending)} findings still await a decision")
    data["signoff"] = {"reviewer": reviewer,
                       "at": (now or datetime.now(UTC)).isoformat(timespec="seconds")}
    _save(run_dir, data)
    signed: dict[str, Any] = data["signoff"]
    return signed


def reviewed_findings(run_dir: Path) -> dict[str, Any]:
    """The released findings of a run with the reviewer's decisions applied."""
    doc = released_doc(run_dir)
    data = load_reviews(run_dir)
    last: dict[str, dict[str, Any]] = {}
    for entry in data["decisions"]:
        last[entry["finding"]] = entry
    for finding in doc["findings"]:
        entry = last.get(finding["id"])
        finding["review"] = entry
        if entry is None or finding["status"] in NOT_REVIEWABLE:
            continue
        finding["filters"]["expert"] = {"status": entry["decision"], "decided_by": entry["reviewer"],
                                        "evidence": [entry["comment"]] if entry["comment"] else []}
        finding["status"] = resolve_status(finding["kind"], Filters.model_validate(finding["filters"]))
        if entry["name"]:
            finding["name"] = entry["name"]
    doc["signoff"] = data["signoff"]
    return doc
