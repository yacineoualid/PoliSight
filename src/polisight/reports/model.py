"""A report as a list of blocks, independent of the output format.

The same blocks are rendered to HTML, Word and PDF, so the three formats say the same
thing. Tables record which columns hold counts, for the disclosure scan of the exports.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Heading:
    text: str
    level: int = 2


@dataclass
class Paragraph:
    text: str
    style: str = "normal"  # normal | lead | note


@dataclass
class Bullets:
    items: list[str]


@dataclass
class Table:
    columns: list[str]
    rows: list[list[str]]
    caption: str = ""
    count_columns: list[int] = field(default_factory=list)
    numeric_columns: list[int] = field(default_factory=list)
    verbatim: bool = False              # versions and identifiers: written as they are in any language


@dataclass
class Figure:
    svg: str
    caption: str
    alt: str


Block = Heading | Paragraph | Bullets | Table | Figure


@dataclass
class Report:
    title: str
    subtitle: str
    lang: str
    blocks: list[Block] = field(default_factory=list)
    kept: list[str] = field(default_factory=list)       # words of others, printed as they were written

    def add(self, *blocks: Block) -> None:
        self.blocks.extend(blocks)

    def tables(self) -> list[Table]:
        return [b for b in self.blocks if isinstance(b, Table)]

    def text(self) -> str:
        """Every sentence and cell of the report, for checks on wording."""
        parts = [self.title, self.subtitle]
        for block in self.blocks:
            if isinstance(block, Heading | Paragraph):
                parts.append(block.text)
            elif isinstance(block, Bullets):
                parts.extend(block.items)
            elif isinstance(block, Table):
                parts.append(block.caption)
                parts.extend(block.columns)
                parts.extend(cell for row in block.rows for cell in row)
            else:
                parts.extend([block.caption, block.alt])
        return "\n".join(parts)
