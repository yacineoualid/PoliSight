"""Generation of drafts: prompt, call, guardrails, one repair, fallback, review.

Whatever the model answers, nothing here is shown as a result: every text is a draft
with the evidence pack it was written from, and only a reviewer's acceptance releases it.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from polisight.core.pack import Pack
from polisight.llm.client import AnswerCut, Client, LLMError
from polisight.llm.evidence import build_evidence, halves, render
from polisight.llm.guardrails import Rules, Violation, check_answer, check_item
from polisight.llm.numbers import shown
from polisight.llm.schema import (
    STATUS_NOTE,
    TASKS,
    Claim,
    InsightItem,
    LimitItem,
    _Item,
    answer_format,
    item_model,
)
from polisight.llm.schema import output_schema as schema_of
from polisight.validation.review import ReviewError, reviewed_findings

PROMPT_DIR = Path(__file__).parent / "prompts"
PROMPT_VERSION = "v1"
LANGUAGE_NAMES = {"en": "English", "fr": "French", "ar": "Arabic"}
MAX_ITEMS = 8
REPAIR_MARKER = "REPAIR"
REVIEW_STATES = ("draft", "accepted", "edited", "rejected")
RELEASED_STATES = {"accepted", "edited"}


class DraftError(ValueError):
    """A draft cannot be generated, found or reviewed."""


def prompt_version(task: str) -> str:
    return f"{task}.{PROMPT_VERSION}"


def _template(name: str) -> str:
    path = PROMPT_DIR / f"{name}.{PROMPT_VERSION}.md"
    if not path.is_file():
        raise DraftError(f"no prompt file for `{name}` at version {PROMPT_VERSION}")
    return path.read_text(encoding="utf-8").strip()


def _fill(text: str, values: dict[str, str]) -> str:
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    return text


def render_messages(evidence: dict[str, Any]) -> tuple[list[dict[str, str]], str]:
    """Messages of a task for an evidence pack, and the hash of the rendered prompt."""
    task, language = evidence["task"], evidence["language"]
    values = {
        "language_name": LANGUAGE_NAMES.get(language, language),
        "min_cell": str(evidence["rules"]["min_cell"]),
        "max_items": str(MAX_ITEMS),
        "segments": ", ".join(evidence.get("segments", [])),
        "status_note": STATUS_NOTE.get(language, STATUS_NOTE["en"]),
    }
    effects = evidence["rules"]["causal_wording"] == "impact_findings_only"
    system = _fill(_template("system_effects" if effects else "system"), values)
    user = _fill(_template("user"), {
        "task": _fill(_template(task), values),
        "schema": json.dumps(schema_of(task), ensure_ascii=False),
        "evidence": render(evidence),
    })
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    digest = hashlib.sha256(json.dumps(messages, ensure_ascii=False).encode("utf-8")).hexdigest()
    return messages, digest


def repair_message(schema: list[Violation], per_item: list[list[Violation]]) -> str:
    problems = [v.message for v in schema]
    for position, violations in enumerate(per_item):
        problems += [f"item {position}: [{v.check}] {v.message}" for v in violations]
    listed = shown("\n".join(f"- {p}" for p in problems[:20]))
    return (f"{REPAIR_MARKER}. Your previous answer was rejected by automatic checks:\n{listed}\n"
            "Answer again with the complete JSON object. Keep the items that had no problem, "
            "correct or remove the others, and follow every rule.")


def fallback_items(evidence: dict[str, Any]) -> list[_Item]:
    """Deterministic text when the model gives nothing usable: the statements themselves."""
    task = evidence["task"]
    if task == "narration":
        return [InsightItem(claims=[Claim(text=f["statement"], cites=[f["id"]])])
                for f in evidence["findings"] if f["statement"]]
    if task == "limits":
        return [LimitItem(limit_id=limit["id"], claims=[Claim(text=limit["limit"], cites=[limit["id"]])])
                for limit in evidence["limits"]]
    return []   # no deterministic text exists for the other tasks: nothing is drafted


@dataclass
class Generation:
    task: str
    pack_id: str
    part: str
    outcome: str                      # accepted | repaired | partial | fallback | cut
    drafts: list[dict[str, Any]]
    answers: list[str] = field(default_factory=list)
    first: list[Violation] = field(default_factory=list)     # violations of the first answer
    final: list[Violation] = field(default_factory=list)     # violations left after the repair
    proposed: int = 0                 # items of the last answer
    schema_valid_first: bool = False
    error: str = ""
    log: dict[str, Any] = field(default_factory=dict)
    evidence: dict[str, Any] = field(default_factory=dict)
    cuts: int = 0                     # answers cut because the window was full
    seconds: float = 0.0


def _envelope(item: _Item, number: int, evidence: dict[str, Any], generation: dict[str, Any],
              source: str) -> dict[str, Any]:
    return {
        "id": f"D-{evidence['pack_id']}-{evidence['task']}-{number:02d}",
        "kind": evidence["task"], "language": evidence["language"], "source": source,
        **item.model_dump(),
        "review": {"state": "draft", "reviewer": None, "at": None},
        "generation": generation,
    }


def generate(client: Client, evidence: dict[str, Any], pack: Pack, *, may_split: bool = False) -> Generation:
    """One task on one evidence pack: at most two calls to the model, then the guardrails decide.

    With `may_split`, a first answer that was cut gives no draft: the caller asks again with less."""
    task = evidence["task"]
    rules = rules_of(evidence, pack)
    messages, digest = render_messages(evidence)
    schema = answer_format(task, evidence)
    meta = {"model": client.config.model, "prompt_version": prompt_version(task), "prompt_hash": digest,
            "evidence_pack": evidence["pack_id"], "temperature": client.config.temperature,
            "seed": client.config.seed}
    result = Generation(task=task, pack_id=evidence["pack_id"], part=evidence.get("part", "all"),
                        outcome="fallback", drafts=[], evidence=evidence)
    items: list[_Item] = []
    per_item: list[list[Violation]] = []
    try:
        first = client.chat(messages, schema, name=task)
        result.seconds += first.seconds
        result.answers.append(first.text)
        items, per_item, broken = check_answer(first.text, rules)
        result.schema_valid_first = not broken
        result.first = broken + [v for group in per_item for v in group]
        result.final = list(result.first)
        result.outcome = "accepted"
        if result.first:
            conversation = [*messages, {"role": "assistant", "content": first.text},
                            {"role": "user", "content": repair_message(broken, per_item)}]
            result.outcome = "partial"          # what the first answer holds of good, if the repair fails
            again = client.chat(conversation, schema, name=task)
            result.seconds += again.seconds
            result.answers.append(again.text)
            items, per_item, broken = check_answer(again.text, rules)
            result.final = broken + [v for group in per_item for v in group]
            result.outcome = "repaired" if not result.final else "partial"
    except AnswerCut as exc:
        result.error, result.cuts = str(exc), 1
        result.seconds += exc.result.seconds
    except LLMError as exc:
        result.error = str(exc)
    result.proposed = len(items)
    kept = [item for item, violations in zip(items, per_item, strict=True) if not violations]
    source = "model"
    if result.cuts and not result.answers and may_split and len(evidence["findings"]) > 1:
        result.outcome = "cut"
    elif not kept:
        result.outcome, source = "fallback", "template"
        kept = fallback_items(evidence)
        meta = {**meta, "model": None}
    result.drafts = [_envelope(item, n, evidence, meta, source) for n, item in enumerate(kept, 1)]
    result.log = {
        "event": "generation", "task": task, "pack_id": evidence["pack_id"], "part": result.part,
        **{k: meta[k] for k in ("prompt_version", "prompt_hash", "temperature", "seed")},
        "model": client.config.model, "messages": messages, "answers": result.answers,
        "violations_first": [[v.check, v.message] for v in result.first],
        "violations_final": [[v.check, v.message] for v in result.final],
        "outcome": result.outcome, "error": result.error, "drafts": [d["id"] for d in result.drafts],
        "seconds": round(result.seconds, 1),
    }
    return result


def generations(client: Client, evidence: dict[str, Any], pack: Pack) -> Iterator[Generation]:
    """One task on one evidence pack. When the answer was cut, the pack is asked again in two halves, once:
    a smaller request takes less of the window and calls for a shorter answer."""
    whole = generate(client, evidence, pack, may_split=True)
    yield whole
    if whole.outcome == "cut":
        for half in halves(evidence):
            yield generate(client, half, pack)


def rules_of(evidence: dict[str, Any], pack: Pack) -> Rules:
    terms = [t for group in pack.llm.policy_terms.values() for t in group]
    nouns = [n for group in pack.llm.unit_nouns.values() for n in group]
    return Rules.from_pack(evidence, terms, nouns)


# ---- store of a run: evidence packs, drafts, log ------------------------------------


def _llm_dir(run_dir: Path) -> Path:
    return run_dir / "llm"


def load_drafts(run_dir: Path) -> list[dict[str, Any]]:
    path = _llm_dir(run_dir) / "drafts.json"
    return json.loads(path.read_text(encoding="utf-8"))["drafts"] if path.is_file() else []


def _save_drafts(run_dir: Path, drafts: list[dict[str, Any]]) -> None:
    folder = _llm_dir(run_dir)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "drafts.json").write_text(
        json.dumps({"drafts": drafts}, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
        encoding="utf-8")


def _log(run_dir: Path, entry: dict[str, Any]) -> None:
    folder = _llm_dir(run_dir)
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "log.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")


def released_findings(run_dir: Path) -> dict[str, Any]:
    """Released findings of a run, with the reviewer's decisions applied."""
    try:
        return reviewed_findings(run_dir)
    except ReviewError as exc:
        raise DraftError(f"{exc}. Run `polisight report` on this run first: the language layer "
                         "reads released findings only.") from exc


