"""Profiles, cohort dynamics and selection contrast: descriptive tables on original variables.

These are zone B tables (before disclosure control). Every row carries the
counts needed to apply the minimum cell rule.
"""

from __future__ import annotations

import pandas as pd

from polisight.core.pack import Pack


def segment_profiles(table: pd.DataFrame, segments: pd.Series, pack: Pack) -> pd.DataFrame:
    """One row per segment, variable and statistic, on the original variables (§6.1.3).

    Numeric variables: median. Indicators: rate. Categories: share of each category,
    with all units of the segment as denominator.
    """
    rep = pack.representation
    numeric = rep.log1p_then_robust + rep.robust
    rows: list[dict[str, object]] = []
    groups = [("all", table)] + [(name, table[segments == name]) for name in sorted(segments.unique())]
    for name, part in groups:
        n = len(part)
        for variable in numeric:
            observed = part[variable].dropna()
            rows.append({"segment": name, "n": n, "variable": variable, "statistic": "median",
                         "category": "", "cell_n": len(observed),
                         "value": float(observed.median()) if len(observed) else float("nan")})
        for variable in rep.binary:
            rows.append({"segment": name, "n": n, "variable": variable, "statistic": "rate_pct",
                         "category": "1", "cell_n": int(part[variable].sum()),
                         "value": float(100 * part[variable].mean()) if n else float("nan")})
        for variable in rep.one_hot:
            counts = part[variable].value_counts()
            for category in sorted(table[variable].dropna().unique()):
                cell = int(counts.get(category, 0))
                rows.append({"segment": name, "n": n, "variable": variable, "statistic": "share_pct",
                             "category": str(category), "cell_n": cell,
                             "value": float(100 * cell / n) if n else float("nan")})
    return pd.DataFrame(rows)


def distinguishing_traits(profiles: pd.DataFrame, table: pd.DataFrame, pack: Pack,
                          min_points: float = 15.0, min_spread: float = 0.5) -> dict[str, list[str]]:
    """Variables on which a segment departs from the population (interpretability screen).

    A rate or share departs when it differs by `min_points` percentage points; a median
    when it differs by `min_spread` interquartile ranges of the population.
    """
    overall = profiles[profiles["segment"] == "all"].set_index(["variable", "statistic", "category"])
    traits: dict[str, list[str]] = {}
    for name, part in profiles[profiles["segment"] != "all"].groupby("segment"):
        found = []
        for row in part.itertuples():
            base = overall.loc[(row.variable, row.statistic, row.category), "value"]
            if pd.isna(row.value) or pd.isna(base):
                continue
            if row.statistic == "median":
                values = table[row.variable].dropna()
                iqr = float(values.quantile(0.75) - values.quantile(0.25)) or 1.0
                if abs(row.value - base) / iqr >= min_spread:
                    found.append(str(row.variable))
            elif abs(row.value - base) >= min_points:
                found.append(f"{row.variable}={row.category}" if row.statistic == "share_pct"
                             else str(row.variable))
        traits[str(name)] = found
    return traits


def cohort_composition(table: pd.DataFrame, segments: pd.Series, pack: Pack) -> pd.DataFrame:
    """Share of each segment in each entry cohort; partial cohorts are marked (§6.2.5)."""
    if pack.cohort is None:
        return pd.DataFrame()
    counts = pd.crosstab(table[pack.cohort.variable], segments)
    long = counts.stack().rename("n").reset_index()
    long.columns = ["cohort", "segment", "n"]
    long["cohort_n"] = long["cohort"].map(counts.sum(axis=1))
    long["share_pct"] = 100 * long["n"] / long["cohort_n"]
    long["partial"] = long["cohort"].isin(pack.cohort.partial)
    return long


def stock_and_flow(composition: pd.DataFrame, segments: pd.Series) -> pd.DataFrame:
    """Share of each segment in the whole population (stock) and in the first and last
    complete cohorts (flow)."""
    complete = composition[~composition["partial"]]
    first, last = complete["cohort"].min(), complete["cohort"].max()
    stock = segments.value_counts()
    rows = []
    for name in sorted(segments.unique()):
        def share(cohort: object, name: str = name) -> tuple[int, float]:
            row = complete[(complete["cohort"] == cohort) & (complete["segment"] == name)]
            return (int(row["n"].iloc[0]), float(row["share_pct"].iloc[0])) if len(row) else (0, 0.0)

        first_n, first_share = share(first)
        last_n, last_share = share(last)
        rows.append({"segment": name, "stock_n": int(stock[name]),
                     "stock_share_pct": float(100 * stock[name] / len(segments)),
                     "first_cohort": first, "first_n": first_n, "first_share_pct": first_share,
                     "last_cohort": last, "last_n": last_n, "last_share_pct": last_share})
    return pd.DataFrame(rows)


def survival_by_cohort(table: pd.DataFrame, pack: Pack) -> pd.DataFrame:
    """Rate of the survival signal by cohort, read only for cohorts that reached their term."""
    signal = pack.analysis.survival_signal
    if signal is None or pack.cohort is None:
        return pd.DataFrame()
    variable = pack.cohort.variable
    complete = [c for c in sorted(table[variable].dropna().unique()) if c not in pack.cohort.partial]
    last_complete = max(complete) if complete else None
    rows = []
    for cohort, part in table.groupby(variable):
        at_term = (pack.cohort.term_years is not None and last_complete is not None
                   and cohort + pack.cohort.term_years <= last_complete)
        rows.append({"cohort": cohort, "n": len(part), "signal_n": int(part[signal].sum()),
                     "rate_pct": float(100 * part[signal].mean()), "at_term": bool(at_term)})
    return pd.DataFrame(rows)


def selection_contrast(segments: pd.Series, members: pd.Index) -> pd.DataFrame:
    """How a sub-population (a nested space) is spread over the segments of the whole."""
    inside = segments.index.isin(members)
    rows = []
    for name in sorted(segments.unique()):
        in_segment = segments == name
        rows.append({"segment": name, "n": int(in_segment.sum()),
                     "inside_n": int((in_segment & inside).sum()),
                     "coverage_pct": float(100 * (in_segment & inside).sum() / in_segment.sum()),
                     "share_of_subpopulation_pct": float(100 * (in_segment & inside).sum()
                                                         / max(int(inside.sum()), 1)),
                     "share_of_population_pct": float(100 * in_segment.mean())})
    return pd.DataFrame(rows)
