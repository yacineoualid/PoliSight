"""What a French reader sees: figures with a comma, no English sentence of the engine, and the same figures
(`src/polisight/core/french.py`, `engine_fr.yaml`)."""

from __future__ import annotations

import ast
import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml

from polisight.core import french
from polisight.reports.build import build_report
from polisight.reports.model import Bullets, Paragraph, Report, Table
from polisight.reports.render import in_french, to_html
from polisight.validation.review import reviewed_findings
from tests.conftest import REPO

ENGINE = REPO / "src" / "polisight"
WORDING = yaml.safe_load((ENGINE / "core" / "engine_fr.yaml").read_text(encoding="utf-8"))
FIGURE = re.compile(r"\d+(?:[.,]\d+)*")


@pytest.mark.parametrize(("written", "read"), [
    ("-4.279 µg/m³ (intervalle : -4.78 à -3.237).", "-4,279 µg/m³ (intervalle : -4,78 à -3,237)."),
    ("0.03, 0.05, 0.08", "0,03 ; 0,05 ; 0,08"),
    ("1 770.58 florins, seuil 0.8.", "1 770,58 florins, seuil 0,8."),
    ("PoliSight 0.3.0, numpy 2.1.3, version 1.0", "PoliSight 0.3.0, numpy 2.1.3, version 1.0"),
    ("le 31.12.2026, PM2.5, F-0001.s1", "le 31.12.2026, PM2.5, F-0001.s1"),
    ("« Enquête 2.0 » donne 2.5", "« Enquête 2.0 » donne 2,5"),
    ("4,3 % et 12", "4,3 % et 12"),
])
def test_a_figure_takes_a_comma_and_a_version_a_date_or_a_name_does_not(written: str, read: str) -> None:
    assert french.commas(written) == read
    assert french.commas(read) == read                                  # once is enough


def test_each_sentence_keeps_what_it_holds() -> None:
    for english, said in WORDING["sentences"]:
        held = re.findall(r"\{(\w+)\}", english)
        assert sorted(held) == sorted(set(re.findall(r"\{(\w+)\}", said))), english
        filled = re.sub(r"\{\w+\}", "x1", english)
        assert french.translated(filled) is not None, english
    assert french.both("not a sentence of the engine")["fr"] == "not a sentence of the engine"


