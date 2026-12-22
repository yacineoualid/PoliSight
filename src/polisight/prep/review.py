"""The names that matched nothing, decided on by a person.

They live in the vault, encrypted, with the keys of the population they may correspond to. A decision
attaches a name to a unit, or says that no unit corresponds. It applies to the next run: a run is never
changed.
"""

from __future__ import annotations

import difflib
import hashlib
import json
from typing import Any

import pandas as pd

from polisight.prep.privacy import Vault

NEAREST = 5


class ReviewQueueError(ValueError):
    """A decision cannot be recorded. Messages never hold a name."""


def decisions_digest(data_hash: str, decisions: dict[str, dict[str, str]]) -> str:
    """Identity of the input: the files alone, or the files with what a person decided."""
    if not decisions:
        return data_hash
    body = json.dumps(decisions, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(f"{data_hash}|{body}".encode()).hexdigest()


def _table(vault: Vault, name: str, columns: list[str]) -> pd.DataFrame:
    if not (vault.path / f"{name}.csv.enc").is_file():
        return pd.DataFrame(columns=columns)
    return vault.read_table(name).astype("string").fillna("")


def write_decisions(vault: Vault, decisions: dict[str, dict[str, str]]) -> None:
    rows = [{"link": link, "right_key": right, "left_key": left}
            for link, found in sorted(decisions.items()) for right, left in sorted(found.items())]
    vault.write_table("link_decisions", pd.DataFrame(rows, columns=["link", "right_key", "left_key"]))


def read_decisions(vault: Vault) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for row in _table(vault, "link_decisions", ["link", "right_key", "left_key"]).to_dict("records"):
        out.setdefault(str(row["link"]), {})[str(row["right_key"])] = str(row["left_key"])
    return out


def queue(vault: Vault) -> list[dict[str, Any]]:
    """Names to decide on, and names decided on, each with the nearest names of the population. For an
    analyst, never exported."""
    keys = _table(vault, "link_keys", ["link", "left_key"])
    decided = read_decisions(vault)
    waiting = [(str(row["link"]), str(row["right_key"]))
               for row in _table(vault, "review_queue", ["link", "right_key"]).to_dict("records")]
    waiting += [(link, name) for link, found in decided.items() for name in found]
    out = []
    for link, name in sorted(set(waiting)):
        among = keys.loc[keys["link"] == link, "left_key"].astype(str).tolist()
        out.append({"link": link, "name": name,
                    "nearest": difflib.get_close_matches(name, among, n=NEAREST, cutoff=0.5),
                    "decided": decided.get(link, {}).get(name)})
    return out


def decide(vault: Vault, link: str, name: str, unit: str) -> dict[str, dict[str, str]]:
    """Record a decision: the name of a unit of the population, or nothing when none corresponds."""
    waiting = {(q["link"], q["name"]) for q in queue(vault)}
    if (link, name) not in waiting:
        raise ReviewQueueError("this name is not in the queue of the run")
    keys = _table(vault, "link_keys", ["link", "left_key"])
    if unit and unit not in set(keys.loc[keys["link"] == link, "left_key"].astype(str)):
        raise ReviewQueueError("no unit without a match has this name")
    decisions = read_decisions(vault)
    if unit and unit in {left for right, left in decisions.get(link, {}).items() if right != name}:
        raise ReviewQueueError("another name is already attached to this unit")
    decisions.setdefault(link, {})[name] = unit
    write_decisions(vault, decisions)
    return decisions
