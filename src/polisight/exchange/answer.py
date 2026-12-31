"""The answer to a review file: the decisions made on it, signed by the computer where they were made.

docs/SPEC_PHASE4.md, sections 6.3 and 6.4. An answer is checked as a whole. When one of its decisions is
about a result that changed, nothing is recorded.
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from polisight import __version__
from polisight.core.pack import Pack
from polisight.evaluation.answers import answers_of
from polisight.evaluation.theory import TheoryError, digest_of, events_of
from polisight.evaluation.theory import decide as decide_evidence
from polisight.exchange.keys import code_of, own, public_key, sign, valid
from polisight.exchange.package import (
    FOLDER,
    ExchangeError,
    canonical,
    holds,
    keep,
    pretty,
    received_of,
    sent_of,
    text_key,
)
from polisight.llm.readings import check_edited
from polisight.readings.rules import choose
from polisight.readings.store import ReadingError, basis, load_texts
from polisight.readings.store import decide as decide_text
from polisight.validation.review import (
    NOT_REVIEWABLE,
    ReviewError,
    load_reviews,
    record_review,
    released_doc,
    reviewed_findings,
    sign_off,
    unassessed,
)

ANSWER, VERSION, MAX_ANSWER = "polisight-review-answer", 1, 5_000_000
# What recording an answer can change in a run: put back as it was when one decision is refused.
_LOCK = threading.Lock()
CHANGED = ("reviews.json", "evaluation/theory.json", "readings/texts.json", f"{FOLDER}/answers.json")


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ResultDecision(_Model):
    finding: str = Field(max_length=40)
    decision: Literal["accepted", "amended", "rejected"]
    comment: str = Field(default="", max_length=2000)
    name: str = Field(default="", max_length=80)
    content: str = Field(max_length=64)
    at: datetime
    checklist: dict[str, Any] = {}


class EvidenceDecision(_Model):
    id: str = Field(max_length=40)
    decision: Literal["accepted", "rejected"]
    comment: str = Field(default="", max_length=600)
    content: str = Field(max_length=64)
    at: datetime


class TextDecision(_Model):
    question: str = Field(max_length=100)
    language: Literal["en", "fr"]
    section: str = Field(max_length=40)
    state: Literal["accepted", "edited", "rejected"]
    claims: list[dict[str, Any]] = Field(default=[], max_length=8)
    content: str = Field(max_length=64)
    at: datetime


class Payload(_Model):
    format: Literal["polisight-review-answer"]
    version: int
    polisight: str = Field(max_length=60)
    request: str = Field(pattern=r"^[0-9a-f]{64}$")
    title: str = Field(max_length=300)
    name: str = Field(min_length=1, max_length=64, pattern=r"^[^\x00-\x1f<>]+$")
    at: datetime
    decisions: list[ResultDecision] = Field(default=[], max_length=2000)
    evidence: list[EvidenceDecision] = Field(default=[], max_length=2000)
    texts: list[TextDecision] = Field(default=[], max_length=2000)
    signoff: datetime | None = None


# ---- on the computer of the reviewer -----------------------------------------------------------------------


def _original(text: dict[str, Any], held: dict[str, dict[str, str]]) -> str:
    """The identity of a text as it came: an edited one no longer has its first words."""
    return held["texts"].get(text_key(text), "")


def decided_here(run_dir: Path) -> dict[str, Any]:
    """The decisions made on this computer since the file was opened, the last one on each thing."""
    received = received_of(run_dir)
    if received is None:
        raise ExchangeError("this study was not received for review")
    brought, held = received["brought"], received["holds"]
    reviews = load_reviews(run_dir)
    results = {d["finding"]: {k: d[k] for k in ("finding", "decision", "comment", "name", "content", "at",
                                                "checklist") if k in d}
               for d in reviews["decisions"][brought["decisions"]:]}
    placed = {e["id"]: digest_of(e) for e in events_of(run_dir) if e["kind"] == "placed"}
    evidence = {e["id"]: {"id": e["id"], "decision": e["decision"], "comment": e["comment"], "at": e["at"],
                          "content": placed[e["id"]]}
                for e in events_of(run_dir)[brought["events"]:] if e["kind"] == "decided"}
    texts = [{"question": t["question"], "language": t["language"], "section": t["section"],
              "state": t["state"], "at": t["at"], "content": _original(t, held),
              **({"claims": t["claims"]} if t["state"] == "edited" else {})}
             for t in load_texts(run_dir).values()
             if t["state"] != "draft" and brought["texts"].get(text_key(t)) != [t["state"], t["at"]]]
    signed = reviews["signoff"]
    return {"decisions": [results[k] for k in sorted(results)],
            "evidence": [evidence[k] for k in sorted(evidence)], "texts": texts,
            "signoff": signed["at"] if signed else None}


def waiting(run_dir: Path) -> int:
    """Results of the file that still await a decision."""
    return sum(f["status"] == "candidate" and not unassessed(f)
               for f in reviewed_findings(run_dir)["findings"])


def reviewable(run_dir: Path) -> int:
    """Results of the file on which a reviewer can decide, whatever was decided on them before."""
    return sum(f["status"] not in NOT_REVIEWABLE and not unassessed(f)
               for f in released_doc(run_dir)["findings"])


def write_answer(run_dir: Path, home: Path, name: str, *, at: datetime | None = None) -> bytes:
    received = received_of(run_dir)
    made = decided_here(run_dir)
    if received is None or not (made["decisions"] or made["evidence"] or made["texts"]):
        raise ExchangeError("nothing was decided on this study yet")
    try:
        payload = Payload.model_validate({
            "format": ANSWER, "version": VERSION, "polisight": __version__, "request": received["id"],
            "title": received["title"], "name": " ".join(name.split()),
            "at": at or datetime.now(UTC).replace(microsecond=0), **made}).model_dump(mode="json")
    except ValidationError as exc:
        raise ExchangeError("a name of 1 to 64 characters is needed") from exc
    content = pretty({"payload": payload, "key": public_key(home),
                      "signature": sign(home, canonical(payload))})
    keep(run_dir / FOLDER / "answer.json", content)
    return content


def carry_over(before: Path, run_dir: Path) -> int:
    """A new file about the same analysis: what was decided here on results that did not change is kept. A
    decision that came back with the file is not repeated."""
    held, reviews, done = holds(run_dir)["findings"], load_reviews(run_dir), 0
    known = {(d["finding"], d["content"], d["decision"], (d.get("from") or {}).get("decided_at"))
             for d in reviews["decisions"]}
    for made in decided_here(before)["decisions"]:
        same = (made["finding"], made["content"], made["decision"], made["at"])
        if held.get(made["finding"]) != made["content"] or same in known:
            continue
        reviewer = next(d["reviewer"] for d in reversed(load_reviews(before)["decisions"])
                        if d["finding"] == made["finding"])
        record_review(run_dir, made["finding"], made["decision"], reviewer, comment=made["comment"],
                      name=made["name"], checklist=made.get("checklist"),
                      now=datetime.fromisoformat(made["at"]))
        done += 1
    return done


# ---- on the computer of the analyst ------------------------------------------------------------------------


@dataclass
class Answer:
    """An answer whose signature and content were checked against the run."""

    payload: Payload
    key: str
    code: str
    own: bool
    digest: str
    request: dict[str, Any]
    skipped: list[str] = field(default_factory=list)       # evidence and texts that changed since

    def as_dict(self) -> dict[str, Any]:
        said = self.payload.model_dump(mode="json", include={
            "name", "at", "decisions", "evidence", "texts", "signoff"})
        return {**said, "code": self.code, "own": self.own, "digest": self.digest,
                "round": self.request["round"], "skipped": self.skipped}


def answers_received(run_dir: Path) -> list[dict[str, Any]]:
    path = run_dir / FOLDER / "answers.json"
    return list(json.loads(path.read_text(encoding="utf-8"))["answers"]) if path.is_file() else []


def read_answer(content: bytes, run_dir: Path, home: Path) -> Answer:
    """Check an answer. Nothing is recorded here; each refusal says why."""
    if len(content) > MAX_ANSWER:
        raise ExchangeError(f"this answer is larger than {MAX_ANSWER // 1_000_000} MB")
    try:
        doc = json.loads(content)
        said, key, signature = doc["payload"], str(doc["key"]), str(doc["signature"])
        if said["format"] != ANSWER:
            raise ExchangeError("this is not an answer written by PoliSight")
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        if isinstance(exc, ExchangeError):
            raise
        raise ExchangeError("this is not an answer written by PoliSight") from exc
    if isinstance(said.get("version"), int) and said["version"] > VERSION:
        raise ExchangeError("this answer was written by a newer PoliSight: install it to read this answer")
    if not valid(key, signature, canonical(said)):
        raise ExchangeError("the signature of this answer is not valid: it was changed after it was written")
    try:
        payload = Payload.model_validate(said)
    except ValidationError as exc:
        raise ExchangeError("the content of this answer cannot be read") from exc
    request = next((s for s in sent_of(run_dir)["sent"] if s["id"] == payload.request), None)
    if request is None:
        raise ExchangeError("this answer is about another file: it was not written from this run")
    digest = hashlib.sha256(canonical(said)).hexdigest()
    if any(a["digest"] == digest for a in answers_received(run_dir)):
        raise ExchangeError("this answer was recorded already")
    held, now = request["holds"], holds(run_dir)
    for item in payload.decisions:
        if held["findings"].get(item.finding) != item.content:
            raise ExchangeError(f"this answer decides on `{item.finding}`, which is not in the file it "
                                f"answers")
        if now["findings"].get(item.finding) != item.content:
            raise ExchangeError(f"`{item.finding}` changed after the file was written: write a new file")
    skipped = [e.id for e in payload.evidence
               if held["evidence"].get(e.id) != e.content or now["evidence"].get(e.id) != e.content]
    for text in payload.texts:
        name = f"{text.question}/{text.language}/{text.section}"
        if held["texts"].get(name) != text.content or now["texts"].get(name) != text.content:
            skipped.append(name)
    return Answer(payload, key, code_of(key), own(home, key), digest, request, skipped)


def _texts(answer: Answer, run_dir: Path, pack: Pack, origin: dict[str, Any], reviewer: str) -> None:
    found = {a["question"]: a for a in answers_of(pack, run_dir)[0]}
    minimum = int(released_doc(run_dir)["min_cell"])
    for text in answer.payload.texts:
        name = f"{text.question}/{text.language}/{text.section}"
        if name in answer.skipped:
            continue
        said = found[text.question]
        chosen = choose(said) if said["state"] == "answered" else []
        try:                                # an edited text passes the same checks as where it was edited
            claims = check_edited(said, pack, minimum, text.language, text.claims) if text.claims else None
            if text.state != "rejected" and not chosen:
                raise ReadingError("a text is accepted after the results it rests on")
            decide_text(run_dir, text.question, text.language, text.section, text.state, reviewer,
                        stands_on=basis(chosen), claims=claims, origin=origin,
                        at=text.at.isoformat(timespec="seconds"))
        except ReadingError:
            answer.skipped.append(name)     # the results it rests on are others now


def record_answer(answer: Answer, run_dir: Path, pack: Pack, by: str, *, at: datetime | None = None,
                  after: Callable[[], None] | None = None) -> dict[str, Any]:
    """Record the decisions of an answer, all of them or none."""
    with _LOCK:                 # one answer at a time: a second click must not record it twice
        if any(a["digest"] == answer.digest for a in answers_received(run_dir)):
            raise ExchangeError("this answer was recorded already")
        return _record(answer, run_dir, pack, by, at, after)


def _record(answer: Answer, run_dir: Path, pack: Pack, by: str, at: datetime | None,
            after: Callable[[], None] | None) -> dict[str, Any]:
    before = {name: (run_dir / name).read_bytes() if (run_dir / name).is_file() else None for name in CHANGED}
    moment = (at or datetime.now(UTC)).isoformat(timespec="seconds")
    reviewer, answer.skipped = answer.payload.name, list(answer.skipped)
    origin = {"code": answer.code, "own": answer.own, "request": answer.payload.request[:16],
              "recorded_at": moment, "recorded_by": by}
    written = False
    try:
        for item in answer.payload.decisions:
            when = item.at.isoformat(timespec="seconds")
            record_review(run_dir, item.finding, item.decision, reviewer, comment=item.comment,
                          name=item.name, checklist=item.checklist or None, now=item.at,
                          origin={**origin, "decided_at": when})
        findings = reviewed_findings(run_dir)["findings"]
        for piece in answer.payload.evidence:
            if piece.id in answer.skipped:
                continue
            try:
                decide_evidence(run_dir, findings, piece.id, piece.decision, reviewer, comment=piece.comment,
                                at=piece.at, origin=origin)
            except TheoryError:
                answer.skipped.append(piece.id)         # withdrawn, or fallen with its result
        _texts(answer, run_dir, pack, origin, reviewer)
        signed = False
        if answer.payload.signoff is not None and waiting(run_dir) == 0:
            sign_off(run_dir, reviewer, now=answer.payload.signoff)
            signed = True
        entry = {"digest": answer.digest, "request": answer.payload.request, "round": answer.request["round"],
                 "name": reviewer, "code": answer.code, "key": answer.key, "own": answer.own,
                 "recorded_at": moment, "recorded_by": by, "decisions": len(answer.payload.decisions),
                 "evidence": len(answer.payload.evidence), "texts": len(answer.payload.texts),
                 "skipped": answer.skipped, "signed_off": signed, "waiting": waiting(run_dir)}
        keep(run_dir / FOLDER / "answers.json",
             pretty({"answers": [*answers_received(run_dir), entry]}))
        written = True
        if after is not None:
            after()
    except Exception as exc:
        for name, content in before.items():
            if content is not None:
                keep(run_dir / name, content)
            else:
                (run_dir / name).unlink(missing_ok=True)
        if written and after is not None:       # the reports of before, with the decisions of before
            with suppress(Exception):
                after()
        if isinstance(exc, ReviewError):
            raise ExchangeError(f"nothing was recorded: {exc}") from exc
        raise
    return entry
