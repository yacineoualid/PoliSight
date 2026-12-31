"""The menu of a study, the step that comes next, and the words that pages show (docs/USER_GUIDE.md)."""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any, get_args

import pytest

from polisight.api.stage import STEPS, can_be_planned, pending, stage
from polisight.core.pack import load_pack
from polisight.disclosure.export import TABLES
from polisight.findings.model import PHASE1_KINDS, PHASE2_KINDS, FilterResult

REPO = Path(__file__).resolve().parents[1]
SOURCES = REPO / "web" / "src"


def finding(status: str = "candidate", **checks: str) -> dict[str, Any]:
    names = ("statistical", "robustness", "interpretability")
    return {"status": status, "filters": {n: {"status": checks.get(n, "pass")} for n in names}}


@pytest.mark.parametrize(("plan", "findings", "signed", "expected"), [
    ("open", [], False, "lock_plan"),
    ("open", [finding()], False, "lock_plan"),              # the signature covers the effects too
    ("running", [], False, "wait"),
    ("stopped", [finding("validated")], False, "repair_plan"),
    ("locked", [finding(), finding("validated")], False, "decide"),
    ("none", [finding()], False, "decide"),                 # no effect is asked for: no plan to lock
    ("locked", [finding("validated"), finding("rejected")], False, "sign_off"),
    ("locked", [finding(robustness="pending")], False, "sign_off"),   # waits for a check, not a person
    ("locked", [], False, ""),
    ("locked", [finding("validated")], True, "read"),
    ("open", [finding("validated")], True, "read"),
])
def test_each_state_has_one_next_step(plan: str, findings: list[dict[str, Any]], signed: bool,
                                      expected: str) -> None:
    said = stage(findings, plan=plan, signed=signed)
    assert said["next"] == expected
    assert (said["page"], said["role"]) == STEPS.get(expected, ("", ""))
    assert said["pending"] == pending(findings)


def test_a_received_study_is_decided_then_answered() -> None:
    assert stage([finding()], plan="locked", signed=False, received=True)["next"] == "decide"
    assert stage([finding("validated")], plan="open", signed=False, received=True)["next"] == "answer"


def test_a_plan_is_asked_only_where_one_can_answer() -> None:
    assert can_be_planned(load_pack(REPO / "packs" / "clean_air_regulation"), proposed=False)
    empty = load_pack(REPO / "packs" / "clean_air_regulation").model_copy(deep=True)
    empty.evaluation.questions = []
    assert not can_be_planned(empty, proposed=False)


def test_every_word_of_the_engine_has_a_label_in_both_languages() -> None:
    """Kinds, checks, steps, tables and columns: a page in French shows no name of the engine."""
    english, french = (SOURCES / "i18n.tsx").read_text(encoding="utf-8").split("const fr:")
    statuses = get_args(FilterResult.model_fields["status"].annotation)
    columns: set[str] = set()
    for spec in TABLES:
        rule = spec.rule
        columns |= {*rule.counts, *rule.statistics, *(c for names in rule.statistics.values() for c in names)}
    needed = {
        "kind_": [*PHASE1_KINDS, *PHASE2_KINDS], "check_": [*statuses, "not_asked"],
        "next_": STEPS, "why_": STEPS, "table_": [spec.name.removesuffix("_*") for spec in TABLES],
        "col_": columns, "format_": ["docx", "html", "pdf"], "report_in_": ["en", "fr"]}
    for prefix, names in needed.items():
        for name in names:
            for language in (english, french):
                assert re.search(rf'(?<![\w"]){re.escape(prefix + name)}: "', language), prefix + name


def test_every_reason_that_the_exploratory_analysis_writes_is_put_in_words() -> None:
    tree = ast.parse((REPO / "src/polisight/analysis/pipeline.py").read_text(encoding="utf-8"))
    written = {part.value for node in ast.walk(tree) if isinstance(node, ast.keyword) and node.arg == "reason"
               for part in ast.walk(node.value)
               if isinstance(part, ast.Constant) and isinstance(part.value, str) and part.value}
    view = (SOURCES / "RunView.tsx").read_text(encoding="utf-8")
    assert len(written) >= 3
    for reason in written:
        assert f'"{reason}": "why' in view, reason


def test_every_page_of_a_study_is_in_the_menu() -> None:
    menu = (SOURCES / "Menu.tsx").read_text(encoding="utf-8")
    pages = set(re.findall(r'"(\w+)"', menu.split("export type Tab =")[1].split(";")[0]))
    grouped = re.findall(r'"(\w+)"', " ".join(re.findall(r"tabs: \[([^\]]*)\]", menu)))
    assert sorted(grouped) == sorted(pages)