def draft_tasks(run_dir: Path, pack: Pack, client: Client, tasks: list[str] | None = None,
                language: str = "en", *, include_candidates: bool = False,
                question: str | None = None,
                progress: Callable[[int, int], None] | None = None) -> list[Generation]:
    """Generate the drafts of a run. Reviewed drafts are never overwritten.

    Drafts are saved after each request: when `progress` raises, to stop the work, or the server fails, what
    was written is kept. `progress` receives the requests done and the requests planned.
    """
    doc = released_findings(run_dir)
    existing = {d["id"]: d for d in load_drafts(run_dir)}
    planned: list[dict[str, Any]] = []
    for task in tasks or [t for t in TASKS if t != "qa"]:
        if task not in TASKS:
            raise DraftError(f"unknown task `{task}`")
        if task == "qa" and not question:
            raise DraftError("the `qa` task needs a question")
        planned += build_evidence(doc, pack, task, language, include_candidates=include_candidates,
                                  question=question if task == "qa" else None,
                                  context_tokens=client.config.context_tokens)
    done: list[Generation] = []
    folder = _llm_dir(run_dir) / "evidence"
    for number, evidence in enumerate(planned):
        if progress:
            progress(number, len(planned))
        for generation in generations(client, evidence, pack):
            folder.mkdir(parents=True, exist_ok=True)
            (folder / f"{generation.pack_id}.json").write_text(
                json.dumps(generation.evidence, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                encoding="utf-8")
            _log(run_dir, generation.log)
            for draft in generation.drafts:
                if existing.get(draft["id"], {}).get("review", {}).get("state", "draft") == "draft":
                    existing[draft["id"]] = draft
            _save_drafts(run_dir, sorted(existing.values(), key=lambda d: d["id"]))
            done.append(generation)
    if progress and planned:
        progress(len(planned), len(planned))
    return done


def item_of(draft: dict[str, Any]) -> _Item:
    model = item_model(draft["kind"])
    return model.model_validate({k: draft[k] for k in model.model_fields if k in draft})


def review(run_dir: Path, pack: Pack, draft_id: str, state: str, reviewer: str, *,
           content: dict[str, Any] | None = None, now: datetime | None = None) -> dict[str, Any]:
    """Record a reviewer's decision. An edited text passes the guardrails again or is refused."""
    if state not in REVIEW_STATES[1:]:
        raise DraftError(f"state must be one of {REVIEW_STATES[1:]}")
    if not reviewer.strip():
        raise DraftError("a reviewer is required")
    drafts = load_drafts(run_dir)
    draft = next((d for d in drafts if d["id"] == draft_id), None)
    if draft is None:
        raise DraftError(f"no draft `{draft_id}` in this run")
    if (state == "edited") != (content is not None):
        raise DraftError("`edited` goes with new content, and only `edited` does")
    if content is not None:
        path = _llm_dir(run_dir) / "evidence" / f"{draft['generation']['evidence_pack']}.json"
        evidence = json.loads(path.read_text(encoding="utf-8"))
        try:
            item = item_model(draft["kind"]).model_validate(content)
        except ValueError as exc:
            raise DraftError(f"the edited content does not follow the schema: {exc}") from exc
        violations = check_item(item, rules_of(evidence, pack))
        if violations:
            raise DraftError("the edited text is refused: " + "; ".join(
                f"[{v.check}] {v.message}" for v in violations[:5]))
        draft.update(item.model_dump())
    at = (now or datetime.now(UTC)).isoformat(timespec="seconds")
    draft["review"] = {"state": state, "reviewer": reviewer, "at": at}
    _save_drafts(run_dir, drafts)
    _log(run_dir, {"event": "review", "draft": draft_id, "state": state, "reviewer": reviewer, "at": at})
    return draft


def released_drafts(run_dir: Path) -> list[dict[str, Any]]:
    """Drafts that a reviewer accepted: the only generated text that may be shown as a result."""
    return [d for d in load_drafts(run_dir) if d["review"]["state"] in RELEASED_STATES]
