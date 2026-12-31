"""In the report of a study: what its protocol expected, what came, and what changed in the analyses."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from polisight.evaluation.plan import run_lock
from polisight.planning.protocol import compared, of_run
from polisight.planning.wording import moment, number, t
from polisight.reports.model import Bullets, Heading, Paragraph, Report, Table

VERDICTS = {"F": ("feasible", "possible"), "C": ("feasible on conditions", "possible sous conditions"),
            "N": ("not feasible", "impossible")}


def _verdict(name: str, lang: str) -> str:
    return VERDICTS[name][0 if lang == "en" else 1]


def _smallest(found: dict[str, float] | float | None, kind: str, lang: str) -> str:
    if found is None:
        return "–"
    low, high = (found["low"], found["high"]) if isinstance(found, dict) else (found, found)
    a, b = number(low, lang), number(high, lang)
    said = a if a == b else t("to", lang, low=a, high=b)
    return f"{said} {t('points', lang)}" if kind == "share" else said


def add_since(report: Report, run_dir: Path, titles: dict[str, Any], least: int, lang: str) -> None:
    """Nothing is added to the report of a study that had no protocol."""
    found = of_run(run_dir)
    if found is None:
        return
    mark = found["seal"]
    report.add(Heading(t("h_since", lang)), Paragraph(t(
        "since_note", lang, number=mark["number"], at=moment(mark["at"]), by=mark["by"],
        hash=mark["hash"][:16])))
    amended = [t("amended", lang, at=moment(m["at"]), reason=m["reason"])
               for m in found["history"] if m["parent"]]
    if amended:
        report.add(Bullets(amended))
    said = compared(found, run_dir, least)
    rows = []
    for file in said["files"]:
        name = file["description"] or file["file"]
        if not file["arrived"]:
            rows.append([name, "–", "–", t("not_arrived", lang)])
        for r in file["rows"]:
            real = r["found"] if isinstance(r["found"], str) else number(r["found"], lang)
            rows.append([name, t(r["what"], lang), number(r["expected"], lang), real])
    if rows:
        report.add(Table([t("file", lang), t("figure", lang), t("expected", lang), t("found", lang)], rows,
                         t("c_found", lang)))
    designs = [[d["question"], d["title"].get(lang) or d["title"]["en"], _verdict(d["expected"], lang),
                f"{_verdict(d['found'], lang)}. {d['reason'].get(lang, '')}".strip(". ") if d["found"] == "N"
                else _verdict(d["found"], lang), _smallest(d["smallest"], d["kind"], lang),
                _smallest(d["smallest_found"], d["kind"], lang)] for d in said["designs"]]
    if designs:
        heads = ("question", "design", "then", "now", "smallest_then", "smallest_now")
        report.add(Table([t(k, lang) for k in heads], designs, t("c_designs", lang)))
    if run_lock(run_dir) is None:
        report.add(Paragraph(t("not_locked", lang)))
        return
    changed = [[c["question"], (titles.get(c["method"]) or {}).get(lang) or c["method"],
                t("changed", lang, fields=", ".join(t(f"f_{f}", lang) for f in c["fields"]))
                if c["what"] == "changed" else t(c["what"], lang)] for c in said["analyses"]]
    report.add(Table([t(k, lang) for k in ("question", "design", "change")], changed, t("c_changed", lang))
               if changed else Paragraph(t("as_planned", lang)))
