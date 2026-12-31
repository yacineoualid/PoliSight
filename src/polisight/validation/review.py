"""Expert review of findings: the fourth filter (docs/SPEC.md, sections 4.3 and 5.2).

A run is immutable. A reviewer's decisions are stored next to it, in `reviews.json`,
as an append-only history, and are applied when the findings are read. A finding is
validated only when the reviewer accepts or amends it and its first three filters hold.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from polisight.findings.model import Diagnostic, Filters, resolve_status
from polisight.validation.checklist import checklist_problems, clean

DECISIONS = ("accepted", "amended", "rejected")
NOT_REVIEWABLE = {"rejected", "artefact", "not_credible"}   # kept and shown, never validated


class ReviewError(ValueError):
    """A review decision cannot be recorded."""


def content_digest(finding: dict[str, Any]) -> str:
    """What a reviewer read. A method that runs again may give the same number to another result."""
    said = {"kind": finding["kind"], "text": finding["statement"].get("text"),
            "subject": finding.get("subject")}
    return hashlib.sha256(json.dumps(said, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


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
                  name: str = "", checklist: dict[str, Any] | None = None,
                  now: datetime | None = None, origin: dict[str, Any] | None = None) -> dict[str, Any]:
    """Record a decision on one released finding. The history is kept; the last decision applies. `origin`
    names the computer of a decision that came in an answer (`polisight.exchange`)."""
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
    if decision != "rejected" and unassessed(finding):
        raise ReviewError(f"`{finding_id}` cannot be accepted yet: {unassessed(finding)}")
    effect = finding.get("family") == "impact"
    if finding.get("family") in {"simulation", "cost", "document", "qualitative"} and name.strip():
        raise ReviewError("this kind of result is not renamed; use the comment")
    if effect and name.strip():
        raise ReviewError("an effect is not renamed; an amendment narrows its reading in the comment")
    if effect and decision != "rejected":
        missing = checklist_problems(checklist or {})
        if missing:
            raise ReviewError(f"an effect is accepted with its checklist answered; missing: "
                              f"{', '.join(missing)}")
    data = load_reviews(run_dir)
    entry: dict[str, Any] = {"finding": finding_id, "decision": decision, "reviewer": reviewer,
                             "comment": comment.strip(), "name": name.strip(),
                             "content": content_digest(finding),
                             "at": (now or datetime.now(UTC)).isoformat(timespec="seconds")}
    if effect and decision != "rejected":
        entry["checklist"] = clean(checklist or {})
    if origin:
        entry["from"] = origin
    data["decisions"].append(entry)
    data["signoff"] = None      # a new decision reopens the review
    _save(run_dir, data)
    return entry


def unassessed(finding: dict[str, Any]) -> str:
    """Why no decision can validate a finding yet: a check before the expert's is still to be made. Empty
    otherwise. The sign-off does not wait for such a finding: it stays a candidate, and says why."""
    for name in ("statistical", "robustness", "interpretability"):
        state = finding["filters"][name]
        if state["status"] == "pending":
            return str((state["evidence"] or [f"the {name} filter is pending"])[0])
    return ""


def reopen(run_dir: Path) -> None:
    """New findings reopen a review that was signed off."""
    data = load_reviews(run_dir)
    if data["signoff"] is not None:
        data["signoff"] = None
        _save(run_dir, data)


def _signatures(decisions: list[dict[str, Any]], finding_id: str) -> tuple[int, bool]:
    """Reviewers whose last decision accepts the finding, and whether one of them rejects it."""
    last = {e["reviewer"]: e["decision"] for e in decisions if e["finding"] == finding_id}
    return sum(d in {"accepted", "amended"} for d in last.values()), "rejected" in last.values()


def _analysts_file(run_dir: Path) -> Path:
    return run_dir / "analysts.json"


def add_analyst(run_dir: Path, name: str) -> None:
    """Remember who worked on the analysis of a run: who started it, who ran the methods of the plan."""
    names = sorted({*analysts(run_dir, locked=False), name.strip()} - {""})
    _analysts_file(run_dir).write_text(json.dumps({"names": names}, ensure_ascii=False) + "\n",
                                       encoding="utf-8")


def analysts(run_dir: Path, *, locked: bool = True) -> set[str]:
    """People who worked on the analysis, the author of the locked plan included."""
    path, names = _analysts_file(run_dir), set()
    if path.is_file():
        names |= set(json.loads(path.read_text(encoding="utf-8"))["names"])
    lock = run_dir / "evaluation" / "plan.lock.json"
    if locked and lock.is_file():
        names.add(str(json.loads(lock.read_text(encoding="utf-8"))["lock"]["by"]))
    return {name.strip() for name in names if name.strip()}


def _same_person(run_dir: Path, findings: list[dict[str, Any]], decisions: list[dict[str, Any]]
                 ) -> dict[str, Any] | None:
    """Accepted results that nobody but their analyst has reviewed. None when there is none.

    One person may analyse and review on their own computer; every report then says so. A decision signed by
    the analyst's own installation counts as theirs, whatever name it carries."""
    known = {name.casefold(): name for name in analysts(run_dir)}
    accepted = [f["id"] for f in findings if f["status"] == "validated"]
    people: set[str] = set()
    alone = []
    for finding in findings:
        if finding["status"] != "validated":
            continue
        last = {e["reviewer"].strip(): e for e in decisions if e["finding"] == finding["id"]}
        signed = {name: e for name, e in last.items() if e["decision"] in {"accepted", "amended"}}
        if signed and all(name.casefold() in known or (e.get("from") or {}).get("own")
                          for name, e in signed.items()):
            alone.append(finding["id"])
            people |= set(signed)
    return {"people": sorted(people), "findings": alone, "accepted": len(accepted)} if alone else None


