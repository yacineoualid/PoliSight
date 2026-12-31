"""Evidence along the theory of change (docs/SPEC_PHASE4.md, section 5).

On a step, results are placed by rule, through its indicator. On a link, a person says what an accepted result
means for it, and a reviewer accepts or rejects that. The state of a link follows from what was accepted, as
one word of a closed list: there is no count, no average and no score, and nothing here measures an effect.

A run keeps the history in `evaluation/theory.json`. Nothing in it is ever changed: what is added applies.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from polisight.core.evaluation import TheoryOfChange, link_id
from polisight.core.pack import Pack
from polisight.evaluation.plan import DIRECTORY
from polisight.llm.lint import causal_issues, labelling_issues
from polisight.validation.review import content_digest

FILE = "theory.json"
SAYS = ("supports", "against", "unsettled")
STATES = ("unexamined", "contradicted", "mixed", "unsettled", "supported")     # what a reader needs first
STEPS = ("measured", "undetected", "described", "not_credible", "unmeasured")
LANGUAGES = ("en", "fr")
MAX_WHY = 600
PLACED = ("id", "target", "finding", "says", "why", "by", "at", "content")
_LOCK = threading.Lock()


class TheoryError(ValueError):
    """The evidence cannot be recorded. The message says why."""


@dataclass(frozen=True)
class Evidence:
    """What somebody said that a result means for a link, or for a factor outside the policy."""

    id: str
    target: str
    finding: str
    says: str
    why: dict[str, str]  # by language
    by: str
    at: str
    content: str  # digest of the result as it read then
    state: str = "waiting"  # waiting accepted rejected withdrawn fallen
    reviewer: str = ""
    comment: str = ""
    code: str = ""  # of the computer that decided, when the decision came in an answer
    own: bool = False  # and whether it is the analyst's own


@dataclass
class View:
    """The theory of a study with its evidence, as it stands."""

    links: dict[str, str] = field(default_factory=dict)  # link -> state
    factors: dict[str, str] = field(default_factory=dict)
    steps: dict[str, dict[str, Any]] = field(default_factory=dict)  # node -> state and results
    evidence: list[Evidence] = field(default_factory=list)
    alone: list[str] = field(default_factory=list)  # accepted by whoever wrote them

    @property
    def examined(self) -> bool:
        """Whether a reviewer has accepted something. Before that, a report shows the theory as declared."""
        return any(e.state == "accepted" for e in self.evidence)

    def on(self, target: str, *states: str) -> list[Evidence]:
        wanted = states or ("accepted",)
        return [e for e in self.evidence if e.target == target and e.state in wanted]


# ---- the history ------------------------------------------------------------------------------------------


def _path(run_dir: Path) -> Path:
    return run_dir / DIRECTORY / FILE


def _events(run_dir: Path) -> list[dict[str, Any]]:
    path = _path(run_dir)
    return list(json.loads(path.read_text(encoding="utf-8"))["events"]) if path.is_file() else []


def events_of(run_dir: Path) -> list[dict[str, Any]]:
    """The history as it was written: what was placed, decided on and withdrawn."""
    return _events(run_dir)


def digest_of(event: dict[str, Any]) -> str:
    """What a reviewer read of a piece of evidence."""
    said = [event[name] for name in ("target", "finding", "says", "why", "content")]
    return hashlib.sha256(json.dumps(said, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


def _add(run_dir: Path, event: dict[str, Any], at: datetime | None) -> None:
    events = [*_events(run_dir), {**event, "at": (at or datetime.now(UTC)).isoformat(timespec="seconds")}]
    path = _path(run_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps({"events": events}, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                    encoding="utf-8")
    os.replace(part, path)


def _listed(events: list[dict[str, Any]], findings: dict[str, dict[str, Any]]) -> list[Evidence]:
    """Every piece of evidence with what was last decided on it. It falls with its result."""
    out: dict[str, dict[str, Any]] = {}
    for event in events:
        if event["kind"] == "placed":
            out[event["id"]] = {k: event[k] for k in PLACED}
        elif event["kind"] == "decided":
            origin = event.get("from") or {}
            out[event["id"]] |= {"state": event["decision"], "reviewer": event["by"],
                                 "comment": event["comment"], "code": origin.get("code", ""),
                                 "own": bool(origin.get("own"))}
        else:
            out[event["id"]] |= {"state": "withdrawn"}
    found = []
    for item in out.values():
        finding = findings.get(item["finding"])
        stands = finding is not None and finding["status"] == "validated" \
            and content_digest(finding) == item["content"]
        if not stands and item.get("state", "waiting") in ("waiting", "accepted"):
            item["state"] = "fallen"
        found.append(Evidence(**item))
    return found


# ---- what follows by rule ----------------------------------------------------------------------------------


def state_of(accepted: list[Evidence]) -> str:
    said = {e.says for e in accepted}
    if not said:
        return "unexamined"
    if {"supports", "against"} <= said:
        return "mixed"
    return "supported" if "supports" in said else "contradicted" if "against" in said else "unsettled"


def _about(finding: dict[str, Any], names: set[str]) -> bool:
    impact = finding.get("impact") or {"estimand": {}}
    return impact["estimand"].get("outcome") in names and not (finding.get("subject") or {}).get("subgroup")


def _step(node: Any, pack: Pack, findings: list[dict[str, Any]]) -> dict[str, Any]:
    """What the study holds on the indicator of a step: an effect, none detected, a description, nothing."""
    if not node.indicator:
        return {"state": "unmeasured", "findings": []}
    indicator = pack.evaluation.indicator(node.indicator)
    effects = [f for f in findings if _about(f, {indicator.id, indicator.variable})]
    accepted = [f for f in effects if f["status"] == "validated"]
    if accepted:
        detected = [f for f in accepted if f["impact"]["detected"]]
        return {"state": "measured" if detected else "undetected", "findings": [f["id"] for f in accepted]}
    asked = {q.id for q in pack.evaluation.questions if node.id in q.nodes}
    described = [f["id"] for f in findings if f["status"] == "validated" and not f.get("impact")
                 and asked & set(f.get("questions") or [])]
    if described:
        return {"state": "described", "findings": described}
    broken = [f["id"] for f in effects if f["status"] == "not_credible"]
    return {"state": "not_credible" if broken else "unmeasured", "findings": broken}


def theory_view(pack: Pack, run_dir: Path, findings: list[dict[str, Any]]) -> View:
    """`findings` are those of the run with the decisions of its reviewers."""
    theory = pack.evaluation.theory_of_change
    found = _listed(_events(run_dir), {f["id"]: f for f in findings})
    view = View(evidence=found)
    view.links = {link_id(link): state_of(view.on(link_id(link))) for link in theory.links}
    view.factors = {f.id: state_of(view.on(f.id)) for f in theory.external_factors}
    view.steps = {node.id: _step(node, pack, findings) for node in theory.nodes}
    view.alone = [e.id for e in found
                  if e.state == "accepted"
                  and (e.own or e.by.strip().casefold() == e.reviewer.strip().casefold())]
    return view


def links_of(theory: TheoryOfChange, nodes: list[str]) -> list[str]:
    """The links that a question is about: those between the steps it names, or all of them."""
    chosen = [link_id(k) for k in theory.links if {k.source, k.target} & set(nodes)] if nodes else []
    return chosen or [link_id(k) for k in theory.links]


# ---- what a person does ------------------------------------------------------------------------------------


def _paths(theory: TheoryOfChange) -> list[list[str]]:
    """Every way from a step that nothing leads to, to a step that leads nowhere, as lists of links."""
    after: dict[str, list[str]] = {node.id: [] for node in theory.nodes}
    for link in theory.links:
        after[link.source].append(link.target)
    reached = {link.target for link in theory.links}
    out: list[list[str]] = []

    def walk(node: str, so_far: list[str]) -> None:
        if not after[node]:
            out.append(so_far)
        for target in after[node]:
            walk(target, [*so_far, f"{node}>{target}"])

    for node in theory.nodes:
        if node.id not in reached:
            walk(node.id, [])
    return [path for path in out if len(path) > 1]


def settles(finding: dict[str, Any], pack: Pack) -> list[str] | None:
    """The links that an effect can speak for or against. None for a result that measures no effect: a person
    says.

    An effect is that of the whole policy on the outcome of a step. It speaks of one link only when that link
    goes from what the policy does to that step: further along, it is the effect of everything in between."""
    if not finding.get("impact"):
        return None
    if not finding["impact"]["detected"]:
        return []
    theory = pack.evaluation.theory_of_change
    nodes = {node.id: node for node in theory.nodes}
    out = []
    for link in theory.links:
        named = nodes[link.target].indicator
        indicator = pack.evaluation.indicator(named) if named else None
        if nodes[link.source].level in ("input", "activity") and indicator is not None \
                and _about(finding, {indicator.id, indicator.variable}):
            out.append(link_id(link))
    return out


def _check_words(why: dict[str, str], finding: dict[str, Any], pack: Pack) -> dict[str, str]:
    said = {lang: " ".join(text.split()) for lang, text in why.items() if text.strip()}
    if not said or set(said) - set(LANGUAGES):
        raise TheoryError("say in one sentence what this result means for the link")
    terms = [t for group in pack.llm.policy_terms.values() for t in group]
    for text in said.values():
        if len(text) > MAX_WHY:
            raise TheoryError(f"the reason holds {MAX_WHY} characters at most")
        if labelling_issues(text):
            raise TheoryError("the reason gives a pejorative label to units, or attaches a right to a "
                              "segment")
        if not finding.get("impact") and causal_issues(text, terms):
            raise TheoryError("the reason states an effect, and this result does not measure one: say what "
                              "was "
                              "observed or read")
    return said


def place(run_dir: Path, pack: Pack, findings: list[dict[str, Any]], *, target: str, finding: str, says: str,
          why: dict[str, str], by: str, at: datetime | None = None) -> str:
    """Record what an accepted result says of a link or of a factor. It waits for a reviewer."""
    theory = pack.evaluation.theory_of_change
    links = {link_id(link) for link in theory.links}
    if target not in links | {f.id for f in theory.external_factors}:
        raise TheoryError("the theory of change has no such link nor factor")
    if says not in SAYS:
        raise TheoryError(f"a result {', '.join(SAYS)}")
    if not by.strip():
        raise TheoryError("an author is required")
    result = next((f for f in findings if f["id"] == finding), None)
    if result is None or result["status"] != "validated":
        raise TheoryError("only a result that a reviewer accepted can be placed")
    if result.get("impact") and not result["impact"]["detected"] and says != "unsettled":
        raise TheoryError("\"no effect detected\" does not mean that there is none: it can only leave the "
                          "link unsettled")
    speaks_of = settles(result, pack)
    if target in links and says != "unsettled" and speaks_of is not None and target not in speaks_of:
        raise TheoryError("this effect is that of the whole policy: it speaks of the path that leads to its "
                          "outcome, not of this step. Place it without settling the link, or place a result "
                          "about this step")
    text = _check_words(why, result, pack)  # the design and the interval are written after it, when shown
    with _LOCK:
        live = [e for e in _listed(_events(run_dir), {f["id"]: f for f in findings})
                if e.finding == finding and e.state in ("waiting", "accepted")]
        if any(e.target == target for e in live):
            raise TheoryError("this result is already placed there")
        held = {e.target for e in live} | {target}
        if target in links and any(target in path and set(path) <= held for path in _paths(theory)):
            raise TheoryError("the same result cannot stand on every link of a path: what is seen at its end "
                              "says nothing of its middle")
        number = sum(e["kind"] == "placed" for e in _events(run_dir)) + 1
        name = f"EV-{number:03d}"
        _add(run_dir, {"kind": "placed", "id": name, "target": target, "finding": finding, "says": says,
                       "why": text, "by": by.strip(), "content": content_digest(result)}, at)
    return name


def _waiting(run_dir: Path, findings: list[dict[str, Any]], name: str) -> Evidence:
    found = next((e for e in _listed(_events(run_dir), {f["id"]: f for f in findings}) if e.id == name), None)
    if found is None:
        raise TheoryError("no such evidence")
    return found


def decide(run_dir: Path, findings: list[dict[str, Any]], name: str, decision: str, reviewer: str, *,
           comment: str = "", at: datetime | None = None, origin: dict[str, Any] | None = None) -> None:
    """A reviewer accepts or rejects a piece of evidence. The last decision applies. `origin` names the
    computer of a decision that came in an answer (`polisight.exchange`)."""
    if decision not in ("accepted", "rejected"):
        raise TheoryError("evidence is accepted or rejected")
    if not reviewer.strip():
        raise TheoryError("a reviewer is required")
    if len(comment) > MAX_WHY:
        raise TheoryError(f"a comment holds {MAX_WHY} characters at most")
    with _LOCK:
        state = _waiting(run_dir, findings, name).state
        if state in ("withdrawn", "fallen"):
            raise TheoryError("this evidence no longer stands: " + (
                "it was withdrawn" if state == "withdrawn" else "its result changed or is no longer "
                                                                "accepted"))
        _add(run_dir, {"kind": "decided", "id": name, "decision": decision, "by": reviewer.strip(),
                       "comment": comment.strip(), **({"from": origin} if origin else {})}, at)


def withdraw(run_dir: Path, findings: list[dict[str, Any]], name: str, by: str, *,
             at: datetime | None = None) -> None:
    with _LOCK:
        if _waiting(run_dir, findings, name).state == "withdrawn":
            raise TheoryError("this evidence was withdrawn already")
        _add(run_dir, {"kind": "withdrawn", "id": name, "by": by.strip()}, at)
