"""Agreement between the model's coding and a person's, on a random sample.

    qualitative/sample.csv    contributions to code, one column per code (zone A)
    qualitative/human.json    what the person coded, and with which codebook

The person does not see the model's codes. The measure is Cohen's kappa, code by code.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sklearn.metrics import cohen_kappa_score

from polisight.qualitative.codebook import approved
from polisight.qualitative.corpus import QualitativeError, folder, load_contributions, read_json, write_json
from polisight.qualitative.records import MIN_SAMPLE, human_coding, load_coding, sampled

DEFAULT_SAMPLE = 100
BLIND = "a person is to code the whole sample first: they must not see what the model gave"
DONE = "done"
YES, NO = {"1", "x", "yes", "oui", "true"}, {"", "0", "no", "non", "false"}


def _safe(text: str) -> str:
    """A cell that a spreadsheet would read as a formula is written as text."""
    return f"'{text}" if text[:1] in "=+-@\t\r" else text


def write_sample(run_dir: Path, *, seed: int, n: int = DEFAULT_SAMPLE) -> tuple[Path, int]:
    """The sheet that a person fills in. It says nothing of what the model coded."""
    found = approved(run_dir)
    if found is None:
        raise QualitativeError("approve a codebook first: the person codes with the same one as the model")
    codebook, _ = found
    chosen = sampled(load_contributions(run_dir), n, seed, "agreement")
    path = folder(run_dir) / "sample.csv"
    if path.exists():
        raise QualitativeError(f"{path.name} exists: it may hold a person's work. Rename it, then draw again")
    with path.open("w", encoding="utf-8-sig", newline="") as out:
        sheet = csv.writer(out)
        sheet.writerow(["contribution", "text", *[c.id for c in codebook.codes], DONE])
        for contribution in chosen:
            sheet.writerow([contribution.id, _safe(contribution.text), *[""] * len(codebook.codes), ""])
    write_json(folder(run_dir) / "sample.json", {"codebook": codebook.hash, "seed": seed,
                                                 "contributions": [c.id for c in chosen]})
    return path, len(chosen)


def read_sample(run_dir: Path, by: str) -> dict[str, Any]:
    """Take in the filled sheet. A row counts once its `done` column is marked; there, an empty cell
    means that the code does not apply."""
    if not by.strip():
        raise QualitativeError("say who coded the sample")
    drawn, found = read_json(folder(run_dir) / "sample.json"), approved(run_dir)
    if not drawn or found is None:
        raise QualitativeError("no sample was drawn in this run")
    codebook, _ = found
    if drawn["codebook"] != codebook.hash:
        raise QualitativeError("the codebook changed after the sample was drawn: draw and code a new sample")
    with (folder(run_dir) / "sample.csv").open(encoding="utf-8-sig", newline="") as source:
        start = source.read(4096)
        source.seek(0)
        separator = ";" if start.split("\n")[0].count(";") > start.split("\n")[0].count(",") else ","
        rows = list(csv.DictReader(source, delimiter=separator))
    codes = [c.id for c in codebook.codes]
    if not rows or any(name not in rows[0] for name in ("contribution", DONE, *codes)):
        raise QualitativeError("the sheet no longer has its columns")
    coded: dict[str, list[str]] = {}
    for number, row in enumerate(rows, start=2):
        values = {name: str(row[name] or "").strip().lower() for name in (*codes, DONE)}
        wrong = [name for name, value in values.items() if value not in YES | NO]
        if wrong:
            raise QualitativeError(f"line {number}: the column {wrong[0]} holds something else than 1 or 0")
        if values[DONE] in YES:
            coded[str(row["contribution"])] = [c for c in codes if values[c] in YES]
        elif any(values[c] in YES for c in codes):
            raise QualitativeError(f"line {number} has codes and is not marked as {DONE}")
    if set(coded) - set(drawn["contributions"]):
        raise QualitativeError("the sheet holds contributions that were not drawn")
    entry = {"codebook": codebook.hash, "coded_by": by.strip(), "drawn": len(drawn["contributions"]),
             "codes": coded}
    write_json(folder(run_dir) / "human.json", entry)
    return entry


def draw_sample(run_dir: Path, *, seed: int, n: int = DEFAULT_SAMPLE) -> int:
    """Draw the contributions that a person codes on screen, without a sheet."""
    found = approved(run_dir)
    if found is None:
        raise QualitativeError("approve a codebook first: the person codes with the same one as the model")
    drawn = read_json(folder(run_dir) / "sample.json")
    if drawn.get("codebook") == found[0].hash:
        raise QualitativeError("a sample was already drawn for this codebook")
    chosen = sampled(load_contributions(run_dir), n, seed, "agreement")
    write_json(folder(run_dir) / "sample.json", {"codebook": found[0].hash, "seed": seed,
                                                 "contributions": [c.id for c in chosen]})
    return len(chosen)


def still_blind(run_dir: Path) -> bool:
    """A sample was drawn and the person has not finished with it: a sheet that was not given back, or
    contributions left to code on screen. Until then, nothing may show them what the model gave: neither
    the agreement, which moves with each contribution, nor the contributions under a code."""
    found, drawn = approved(run_dir), read_json(folder(run_dir) / "sample.json")
    if found is None or drawn.get("codebook") != found[0].hash:
        return False
    entry = human_coding(run_dir)
    return entry is None or bool(entry.get("on_screen") and len(entry["codes"]) < len(drawn["contributions"]))


def next_to_code(run_dir: Path) -> dict[str, Any]:
    """The next contribution of the sample, with its text and nothing of what the model coded."""
    found, drawn = approved(run_dir), read_json(folder(run_dir) / "sample.json")
    if found is None or drawn.get("codebook") != found[0].hash:
        raise QualitativeError("no sample was drawn for the codebook in force")
    entry = human_coding(run_dir)
    done = set(entry["codes"]) if entry else set()
    left = [name for name in drawn["contributions"] if name not in done]
    texts = {c.id: c.text for c in load_contributions(run_dir)} if left else {}
    return {"drawn": len(drawn["contributions"]), "done": len(done), "id": left[0] if left else None,
            "text": texts.get(left[0], "") if left else "",
            "codes": [{"id": c.id, "label": c.label, "definition": c.definition, "include": c.include,
                       "exclude": c.exclude} for c in found[0].codes]}


def code_one(run_dir: Path, contribution: str, codes: list[str], by: str) -> dict[str, Any]:
    """Record what a person gave to one contribution of the sample."""
    found, drawn = approved(run_dir), read_json(folder(run_dir) / "sample.json")
    if found is None or drawn.get("codebook") != found[0].hash:
        raise QualitativeError("no sample was drawn for the codebook in force")
    known = [c.id for c in found[0].codes]
    if contribution not in drawn["contributions"] or set(codes) - set(known):
        raise QualitativeError("a contribution or a code that is not of this sample")
    entry = human_coding(run_dir) or {"codebook": found[0].hash, "coded_by": "", "codes": {},
                                      "on_screen": True}
    people = [p for p in entry["coded_by"].split(", ") if p]
    entry |= {"coded_by": ", ".join(dict.fromkeys([*people, by])), "drawn": len(drawn["contributions"]),
              "codes": {**entry["codes"], contribution: [c for c in known if c in codes]}}
    write_json(folder(run_dir) / "human.json", entry)
    return entry


def kappa(first: Sequence[bool], second: Sequence[bool]) -> float | None:
    """Cohen's kappa; None when neither coder ever hesitated between yes and no: nothing to agree on."""
    if not first or len(set(first) | set(second)) < 2:
        return None
    value = float(cohen_kappa_score(list(first), list(second)))
    return None if math.isnan(value) else value


