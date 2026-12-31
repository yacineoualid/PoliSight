"""Deterministic reports (SPEC rows LL-6, PR-6; milestone 3)."""

from __future__ import annotations

import ast
import re
import sys
import zipfile
from pathlib import Path

import pytest
from docx import Document

from polisight.cli import main
from polisight.core import french
from polisight.core.pack import Pack
from polisight.disclosure.export import ExportBundle
from polisight.reports import ReportError, write_reports
from polisight.reports.build import build_report
from polisight.reports.model import Figure, Heading, Table
from polisight.reports.render import in_french, pdf_available, to_docx, to_html
from polisight.reports.strings import LANGUAGES, REASONS_FR, STRINGS
from tests.conftest import PACK_DIR, REPO, Run

CAUSAL = re.compile(
    r"\b(causes?d?|leads? to|led to|results? in|thanks to|due to|because of|impact of|effect of the "
    r"(label|scheme|programme)|grâce à|à cause de|entraîne|provoque|permet de|a pour effet|"
    r"conduit à|impact de)\b", re.IGNORECASE)
LABELLING = re.compile(r"fraud|suspect|suspicious|cheat|failing firm|défaillan|tricheu|"
                       r"frauduleu", re.IGNORECASE)


def test_report_without_llm(product_exports: ExportBundle, pack: Pack) -> None:
    """A full report is produced by templates alone: no model, no network (LL-6)."""
    exports = product_exports.run_dir / "exports"
    for lang in LANGUAGES:
        for suffix in ("html", "docx"):
            assert (exports / f"report_{lang}.{suffix}").stat().st_size > 20_000
    report = build_report(product_exports, pack, "en")
    headings = [b.text for b in report.blocks if isinstance(b, Heading) and b.level == 2]
    assert headings == ["About this report", "How to read this report",
                        "Results by evaluation function", "Structure of the population",
                        "Atypical cases", "Entry cohorts", "Free-text descriptions",
                        "What the data cover", "Limits", "Structures examined and not retained",
                        "Methods annex"]
    assert len(report.tables()) >= 20 and sum(isinstance(b, Figure) for b in report.blocks) == 2
    # The reports package reaches no model and no network: it imports neither.
    for path in (REPO / "src" / "polisight" / "reports").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            modules = [a.name for a in node.names] if isinstance(node, ast.Import) else (
                [node.module] if isinstance(node, ast.ImportFrom) and node.module else [])
            assert not any(m.split(".")[0] in {"polisight.llm", "requests", "httpx", "urllib",
                                               "socket", "http", "openai"} or m.startswith(
                "polisight.llm") for m in modules), path.name


def test_report_states_what_it_is(product_exports: ExportBundle, pack: Pack) -> None:
    text = build_report(product_exports, pack, "en").text()
    assert "none of the results of this report has been reviewed by an expert" in text
    assert "It measures no effect of the policy" in text
    assert "not administrative categories" in text
    assert "neither a fault nor a failure" in text
    assert "No language model wrote them" in text
    assert "accepted in review" not in text  # nothing is validated before a reviewer decides


def test_every_finding_and_limit_is_in_the_report(product_exports: ExportBundle, pack: Pack) -> None:
    for lang in LANGUAGES:
        text = build_report(product_exports, pack, lang).text()
        for finding in product_exports.findings:
            assert finding["id"] in text
            assert finding["statement"]["text"][lang] in text
        for limit in product_exports.limits:
            assert limit["id"] in text
            assert limit["limit_fr" if lang == "fr" else "limit"] in text
    rejected = [f for f in product_exports.findings if f["status"] == "rejected"]
    assert rejected and all(REASONS_FR[f["reason"]] in text for f in rejected)


def test_languages_have_the_same_structure(product_exports: ExportBundle, pack: Pack) -> None:
    english, french = (build_report(product_exports, pack, lang) for lang in LANGUAGES)
    assert [type(b) for b in english.blocks] == [type(b) for b in french.blocks]
    for a, b in zip(english.tables(), french.tables(), strict=True):
        assert len(a.rows) == len(b.rows) and a.count_columns == b.count_columns
    same = {"mode", "k", "silhouette", "davies_bouldin", "calinski_harabasz", "segment",
            "variable", "iforest", "documents", "version", "f_expert",
            "fam_documents", "fam_qualitative"}  # the same word in both languages
    assert [key for key, (en, fr) in STRINGS.items()
            if not en or not fr or (en == fr and key not in same)] == []


def test_no_causal_wording_in_templates(product_exports: ExportBundle, small_exports: ExportBundle,
                                        pack: Pack) -> None:
    for sentences in STRINGS.values():
        for sentence in sentences:
            assert not CAUSAL.search(sentence), sentence
            assert not LABELLING.search(sentence), sentence
    for bundle in (product_exports, small_exports):
        for lang in LANGUAGES:
            text = build_report(bundle, pack, lang).text()
            assert not CAUSAL.search(text), CAUSAL.search(text)
            assert not LABELLING.search(text), LABELLING.search(text)


