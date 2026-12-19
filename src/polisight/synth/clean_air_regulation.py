"""Synthetic data for the `clean_air_regulation` study pack.

A regulation applies to some districts from 2021. The outcome is published by
district and year, and nationally by month. The effect is planted and written in
the truth table. Nothing here describes a real place or a real regulation.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

YEARS = list(range(2012, 2025))
START = 2021
EFFECT = {2021: -3.0, 2022: -4.5, 2023: -4.5, 2024: -4.5}  # µg/m³, on regulated districts
NATIONAL_EFFECT_SHARE = 0.25                               # regulated districts weigh this much nationally
SYLLABLES = ["ar", "bel", "cor", "dun", "el", "fen", "gar", "hol", "is", "kel", "lor", "mar", "nor",
             "os", "pen", "quil", "ros", "sal", "tor", "ul", "ver", "wen"]

DECREE = """Decree 2021-14 on the circulation of older vehicles (fictional text)

Article 1. From 1 January 2021, vehicles registered before 2006 may not circulate from Monday
to Friday, between 7 a.m. and 8 p.m., in the districts listed in the annex.

Article 2. Emergency vehicles, public transport and vehicles of persons holding a mobility
card are exempt.

Article 3. Controls are carried out by the road authority. The budget for controls and
signage is set in the finance annex.

Article 4. The ministry publishes each year the annual mean concentration of particulate
matter by district.

Annex. Listed districts: {districts}.
"""


@dataclass
class SyntheticStudy:
    out_dir: Path
    truth: pd.DataFrame
    files: dict[str, Path]


def _names(rng: np.random.Generator, n: int) -> list[str]:
    names: set[str] = set()
    while len(names) < n:
        parts = [SYLLABLES[int(i)] for i in rng.integers(0, len(SYLLABLES), size=int(rng.integers(2, 4)))]
        names.add("".join(parts).capitalize())
    return sorted(names)


def generate(out_dir: Path, *, n_units: int = 40, seed: int = 42) -> SyntheticStudy:
    """Write the yearbook table, the national bulletin and the decree. `n_units` is districts."""
    n = max(12, int(n_units))
    rng = np.random.default_rng(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    districts = _names(rng, n)
    inhabitants = np.round(np.exp(rng.normal(11.3, 0.7, size=n)), -2).astype(int)
    vehicles = np.round(rng.normal(420, 60, size=n)).astype(int)
    # Regulated districts are the denser ones, with noise: selection is not random.
    score = (vehicles - vehicles.mean()) / vehicles.std() + rng.normal(0, 0.8, size=n)
    regulated = np.zeros(n, dtype=bool)
    regulated[np.argsort(-score)[: max(3, n // 6)]] = True
    level = 24 + 0.02 * (vehicles - 420) + rng.normal(0, 3.0, size=n)
    loading = rng.normal(1.0, 0.25, size=n)
    common = np.cumsum(rng.normal(-0.25, 0.6, size=len(YEARS)))    # shared trend and shocks

    rows, truth = [], []
    for i, name in enumerate(districts):
        for t, year in enumerate(YEARS):
            effect = EFFECT.get(year, 0.0) if regulated[i] else 0.0
            value = level[i] + loading[i] * common[t] + effect + rng.normal(0, 0.9)
            rows.append({
                "District": name, "Year": year,
                "First year under the regulation": START if regulated[i] else None,
                "PM10 annual mean (µg/m³)": round(float(value), 1),
                "Inhabitants": int(inhabitants[i] * (1 + 0.004 * t)),
                "Vehicles per 1,000 inhabitants": int(vehicles[i] + 2 * t),
            })
        truth.append({"district": name, "regulated": bool(regulated[i]),
                      **{f"effect_{year}": (EFFECT[year] if regulated[i] else 0.0) for year in EFFECT}})

    months = pd.period_range("2015-01", "2024-12", freq="M")
    season = 4.0 * np.cos(2 * np.pi * (months.month - 1) / 12)        # higher in winter
    drift = np.linspace(0, -1.5, len(months))
    after = np.array([NATIONAL_EFFECT_SHARE * EFFECT.get(m.year, 0.0) for m in months])
    national = 26 + season + drift + after + rng.normal(0, 0.7, size=len(months))
    bulletin = pd.DataFrame({"Month": months.astype(str),
                             "PM10 national mean (µg/m³)": np.round(national, 1)})

    files = {"yearbook": out_dir / "air_quality_yearbook.csv",
             "bulletin": out_dir / "national_bulletin.csv",
             "decree": out_dir / "decree_2021_14.txt"}
    pd.DataFrame(rows).to_csv(files["yearbook"], index=False)
    bulletin.to_csv(files["bulletin"], index=False)
    listed = ", ".join(name for name, flag in zip(districts, regulated, strict=True) if flag)
    files["decree"].write_text(DECREE.format(districts=listed), encoding="utf-8")
    return SyntheticStudy(out_dir=out_dir, truth=pd.DataFrame(truth), files=files)
