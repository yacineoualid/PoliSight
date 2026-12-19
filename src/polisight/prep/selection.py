"""Who is covered by each enrichment (§5.2.5).

Matched and unmatched units of every link are compared on the profile
variables, so that a reader knows how a sub-population differs from the whole.
Statistics on fewer units than the minimum cell are withheld.
"""

from __future__ import annotations

import pandas as pd

from polisight.core.pack import Pack


def attrition_report(table: pd.DataFrame, pack: Pack) -> pd.DataFrame:
    rep = pack.representation
    profile = set(pack.blocks.get("A", []))
    numeric = [v for v in rep.log1p_then_robust + rep.robust if v in profile]
    shares = [v for v in rep.binary if v in profile]
    categorical = [v for v in rep.one_hot if v in profile]
    rows: list[dict[str, object]] = []
    for link in pack.linkage:
        if link.indicator is None:
            continue
        for label, flag in (("matched", 1), ("unmatched", 0)):
            group = table[table[link.indicator.name] == flag]
            n = len(group)
            shown = n >= pack.privacy.min_cell

            def add(variable: str, statistic: str, category: str, value: float, cell: int,
                    link_id: str = link.id, label: str = label, n: int = n,
                    shown: bool = shown) -> None:
                ok = shown and (cell >= pack.privacy.min_cell or cell == 0)
                rows.append({
                    "link": link_id, "group": label, "n": n if shown else None,
                    "variable": variable, "statistic": statistic, "category": category,
                    "value": round(float(value), 6) if ok and pd.notna(value) else None,
                })

            for variable in numeric:
                observed = group[variable].dropna()
                add(variable, "median", "", observed.median() if len(observed) else float("nan"),
                    len(observed))
            for variable in shares:
                add(variable, "share", "1", group[variable].mean() if n else float("nan"),
                    int(group[variable].sum()) if n else 0)
            for variable in categorical:
                counts = group[variable].value_counts()
                for category in sorted(table[variable].dropna().unique()):
                    cell = int(counts.get(category, 0))
                    add(variable, "share", str(category), cell / n if n else float("nan"), cell)
    return pd.DataFrame(
        rows, columns=["link", "group", "n", "variable", "statistic", "category", "value"]
    )
