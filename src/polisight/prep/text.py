"""Free text: contact details are removed before anything else reads the text."""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any

import pandas as pd

PATTERNS = {
    "url": re.compile(r"(?:https?://|www\.)\S+|\b[\w-]+(?:\.[\w-]+)*\.(?:com|net|org|dz|io|fr|co|app)\b(?:/\S*)?",
                      re.IGNORECASE),
    "email": re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"),
    "phone": re.compile(r"(?<![\w.])(?:\+|00)?\d[\d\s().-]{7,}\d(?![\w.])"),
}
# E-mail addresses first: a URL pattern would otherwise eat their domain.
ORDER = ("email", "url", "phone")


def strip_contact_details(text: Any, kinds: Sequence[str]) -> tuple[Any, int]:
    """Return the text without the declared kinds of contact details, and how many were removed."""
    if pd.isna(text):
        return text, 0
    out, removed = str(text), 0
    for kind in ORDER:
        if kind in kinds:
            out, n = PATTERNS[kind].subn(" ", out)
            removed += n
    return re.sub(r"\s+", " ", out).strip(), removed
