"""Text of a document: PDF with a text layer, Word, HTML, plain text. No OCR, no network.

A document is untrusted input. It is parsed, never executed: scripts and styles of a web page are
dropped, links are not followed, and nothing embedded is opened.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

KINDS = {".pdf": "pdf", ".docx": "word", ".html": "html", ".htm": "html", ".txt": "text", ".md": "text"}
MAX_BYTES = 50_000_000


class DocumentError(ValueError):
    """A document cannot be read. Messages name the file, never its content."""


@dataclass(frozen=True)
class Block:
    """A paragraph or a heading, with the page it stands on when the format has pages."""

    text: str
    page: int | None = None
    heading: bool = False
    label: str = ""  # "Article 3" or "2.1", when the paragraph starts a numbered part


@dataclass(frozen=True)
class Extracted:
    kind: str
    title: str
    blocks: list[Block]
    pages: int  # 0 when the format has no pages
    unread_pages: int  # pages without a text layer: scanned images, for instance


# A numbered part: "Article 3", "Section 2.1", "Annexe II", "2.1.", "المادة 3".
LABEL = re.compile(
    r"^(?:(?:article|section|chapter|title|part|annex|appendix|chapitre|titre|partie|annexe)"
    r"(?: (?:\d+(?:[.-]\d+)*|[IVXLC]+|[A-Z]|premier|first)\b)?(?=[\s.:–—-]|$)"
    r"|\d{1,2}(?:\.\d{1,2})+\.?(?= )|\d{1,2}\.(?= [^\W\d])|[IVXLC]{1,6}\.(?= [^\W\d])"
    r"|المادة \d+|الفصل \w+|الباب \w+)", re.IGNORECASE)
TITLE_LENGTH = 90


def _clean(text: str) -> str:
    return re.sub(r"[ \t\u00a0\u202f]+", " ", text.replace("\u00ad", "")).strip()


def label_of(text: str) -> str:
    found = LABEL.match(text)
    return found.group(0).rstrip(" .:") if found else ""


def _is_title(line: str) -> bool:
    """A numbered line with a short name after the number, and no sentence in it."""
    return bool(label_of(line)) and len(line) < TITLE_LENGTH and line[-1] not in ".;,:" \
        and ". " not in line[len(label_of(line)) + 2:] and len(line.split()) <= 12


def _paragraphs(text: str, page: int | None = None) -> list[Block]:
    """Blocks of plain text. An empty line ends a paragraph, and so does a line that starts a numbered
    part: the text of a PDF rarely has empty lines."""
    out: list[Block] = []
    held: list[str] = []

    def flush() -> None:
        if held:
            joined = re.sub(r"(\w)- (?=[a-zà-ÿ])", r"\1", " ".join(held))  # words cut at the end of a line
            out.append(Block(joined, page, False, label_of(joined)))
            held.clear()

    lines = [_clean(line) for line in text.split("\n")]
    for i, line in enumerate(lines):
        if not line:
            flush()
            continue
        if label_of(line):
            flush()
            following = lines[i + 1] if i + 1 < len(lines) else ""
            if _is_title(line) and (not following or following[:1].isupper() or bool(label_of(following))):
                out.append(Block(line, page, True, label_of(line)))
                continue
        held.append(line)
    flush()
    return out


def _title(blocks: list[Block], text: str = "") -> str:
    first = next((_clean(line) for line in text.split("\n") if _clean(line)), "") or (
        blocks[0].text if blocks else "")
    return first if len(first) <= 160 else first[:160].rsplit(" ", 1)[0] + "…"


class _Page(HTMLParser):
    BLOCKS = frozenset({"p", "li", "td", "th", "div", "section", "article", "blockquote", "br", "tr", "dt",
                        "dd", "body", "table", "ul", "ol"})
    HEADINGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})
    DROPPED = frozenset({"script", "style", "noscript", "template", "svg"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[Block] = []
        self.title = ""
        self._text: list[str] = []
        self._heading, self._dropped, self._naming = False, 0, False

    def _flush(self) -> None:
        text = _clean(re.sub(r"\s+", " ", "".join(self._text)))
        if text and self._naming:
            self.title = text
        elif text:
            self.blocks.append(Block(text, None, self._heading or _is_title(text), label_of(text)))
        self._text = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.DROPPED:
            self._dropped += 1
        elif tag == "title":
            self._flush()
            self._naming = True
        elif tag in self.BLOCKS or tag in self.HEADINGS:
            self._flush()
            self._heading = tag in self.HEADINGS

    def handle_endtag(self, tag: str) -> None:
        if tag in self.DROPPED:
            self._dropped = max(self._dropped - 1, 0)
        elif tag == "title":
            self._flush()
            self._naming = False
        elif tag in self.BLOCKS or tag in self.HEADINGS:
            self._flush()
            self._heading = False

    def handle_data(self, data: str) -> None:
        if not self._dropped:
            self._text.append(data)

    def close(self) -> None:
        super().close()
        self._flush()


def _decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


def _pdf(raw: bytes, name: str) -> Extracted:
    try:
        from pypdf import PdfReader
        from pypdf.errors import PyPdfError
    except ImportError as exc:
        raise DocumentError(f"{name}: reading a PDF needs the `library` extra "
                            f"(pip install 'polisight[library]')") from exc
    try:
        reader = PdfReader(io.BytesIO(raw))
        if reader.is_encrypted and not reader.decrypt(""):
            raise DocumentError(f"{name}: the file is protected by a password")
        pages = [page.extract_text() or "" for page in reader.pages]
    except PyPdfError as exc:
        raise DocumentError(f"{name}: not a readable PDF ({type(exc).__name__})") from exc
    blocks = [block for i, text in enumerate(pages, start=1) for block in _paragraphs(text, i)]
    return Extracted("pdf", _title(blocks, pages[0] if pages else ""), blocks, len(pages),
                     sum(not text.strip() for text in pages))


def _word(raw: bytes, name: str) -> Extracted:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        document = Document(io.BytesIO(raw))
    except Exception as exc:  # the library lets errors of zip and XML through, of many types
        raise DocumentError(f"{name}: not a readable Word document ({type(exc).__name__})") from exc
    blocks = []
    for item in document.iter_inner_content():
        if isinstance(item, Paragraph):
            text, style = _clean(item.text), str(getattr(item.style, "name", "") or "")
            if text:
                blocks.append(Block(text, None, style.startswith(("Heading", "Title")) or _is_title(text),
                                    label_of(text)))
        elif isinstance(item, Table):
            for row in item.rows:
                cells = [_clean(cell.text) for cell in row.cells]
                if any(cells):
                    blocks.append(Block(" | ".join(cells)))
    return Extracted("word", _title(blocks), blocks, 0, 0)


def read_document(path: Path) -> Extracted:
    """Text blocks of a file. The type is that of its extension, and the content has to agree."""
    kind = KINDS.get(path.suffix.lower())
    if kind is None:
        raise DocumentError(f"{path.name}: only {', '.join(sorted(KINDS))} files are read")
    if path.stat().st_size > MAX_BYTES:
        raise DocumentError(f"{path.name}: larger than {MAX_BYTES // 1_000_000} MB")
    raw = path.read_bytes()
    if kind == "pdf":
        return _pdf(raw, path.name)
    if kind == "word":
        return _word(raw, path.name)
    text = _decode(raw)
    if "\x00" in text:
        raise DocumentError(f"{path.name}: this is not text")
    if kind == "html":
        parser = _Page()
        parser.feed(text)
        parser.close()
        return Extracted("html", parser.title or _title(parser.blocks), parser.blocks, 0, 0)
    text = text.replace("\r\n", "\n")
    blocks = _paragraphs(text)
    return Extracted("text", _title(blocks, text), blocks, 0, 0)
