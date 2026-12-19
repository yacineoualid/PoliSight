"""Estimators of the counterfactual-readiness module. Pure functions on tables in memory.

Two designs, both standard and both resting on assumptions that the data cannot prove:

- exact matching on coarsened covariates: participants and comparison units are compared
  inside cells of identical (binned) characteristics, and the cell differences are averaged
  with the participants' weights;
- difference in differences: the change of the outcome between the period before and the
  period after is compared between the two groups.

Nothing here is called by the analysis, and no result of this module is a finding.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

Z95 = 1.959963984540054


@dataclass
class Estimate:
    id: str
    value: float | None
    se: float | None
    n_participants: int
    n_comparison: int
    note: str = ""

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"id": self.id, "n_participants": self.n_participants,
                               "n_comparison": self.n_comparison, "note": self.note}
        if self.value is None or self.se is None:
            return {**out, "estimate": None, "se": None, "ci_low": None, "ci_high": None}
        return {**out, "estimate": round(self.value, 3), "se": round(self.se, 3),
                "ci_low": round(self.value - Z95 * self.se, 3),
                "ci_high": round(self.value + Z95 * self.se, 3)}


def cells(participants: pd.DataFrame, comparison: pd.DataFrame, exact: list[str],
          binned: dict[str, int]) -> tuple[pd.Series, pd.Series]:
    """Label of the matching cell of every unit. Bin edges are quantiles of the participants."""
    parts_t = [participants[name].astype(str) for name in exact]
    parts_c = [comparison[name].astype(str) for name in exact]
    for name, bins in binned.items():
        values = pd.to_numeric(participants[name], errors="coerce")
        edges = np.unique(np.quantile(values.dropna(), np.linspace(0, 1, bins + 1))[1:-1])
        for frame, parts in ((participants, parts_t), (comparison, parts_c)):
            numeric = pd.to_numeric(frame[name], errors="coerce")
            code = pd.Series(np.searchsorted(edges, numeric.to_numpy(), side="right"), index=frame.index)
            parts.append(code.where(numeric.notna(), -1).astype(int).astype(str))

    def join(parts: list[pd.Series], index: pd.Index) -> pd.Series:
        if not parts:
            return pd.Series("all", index=index)
        label = parts[0]
        for part in parts[1:]:
            label = label + "|" + part
        return label

    return join(parts_t, participants.index), join(parts_c, comparison.index)


def supported_cells(cell_t: pd.Series, cell_c: pd.Series, min_cell: int) -> list[str]:
    """Cells that hold at least `min_cell` units of each group, and no missing covariate."""
    count_t, count_c = cell_t.value_counts(), cell_c.value_counts()
    return sorted(c for c in count_t.index
                  if count_t[c] >= min_cell and count_c.get(c, 0) >= min_cell and "-1" not in c.split("|")
                  and "nan" not in c.split("|"))


def comparison_weights(cell_t: pd.Series, cell_c: pd.Series, kept: list[str]) -> pd.Series:
    """Weight of each comparison unit so that the cells have the participants' distribution."""
    count_t, count_c = cell_t.value_counts(), cell_c.value_counts()
    total = sum(int(count_t[c]) for c in kept)
    weights = cell_c.map(lambda c: count_t[c] / count_c[c] / total if c in set(kept) else 0.0)
    return weights.astype(float)


def difference(id: str, y_t: pd.Series, y_c: pd.Series) -> Estimate:
    """Difference of two means with a Welch standard error."""
    y_t, y_c = y_t.dropna(), y_c.dropna()
    if len(y_t) < 2 or len(y_c) < 2:
        return Estimate(id, None, None, len(y_t), len(y_c), "too few units")
    se = float(np.sqrt(y_t.var(ddof=1) / len(y_t) + y_c.var(ddof=1) / len(y_c)))
    return Estimate(id, float(y_t.mean() - y_c.mean()), se, len(y_t), len(y_c))


def matched(id: str, y_t: pd.Series, y_c: pd.Series, cell_t: pd.Series, cell_c: pd.Series,
            kept: list[str], group: pd.Series | None = None) -> Estimate:
    """Average over the participants' cells of (participants' mean - comparison mean).

    With `group` (a boolean mask on participants), the average runs over the participants of
    that group only, each compared with the comparison units of its own cell.
    """
    inside_t = cell_t.isin(kept) & y_t.notna()
    if group is not None:
        inside_t &= group
    inside_c = cell_c.isin(kept) & y_c.notna()
    n_t = int(inside_t.sum())
    if n_t < 2:
        return Estimate(id, None, None, n_t, int(inside_c.sum()), "too few units")
    value, variance, used_c = 0.0, 0.0, 0
    treated = y_t[inside_t]
    for cell, members in treated.groupby(cell_t[inside_t]):
        controls = y_c[inside_c & (cell_c == cell)]
        if len(controls) < 2:
            return Estimate(id, None, None, n_t, int(inside_c.sum()), "a cell lost its comparison units")
        weight = len(members) / n_t
        value += weight * (float(members.mean()) - float(controls.mean()))
        variance += weight**2 * float(controls.var(ddof=1)) / len(controls)
        used_c += len(controls)
    variance += float(treated.var(ddof=1)) / n_t
    return Estimate(id, value, float(np.sqrt(variance)), n_t, used_c)


def standardised_difference(x_t: pd.Series, x_c: pd.Series, w_c: pd.Series | None = None) -> float | None:
    """(mean of participants - mean of comparison) / standard deviation of the participants."""
    x_t, x_c = x_t.astype(float), x_c.astype(float)
    spread = float(x_t.std(ddof=1)) if x_t.notna().sum() > 1 else 0.0
    if not spread or x_c.notna().sum() == 0:
        return None
    if w_c is None:
        mean_c = float(x_c.mean())
    else:
        known = x_c.notna() & (w_c > 0)
        if not known.any():
            return None
        mean_c = float(np.average(x_c[known], weights=w_c[known]))
    return round((float(x_t.mean()) - mean_c) / spread, 3)
