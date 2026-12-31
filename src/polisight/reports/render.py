"""Render a report to HTML, Word and PDF.

The HTML file stands alone: styles and figures are inline, nothing is fetched. The Word
file holds the same text and tables; figures are left to the tables that carry the same
numbers. PDF is the HTML printed by WeasyPrint, when that library is installed.
"""

from __future__ import annotations

import io
import zipfile
from dataclasses import replace
from datetime import datetime
from html import escape
from pathlib import Path

from polisight.core.french import commas, through
from polisight.reports.model import Block, Bullets, Figure, Heading, Paragraph, Report, Table

CSS = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { margin: 0; background: #f6f6f4; color: #191919;
       font: 15px/1.55 system-ui, -apple-system, 'Segoe UI', sans-serif; }
main { max-width: 60rem; margin: 0 auto; padding: 2.5rem 2rem 4rem; background: #ffffff; }
h1 { font-size: 1.75rem; line-height: 1.25; margin: 0 0 .25rem; }
.subtitle { color: #666666; margin: 0 0 1.5rem; }
h2 { font-size: 1.3rem; margin: 2.5rem 0 .75rem; padding-top: 1rem; border-top: 1px solid #dddddd; }
h3 { font-size: 1.05rem; margin: 1.75rem 0 .5rem; }
p, li { max-width: 46rem; }
p.lead { padding: .75rem 1rem; background: #f1f5fb; border-left: 4px solid #257de0; }
p.note { color: #444444; font-size: .93rem; }
.scroll { overflow-x: auto; margin: 1rem 0 1.5rem; }
table { border-collapse: collapse; font-size: .9rem; font-variant-numeric: tabular-nums; }
caption { caption-side: top; text-align: left; font-weight: 600; padding-bottom: .4rem; }
th, td { padding: .3rem .7rem; border-bottom: 1px solid #e3e3e3; text-align: left;
         vertical-align: top; }
thead th { border-bottom: 2px solid #999999; font-weight: 600; }
td.num, th.num { text-align: right; white-space: nowrap; }
td.withheld { color: #666666; font-style: italic; }
figure { margin: 1rem 0 1.5rem; }
figure svg { max-width: 100%; height: auto; }
figcaption { color: #444444; font-size: .9rem; }
@page { size: A4; margin: 18mm 15mm; }
@media print { body { background: #ffffff; font-size: 10.5pt; } main { padding: 0; max-width: none; }
               h2 { break-after: avoid; } tr, figure { break-inside: avoid; } }
"""


def to_html(report: Report, withheld: str) -> str:
    """A self-contained HTML document."""
    out = ['<!DOCTYPE html>', f'<html lang="{report.lang}">', '<head>', '<meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width, initial-scale=1">',
           f'<title>{escape(report.title)}</title>', f'<style>{CSS}</style>', '</head>',
           '<body>', '<main>', f'<h1>{escape(report.title)}</h1>',
           f'<p class="subtitle">{escape(report.subtitle)}</p>']
    for block in report.blocks:
        if isinstance(block, Heading):
            out.append(f'<h{block.level}>{escape(block.text)}</h{block.level}>')
        elif isinstance(block, Paragraph):
            css = f' class="{block.style}"' if block.style != "normal" else ""
            out.append(f'<p{css}>{escape(block.text)}</p>')
        elif isinstance(block, Bullets):
            out.append('<ul>' + ''.join(f'<li>{escape(item)}</li>' for item in block.items) + '</ul>')
        elif isinstance(block, Figure):
            out.append(f'<figure>{block.svg}<figcaption>{escape(block.caption)}</figcaption></figure>')
        elif isinstance(block, Table):
            out.append('<div class="scroll"><table>')
            if block.caption:
                out.append(f'<caption>{escape(block.caption)}</caption>')
            out.append('<thead><tr>')
            for i, column in enumerate(block.columns):
                css = ' class="num"' if i in block.numeric_columns else ''
                kind = ' data-kind="count"' if i in block.count_columns else ''
                out.append(f'<th scope="col"{css}{kind}>{escape(column)}</th>')
            out.append('</tr></thead><tbody>')
            for row in block.rows:
                out.append('<tr>')
                for i, cell in enumerate(row):
                    classes = [name for name, wanted in (("num", i in block.numeric_columns),
                                                         ("withheld", cell == withheld)) if wanted]
                    css = f' class="{" ".join(classes)}"' if classes else ''
                    out.append(f'<td{css}>{escape(cell)}</td>')
                out.append('</tr>')
            out.append('</tbody></table></div>')
    out += ['</main>', '</body>', '</html>']
    return "\n".join(out) + "\n"


def _fixed_zip(data: bytes) -> bytes:
    """The same archive with fixed entry dates, so that two runs give the same bytes."""
    source = zipfile.ZipFile(io.BytesIO(data))
    target = io.BytesIO()
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for info in source.infolist():
            entry = zipfile.ZipInfo(info.filename, date_time=(1980, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = info.external_attr
            archive.writestr(entry, source.read(info.filename))
    return target.getvalue()


def to_docx(report: Report) -> bytes:
    """A Word document with the same headings, sentences and tables."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    document = Document()
    fixed = datetime(2000, 1, 1)
    properties = document.core_properties
    properties.title, properties.subject, properties.author = report.title, report.subtitle, "PoliSight"
    properties.language = report.lang
    properties.created = properties.modified = properties.last_printed = fixed
    properties.revision = 1
    document.styles["Normal"].font.size = Pt(10)
    document.add_heading(report.title, level=0)
    document.add_paragraph(report.subtitle)
    for block in report.blocks:
        if isinstance(block, Heading):
            document.add_heading(block.text, level=block.level - 1)
        elif isinstance(block, Paragraph):
            paragraph = document.add_paragraph()
            run = paragraph.add_run(block.text)
            run.bold = block.style == "lead"
            run.italic = block.style == "note"
        elif isinstance(block, Bullets):
            for item in block.items:
                document.add_paragraph(item, style="List Bullet")
        elif isinstance(block, Table):
            if block.caption:
                document.add_paragraph().add_run(block.caption).bold = True
            table = document.add_table(rows=1, cols=len(block.columns))
            table.style = "Light Grid Accent 1"
            for cell, column in zip(table.rows[0].cells, block.columns, strict=True):
                cell.text = column
            for row in block.rows:
                cells = table.add_row().cells
                for i, (cell, value) in enumerate(zip(cells, row, strict=True)):
                    cell.text = value
                    if i in block.numeric_columns:
                        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
            document.add_paragraph()
        # Figures are not drawn in Word: the table that follows each one holds its numbers.
    buffer = io.BytesIO()
    document.save(buffer)
    return _fixed_zip(buffer.getvalue())


def pdf_available() -> bool:
    try:
        import weasyprint  # noqa: F401
    except Exception:  # the library needs system libraries that may be absent
        return False
    return True


def to_pdf(html: str) -> bytes:
    """The HTML report printed to PDF; needs WeasyPrint and its system libraries."""
    import weasyprint

    return bytes(weasyprint.HTML(string=html).write_pdf())


def in_french(report: Report) -> Report:
    """The same report with French figures: 4.058 is printed 4,058, in sentences, tables and drawings. The
    words of a person, of a document or of the study are printed as they were written."""
    def said(text: str) -> str:
        return commas(text, report.kept)

    def block(one: Block) -> Block:
        if isinstance(one, Heading | Paragraph):
            return replace(one, text=said(one.text))
        if isinstance(one, Bullets):
            return Bullets([said(item) for item in one.items])
        if isinstance(one, Figure):
            return Figure(through(one.svg, said), said(one.caption), said(one.alt))
        rows = one.rows if one.verbatim else [[said(cell) for cell in row] for row in one.rows]
        return replace(one, rows=rows, columns=[said(name) for name in one.columns],
                       caption=said(one.caption))
    return replace(report, blocks=[block(one) for one in report.blocks])


def write(report: Report, folder: Path, formats: list[str], withheld: str) -> dict[str, Path]:
    """Write the report in the requested formats; returns format -> path."""
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"report_{report.lang}"
    report = in_french(report) if report.lang == "fr" else report
    html = to_html(report, withheld)
    written: dict[str, Path] = {}
    if "html" in formats:
        written["html"] = folder / f"{stem}.html"
        written["html"].write_text(html, encoding="utf-8")
    if "docx" in formats:
        written["docx"] = folder / f"{stem}.docx"
        written["docx"].write_bytes(to_docx(report))
    if "pdf" in formats:
        written["pdf"] = folder / f"{stem}.pdf"
        written["pdf"].write_bytes(to_pdf(html))
    return written
