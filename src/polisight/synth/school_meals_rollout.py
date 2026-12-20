"""Synthetic data for the `school_meals_rollout` study pack.

Districts enter a school-meals programme in three waves; some never do. Schools are
observed every year. The effect on attendance grows with the years since entry and
differs by wave; it is planted and written in the truth table. Nothing here
describes a real school, district or programme.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

YEARS = list(range(2015, 2025))
WAVES = [2019, 2021, 2023]
# Effect on the attendance rate, in points, by years since entry (0, 1, 2 and more), for each wave.
EFFECT = {2019: [1.0, 1.8, 2.4], 2021: [0.8, 1.5, 2.0], 2023: [0.6, 1.2, 1.2]}
SYLLABLES = ["ash", "bry", "cal", "den", "esk", "fal", "gil", "hav", "ing", "kir", "lin", "mor", "nar",
             "oak", "pel", "ryd", "sel", "tam", "ulm", "var"]
ANSWERS = {
    "parent": ["My child no longer leaves at midday.", "The meal helps us at the end of the month.",
               "The queue is long and the break is short.", "I would like to know what is served."],
    "teacher": ["Afternoon lessons are calmer.", "Supervising the meal takes time from preparation.",
                "Fewer pupils are absent on market days.", "The kitchen needs more staff."],
}


@dataclass
class SyntheticStudy:
    out_dir: Path
    truth: pd.DataFrame
    files: dict[str, Path]


def effect(wave: int | None, year: int) -> float:
    if wave is None or year < wave:
        return 0.0
    return EFFECT[wave][min(year - wave, 2)]


def generate(out_dir: Path, *, n_units: int = 300, seed: int = 42) -> SyntheticStudy:
    """Write the school-year records and the consultation answers. `n_units` is schools."""
    n = max(60, int(n_units))
    rng = np.random.default_rng(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    n_districts = max(12, n // 10)
    names: set[str] = set()
    while len(names) < n_districts:
        names.add("".join(SYLLABLES[int(i)] for i in rng.integers(0, len(SYLLABLES), size=2)).capitalize())
    districts = sorted(names)
    # Districts with lower attendance entered first, with noise: the order was not random.
    district_level = rng.normal(88, 2.5, size=n_districts)
    order = np.argsort(district_level + rng.normal(0, 2.0, size=n_districts))
    wave_of: dict[str, int | None] = {}
    share = n_districts // 4
    for position, index in enumerate(order):
        wave_of[districts[int(index)]] = WAVES[position // share] if position < 3 * share else None
    common = np.cumsum(rng.normal(0.15, 0.3, size=len(YEARS)))

    rows, truth = [], []
    for s in range(n):
        d = int(rng.integers(0, n_districts))
        district, wave = districts[d], wave_of[districts[d]]
        rural = int(rng.random() < 0.4)
        pupils = int(rng.integers(60, 420))
        level = district_level[d] + rng.normal(0, 1.5) - 1.0 * rural
        code = f"S{s:04d}"
        for t, year in enumerate(YEARS):
            value = level + common[t] + effect(wave, year) + rng.normal(0, 0.8)
            rows.append({"School code": code, "District": district, "School year (start)": year,
                         "First year with meals": wave,
                         "Attendance rate (%)": round(float(min(value, 100)), 1),
                         "Pupils enrolled": int(pupils * (1 + 0.01 * t)), "Rural (1/0)": rural})
        truth.append({"school": code, "district": district, "wave": wave,
                      **{f"effect_{year}": effect(wave, year) for year in YEARS if year >= WAVES[0]}})

    kinds = rng.choice(["parent", "teacher"], size=120, p=[0.7, 0.3])
    answers = pd.DataFrame({
        "Answer number": [f"A{i:04d}" for i in range(len(kinds))],
        "Respondent": kinds,
        "Answer": [ANSWERS[str(kind)][int(rng.integers(0, 4))] for kind in kinds],
    })
    files = {"school_years": out_dir / "school_year_records.csv",
             "consultation": out_dir / "consultation_answers.csv"}
    pd.DataFrame(rows).to_csv(files["school_years"], index=False)
    answers.to_csv(files["consultation"], index=False)
    return SyntheticStudy(out_dir=out_dir, truth=pd.DataFrame(truth), files=files)
