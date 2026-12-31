"""The review file: a compressed folder of released results, with the hash of each of its parts.

docs/SPEC_PHASE4.md, sections 6.2 and 6.4. The list of its parts is closed. The scan for small cells runs when
the file is written and again when it is opened. Nothing in it can run: JSON and CSV only.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import tempfile
import uuid
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from polisight import __version__
from polisight.core.pack import DECLARED, MIN_CELL_FLOOR, Pack, PackError, load_pack
from polisight.disclosure.scan import scan_exports
from polisight.evaluation.answers import answers_of
from polisight.evaluation.matrix import build_matrix
from polisight.evaluation.plan import PlanError, deviations, run_lock
from polisight.evaluation.theory import digest_of, events_of
from polisight.exchange.declared import declared
from polisight.findings.model import Finding
from polisight.methods.registry import load_registry
from polisight.readings.assemble import readings
from polisight.readings.store import load_texts
from polisight.reports.strings import LANGUAGES
from polisight.validation.review import ReviewError, analysts, content_digest, load_reviews, released_doc

REQUEST, VERSION = "polisight-review-request", 1
HEAD = "request.json"
MAX_FILE, MAX_PART, MAX_ALL, MAX_PARTS = 25_000_000, 20_000_000, 60_000_000, 300
FOLDER = "exchange"
# Each part of the file, and its place in the run of the person who opens it.
PLACES = {
    "declared.json": f"../study/{DECLARED}", "findings.json": "exports/findings.json",
    "manifest.json": "exports/manifest.json", "matrix.json": "evaluation/matrix.json",
    "plan.json": "evaluation/plan.lock.json", "deviations.json": "evaluation/deviations.json",
    "advice.json": "evaluation/advice.json", "theory.json": "evaluation/theory.json",
    "methods.json": "results/methods.json", "texts.json": "readings/texts.json",
    "reviews.json": "reviews.json", "people.json": "analysts.json", "run.json": "registry.json"}
ALWAYS = ("declared.json", "findings.json", "manifest.json", "matrix.json", "reviews.json", "people.json",
          "run.json")
TABLE = re.compile(r"tables/[a-z0-9_]{1,80}\.csv")
# It names the columns of the source files.
STAYS = {"data_quality_audit"}
_RUN = ("run_id", "seed", "mode", "code_version", "created_at", "libraries", "pack")
_ZIP_TIME = (1980, 1, 1, 0, 0, 0)       # the same content gives the same file


class ExchangeError(ValueError):
    """A review file or an answer that cannot be written, or that is refused. The message says which."""


def canonical(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def text_key(text: dict[str, Any]) -> str:
    return f"{text['question']}/{text['language']}/{text['section']}"


def text_digest(text: dict[str, Any]) -> str:
    return hashlib.sha256(canonical([text["basis"], text["claims"]])).hexdigest()[:16]


def holds(run_dir: Path) -> dict[str, dict[str, str]]:
    """What a decision can be about, with the identity of what was read."""
    return {"findings": {f["id"]: content_digest(f) for f in released_doc(run_dir)["findings"]},
            "evidence": {e["id"]: digest_of(e) for e in events_of(run_dir) if e["kind"] == "placed"},
            "texts": {text_key(t): text_digest(t) for t in load_texts(run_dir).values()}}


# ---- what goes in ------------------------------------------------------------------------------------------


def _left_out(findings: list[dict[str, Any]], quotes: bool) -> set[str]:
    return set() if quotes else {f["id"] for f in findings if f.get("family") == "document"}


def parts_of(run_dir: Path, pack: Pack, *, quotes: bool = True) -> dict[str, bytes]:
    """The parts of the file, by name. `quotes` is false when what documents say stays here."""
    doc = released_doc(run_dir)
    out = _left_out(doc["findings"], quotes)
    asked = {q for f in doc["findings"] if f["id"] in out for q in f.get("questions") or []}
    doc["findings"] = [{k: v for k, v in f.items() if k != "provenance"}
                       for f in doc["findings"] if f["id"] not in out]
    exports = json.loads((run_dir / "exports" / "manifest.json").read_text(encoding="utf-8"))
    tables = {name: entry for name, entry in exports["tables"].items() if name not in STAYS}
    registry = json.loads((run_dir / "registry.json").read_text(encoding="utf-8"))
    reviews = load_reviews(run_dir)
    placed = {e["id"] for e in events_of(run_dir) if e["kind"] == "placed" and e["finding"] not in out}
    parts: dict[str, Any] = {
        "declared.json": {"pack_hash": pack.content_hash, "declared": declared(pack)},
        "findings.json": doc,
        "manifest.json": {"run_id": exports["run_id"], "study_id": exports["study_id"],
                          "min_cell": exports["min_cell"], "files": {}, "tables": tables,
                          "withheld_cells": sum(t["gate"]["withheld_cells"] for t in tables.values())},
        "matrix.json": {"rows": [_row(row, out) for row in build_matrix(pack, load_registry(), run_dir)]},
        "reviews.json": {"decisions": [d for d in reviews["decisions"] if d["finding"] not in out],
                         "signoff": None},
        "people.json": {"names": sorted(analysts(run_dir))},
        "run.json": {name: registry[name] for name in _RUN if name in registry},
        "theory.json": {"events": [e for e in events_of(run_dir) if e["id"] in placed]},
        "texts.json": {"texts": [t for t in load_texts(run_dir).values() if t["question"] not in asked]},
        "deviations.json": deviations(run_dir)}
    lock, advice = run_lock(run_dir), run_dir / "evaluation" / "advice.json"
    if lock is not None:
        parts["plan.json"] = lock.model_dump(mode="json")
    if advice.is_file():            # without the counts behind the verdicts
        parts["advice.json"] = {k: v for k, v in json.loads(advice.read_text(encoding="utf-8")).items()
                                if k not in ("facts", "readiness")}
    methods = run_dir / "results" / "methods.json"
    if methods.is_file():
        parts["methods.json"] = [{"id": m["id"], "status": m["status"]}
                                 for m in json.loads(methods.read_text(encoding="utf-8"))]
    for name, empty in (("theory.json", {"events": []}), ("texts.json", {"texts": []}),
                        ("deviations.json", [])):
        if parts[name] == empty:
            del parts[name]
    written = {name: (json.dumps(value, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8")
               for name, value in parts.items()}
    for name in tables:
        written[f"tables/{name}.csv"] = (run_dir / "exports" / "tables" / f"{name}.csv").read_bytes()
    return dict(sorted(written.items()))


def _row(row: dict[str, Any], out: set[str]) -> dict[str, Any]:
    cited = "; ".join(name for name in row["findings"].split("; ") if name not in out)
    return {**row, "dataset": "", "variable": "", "findings": cited}


def summary(run_dir: Path) -> dict[str, Any]:
    """What the page lists before the file is written."""
    findings = released_doc(run_dir)["findings"]
    quoted = [f["id"] for f in findings if f.get("family") == "document"]
    tables = json.loads((run_dir / "exports" / "manifest.json").read_text(encoding="utf-8"))["tables"]
    return {"findings": len(findings), "quotes": quoted, "tables": len(set(tables) - STAYS),
            "evidence": sum(e["kind"] == "placed" for e in events_of(run_dir)),
            "texts": len(load_texts(run_dir)), "plan": run_lock(run_dir) is not None,
            "decisions": len(load_reviews(run_dir)["decisions"])}


# ---- a file ------------------------------------------------------------------------------------------------


@dataclass
class Request:
    """A review file whose parts were checked against their list."""

    id: str
    head: dict[str, Any]
    parts: dict[str, bytes] = field(default_factory=dict)


def _lay_out(parts: dict[str, bytes], root: Path) -> Path:
    """Write the parts at their places under `root`. The names are ours, never those of the file."""
    run = root / "run"
    for name, content in parts.items():
        target = (run / (PLACES[name] if name in PLACES else f"exports/{name}")).resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    (run / "exports" / "tables").mkdir(parents=True, exist_ok=True)
    return run


def _check(parts: dict[str, bytes], root: Path) -> Path:
    """Lay the parts out, look for small cells, and read them as the pages will."""
    run = _lay_out(parts, root)
    try:
        # The rule is ours: a file does not choose the smallest cell that it may show.
        announced = [json.loads(parts[name])["min_cell"] for name in ("manifest.json", "findings.json")]
        if min(int(value) for value in announced) < MIN_CELL_FLOOR:
            raise ExchangeError(f"the scan for small cells refuses this file: its minimum is under "
                                f"{MIN_CELL_FLOOR}")
        problems = scan_exports(run / "exports")
        if problems:
            raise ExchangeError(f"the scan for small cells refuses this file: {problems[0]}")
        pack = load_pack(root / "study")
        for finding in released_doc(run)["findings"]:
            Finding.model_validate(finding)
        answers, doc = answers_of(pack, run)
        for lang in LANGUAGES:
            readings(answers, doc["findings"], doc.get("limits", []), pack, run, lang, inside=True)
        holds(run)
    except ExchangeError:
        raise
    except (PackError, PlanError, ReviewError, ValueError, KeyError, TypeError, AttributeError,
            StopIteration, OSError, IndexError) as exc:
        raise ExchangeError(f"the content of this file cannot be read: {type(exc).__name__}") from exc
    return run


def sent_of(run_dir: Path) -> dict[str, Any]:
    path = run_dir / FOLDER / "sent.json"
    found: dict[str, Any] = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {
        "thread": "", "sent": []}
    return found


def write_request(run_dir: Path, pack: Pack, title: str, by: str, *, quotes: bool = True,
                  at: datetime | None = None, thread: str = "") -> tuple[dict[str, Any], bytes]:
    """The file, and what the run remembers of it: an answer is compared with it."""
    try:
        parts = parts_of(run_dir, pack, quotes=quotes)
    except ReviewError as exc:
        raise ExchangeError("there is no result to review yet") from exc
    if not json.loads(parts["findings.json"])["findings"]:
        raise ExchangeError("there is no result to review in this file")
    with tempfile.TemporaryDirectory(dir=run_dir) as folder:
        run = _check(parts, Path(folder))
        held = holds(run)
    sent = sent_of(run_dir)
    sent["thread"] = sent["thread"] or thread or uuid.uuid4().hex
    moment = (at or datetime.now(UTC)).isoformat(timespec="seconds")
    head = canonical({
        "format": REQUEST, "version": VERSION, "polisight": __version__, "title": title, "by": by,
        "at": moment, "thread": sent["thread"], "round": len(sent["sent"]) + 1, "quotes": quotes,
        "parts": {name: {"sha256": hashlib.sha256(c).hexdigest(), "size": len(c)}
                  for name, c in parts.items()}})
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in ((HEAD, head), *parts.items()):
            info = zipfile.ZipInfo(name, _ZIP_TIME)
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o600 << 16
            info.create_system = 3          # the same on every system
            archive.writestr(info, content)
    content = stream.getvalue()
    if len(content) > MAX_FILE:
        raise ExchangeError(f"the file would be larger than {MAX_FILE // 1_000_000} MB")
    entry = {"id": hashlib.sha256(head).hexdigest(), "round": len(sent["sent"]) + 1, "at": moment, "by": by,
             "quotes": quotes, "size": len(content), "sha256": hashlib.sha256(content).hexdigest(),
             "holds": held}
    sent["sent"].append(entry)
    keep(run_dir / FOLDER / f"request-{entry['round']}.zip", content)
    keep(run_dir / FOLDER / "sent.json", pretty(sent))
    return entry, content


def pretty(value: Any) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8")


def keep(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(path.suffix + ".part")
    part.write_bytes(content)
    part.replace(path)


def _read(archive: zipfile.ZipFile, name: str, limit: int) -> bytes:
    with archive.open(name) as part:
        content = part.read(limit + 1)          # what is there, whatever the archive announces
    if len(content) > limit:
        raise ExchangeError(f"`{name[:60]}` is larger than this version accepts")
    return content


def read_request(content: bytes) -> Request:
    """Open a file that somebody sent. Everything is checked before anything is written."""
    if len(content) > MAX_FILE:
        raise ExchangeError(f"this file is larger than {MAX_FILE // 1_000_000} MB")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = [info.filename for info in archive.infolist()]
            if len(names) > MAX_PARTS or HEAD not in names:
                raise ExchangeError("this is not a review file written by PoliSight")
            raw = _read(archive, HEAD, MAX_PART)
            head = json.loads(raw)
            if not isinstance(head, dict) or head.get("format") != REQUEST:
                raise ExchangeError("this is not a review file written by PoliSight")
            if not isinstance(head.get("version"), int) or head["version"] > VERSION:
                raise ExchangeError("this file was written by a newer PoliSight: install it, or ask for a "
                                    "file written by this version")
            listed = head["parts"]
            strange = [n for n in listed if n not in PLACES and not TABLE.fullmatch(n)]
            extra = sorted((set(names) - {HEAD}) ^ set(listed))
            if strange or extra or len(names) != len(set(names)):
                named = (strange or extra or names)[0]
                raise ExchangeError(f"this file does not hold what its list says: `{named[:60]}`")
            missing = [n for n in ALWAYS if n not in listed]
            if missing:
                raise ExchangeError(f"this file is not complete: `{missing[0]}` is missing")
            parts, total = {}, 0
            for name, entry in listed.items():
                parts[name] = _read(archive, name, min(MAX_PART, MAX_ALL - total))
                total += len(parts[name])
                if hashlib.sha256(parts[name]).hexdigest() != entry["sha256"]:
                    raise ExchangeError(f"`{name}` was changed after the file was written")
    except ExchangeError:
        raise
    except (zipfile.BadZipFile, zipfile.LargeZipFile, ValueError, KeyError, TypeError, AttributeError,
            RuntimeError, NotImplementedError, EOFError, OSError) as exc:
        raise ExchangeError("this is not a review file written by PoliSight") from exc
    said = {"title": str, "by": str, "at": str, "thread": str, "round": int, "quotes": bool}
    if any(not isinstance(head.get(name), kind) for name, kind in said.items()):
        raise ExchangeError("this is not a review file written by PoliSight")
    return Request(hashlib.sha256(raw).hexdigest(), head, parts)


def install(request: Request, folder: Path, by: str, carry: Callable[[Path], None] | None = None) -> Path:
    """Open a request as a received study under `folder`, which must not exist. Returns its run."""
    folder.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as temporary:
        root = Path(temporary) / "received"
        root.mkdir()
        run = _check(request.parts, root)
        brought = {"decisions": len(load_reviews(run)["decisions"]), "events": len(events_of(run)),
                   "texts": {text_key(t): [t["state"], t["at"]] for t in load_texts(run).values()}}
        keep(run / FOLDER / "received.json", pretty({
            "id": request.id,
            **{k: request.head[k] for k in ("title", "by", "at", "thread", "round", "quotes")},
            "opened_by": by, "opened_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "brought": brought, "holds": holds(run)}))
        if carry is not None:
            carry(run)
        root.rename(folder)
    return folder / "run"


def received_of(run_dir: Path) -> dict[str, Any] | None:
    path = run_dir / FOLDER / "received.json"
    found: dict[str, Any] | None = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    return found
