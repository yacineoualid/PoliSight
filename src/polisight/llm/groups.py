"""Which group a sentence gives a figure to, and whether it is that group's figure.

A light model takes a true figure of the evidence and gives it to the wrong group: "from 4.7 % in S3 to
11.7 % in S4", when these are S2 and S3. The figure exists, the result is cited, and the sentence is false.
This check reads the sentence as a reader does: "11.7 % in S3", "S3 (11.7 %)", "S3 has a take-up of 11.7 %".
Where the sentence does not say plainly to whom a figure belongs, it says nothing: another check, or the
reviewer, decides.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Any

from polisight.llm.numbers import Number, extract, matches

_SEGMENT = re.compile(r"(?<![\w.-])S\d+(?![\w.-]*\d)")
_NUMBERED = re.compile(r"(?<!\w)(?:segments?|groupe?)\s+(\d{1,2})(?![\w.,]*\d|\s*%)", re.I)   # "Segment 3"
_COHORT = re.compile(
    r"(?<!\w)(?:(?P<a>(?:19|20)\d{2})\s+(?:entry\s+)?cohort|cohorte?\s+(?:of\s+|de\s+|d['’]entrée\s+(?:de\s+)?)?"
    r"(?P<b>(?:19|20)\d{2}))(?!\w)", re.I)
_SENTENCE = re.compile(r"(?<=[.;!?])\s+|\n")
# "7.9 % in S1", "317 units of the segment S1": a preposition ties the group to the figure before it. Not
# across another thought: in "11.7 % and the lowest in S2", 11.7 is not the figure of S2.
_FOLLOWS = re.compile(
    r"[\s%٪]*(?:(?!(?:and|et|or|ou|but|mais|while|whereas|tandis|alors|with|avec|against|contre|than|que|then|"
    r"puis|versus|vs)\b)[^\W\d][\w'’-]*\s+){0,6}?(?:in|of|for|among|within|inside|dans|de|du|des|pour|parmi|chez|en)\s+"
    r"(?:the\s+|le\s+|la\s+|les\s+|l['’])?(?:segment\s+|group\s+|groupe\s+)?", re.I)
_BRACKET = re.compile(r"\s*[%٪]?\s*\(\s*(?:segment\s+|group\s+|groupe\s+)?", re.I)      # "4.7 % (S2)"
# Words after which a figure is no longer that of the group named before it.
_ELSEWHERE = re.compile(
    r"\b(?:against|contre|versus|vs|than|que|while|whereas|tandis|alors|compared|comparé\w*|rest|reste|others?|"
    r"autres?|population|overall|average|moyenne|ensemble|total|whole|all|toute?s?|tous|elsewhere|ailleurs|"
    r"outside|hors|except|sauf|but|mais|differ\w*|diff[ée]r\w*|higher|lower|more|less|above|below|beyond|"
    r"sup[ée]rieur\w*|inf[ée]rieur\w*|plus|moins|au-del[àa]|au-dessous|from|instead)\b|;", re.I)
_LIST = re.compile(r"\s*(?:,|and|et|or|ou|to|à|-|–|/|&)\s*(?:the\s+|segment\s+)?", re.I)


@dataclass(frozen=True)
class Mention:
    group: str
    start: int
    end: int


_GENERIC = {"rest", "others", "other", "atypical", "typical", "total", "whole", "population", "none"}


def _named(names: Iterable[str]) -> re.Pattern[str] | None:
    """Groups that a study names with a word ("teacher"), in the singular or the plural."""
    words = sorted({n for n in names if re.fullmatch(r"[^\W\d_]{4,}", n) and n.lower() not in _GENERIC},
                   key=len, reverse=True)
    return re.compile(r"(?<!\w)(" + "|".join(map(re.escape, words)) + r")s?(?!\w)", re.I) if words else None


def mentions(text: str, names: Iterable[str] = ()) -> list[Mention]:
    known = {n.lower(): n for n in names}
    found = [Mention(m.group(0), m.start(), m.end()) for m in _SEGMENT.finditer(text)]
    found += [Mention(f"S{m.group(1)}", m.start(), m.end()) for m in _NUMBERED.finditer(text)]
    found += [Mention(f"cohort={m.group('a') or m.group('b')}", m.start(), m.end())
              for m in _COHORT.finditer(text)]
    pattern = _named(names)
    if pattern:
        found += [Mention(known[m.group(1).lower()], m.start(), m.end()) for m in pattern.finditer(text)]
    return sorted(found, key=lambda m: m.start)


def _kind(group: str) -> str:
    return "cohort" if group.startswith("cohort=") else "segment" if _SEGMENT.fullmatch(group) else "name"


def given(text: str, names: Iterable[str] = ()) -> Iterator[tuple[Number, str]]:
    """Each figure of a text with the group that the sentence plainly gives it to."""
    names = list(names)
    for sentence in _SENTENCE.split(text):
        every = mentions(sentence, names)
        years = [(m.start, m.end) for m in every if _kind(m.group) == "cohort"]
        numbers = [n for n in extract(sentence) if not any(a <= n.start < b for a, b in years)]
        for kind in ("segment", "cohort", "name"):
            groups = [m for m in every if _kind(m.group) == kind]
            # A group has one figure by mention. What comes after may be that of the others: "S5 shows a
            # median of 5 years, which is different from the 1 year of the other segments".
            taken: set[int] = set()
            for i, number in enumerate(numbers):
                later = next((m for m in groups if m.start >= number.end), None)
                following = numbers[i + 1].start if i + 1 < len(numbers) else len(sentence)
                if later and later.start <= following and (
                        _FOLLOWS.fullmatch(sentence, number.end, later.start)
                        or _BRACKET.fullmatch(sentence, number.end, later.start)):
                    taken.add(later.start)
                    yield number, later.group
                    continue
                before = [m for m in groups if m.end <= number.start]
                if not before or before[-1].start in taken \
                        or _ELSEWHERE.search(sentence, before[-1].end, number.start):
                    continue
                if len(before) > 1 and _LIST.fullmatch(sentence, before[-2].end, before[-1].start):
                    continue                                    # "S1 and S3 hold 7.9 % and 11.7 %"
                taken.add(before[-1].start)
                yield number, before[-1].group


def _holds(group: str, wanted: str) -> bool:
    """Whether the group of a statistic ("S5, cohort=2021", "S1|North") is, or is within, the one named."""
    return wanted.lower() in {part.strip().lower() for part in re.split(r"[,|]", group)}


def misplaced(text: str, cites: Sequence[str], index: list[dict[str, Any]],
              statements: dict[str, str]) -> list[tuple[Number, str, str]]:
    """Figures given to a group that is not theirs: the figure, that group, and the right one."""
    cited = [e for e in index if e["finding"] in cites]
    names = {part.strip() for e in cited for part in re.split(r"[,|]", str(e.get("group", "")))}
    out = []
    for number, group in given(text, names):
        value, decimals = number.readings[0][0]
        same = [e for e in cited if matches(value, decimals, float(e["value"]))
                and (not number.percent or e.get("unit") == "%" or str(e["ref"]).endswith("#text"))]
        if not same or any(str(e["ref"]).endswith("#text") or _holds(str(e.get("group", "")), group)
                           for e in same):
            continue
        if any(matches(value, decimals, n.value) and g == group
               for c in cites for n, g in given(statements.get(c, ""), names)):
            continue
        # The same figure may also be that of a group of another kind, of which nothing says that it is not in
        # this one: "for the 2021 cohort, 16 units of S5 renewed", when 16 is the figure of S5.
        if any(parts and all(_kind(p) != _kind(group) for p in parts) for parts in (
                {p.strip() for p in re.split(r"[,|]", str(e.get("group", "")))} - {"", "all"} for e in same)):
            continue
        # The groups of the same kind that own the figure, first under a name that this group has too. A total
        # is wrong for a group only when that group has a figure of its own under the same name.
        own = {e.get("name") for e in cited if _holds(str(e.get("group", "")), group)}
        rival = [e for e in same if e.get("name") in own]
        owners = sorted({part.strip() for e in rival or same
                         for part in re.split(r"[,|]", str(e.get("group", "")))
                         if part.strip() not in {"", "all"} and _kind(part.strip()) == _kind(group)})
        if owners or rival:
            out.append((number, group, " or ".join(owners) or "the whole"))
    return out
