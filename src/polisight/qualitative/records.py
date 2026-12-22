"""What was coded, by the model and by a person, read back from the run. No model is called here, so the
advisor and the methods can read it."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np

from polisight.qualitative.codebook import approved
from polisight.qualitative.corpus import Contribution, QualitativeError, corpus_hash, folder, read_json

MIN_SAMPLE = 50  # contributions coded by a person, under which agreement is not assessed


def sampled(contributions: list[Contribution], n: int, seed: int, purpose: str) -> list[Contribution]:
    """A simple random sample, in the order of the corpus."""
    if n >= len(contributions):
        return list(contributions)
    # The digest of a text gives the generator the same start on every version of Python.
    digest = hashlib.sha256(f"{seed}:{purpose}".encode()).digest()
    drawn = np.random.default_rng(int.from_bytes(digest[:8], "big")).permutation(len(contributions))[:n]
    return [contributions[i] for i in sorted(int(i) for i in drawn)]


def human_coding(run_dir: Path) -> dict[str, Any] | None:
    """The person's coding of the sample, when it was made with the codebook in force."""
    entry, found = read_json(folder(run_dir) / "human.json"), approved(run_dir)
    return entry if entry and found is not None and entry["codebook"] == found[0].hash else None


def read_lines(path: Path) -> list[dict[str, Any]]:
    """Complete lines only: the last one may have been cut by an interruption."""
    out = []
    for line in path.read_text(encoding="utf-8").splitlines() if path.is_file() else []:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


Pass = dict[str, list[str] | None]  # contribution -> its codes, or None when it could not be coded


def load_coding(run_dir: Path) -> tuple[dict[str, Any], Pass, Pass]:
    """The finished coding of the codebook in force: its record, the first pass and the second."""
    found, record = approved(run_dir), read_json(folder(run_dir) / "coding.json")
    if found is None:
        raise QualitativeError("no person has approved a codebook")
    if not record.get("complete"):
        raise QualitativeError("the contributions are not coded yet, or the coding was interrupted")
    if record["codebook"] != found[0].hash or record["corpus"] != corpus_hash(run_dir):
        raise QualitativeError("the coding was made with another codebook or other contributions: code again")
    entries = read_lines(folder(run_dir) / "codings.jsonl")
    return (record, {e["id"]: e["codes"] for e in entries if e["pass"] == 1},
            {e["id"]: e["codes"] for e in entries if e["pass"] == 2})