def test_html_report_stands_alone(product_exports: ExportBundle) -> None:
    """No script, no link, no remote address: the file can be opened on an offline machine."""
    for lang in LANGUAGES:
        html = (product_exports.run_dir / "exports" / f"report_{lang}.html").read_text(encoding="utf-8")
        assert html.startswith("<!DOCTYPE html>") and f'<html lang="{lang}">' in html
        assert not re.search(r"<script|<link|<iframe|<img|@import|url\(", html, re.IGNORECASE)
        remote = set(re.findall(r"https?://[^\s\"'<>]+", html))
        assert remote <= {"http://www.w3.org/2000/svg"}  # the SVG namespace, not a request
        assert html.count("<svg") == 2 and html.count('role="img"') == 2
        assert html.count("<table>") == html.count("</table>") >= 20


def test_html_escapes_content(product_exports: ExportBundle, pack: Pack) -> None:
    report = build_report(product_exports, pack, "en")
    report.blocks.insert(0, Table(["<b>x</b>"], [["<script>alert(1)</script> & co"]], "a < b"))
    html = to_html(report, "withheld")
    assert "<script>" not in html and "&lt;script&gt;alert(1)&lt;/script&gt; &amp; co" in html


def test_word_report_has_the_same_tables(product_exports: ExportBundle, pack: Pack) -> None:
    for lang in LANGUAGES:
        report = build_report(product_exports, pack, lang)
        report = in_french(report) if lang == "fr" else report           # figures with a comma, nothing else
        document = Document(str(product_exports.run_dir / "exports" / f"report_{lang}.docx"))
        assert len(document.tables) == len(report.tables())
        for written, table in zip(document.tables, report.tables(), strict=True):
            assert [c.text for c in written.rows[0].cells] == table.columns
            assert [[c.text for c in row.cells] for row in written.rows[1:]] == table.rows
        paragraphs = "\n".join(p.text for p in document.paragraphs)
        assert report.title in paragraphs
        for finding in product_exports.findings[:3]:
            assert french.statement(finding)[lang] in paragraphs or finding["status"] != "candidate"
        assert to_docx(report) == to_docx(report)  # same bytes on every run
        with zipfile.ZipFile(product_exports.run_dir / "exports" / f"report_{lang}.docx") as archive:
            assert {info.date_time for info in archive.infolist()} == {(1980, 1, 1, 0, 0, 0)}


def test_withheld_cells_are_marked(small_exports: ExportBundle, pack: Pack) -> None:
    english, french = (build_report(small_exports, pack, lang) for lang in LANGUAGES)
    cells_en = [c for t in english.tables() for row in t.rows for c in row]
    cells_fr = [c for t in french.tables() for row in t.rows for c in row]
    assert cells_en.count("withheld") == cells_fr.count("non communiqué") > 20
    assert "No segmentation passed the filters" in english.text()
    assert "Size of the segments" not in english.text()


@pytest.mark.skipif(not pdf_available(), reason="WeasyPrint is not installed")
def test_pdf_report(pack: Pack, product_run: Run, product_exports: ExportBundle,
                    tmp_path: Path) -> None:
    import shutil

    run = tmp_path / "run"
    shutil.copytree(product_run.out, run)
    bundle = write_reports(run, pack, languages=["fr"], formats=["pdf"])
    data = (run / "exports" / "report_fr.pdf").read_bytes()
    assert data.startswith(b"%PDF") and len(data) > 30_000
    assert set(bundle.files) >= {"report_fr.pdf", "findings.json"}
    assert not (run / "exports" / "report_en.html").exists()  # earlier reports are cleared


def test_unknown_format_is_refused(pack: Pack, product_run: Run, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ReportError, match="unknown"):
        write_reports(product_run.out, pack, formats=["odt"])
    monkeypatch.setitem(sys.modules, "weasyprint", None)  # as on a machine without the library
    with pytest.raises(ReportError, match="HTML and Word are always available"):
        write_reports(product_run.out, pack, formats=["pdf"])


def test_report_command_prints_aggregates_only(product_run: Run, product_exports: ExportBundle,
                                               tmp_path: Path,
                                               capsys: pytest.CaptureFixture[str]) -> None:
    import shutil

    run = tmp_path / "run"
    shutil.copytree(product_run.out, run)
    code = main(["report", "--pack", str(PACK_DIR), "--run", str(run), "--lang", "en",
                 "--format", "html"])
    out = capsys.readouterr().out
    assert code == 0
    assert "disclosure scan of the exports: PASS" in out and "cells withheld:" in out
    assert re.search(r"report_en\.html {2}sha256 [0-9a-f]{16}", out) and "report_fr" not in out
    assert not re.search(r"SU\d{4}", out) and "exemple-synthetique" not in out
    code = main(["report", "--pack", str(PACK_DIR), "--run", str(tmp_path / "absent")])
    assert code == 2 and "analyse" in capsys.readouterr().err
