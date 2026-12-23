"""Figures as a reader needs them: rounded once, in one place, the same for rules and for a model."""

from __future__ import annotations

import math
import re

# A decimal figure of a statement: 4.058, -1.299. Years, identifiers and grouped thousands are left alone.
_NAME = re.compile(r"`([^`]+)`")
_DECIMAL = re.compile(r"(?<![\w.,])(\d+)\.(\d+)(?!\.?\d|\w)")


def rounding(value: float) -> int:
    """Decimals kept: one from 1 upwards, none from 100 upwards, two significant figures below 1."""
    size = abs(value)
    if size >= 99.95:
        return 0
    if size >= 1 or size == 0:
        return 1
    return min(1 - math.floor(math.log10(size)), 6)


def rounded(value: float) -> float:
    if not math.isfinite(value) or float(value).is_integer():
        return value
    return round(value, rounding(value))


def printed(value: float, lang: str, like: float | None = None) -> str:
    """4.058 gives 4.1 in English and 4,1 in French; 1232 gives 1,232 and 1 232.

    `like`: rounded as this other value, so that the two bounds of an interval have the same decimals.
    """
    if not math.isfinite(value):
        return "∞" if value > 0 else "−∞"
    if float(value).is_integer():
        text = f"{value:,.0f}"
    else:
        text = f"{value:,.{rounding(value if like is None else like)}f}"
        text = text.rstrip("0").rstrip(".") if "." in text else text
    text = "0" if text in ("-0", "") else text
    return text.replace(",", "\u202f").replace(".", ",") if lang == "fr" else text


def plain(text: str, lang: str) -> str:
    """A statement with its decimal figures rounded for a reader, and names in quotation marks."""
    text = _NAME.sub("« \\1 »" if lang == "fr" else "“\\1”", text)
    return _DECIMAL.sub(lambda m: printed(float(m.group(0)), lang), text)
