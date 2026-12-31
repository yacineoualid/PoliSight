"""Deterministic reports: fixed templates filled with findings and protected tables."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from polisight.core.pack import Pack
from polisight.disclosure.export import ExportBundle, build_exports, write_manifest
from polisight.reports.build import build_report
from polisight.reports.render import pdf_available, write
from polisight.reports.strings import LANGUAGES, text
from polisight.validation.review import reviewed_findings

FORMATS = ("html", "docx", "pdf")


class ReportError(RuntimeError):
    pass


def write_reports(run_dir: Path, pack: Pack, languages: list[str] | None = None,
                  formats: list[str] | None = None) -> ExportBundle:
    """Export the tables and findings of a run, then write its reports.

    Everything is written under `exports/` of the run, and the manifest lists every file
    with its hash.
    """
    languages = languages or list(LANGUAGES)
    formats = formats or ["html", "docx"]
    unknown = [x for x in languages if x not in LANGUAGES] + [x for x in formats if x not in FORMATS]
    if unknown:
        raise ReportError(f"unknown language or format: {', '.join(unknown)}")
    if "pdf" in formats and not pdf_available():
        raise ReportError("PDF needs WeasyPrint and its system libraries "
                          "(`pip install polisight[pdf]`); HTML and Word are always available")
    bundle = build_exports(run_dir, pack)
    for lang in languages:
        report = build_report(bundle, pack, lang)
        for path in write(report, run_dir / "exports", formats, text("withheld", lang)).values():
            bundle.files[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    write_manifest(bundle)
    return bundle


REVIEWED_DIR = "reviewed"


def write_reviewed_reports(run_dir: Path, pack: Pack, languages: list[str] | None = None,
                           formats: list[str] | None = None,
                           accepted_texts: list[dict[str, Any]] | None = None) -> dict[str, str]:
    """Reports of a run after its expert review, written under `reviewed/` of the run.

    Same tables as the first reports (they passed the disclosure gate); findings carry the
    reviewer's decisions and names, rejected ones are left out, and the texts the reviewer
    accepted are added. The first exports are not modified. Returns file name -> SHA-256.
    """
    languages = languages or list(LANGUAGES)
    formats = formats or ["html", "docx"]
    doc = reviewed_findings(run_dir)
    if doc["signoff"] is None:
        raise ReportError("the review of this run is not signed off")
    bundle = build_exports(run_dir, pack, write=False)      # same protected tables, nothing rewritten
    bundle.findings, bundle.signoff, bundle.limits = doc["findings"], doc["signoff"], doc["limits"]
    bundle.same_person, bundle.elsewhere = doc["same_person"], doc["elsewhere"]
    bundle.accepted_texts = list(accepted_texts or [])
    folder = run_dir / REVIEWED_DIR
    files: dict[str, str] = {}
    for lang in languages:
        report = build_report(bundle, pack, lang)
        for path in write(report, folder, formats, text("withheld", lang)).values():
            files[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    (folder / "manifest.json").write_text(
        json.dumps({"signoff": doc["signoff"], "files": files, "min_cell": bundle.min_cell},
                   indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return files