def _said(node: ast.AST) -> Iterator[str]:
    """The sentences that an expression may give, a name or a figure written x1."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        yield node.value
    elif isinstance(node, ast.JoinedStr):
        yield "".join(p.value if isinstance(p, ast.Constant) else "x1" for p in node.values)  # type: ignore[misc]
    elif isinstance(node, ast.IfExp):
        yield from (*_said(node.body), *_said(node.orelse))
    elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        yield from (a + b for a in _said(node.left) for b in _said(node.right))
    elif isinstance(node, ast.List | ast.Tuple):
        for part in node.elts:
            yield from _said(part)
    elif isinstance(node, ast.BoolOp):
        for part in node.values:
            yield from _said(part)


def _sources() -> Iterator[tuple[Path, ast.Call]]:
    for folder in ("prep", "analysis", "impact", "economics", "simulation", "library", "qualitative",
                   "validation"):
        for path in sorted((ENGINE / folder).glob("*.py")):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call):
                    yield path, node


def test_every_sentence_that_the_engine_can_write_has_its_french() -> None:
    """Read in the source: also those that no demonstration ever triggers."""
    found: dict[str, str] = {}
    for path, call in _sources():
        name = ast.unparse(call.func)
        lines: list[ast.AST] = [k.value for k in call.keywords if k.arg and k.arg.endswith("evidence")]
        if name.endswith("journal.log"):
            lines += call.args[3:4]
        elif name.endswith("ctx.log") or name == "log":
            lines += call.args[2:3]
        elif name.endswith("factory.add"):
            lines += [k.value for k in call.keywords if k.arg == "questions"]
        elif name.endswith(("common.withheld", "self._withhold")) and len(call.args) > 1:
            found |= {f"estimate withheld: {said}": path.name for said in _said(call.args[1])}
        found |= {said: path.name for line in lines for said in _said(line)}
    # Written from names that are only known in a run: the ways of inference (next test), the units counted
    # (the shared studies, below), and `column gt value`, whose two forms are in the table.
    known = {"", "x1", "inference: x1", "estimate withheld: x1", "x1: x1, x1: x1", "x1 x1 x1"}
    assert len(found) > 80
    missing = {said: name for said, name in found.items()
               if said not in known and french.translated(said) is None}
    assert missing == {}


def test_every_step_and_every_way_of_inference_has_its_french() -> None:
    steps = {said for _, call in _sources() for name in [ast.unparse(call.func)]
             if name.endswith((".log",)) or name == "log" for said in _said(call.args[0]) if call.args}
    assert {s for s in steps if s.isalpha()} - set(WORDING["steps"]) == set()
    ways = set()
    for path in (ENGINE / "impact").glob("*.py"):
        ways |= {said for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
                 if isinstance(node, ast.Constant | ast.JoinedStr) for said in _said(node)
                 if re.match(r"(robust|cluster-robust|heteroskedasticity|wild|randomisation test|placebo test"
                             r"|autoregressive)\b.*(errors|draws|clusters|places|interval|autocorrelation)",
                             said)}
    assert len(ways) >= 8
    assert [way for way in ways if french.translated(f"inference: {way}") is None] == []


def test_what_the_shared_studies_show_is_in_french(studies: dict[str, dict[str, Any]]) -> None:
    for name, study in studies.items():
        doc = reviewed_findings(study["run"])
        for finding in doc["findings"]:
            shown = french.displayed(finding)
            lines = [line for said in shown["filters"].values() for line in said["evidence"]]
            assert [x["en"] for x in [*lines, *shown["expert_questions"]] if x["en"] == x["fr"]] == [], name
            for figure in shown["statistics"]:
                variable = re.search(r":(median|rate|rate_pct|share_pct)$", figure["name"])
                assert variable or figure["label"]["fr"] != figure["name"].replace("_", " ") \
                    or figure["name"] == "documents", (name, figure["name"])
            assert not re.search(r"\d\.\d", shown["statement"]["text"]["fr"]), (name, finding["id"])
            assert finding["statement"] == reviewed_findings(study["run"])["findings"][
                doc["findings"].index(finding)]["statement"]                   # the file is not touched
        lines = (study["run"] / "journal.jsonl").read_text(encoding="utf-8").splitlines()
        for entry in french.journal(json.loads(line) for line in lines if line.strip()):
            neutral = re.fullmatch(r"\S+ = \S+( [/>-] \S+)?", entry["message"]["en"])
            assert neutral or entry["message"]["fr"] != entry["message"]["en"], (name, entry["message"])


def _figures(report: Report) -> list[str]:
    page = re.sub(r"<style.*?</style>", "", to_html(report, "masqué"), flags=re.DOTALL)
    return [n.replace(",", ".") for text in re.findall(r">([^<>]+)<", page) for n in FIGURE.findall(text)]


def test_the_french_report_holds_the_same_figures(studies: dict[str, dict[str, Any]]) -> None:
    """In the same order: only the way they are written changes."""
    for study in studies.values():
        before = build_report(study["bundle"], study["pack"], "fr")
        after = in_french(before)
        assert _figures(before) == _figures(after)
        assert len(_figures(before)) > 300
        printed = (study["run"] / "exports" / "report_fr.html").read_text(encoding="utf-8")
        said = " ".join(re.findall(r">([^<>]+)<", re.sub(r"<style.*?</style>", "", printed, flags=re.DOTALL)))
        software = {str(v) for v in study["bundle"].registry["libraries"].values()}
        left = {n for n in re.findall(r"(?<![\w.])\d+\.\d+(?![\w.])", said)} - software
        assert left == set()
        english = (study["run"] / "exports" / "report_en.html").read_text(encoding="utf-8")
        assert re.search(r">[^<>]*\d\.\d[^<>]*<", english)                    # English keeps its point


def test_the_words_of_others_are_shown_as_they_were_written() -> None:
    """A person, a document, the study: "article 3.2" is not a figure."""
    comment, claim = "voir l'article 3.2", "Le décret, section 4.1, nomme l'autorité"
    kept = french.words_of_others({"review": {"comment": comment}, "at": "0.8"}, [claim, 0.8, "aucun"])
    assert kept == [claim, comment]                                     # not a figure alone
    report = Report("Étude", "", "fr", [
        Paragraph(f"Effet : 1.5 point. {comment} ; écart 0.8."), Bullets([claim, "part : 2.5 %"]),
        Table(["n"], [[comment, "3.2"]]), Table(["numpy"], [["2.1"]], verbatim=True)], kept=kept)
    shown = in_french(report).text()
    for words in (comment, claim, "Effet : 1,5 point.", "écart 0,8.", "part : 2,5 %", "\n3,2", "2.1"):
        assert words in shown, words
    said = f"« Une règle » : {claim} (à 1.5 km)."
    finding = {"statement": {"text": {"en": "", "fr": said}}, "document": {"claim": claim}}
    assert french.statement(finding)["fr"] == f"« Une règle » : {claim} (à 1,5 km)."


def test_the_demonstrations_are_written_in_both_languages() -> None:
    def alone(value: Any, where: str) -> Iterator[str]:
        if isinstance(value, dict):
            if isinstance(value.get("en"), str) and not value.get("fr"):
                yield where
            for key, part in value.items():
                yield from alone(part, f"{where}.{key}")
        elif isinstance(value, list):
            for i, part in enumerate(value):
                yield from alone(part, f"{where}[{i}]")
    for path in sorted((REPO / "packs").glob("*/pack.yaml")):
        assert list(alone(yaml.safe_load(path.read_text(encoding="utf-8")), path.parent.name)) == []
