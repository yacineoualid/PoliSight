"""Atypical cases inside segments: three detectors and a concordance rule (§6.2.1).

A unit is retained when at least two detectors flag it. Outputs for readers are
aggregate profiles; unit flags stay in the analysis store.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor, NearestNeighbors

from polisight.core.pack import AnomalySpec

DETECTORS = ("dbscan", "iforest", "lof")


def knee_radius(z: np.ndarray, min_samples: int) -> float:
    """Radius for DBSCAN: the point of the sorted k-distance curve farthest from the diagonal.

    The neighbour search includes the point itself, as in the thesis script.
    """
    distances, _ = NearestNeighbors(n_neighbors=min_samples).fit(z).kneighbors(z)
    curve = np.sort(distances[:, -1])
    x = np.arange(len(curve)) / max(len(curve) - 1, 1)
    y = (curve - curve.min()) / (curve.max() - curve.min() + 1e-12)
    return float(curve[np.argmax(np.abs(y - x))])


def detect(z: np.ndarray, spec: AnomalySpec, seed: int, *, contamination: float | None = None,
           lof_neighbors: int | None = None) -> tuple[pd.DataFrame, float]:
    """Flags of the three detectors on one set of units, and the DBSCAN radius used."""
    rate = spec.contamination if contamination is None else contamination
    neighbors = spec.lof_neighbors if lof_neighbors is None else lof_neighbors
    if len(z) <= max(spec.min_samples, neighbors):
        raise ValueError("too few units for anomaly detection in this group")
    radius = knee_radius(z, spec.min_samples)
    flags = pd.DataFrame({
        "dbscan": DBSCAN(eps=radius, min_samples=spec.min_samples).fit(z).labels_ == -1,
        "iforest": IsolationForest(contamination=rate, n_estimators=spec.n_estimators,
                                   random_state=seed).fit(z).predict(z) == -1,
        "lof": LocalOutlierFactor(n_neighbors=neighbors, contamination=rate).fit_predict(z) == -1,
    })
    return flags.astype(int), radius


def detect_by_segment(x: pd.DataFrame, segments: pd.Series, spec: AnomalySpec, seed: int,
                      contamination: float | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Detection inside each segment. Returns unit flags and one aggregate row per segment."""
    flags = pd.DataFrame(0, index=x.index, columns=list(DETECTORS))
    rows = []
    for name in sorted(segments.unique()):
        idx = segments.index[segments == name]
        if len(idx) <= max(spec.min_samples, spec.lof_neighbors):
            # Too few units for the detectors: the segment is reported as not examined
            # (no radius, no flag), never guessed at.
            rows.append({"segment": name, "n": len(idx), "eps": float("nan"),
                         **{d: 0 for d in DETECTORS}, "concordant": 0})
            continue
        found, radius = detect(x.loc[idx].to_numpy(), spec, seed, contamination=contamination)
        flags.loc[idx, list(DETECTORS)] = found.to_numpy()
        concordant = found.sum(axis=1) >= spec.concordance
        row: dict[str, object] = {"segment": name, "n": len(idx), "eps": radius}
        row.update({d: int(found[d].sum()) for d in DETECTORS})
        row["concordant"] = int(concordant.sum())
        rows.append(row)
    flags["n_methods"] = flags[list(DETECTORS)].sum(axis=1)
    flags["concordant"] = (flags["n_methods"] >= spec.concordance).astype(int)
    return flags, pd.DataFrame(rows)


def sensitivity_band(x: pd.DataFrame, segments: pd.Series, spec: AnomalySpec,
                     seed: int) -> dict[float, int]:
    """Total of concordant cases for each contamination rate (Isolation Forest and LOF)."""
    return {rate: int(detect_by_segment(x, segments, spec, seed, rate)[0]["concordant"].sum())
            for rate in spec.sensitivity}


def artefacts(by_segment: pd.DataFrame, spec: AnomalySpec) -> list[dict[str, object]]:
    """Detector results that are implausible: one detector flags a large share of a segment."""
    found = []
    for row in by_segment.to_dict("records"):
        for detector in DETECTORS:
            share = row[detector] / row["n"]
            if share > spec.artefact_share:
                found.append({"segment": row["segment"], "detector": detector, "n": row["n"],
                              "flagged": row[detector], "share": float(share)})
    return found


def aggregate_profile(table: pd.DataFrame, concordant: pd.Series,
                      variables: list[str]) -> pd.DataFrame:
    """Atypical cases against the rest: medians of numeric variables, rates of binary ones."""
    rows = []
    groups = {"atypical": table[concordant == 1], "rest": table[concordant == 0]}
    for variable in variables:
        binary = table[variable].dropna().nunique() <= 2
        for group, part in groups.items():
            observed = part[variable].dropna()
            rows.append({
                "variable": variable,
                "statistic": "rate" if binary else "median",
                "group": group,
                "n": len(part),
                "numerator_n": int(observed.sum()) if binary else len(observed),
                "value": float(observed.mean()) if binary and len(observed) else (
                    float(observed.median()) if len(observed) else float("nan")),
            })
    return pd.DataFrame(rows)