@dataclass(frozen=True)
class Agreement:
    code: str
    n: int  # contributions that both coded
    person: int  # of which the person gave the code to
    model: int
    kappa: float | None
    by_language: dict[str, tuple[int, float | None]]  # contributions and kappa, where there are enough

    @property
    def assessed(self) -> bool:
        return self.kappa is not None


def agreement(run_dir: Path, min_cell: int) -> list[Agreement]:
    """Agreement by code. It is not assessed with fewer than 50 contributions, nor for a code that one of
    the two found in fewer than the minimum cell: a kappa on so few cases says nothing, and tells them."""
    found = approved(run_dir)
    assert found is not None
    codebook, person = found[0], human_coding(run_dir)
    _, model, _ = load_coding(run_dir)
    languages = {c.id: c.language for c in load_contributions(run_dir)}
    both = sorted(i for i in (person["codes"] if person else {}) if model.get(i) is not None)
    out = []
    for code in codebook.codes:
        def pair(ids: list[str], name: str = code.id) -> tuple[list[bool], list[bool]]:
            assert person is not None
            return [name in person["codes"][i] for i in ids], [name in (model[i] or []) for i in ids]

        def measure(ids: list[str]) -> tuple[int, int, float | None]:
            if not ids:
                return 0, 0, None
            a, b = pair(ids)
            enough = len(ids) >= MIN_SAMPLE and min(sum(a), sum(b)) >= min_cell
            return sum(a), sum(b), kappa(a, b) if enough else None

        by_person, by_model, value = measure(both)
        spoken = sorted({languages[i] for i in both} - {""})
        by_language = {lang: (len(ids), measure(ids)[2]) for lang in spoken
                       if (ids := [i for i in both if languages[i] == lang])} if len(spoken) > 1 else {}
        out.append(Agreement(code.id, len(both), by_person, by_model, value, by_language))
    return out
