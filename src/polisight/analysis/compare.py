"""Comparison of two runs of the same study (for example before and after a registry update).

Aggregates only: retained structure, sizes, cohort composition and survival signal are
read from the exports of both runs (zone C). Unit identifiers are drawn again at every
run, so the agreement of the two segmentations on the units they share can only be
computed through the two vaults; it is done in memory and only the indices are returned.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
from sklearn.metrics import adjusted_rand_score

from polisight.core.pack import Pack
from polisight.disclosure.gate import is_small
from polisight.prep.privacy import Vault


class CompareError(ValueError):
    """Two runs cannot be compared."""


def _table(run_dir: Path, name: str) -> pd.DataFrame | None:
    path = run_dir / "exports" / "tables" / f"{name}.csv"
    return pd.read_csv(path) if path.is_file() else None


def _registry(run_dir: Path) -> dict[str, Any]:
    path = run_dir / "registry.json"
    if not path.is_file() or not (run_dir / "exports" / "manifest.json").is_file():
        raise CompareError(f"{run_dir.name}: not an exported run")
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _retained(run_dir: Path) -> dict[str, Any]:
    doc = json.loads((run_dir / "exports" / "findings.json").read_text(encoding="utf-8"))
    structure = next((f for f in doc["findings"] if f["kind"] == "segment_structure"
                      and f["status"] != "rejected"), None)
    out: dict[str, Any] = {"k": None, "stability": None, "units": None, "silhouette": None}
    if structure:
        stats = {s["name"]: s["value"] for s in structure["statistics"] if not s["suppressed"]}
        out = {"k": structure["subject"].get("k"), "stability": stats.get("stability_ari_mean"),
               "units": next((s["denominator_n"] for s in structure["statistics"]
                              if s["name"] == "mean_silhouette"), None),
               "silhouette": stats.get("mean_silhouette")}
    return out


def _paired(a: pd.DataFrame | None, b: pd.DataFrame | None, keys: list[str],
            value: str) -> list[dict[str, Any]]:
    """Rows of two exported tables side by side; a withheld cell stays withheld."""
    if a is None or b is None:
        return []
    def clean(frame: pd.DataFrame) -> pd.DataFrame:
        frame = frame.copy()
        hidden = frame.get("withheld", pd.Series("", index=frame.index)).astype(object).fillna("").astype(str)
        frame[value] = frame[value].where(~hidden.str.contains(value, regex=False))
        return frame[[*keys, value]]
    merged = clean(a).merge(clean(b), on=keys, how="outer", suffixes=("_a", "_b")).sort_values(keys)
    rows = []
    for record in merged.to_dict("records"):
        va, vb = record[f"{value}_a"], record[f"{value}_b"]
        rows.append({**{k: record[k] for k in keys},
                     "a": None if pd.isna(va) else round(float(va), 1),
                     "b": None if pd.isna(vb) else round(float(vb), 1),
                     "change": None if pd.isna(va) or pd.isna(vb) else round(float(vb) - float(va), 1)})
    return rows


def _agreement(run_a: Path, run_b: Path, vault_a: Path, vault_b: Path, pack: Pack,
               min_cell: int) -> dict[str, Any]:
    keys = list(pack.privacy.correspondence)
    frames = []
    for run_dir, vault_dir in ((run_a, vault_a), (run_b, vault_b)):
        segments_path = run_dir / "store" / "segments.csv"
        if not segments_path.is_file():
            return {"available": False, "reason": "a run has no retained segmentation"}
        table = Vault(vault_dir, run_dir).read_table("correspondence")   # identifying keys: memory only
        id_column = next(c for c in table.columns if c not in keys)
        segments = pd.read_csv(segments_path, usecols=[0, 1])
        segments.columns = [id_column, "segment"]
        frames.append(table.merge(segments, on=id_column)[[*keys, "segment"]].drop_duplicates(keys))
    both = frames[0].merge(frames[1], on=keys, suffixes=("_a", "_b"))
    common, only_a, only_b = len(both), len(frames[0]) - len(both), len(frames[1]) - len(both)
    if any(is_small(n, min_cell) for n in (common, only_a, only_b)) or common == 0:
        return {"available": False, "reason": "a group of units is below the minimum cell"}
    cross = pd.crosstab(both["segment_a"], both["segment_b"])
    return {"available": True, "common_units": common, "only_in_a": only_a, "only_in_b": only_b,
            "ari": round(float(adjusted_rand_score(both["segment_a"], both["segment_b"])), 3),
            "same_segment_share_pct": round(100 * float(cross.max(axis=1).sum()) / common, 1)}


def compare_runs(run_a: Path, run_b: Path, pack: Pack, *, vault_a: Path | None = None,
                 vault_b: Path | None = None) -> dict[str, Any]:
    """What changed between run A (earlier) and run B (later). Aggregates only."""
    reg_a, reg_b = _registry(run_a), _registry(run_b)
    if reg_a["pack"]["id"] != reg_b["pack"]["id"]:
        raise CompareError("the two runs belong to different study packs")
    min_cell = pack.privacy.min_cell
    out: dict[str, Any] = {
        "a": {"run_id": reg_a["run_id"], "created_at": reg_a.get("created_at"), **_retained(run_a)},
        "b": {"run_id": reg_b["run_id"], "created_at": reg_b.get("created_at"), **_retained(run_b)},
        "same_data": reg_a["data_hash"] == reg_b["data_hash"],
        "same_pack_version": reg_a["pack"]["hash"] == reg_b["pack"]["hash"],
        "cohort_composition": _paired(_table(run_a, "cohort_composition"),
                                      _table(run_b, "cohort_composition"), ["cohort", "segment"],
                                      "share_pct"),
        "survival_signal": _paired(_table(run_a, "survival_signal_by_cohort"),
                                   _table(run_b, "survival_signal_by_cohort"), ["cohort"], "rate_pct"),
        "cohort_sizes": _paired(_table(run_a, "survival_signal_by_cohort"),
                                _table(run_b, "survival_signal_by_cohort"), ["cohort"], "n"),
        "note": "Segments are numbered independently in each run: compare compositions through the "
                "agreement index, not segment by segment, unless the agreement is high.",
    }
    if vault_a is not None and vault_b is not None:
        out["segment_agreement"] = _agreement(run_a, run_b, vault_a, vault_b, pack, min_cell)
    else:
        out["segment_agreement"] = {"available": False, "reason": "vaults not provided"}
    return out
