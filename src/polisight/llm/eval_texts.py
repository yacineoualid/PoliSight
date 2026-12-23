"""Evaluation harness of the tasks on texts (docs/SPEC_PHASE2.md, section 13.3).

An invented decree, questions with and without an answer, invented contributions with known codes. It says
whether a local model is fit for these tasks before anyone relies on it. Aggregates only are printed; the
gold texts are fictional.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from polisight.library.answers import ask
from polisight.library.passages import normal
from polisight.library.store import Library
from polisight.llm.assist import extract_intake
from polisight.llm.client import Client
from polisight.llm.eval import EvalResult, Row
from polisight.qualitative.agreement import kappa
from polisight.qualitative.codebook import Codebook
from polisight.qualitative.coding import code_text

MIN_KAPPA, MIN_SHARE, MAX_UNCODED = 0.60, 0.80, 0.05


def _share(name: str, good: int, total: int) -> Row:
    return Row(name, f"{good} of {total}", "PASS" if good >= MIN_SHARE * total else "FAIL")


def _intake(client: Client, gold: dict[str, Any], notes: list[str]) -> list[Row]:
    text, expected = gold["documents"][0]["text"], gold["intake"]["expected"]
    result = extract_intake(client, text, gold["intake"]["language"])
    found = {p["field"]: p["value"] for p in result["proposals"] if p["field"] in expected}

    def same(field: str) -> bool:
        try:
            return float(found[field]) == float(expected[field])
        except ValueError:
            return bool(found[field] == expected[field])

    right = [f for f in expected if f in found and same(f)]
    wrong = [f for f in found if f not in right]
    notes += [f"intake {f}: expected {expected[f]}, proposed {found.get(f, 'nothing')}" for f in expected]
    return [Row("intake: values found in the decree", f"{len(right)} of {len(expected)}"),
            Row("intake: wrong values proposed", str(len(wrong)), "PASS" if not wrong else "FAIL")]


def _answers(client: Client, gold: dict[str, Any], notes: list[str], step: Callable[[], None]) -> list[Row]:
    present = answered = supported = absent = refused = dropped = claims = 0
    with tempfile.TemporaryDirectory() as folder:
        library = Library(Path(folder))
        for number, document in enumerate(gold["documents"]):
            path = Path(folder) / f"document{number}.txt"
            path.write_text(document["text"], encoding="utf-8")
            library.add(path, title=document["title"], language=document["language"])
        for item in gold["questions"]:
            answer = ask(library, client, item["q"], language=item.get("language", "en"))
            step()
            dropped += len(answer["dropped"])
            claims += len(answer["claims"])
            quotes = " ".join(s["quote"] for c in answer["claims"] for s in c["sources"])
            if item.get("absent"):
                absent += 1
                refused += not answer["found"]
            else:
                present += 1
                answered += answer["found"]
                supported += any(normal(w) in normal(quotes) for w in item["words"])
            notes.append(f"{item['q']}\n    expected: {'nothing' if item.get('absent') else item['words']}\n"
                         f"    " + ("; ".join(c["text"] or "(quotation)" for c in answer["claims"])
                                    or f"{answer['text']} {answer['reason']}")
                         + (f"\n    quotes: {quotes}" if quotes else ""))
    return [_share("documents: answered with the right passage", supported, present),
            Row("documents: answered at all", f"{answered} of {present}"),
            _share("documents: absent answer recognised", refused, absent),
            Row("documents: claims given, each quote verified", str(claims)),
            Row("documents: claims dropped by the checks", str(dropped))]


def _coding(client: Client, gold: dict[str, Any], notes: list[str], step: Callable[[], None], *,
            twice: bool = True) -> list[Row]:
    """`twice`: code again with the list in the opposite order, to see how much the order counts."""
    codebook = Codebook.model_validate({"codes": gold["coding"]["codebook"]})
    items = gold["coding"]["contributions"]
    first = Client(replace(client.config, temperature=0.0, max_tokens=512))
    given: list[list[str] | None] = []
    again: list[list[str] | None] = []
    for item in items:
        given.append(code_text(first, codebook, item["t"]))
        if twice:
            again.append(code_text(first, codebook, item["t"], reverse=True))
        step()
        notes.append(f"{item['t']}\n    expected {item['c']}, given {given[-1]}")
    coded = [i for i, codes in enumerate(given) if codes is not None]

    def pair(code: str, ids: list[int]) -> tuple[list[bool], list[bool]]:
        return [code in items[i]["c"] for i in ids], [code in (given[i] or []) for i in ids]

    rows = [Row("coding: contributions not coded", f"{len(items) - len(coded)} of {len(items)}",
                "PASS" if len(items) - len(coded) <= MAX_UNCODED * len(items) else "FAIL")]
    for code in codebook.codes:
        value = kappa(*pair(code.id, coded))
        rows.append(Row(f"coding: kappa, {code.id}", "-" if value is None else f"{value:.2f}",
                        "PASS" if value is not None and value >= MIN_KAPPA else "FAIL"))
    for language in sorted({item["l"] for item in items}):
        ids = [i for i in coded if items[i]["l"] == language]
        pooled = [pair(code.id, ids) for code in codebook.codes]
        value = kappa([v for a, _ in pooled for v in a], [v for _, b in pooled for v in b])
        rows.append(Row(f"coding: kappa over all codes, language {language}",
                        "-" if value is None else f"{value:.2f}"))
    if not twice:
        return rows
    both = [i for i in coded if again[i] is not None]
    same = sum(given[i] == again[i] for i in both)
    rows.append(Row("coding: same codes with the list in the opposite order", f"{same} of {len(both)}"))
    return rows


def evaluate_texts(client: Client, gold: dict[str, Any],
                   progress: Callable[[int, int], None] | None = None) -> EvalResult:
    """Run the three tasks on the gold file. Thresholds: kappa 0.60, four questions in five, and no wrong
    value proposed for the intake."""
    total, done = len(gold["questions"]) + len(gold["coding"]["contributions"]), 0

    def step() -> None:
        nonlocal done
        done += 1
        if progress is not None:
            progress(done, total)

    notes: list[str] = []
    rows = _intake(client, gold, notes) + _answers(client, gold, notes, step) \
        + _coding(client, gold, notes, step)
    return EvalResult(rows=rows, generations=[], texts="\n\n".join(notes))
