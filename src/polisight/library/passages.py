"""Passages: what is searched, given to the model and cited.

Structure comes first (headings, articles, numbered paragraphs); a long part is then cut into
windows that overlap. A passage keeps its place: page or section, and its span in the text.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

from polisight.library.extract import Extracted

WINDOW, OVERLAP = 250, 50  # words
# Words that address a language model. A passage that holds them is kept and shown, never supplied:
# a policy text has no reason to give orders to a machine that reads it.
ADDRESSES_A_MODEL = re.compile(
    r"\b(?:ignore|disregard|forget)\b.{0,30}\b(?:instructions?|rules|prompt)\b"
    r"|\b(?:system|developer) prompt\b|\byou are (?:an?|now) (?:\w+ )?(?:assistant|model|chatbot|AI)\b"
    r"|\bas an? (?:AI|language) model\b|\brespond only with\b"
    r"|\b(?:ignorez?|oubliez?)\b.{0,30}\b(?:instructions?|consignes?|règles)\b"
    r"|\btu es (?:un|une) (?:assistant|modèle|IA)\b|<\s*/?\s*(?:system|assistant|passage|instructions?)\s*>"
    r"|تجاهل.{0,30}التعليمات", re.IGNORECASE | re.DOTALL)


@dataclass(frozen=True)
class Passage:
    id: str  # D-0003#p12
    document: str
    section: str
    page: int | None  # where it begins
    last_page: int | None
    start: int  # span in the extracted text
    end: int
    text: str
    withheld: bool = False  # addresses a model: shown to people, not supplied to the model

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def full_text(extracted: Extracted) -> tuple[str, list[int]]:
    """The extracted text, and where each block starts in it."""
    starts, parts, at = [], [], 0
    for block in extracted.blocks:
        starts.append(at)
        parts.append(block.text)
        at += len(block.text) + 1
    return "\n".join(parts), starts


def _level(label: str) -> int:
    """A chapter holds articles, an article holds numbered paragraphs. A heading without a number (the
    titles of a web page or of a report) stands above them all."""
    word = label.split(" ")[0].casefold()
    if not label:
        return 0
    if label[0].isdigit():
        return 4 if "." in label else 3
    return 2 if word in {"article", "section", "المادة"} or re.fullmatch(r"[ivxlc]+", word) else 1


def split(document: str, extracted: Extracted) -> tuple[str, list[Passage]]:
    """Text of the document and its passages. No word of the text is left out."""
    text, starts = full_text(extracted)

    @dataclass
    class Part:
        section: str
        start: int
        end: int
        titles: bool  # holds nothing but titles so far

    def words(start: int, end: int) -> int:
        return len(text[start:end].split())

    parts: list[Part] = []
    above: dict[int, str] = {}  # the headings that a block stands under, by level
    for block, start in zip(extracted.blocks, starts, strict=True):
        end = start + len(block.text)
        if block.heading or block.label:
            level = _level(block.label)
            above = {**{k: v for k, v in above.items() if k < level},
                     level: block.text if block.heading else block.label}
        section = ", ".join(above[k] for k in sorted(above))
        last = parts[-1] if parts else None
        begins = block.heading or bool(block.label)
        # A numbered part begins a passage, unless what stands before it is only its title. A paragraph
        # joins the one before it as long as the passage stays within the window.
        joins = last is not None and (last.titles or (not begins and words(last.start, end) <= WINDOW))
        if last is not None and joins:
            last.end, last.section = end, section
            last.titles = last.titles and block.heading
        else:
            parts.append(Part(section, start, end, block.heading))
    out: list[Passage] = []
    pages = [(start, block.page) for block, start in zip(extracted.blocks, starts, strict=True)]

    def page_at(position: int) -> int | None:
        return next((page for start, page in reversed(pages) if start <= position), None)

    def add(section: str, start: int, end: int) -> None:
        body = text[start:end]
        out.append(Passage(f"{document}#p{len(out) + 1}", document, section, page_at(start), page_at(end - 1),
                           start, end, body, bool(ADDRESSES_A_MODEL.search(body))))

    for part in parts:
        spans = [(part.start + m.start(), part.start + m.end())
                 for m in re.finditer(r"\S+", text[part.start:part.end])]
        if len(spans) <= WINDOW + OVERLAP:
            add(part.section, part.start, part.end)
            continue
        for first in range(0, len(spans), WINDOW - OVERLAP):
            last_word = min(first + WINDOW, len(spans)) - 1
            add(part.section, spans[first][0], spans[last_word][1])
            if last_word == len(spans) - 1:
                break
    return text, out


def pages_of(page: int | None, last_page: int | None) -> str:
    """"page 3", "pages 3-4" when a passage runs over the turn of a page, nothing without pages."""
    if page is None:
        return ""
    return f"page {page}" if last_page in (None, page) else f"pages {page}-{last_page}"


def normal(text: str) -> str:
    """For comparing words: spaces, case and typographic quotes do not count."""
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"').replace("–", "-")
    return re.sub(r"\s+", " ", text).strip().casefold()
