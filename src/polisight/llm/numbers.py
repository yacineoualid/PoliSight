"""Numbers written in a text: digits with locale marks, and number words in three languages."""

from __future__ import annotations

import re
from dataclasses import dataclass

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬", "01234567890123456789.,")
# Identifiers of segments, findings, statistics, limits and topics are not figures.
_IDENTIFIER = re.compile(r"(?<![\w.])[A-Za-z]+(?:-[A-Za-z]*)?\d+(?:\.s\d+)?(?:#\w+)?(?![\w])")
_NUMBER = re.compile(
    r"(?<![\w.,])(?:\d{1,3}(?:[ \u00a0\u202f,.]\d{3})+(?!\d)(?:[.,]\d+)?|\d+(?:[.,]\d+)?)(?![\w])")
_PERCENT = re.compile(r"\s?(?:%|٪|percent\b|per cent\b|pour cent\b|بالمئة|بالمائة|في المئة|في المائة)")

_UNITS_EN = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
             "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
             "nineteen"]
_TENS_EN = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
            "eighty": 80, "ninety": 90}
_UNITS_FR = ["zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix",
             "onze", "douze", "treize", "quatorze", "quinze", "seize", "dix-sept", "dix-huit", "dix-neuf"]
_TENS_FR = {"vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60}
_AR = {"اثنان": 2, "اثنين": 2, "اثنتان": 2, "اثنتين": 2, "ثلاثة": 3, "ثلاث": 3, "أربعة": 4, "أربع": 4,
       "خمسة": 5, "خمس": 5, "ستة": 6, "ست": 6, "سبعة": 7, "سبع": 7, "ثمانية": 8, "ثماني": 8, "تسعة": 9,
       "تسع": 9, "عشرة": 10, "عشر": 10, "عشرون": 20, "عشرين": 20, "ثلاثون": 30, "ثلاثين": 30,
       "أربعون": 40, "أربعين": 40, "خمسون": 50, "خمسين": 50}
# "one", "un" and "une" are articles and pronouns far more often than counts: not read as numbers.
_SKIP = {"one", "un", "zero", "zéro"}

_WORDS: dict[str, int] = {w: i for i, w in enumerate(_UNITS_EN) if w not in _SKIP}
_WORDS |= {w: i for i, w in enumerate(_UNITS_FR) if w not in _SKIP}
_WORDS |= _TENS_EN | _TENS_FR | _AR
_WORD = re.compile(
    r"(?<![\w-])(?:(" + "|".join(_TENS_EN) + r")[- ](" + "|".join(_UNITS_EN[1:10]) + r")"
    r"|(" + "|".join(_TENS_FR) + r")(?:[- ]et[- ](un)|[- ](" + "|".join(_UNITS_FR[2:10]) + r"))"
    r"|(" + "|".join(sorted(map(re.escape, _WORDS), key=len, reverse=True)) + r"))(?![\w-])",
    re.IGNORECASE)


@dataclass(frozen=True)
class Number:
    raw: str
    start: int
    end: int
    # Readings of the token: each is a list of (value, decimals) that must all be verified.
    readings: tuple[tuple[tuple[float, int], ...], ...]
    percent: bool = False
    word: bool = False

    @property
    def value(self) -> float:
        return self.readings[0][0][0]

    @property
    def is_integer(self) -> bool:
        return all(decimals == 0 for reading in self.readings for _, decimals in reading)


def _plain(token: str) -> tuple[float, int]:
    token = token.replace(",", ".")
    return float(token), len(token.split(".")[1]) if "." in token else 0


def _readings(token: str) -> tuple[tuple[tuple[float, int], ...], ...]:
    grouped = re.fullmatch(r"(\d{1,3})((?:[ \u00a0\u202f,.]\d{3})+)([.,]\d+)?", token)
    if not grouped:
        return ((_plain(token),),)
    head, groups, tail = grouped.groups()
    whole = head + re.sub(r"\D", "", groups)
    out: list[tuple[tuple[float, int], ...]] = [(_plain(whole + (tail or "")),)]
    separators = re.findall(r"[ \u00a0\u202f,.]", groups)
    if tail is None and len(separators) == 1 and separators[0] in ",.":
        out.append((_plain(token),))                       # 1,138 read as a decimal
    if tail is None and all(s not in ",." for s in separators):
        out.append(tuple((float(p), 0) for p in re.split(r"[ \u00a0\u202f]", token)))  # two numbers
    return tuple(out)


def mask_identifiers(text: str) -> str:
    return _IDENTIFIER.sub(lambda m: " " * len(m.group(0)), text)


def extract(text: str) -> list[Number]:
    """Numbers of a text, identifiers excluded, in reading order."""
    clean = mask_identifiers(text.translate(_DIGITS))
    found = []
    for match in _NUMBER.finditer(clean):
        found.append(Number(match.group(0), match.start(), match.end(), _readings(match.group(0)),
                            percent=bool(_PERCENT.match(clean, match.end()))))
    for match in _WORD.finditer(clean):
        tens_en, unit_en, tens_fr, et_un, unit_fr, single = match.groups()
        if tens_en:
            value = _TENS_EN[tens_en.lower()] + _UNITS_EN.index(unit_en.lower())
        elif tens_fr:
            value = _TENS_FR[tens_fr.lower()] + (1 if et_un else _UNITS_FR.index(unit_fr.lower()))
        else:
            value = _WORDS[single.lower()]
        found.append(Number(match.group(0), match.start(), match.end(), (((float(value), 0),),),
                            percent=bool(_PERCENT.match(clean, match.end())), word=True))
    return sorted(found, key=lambda n: n.start)


def matches(value: float, decimals: int, reference: float) -> bool:
    """A written value equals a reference within the rounding its own precision implies."""
    return abs(abs(reference) - abs(value)) <= 0.5 * 10 ** -decimals + 1e-9


_FIGURE = re.compile(r"(?<!\w)([A-Z]-[\w-]+)\.s(\d+)(?!\w)")
_SHOWN = re.compile(r"(?<!\w)([A-Z]-[\w-]+)\.v(\d+)(?!\w)")


def shown(text: str) -> str:
    """Identifiers of figures as a model sees them: `F-0001.v3`. Under their own name, `F-0001.s3`, a light
    model read the third figure of a list as that of the segment S3."""
    return _FIGURE.sub(r"\1.v\2", text)


def as_known(text: str) -> str:
    """The same identifiers, back under their own name, in what a model wrote."""
    return _SHOWN.sub(r"\1.s\2", text)
