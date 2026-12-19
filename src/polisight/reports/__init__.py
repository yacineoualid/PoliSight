"""Deterministic reports: fixed templates filled with findings and protected tables."""

from __future__ import annotations

import hashlib
from pathlib import Path

from polisight.core.pack import Pack
from polisight.disclosure.export import ExportBundle, build_exports, write_manifest
from polisight.reports.build import build_report
from polisight.reports.render import pdf_available, write
from polisight.reports.strings import LANGUAGES, text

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
