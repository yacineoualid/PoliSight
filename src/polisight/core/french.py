"""What the engine writes, as a French reader sees it: figures with a comma, its English sentences in French.

The files of a run are never changed: they keep one form, which every check on figures reads. This is applied
to what is displayed (pages, reports, workbook), and so to the studies made before it existed. A name in
quotation marks, a version or a date is left as it is written. The sentences are in `engine_fr.yaml`."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from functools import cache
from pathlib import Path
from typing import Any

import yaml

Pair = dict[str, str]

# Words of somebody else: a document, a respondent, a name.
_QUOTED = re.compile(r"(«[^»]*»|“[^”]*”|`[^`]*`)")
_NOT_A_FIGURE = r"(?<![\w.,/])(?<!version )(?<!Version )"
_LISTED = re.compile(_NOT_A_FIGURE + r"(\d+\.\d+), (?=[-−]?\d+\.\d)")
_DECIMAL = re.compile(_NOT_A_FIGURE + r"(\d+)\.(\d+)(?!\.?\d|\w)")


def words_of_others(*values: Any) -> list[str]:
    """The strings of these values that hold a point between two digits: "article 3.2", "Survey 2.0". What a
    person, a document or the study wrote is displayed as it was written. A figure alone is no word."""
    found: dict[str, None] = {}

    def walk(value: Any) -> None:
        if isinstance(value, str):
            if re.search(r"\d\.\d", value) and re.search(r"[^\W\d_]", value):
                found[value] = None
        elif isinstance(value, dict):
            for part in value.values():
                walk(part)
        elif isinstance(value, list | tuple):
            for part in value:
                walk(part)
    walk(values)
    return sorted(found, key=len, reverse=True)


def commas(text: str, kept: Iterable[str] = ()) -> str:
    """4.058 gives 4,058. In a list, figures are then parted by semicolons. `kept`: the words of others."""
    others = "|".join(re.escape(words) for words in kept)
    parts = (re.compile(f"({others}|{_QUOTED.pattern[1:]}") if others else _QUOTED).split(text)
    parts[::2] = [_DECIMAL.sub(r"\1,\2", _LISTED.sub(r"\1 ; ", part)) for part in parts[::2]]
    return "".join(parts)


@cache
def _wording() -> dict[str, Any]:
    path = Path(__file__).with_name("engine_fr.yaml")
    found: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return found


@cache
def _sentences() -> list[tuple[re.Pattern[str], str]]:
    out = []
    for english, french in _wording()["sentences"]:
        parts = re.split(r"\{(\w+)\}", english)
        pattern = "".join(f"(?P<{part}>.+?)" if i % 2 else re.escape(part) for i, part in enumerate(parts))
        out.append((re.compile(pattern, re.DOTALL), french))
    return out


def translated(sentence: str) -> str | None:
    """The French of a sentence of the engine, or none when it is not one of its sentences."""
    for pattern, french in _sentences():
        found = pattern.fullmatch(sentence)
        if found is not None:
            return commas(re.sub(r"\{(\w+)\}", lambda m, f=found: f[m[1]], french))  # type: ignore[misc]
    return None


def both(sentence: str) -> Pair:
    """A sentence of the engine for either language; one that has no French stays as it is."""
    return {"en": sentence, "fr": translated(sentence) or sentence}


def _named(section: str, name: str) -> Pair:
    pair = _wording()[section].get(name)
    words = name.replace("_", " ")
    return {"en": pair[0], "fr": commas(pair[1])} if pair else {"en": words, "fr": words}


def step(name: str) -> Pair:
    return _named("steps", name)


def unit(name: str) -> Pair:
    pair = _wording()["units"].get(name)
    return {"en": pair[0], "fr": pair[1]} if pair else {"en": name, "fr": name}


def statistic(name: str, checks: dict[str, Pair]) -> Pair:
    """The name of a figure. `checks`: the diagnostics of the finding, by identifier."""
    known, suffixes = _wording()["statistics"], _wording()["suffixes"]
    if name.startswith("diagnostic_") and name.removeprefix("diagnostic_") in checks:
        return checks[name.removeprefix("diagnostic_")]
    if name not in known:
        for ending, (english, french) in suffixes.items():
            if name.endswith(ending):
                start = name.removesuffix(ending)
                # The rest is a figure of the engine, or a variable of the study, which keeps its name.
                base = _named("statistics", start) if start in known else {"en": start, "fr": start}
                return {"en": f"{base['en']}, {english}", "fr": f"{base['fr']}, {french}"}
    return _named("statistics", name)


def check(line: str, checks: dict[str, Pair]) -> Pair:
    """A line of evidence of a filter: a sentence, or a diagnostic with its value and its verdict."""
    found = re.fullmatch(r"(\w+)(?: = (\S+))?: ([a-z_]+(?: \(warning\))?)", line)
    if found is None or found[1] not in checks or found[3] not in _wording()["verdicts"]:
        return both(line)
    name, (english, french) = checks[found[1]], _wording()["verdicts"][found[3]]
    value = f": {found[2]}" if found[2] else ""
    return {"en": f"{name['en']}{value}, {english}",
            "fr": f"{name['fr']}{commas(value.replace(':', ' :'))}, {french}"}


def _checks(finding: dict[str, Any]) -> dict[str, Pair]:
    blocks = (finding.get(name) or {} for name in ("impact", "simulation", "cost", "qualitative"))
    found = [d for block in blocks for d in block.get("diagnostics", []) if d.get("label")]
    return {d["id"]: {"en": d["label"].get("en", d["id"]),
                      "fr": d["label"].get("fr") or d["label"].get("en", d["id"])} for d in found}


def in_french(pair: dict[str, Any], kept: Iterable[str] = ()) -> dict[str, Any]:
    """A text written by the engine in both languages, with French figures."""
    return {**pair, "fr": commas(pair["fr"], kept)} if isinstance(pair.get("fr"), str) else pair


def statement(finding: dict[str, Any]) -> dict[str, Any]:
    """What a finding says, but for the words that it takes from a document."""
    return in_french(finding["statement"]["text"], words_of_others(finding.get("document")))


def figures(value: Any) -> Any:
    """The same for each text of what the engine wrote whole: an advice, the blocks of an effect."""
    if isinstance(value, dict):
        return in_french({key: figures(part) for key, part in value.items()})
    return [figures(part) for part in value] if isinstance(value, list) else value


def displayed(finding: dict[str, Any]) -> dict[str, Any]:
    """A finding for a page: its statement, its checks, its figures and its questions in both languages."""
    checks = _checks(finding)
    out = {**finding, "statement": {**finding["statement"], "text": statement(finding)}}
    out["filters"] = {name: {**said, "evidence": [check(line, checks) for line in said["evidence"]]}
                      for name, said in finding["filters"].items()}
    out["statistics"] = [{**s, "label": statistic(s["name"], checks), "unit_label": unit(s.get("unit", ""))}
                         for s in finding["statistics"]]
    out["expert_questions"] = [both(question) for question in finding.get("expert_questions", [])]
    for block in ("impact", "simulation", "cost"):
        if out.get(block):
            out[block] = figures(out[block])
    return out


def limits(found: Iterable[dict[str, str]]) -> list[dict[str, str]]:
    return [{**one, "limit_fr": commas(one["limit_fr"])} if one.get("limit_fr") else dict(one)
            for one in found]


def journal(entries: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """The journal of preparation for a page: each operation, and its counts in one line."""
    def counted(counts: dict[str, Any]) -> Pair:
        named = [(_named("counts", name), value) for name, value in counts.items()]
        return {lang: ", ".join(f"{words[lang]} {value}" for words, value in named) for lang in ("en", "fr")}
    return [{**e, "step": step(e["step"]), "message": both(e["message"]),
             "counted": counted(e.get("counts") or {})} for e in entries]


def through(text: str, change: Callable[[str], str] = commas) -> str:
    """The same in the text of a drawing or a page, and nowhere in its tags."""
    return re.sub(r">([^<>]+)<", lambda m: f">{change(m[1])}<", text)
