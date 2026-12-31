"""Report and answers by evaluation question, evaluation matrix, theory of change (section 14.3)."""

from __future__ import annotations

import csv
import json
import re
import shutil
from pathlib import Path
from typing import Any

import pytest

from polisight.core.evaluation import CRITERIA
from polisight.disclosure.scan import scan_exports
from polisight.evaluation.answers import STATES, by_question
from polisight.evaluation.matrix import COLUMNS, build_matrix
from polisight.llm.lint import causal_issues
from polisight.methods.registry import load_registry
from polisight.reports import charts, write_reviewed_reports
from polisight.reports.build import build_report
from polisight.reports.model import Figure, Heading, Report, Table
from polisight.reports.questions import T
from polisight.reports.theory import T as WITH_EVIDENCE
from polisight.validation.checklist import CHECKLIST
from polisight.validation.review import record_review, reviewed_findings, sign_off
from tests.conftest import STUDIES

YES = {item: {"answer": "yes", "comment": ""} for item in CHECKLIST}


def headings(report: Report, level: int) -> list[str]:
    return [b.text for b in report.blocks if isinstance(b, Heading) and b.level == level]


@pytest.mark.parametrize("name", STUDIES)
def test_the_report_follows_the_questions(studies: dict[str, dict[str, Any]], name: str) -> None:
    study = studies[name]
    pack, report = study["pack"], study["report"]
    order = headings(report, 2)
    chapters = ["Answers in brief", "The policy", "Evaluation matrix"]
    criteria = [T[c][0] for c in CRITERIA if any(q.criterion == c for q in pack.evaluation.questions)]
    chapters += [*criteria, "Questions that could not be answered"]
    chapters += ["Who the policy reaches"] if pack.has_registry else []
    chapters += ["Deviations from the analysis plan", "Limits", "Methods annex"]
    assert [h for h in order if h in chapters] == chapters
    # Every question is asked once in the summary and once with its results.
    for question in pack.evaluation.questions:
        assert headings(report, 3).count(f"{question.id}. {question.text['en']}") == 2
    text = report.text()
    for finding in study["bundle"].findings:
        if finding.get("impact") and finding["status"] in {"candidate", "not_credible"}:
            assert finding["statement"]["text"]["en"] in text
            assert text.count(f"{finding['id']}: diagnostics") == 1     # in full once, and only once
    # Every table of the first part of the reports is still there.
    assert scan_exports(study["run"] / "exports") == []


def test_no_result_is_quoted_in_brief_before_a_reviewer_accepts_it(studies: dict[str, dict[str, Any]],
                                                                   tmp_path: Path) -> None:
    study = studies["reminder_letter_trial"]
    pack, run = study["pack"], tmp_path / "run"
    shutil.copytree(study["run"], run)

    def brief(report: Report) -> str:
        texts = [getattr(b, "text", "") for b in report.blocks]
        return "\n".join(texts[texts.index("Answers in brief"):texts.index("The policy")])

    assert "Results await a reviewer." in brief(study["report"]) and "F-0" not in brief(study["report"])
    effects = [f for f in reviewed_findings(run)["findings"] if f.get("impact")]
    for f in reviewed_findings(run)["findings"]:
        if f["status"] == "candidate":
            accept = f["id"] == effects[0]["id"]
            record_review(run, f["id"], "accepted" if accept else "rejected", "reviewer",
                          checklist=YES if accept else None)
    sign_off(run, "reviewer")
    write_reviewed_reports(run, pack)
    english = (run / "reviewed" / "report_en.html").read_text("utf-8")
    summary = english[english.index(">Answers in brief<"):english.index(">The policy<")]
    assert re.findall(r"F-\d{4}", summary) == [effects[0]["id"]]
    assert "Results not retained in review." in summary        # the other question: its results were refused
    # The answers of the checklist are in the methods annex.
    assert english.index(">Methods annex<") < english.index("Reviewer&#x27;s checklist")


def test_what_prevents_an_answer_is_said_with_what_would_allow_it(studies: dict[str, dict[str, Any]]
                                                                  ) -> None:
    study = studies["clean_air_regulation"]
    table = next(t for t in study["report"].tables() if t.caption == T["c_unanswered"][0])
    assert {row[0] for row in table.rows} == {"EQ3. Which vehicle owners does the restriction reach?"}
    assert all(row[1] and row[2] != "" for row in table.rows) and any(row[2] != "–" for row in table.rows)
    assert T["all_answerable"][0] in studies["reminder_letter_trial"]["report"].text()


def test_what_cannot_be_concluded_is_said_under_each_question(studies: dict[str, dict[str, Any]]) -> None:
    for study in studies.values():
        report = study["report"]
        live = [f for f in study["bundle"].findings if f.get("impact") and f["status"] == "candidate"]
        broken = [f["id"] for f in study["bundle"].findings if f.get("impact")
                  and f["status"] == "not_credible"]
        text = report.text()
        for finding in live:
            assert re.search(rf"{finding['id']}\b[^\n]*: not accepted by a reviewer yet", text)
            if not finding["impact"]["detected"]:
                assert re.search(rf"{finding['id']}\b[^\n]*: no effect was detected", text)
        for name in broken:
            assert re.search(rf"{name}\b[^\n]*: failed a decisive check", text)
    assert any(f["status"] == "not_credible" for f in studies["training_jobseekers"]["bundle"].findings)


