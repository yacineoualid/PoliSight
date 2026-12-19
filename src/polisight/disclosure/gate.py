"""The disclosure gate (docs/SPEC.md, section 8.2).

One function, `protect`, is applied to every aggregate table before it is exported,
charted, written in a report or given to a language model. It works on a table and a
rule that says which columns are counts and how cells add up.

Order of operations:

1. small categories are merged into one "other" category where the rule allows it;
2. primary suppression: a count between 1 and `min_cell - 1` is withheld;
3. complement: a count whose distance to its total is between 1 and `min_cell - 1` is
   withheld, since the difference would give the small group;
4. secondary suppression: where cells add up to a total, a single withheld cell could be
   recovered by subtraction, so a second cell of the same group is withheld;
5. quantiles are withheld unless `min_cell` units lie on each side;
6. every statistic computed on a withheld count is withheld with it.

A zero is published: an empty cell names nobody. A withheld cell is empty in the output
and named in the `withheld` column, so that the reader knows something was removed.
`scan` is an independent check used on the finished exports.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

OTHER = "other (aggregated)"
WITHHELD = "withheld"


@dataclass(frozen=True)
class Partition:
    """Cells of `count` add up, inside each group of `by`, to a total that is published.

    `total` names the rows that hold that total, as (column, value): they are left out of
    the cells that add up.
    """

    count: str
    by: tuple[str, ...] = ()
    total: tuple[str, str] | None = None


@dataclass(frozen=True)
class Merge:
    """Small categories of `category` are merged into one "other" category.

    A group is one value of `by`. The same categories are merged in every group of a
    `scope`, otherwise a merged cell could be found again by subtraction across groups.
    `shares` gives, for each share column, its denominator column and its factor (100 for
    a percentage, 1 for a proportion), to recompute it after merging.
    """

    category: str
    count: str
    by: tuple[str, ...] = ()
    scope: tuple[str, ...] = ()
    shares: tuple[tuple[str, str, float], ...] = ()


@dataclass(frozen=True)
class TableRule:
    # Count columns: withheld when between 1 and min_cell - 1.
    counts: tuple[str, ...] = ()
    # (count, total): withheld when the difference is between 1 and min_cell - 1.
    complements: tuple[tuple[str, str], ...] = ()
    partitions: tuple[Partition, ...] = ()
    merges: tuple[Merge, ...] = ()
    # count column -> columns computed on those units, withheld with it.
    statistics: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # (count, columns): quantiles of those units, shown only with min_cell units on each side.
    quantiles: tuple[tuple[str, tuple[str, ...]], ...] = ()
    # Columns that never leave: unit-level extremes, internal parameters.
    drop: tuple[str, ...] = ()


@dataclass
class GateReport:
    rows_in: int = 0
    rows_out: int = 0
    merged_categories: int = 0
    primary: int = 0
    complement: int = 0
    secondary: int = 0
    quantile: int = 0
    dependent: int = 0

    @property
    def withheld_cells(self) -> int:
        return self.primary + self.complement + self.secondary + self.quantile + self.dependent

    def as_dict(self) -> dict[str, int]:
        return {"rows_in": self.rows_in, "rows_out": self.rows_out,
                "merged_categories": self.merged_categories, "primary": self.primary,
                "complement": self.complement, "secondary": self.secondary,
                "quantile": self.quantile, "dependent": self.dependent,
                "withheld_cells": self.withheld_cells}


def is_small(value: object, min_cell: int) -> bool:
    """True for a count that names a group of 1 to `min_cell - 1` units."""
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return False
    return bool(0 < number < min_cell)


def _groups(table: pd.DataFrame, by: tuple[str, ...]) -> list[np.ndarray]:
    if not by:
        return [np.arange(len(table))]
    grouped = table.groupby(list(by), sort=False, dropna=False).indices
    return [np.asarray(index) for index in grouped.values()]


def _cells(table: pd.DataFrame, part: Partition) -> list[np.ndarray]:
    """Row positions of the cells that add up, group by group, without the total rows."""
    if part.total is None:
        return _groups(table, part.by)
    keep = (table[part.total[0]].astype(str) != part.total[1]).to_numpy()
    return [index[keep[index]] for index in _groups(table, part.by) if keep[index].any()]


def _merge(table: pd.DataFrame, rule: Merge, min_cell: int, report: GateReport) -> pd.DataFrame:
    """Aggregation comes before suppression: merge small categories until none is small.

    Inside a scope, every category that is small in some group is merged; the smallest
    remaining categories are added until the merged cell of every group is empty or
    reaches the minimum cell. With fewer than two categories to merge, nothing is done
    and suppression handles the cell.
    """
    pieces = []
    for scope_index in _groups(table, rule.scope):
        part = table.iloc[scope_index]
        counts = pd.to_numeric(part[rule.count], errors="coerce").fillna(0)
        small = counts.map(lambda v: is_small(v, min_cell))
        merged = set(part.loc[small.to_numpy(), rule.category])
        if not merged:
            pieces.append(part)
            continue
        totals = counts.groupby(part[rule.category].to_numpy()).sum().sort_values(kind="stable")
        waiting = [c for c in totals.index if c not in merged]
        group_indices = _groups(part, rule.by)

        def settled(chosen: set[object]) -> bool:
            inside = part[rule.category].isin(chosen).to_numpy()  # noqa: B023
            sums = [counts.to_numpy()[index][inside[index]].sum() for index in group_indices]  # noqa: B023
            return all(value == 0 or value >= min_cell for value in sums)

        while (len(merged) < 2 or not settled(merged)) and waiting:
            merged.add(waiting.pop(0))
        if len(merged) < 2:
            pieces.append(part)
            continue
        report.merged_categories += len(merged)
        inside = part[rule.category].isin(merged).to_numpy()
        for index in group_indices:
            group = part.iloc[index]
            chosen = inside[index]
            pieces.append(group[~chosen])
            if not chosen.any():
                continue
            other = group[chosen].iloc[0].copy()
            other[rule.category] = OTHER
            other[rule.count] = counts.to_numpy()[index][chosen].sum()
            for share, denominator, factor in rule.shares:
                total = float(other[denominator])
                other[share] = factor * float(other[rule.count]) / total if total else np.nan
            pieces.append(other.to_frame().T)
    out = pd.concat(pieces, ignore_index=True) if pieces else table
    return out.astype({c: table[c].dtype for c in table.columns if c != rule.category},
                      errors="ignore")


def protect(table: pd.DataFrame, rule: TableRule, min_cell: int) -> tuple[pd.DataFrame, GateReport]:
    """Return the table that may leave the analysis store, and what was done to it."""
    report = GateReport(rows_in=len(table))
    out = table.drop(columns=[c for c in rule.drop if c in table.columns]).reset_index(drop=True)
    for merge in rule.merges:
        out = _merge(out, merge, min_cell, report)
    report.rows_out = len(out)

    mask = pd.DataFrame(False, index=out.index, columns=out.columns)
    numeric = {c: pd.to_numeric(out[c], errors="coerce") for c in out.columns}

    for column in rule.counts:
        small = numeric[column].map(lambda v: is_small(v, min_cell))
        report.primary += int((small & ~mask[column]).sum())
        mask[column] |= small

    for column, total in rule.complements:
        gap = (numeric[total] - numeric[column]).map(lambda v: is_small(v, min_cell))
        report.complement += int((gap & ~mask[column]).sum())
        mask[column] |= gap

    changed = True
    while changed:  # a cell withheld in one direction can expose another direction
        changed = False
        for part in rule.partitions:
            values = numeric[part.count].to_numpy()
            for index in _cells(out, part):
                hidden = mask[part.count].to_numpy()[index]
                if hidden.sum() != 1:
                    continue
                candidates = [i for i, h in zip(index, hidden, strict=True)
                              if not h and not np.isnan(values[i])]
                if not candidates:
                    continue
                positive = [i for i in candidates if values[i] > 0] or candidates
                chosen = min(positive, key=lambda i: (values[i], i))
                mask.loc[out.index[chosen], part.count] = True
                report.secondary += 1
                changed = True

    for column, columns in rule.quantiles:
        thin = numeric[column] < 2 * min_cell
        for target in columns:
            report.quantile += int((thin & ~mask[target] & out[target].notna()).sum())
            mask[target] |= thin

    for column, columns in rule.statistics.items():
        for target in columns:
            report.dependent += int((mask[column] & ~mask[target] & out[target].notna()).sum())
            mask[target] |= mask[column]

    protected = out.copy()
    for column in out.columns:
        if mask[column].any():
            protected[column] = protected[column].astype(object).where(~mask[column], None)
    protected[WITHHELD] = [";".join(c for c in out.columns if mask.at[i, c]) for i in out.index]
    return protected, report


def scan(table: pd.DataFrame, rule: TableRule, min_cell: int) -> list[str]:
    """Problems left in an exported table; an empty list means it may be published.

    Written apart from `protect` on purpose: it reads the finished table and looks for a
    small count, a statistic left next to a withheld count, and a withheld cell that
    subtraction from the published cells would give back.
    """
    problems: list[str] = []
    numeric = {c: pd.to_numeric(table[c], errors="coerce") for c in table.columns}
    for column in rule.drop:
        if column in table.columns:
            problems.append(f"column `{column}` must not be exported")
    for column in rule.counts:
        for row in np.flatnonzero(numeric[column].map(lambda v: is_small(v, min_cell)).to_numpy()):
            problems.append(f"row {row}: count `{column}` below {min_cell}")
    for column, total in rule.complements:
        gap = (numeric[total] - numeric[column]).map(lambda v: is_small(v, min_cell))
        for row in np.flatnonzero(gap.to_numpy()):
            problems.append(f"row {row}: `{total}` minus `{column}` is below {min_cell}")
    for column, columns in rule.statistics.items():
        for target in columns:
            left = table[column].isna() & table[target].notna()
            for row in np.flatnonzero(left.to_numpy()):
                problems.append(f"row {row}: `{target}` shown although `{column}` is withheld")
    for column, columns in rule.quantiles:
        for target in columns:
            thin = (numeric[column] < 2 * min_cell) & table[target].notna()
            for row in np.flatnonzero(thin.to_numpy()):
                problems.append(f"row {row}: quantile `{target}` on fewer than {2 * min_cell} units")
    for part in rule.partitions:
        for index in _cells(table, part):
            cells = table[part.count].iloc[index]
            if cells.isna().sum() == 1 and len(cells) > 1:
                problems.append(f"rows {index[0]}-{index[-1]}: one withheld `{part.count}` "
                                "can be recovered by subtraction")
    return problems