def _elsewhere(findings: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Who decided from another computer on results that are shown, and the code of that computer. It does
    not say that they are independent: PoliSight does not know."""
    found: dict[tuple[str, str], int] = {}
    for finding in findings:
        origin = (finding.get("review") or {}).get("from")
        if origin and not origin["own"] and finding["status"] in {"validated", "rejected"}:
            key = (finding["review"]["reviewer"], origin["code"])
            found[key] = found.get(key, 0) + 1
    return [{"name": name, "code": code, "results": n} for (name, code), n in sorted(found.items())]


def sign_off(run_dir: Path, reviewer: str, *, now: datetime | None = None) -> dict[str, Any]:
    """The reviewer states that the review of this run is complete."""
    data = load_reviews(run_dir)
    pending = [f["id"] for f in reviewed_findings(run_dir)["findings"]
               if f["status"] == "candidate" and not unassessed(f)]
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
        if entry is not None and entry.get("content", content_digest(finding)) != content_digest(finding):
            entry = None  # the decision was made on another text: it does not carry over
        finding["review"] = entry
        if entry is None or finding["status"] in NOT_REVIEWABLE:
            continue
        finding["filters"]["expert"] = {"status": entry["decision"], "decided_by": entry["reviewer"],
                                        "evidence": [entry["comment"]] if entry["comment"] else []}
        impact = finding.get("impact")
        if impact is not None:
            needed = int(doc.get("impact_signatures", 1))
            now_ = content_digest(finding)
            signed, refused = _signatures(
                [e for e in data["decisions"] if e.get("content", now_) == now_], finding["id"])
            finding["signatures"] = {"given": signed, "needed": needed}
            if refused:
                finding["filters"]["expert"]["status"] = "rejected"
            elif signed < needed:
                finding["filters"]["expert"]["status"] = "pending"
        block = impact or finding.get("simulation") or finding.get("cost") or finding.get("qualitative")
        checks = [Diagnostic.model_validate(d) for d in block["diagnostics"]] if block else None
        finding["status"] = resolve_status(finding["kind"], Filters.model_validate(finding["filters"]),
                                           checks)
        if entry["name"]:
            finding["name"] = entry["name"]
    _unsupported_costs(doc["findings"])
    doc["signoff"] = data["signoff"]
    _review_took_place(doc)
    doc["same_person"] = _same_person(run_dir, doc["findings"], data["decisions"])
    doc["elsewhere"] = _elsewhere(doc["findings"])
    return doc


def _review_took_place(doc: dict[str, Any]) -> None:
    """The limit "expert review has not taken place" stops being true of a result once somebody decided on
    it, and of the study once the review is signed off."""
    pending = {item["id"] for item in doc.get("limits", []) if item.get("raised_by") == "validation"}
    for finding in doc["findings"]:
        if finding["status"] != "candidate":
            finding["limits"] = [name for name in finding["limits"] if name not in pending]
    if doc["signoff"] is not None:
        doc["limits"] = [item for item in doc.get("limits", []) if item["id"] not in pending]


def _unsupported_costs(findings: list[dict[str, Any]]) -> None:
    """A cost result falls with the effect it rests on: a reviewer who takes back the acceptance of an
    effect takes back what was built on it."""
    accepted = {f["id"] for f in findings if f["status"] == "validated"}
    for finding in findings:
        lost = sorted(set((finding.get("cost") or {}).get("rests_on", [])) - accepted)
        if lost and finding["status"] in {"candidate", "validated"}:
            finding["status"] = "not_credible"
            finding["reason"] = f"the effect it rests on is not validated: {', '.join(lost)}"