def test_both_languages_have_the_same_blocks(studies: dict[str, dict[str, Any]]) -> None:
    for name, study in studies.items():
        french = build_report(study["bundle"], study["pack"], "fr")
        assert [type(b) for b in french.blocks] == [type(b) for b in study["report"].blocks], name
        for a, b in zip(study["report"].tables(), french.tables(), strict=True):
            assert len(a.rows) == len(b.rows) and a.count_columns == b.count_columns
    same = {"question", "version", "kind", "impact", "l_impact", "phases", "k_programme", "k_information",
            "k_service"}
    assert [k for k, (en, fr) in T.items() if not en or not fr or (en == fr and k not in same)] == []
    # The fixed wording of the report claims nothing on causes: only an impact finding may. The labels of
    # the theory of change speak of hypotheses, and the report says so above the diagram.
    allowed = {"c_theory", "leads", "l_impact"}
    assert [k for k, pair in T.items() for text in pair if causal_issues(text) and k not in allowed] == []


def test_the_matrix_is_exported_and_agrees_with_the_findings(studies: dict[str, dict[str, Any]]) -> None:
    for study in studies.values():
        exports = study["run"] / "exports"
        with (exports / "evaluation_matrix.csv").open(encoding="utf-8", newline="") as source:
            rows = list(csv.DictReader(source))
        assert list(rows[0]) == list(COLUMNS)
        known = {f["id"] for f in json.loads((exports / "findings.json").read_text("utf-8"))["findings"]}
        named = {name for row in rows for name in row["findings"].split("; ") if name}
        assert named and named <= known
        manifest = json.loads((exports / "manifest.json").read_text("utf-8"))
        assert "evaluation_matrix.csv" in manifest["files"]


def test_a_study_without_questions_keeps_its_report(product_exports: Any, pack: Any) -> None:
    assert product_exports.matrix == [] and not pack.evaluation.questions
    report = build_report(product_exports, pack, "en")
    assert "Answers in brief" not in headings(report, 2) and "Functions" not in headings(report, 1)
    assert "evaluation_matrix.csv" not in product_exports.files


def test_the_state_of_a_question(studies: dict[str, dict[str, Any]]) -> None:
    study = studies["clean_air_regulation"]
    pack, run = study["pack"], study["run"]
    rows = build_matrix(pack, load_registry(entry_points=[]), run)
    findings = json.loads((run / "exports" / "findings.json").read_text("utf-8"))["findings"]
    states = {a["question"]: a["state"] for a in by_question(pack, rows, findings)}
    assert states == {"EQ1": "can_be_run", "EQ2": "awaiting", "EQ3": "unanswerable", "EQ4": "awaiting",
                      "EQ5": "can_be_run"}
    for status, state in (("validated", "answered"), ("not_credible", "not_credible"),
                          ("rejected", "not_retained")):
        changed = [{**f, "status": status} for f in findings]
        assert {a["question"]: a["state"] for a in by_question(pack, rows, changed)}["EQ2"] == state
    assert {a["state"] for a in by_question(pack, rows, [])} <= set(STATES)


def test_the_theory_of_change_is_drawn_whole() -> None:
    columns = [("Inputs", [("I1", "Money")]), ("Activities", []),
               ("Outputs", [("P1", "Meals are served"), ("P2", "A <very> long text " * 12)])]
    links = [("I1", "P1"), ("I1", "P2"), ("P1", "P2")]
    drawing = charts.theory_of_change(columns, links, label="How it works")
    assert drawing.count("<rect") == 1 + 3 and drawing.count("marker-end") == 3
    assert "Activities" not in drawing and "&lt;very&gt;" in drawing and "…" in drawing
    assert 'aria-label="How it works"' in drawing and "http" not in drawing.replace("http://www.w3.org", "")


def test_the_diagram_has_its_table(studies: dict[str, dict[str, Any]]) -> None:
    study = studies["clean_air_regulation"]
    blocks = study["report"].blocks
    at = next(i for i, b in enumerate(blocks) if isinstance(b, Figure)
              and b.caption == WITH_EVIDENCE["h_theory"][0])
    table = blocks[at + 1]
    theory = study["pack"].evaluation.theory_of_change
    assert isinstance(table, Table) and len(table.rows) == len(theory.links)
    said = " ".join(cell for row in table.rows for cell in row)
    assert all(link.assumption["en"] in said for link in theory.links if link.assumption)
    # The study asks how the policy works: the state of each link is there, before any evidence.
    assert said.count(WITH_EVIDENCE["unexamined"][0]) == len(theory.links)
