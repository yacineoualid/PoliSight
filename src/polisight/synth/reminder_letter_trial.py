"""Synthetic data for the `reminder_letter_trial` study pack.

Assignment is drawn by lot within tax offices. The effect of a delivered letter is
planted. Nothing here describes a real trial or a real person.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

DELIVERED = 0.90             # share of the letters drawn that reach the taxpayer
EFFECT_ON_TIME = 0.10        # on the probability of filing on time, for a delivered letter
EFFECT_DAYS = -4.0           # on the days after the deadline
OFFICES = ["Harbour", "Hillside", "Old Town", "Riverside", "Station"]
TRADES = ["Building", "Catering", "Repairs", "Retail"]
FIRST = ["ad", "bo", "ce", "du", "em", "fi", "gu", "ho", "ir", "ju", "ko", "li"]
LAST = ["ander", "brook", "croft", "dell", "ever", "grove", "holm", "mere", "shaw", "wood"]


@dataclass
class SyntheticStudy:
    out_dir: Path
    truth: pd.DataFrame
    files: dict[str, Path]


def generate(out_dir: Path, *, n_units: int = 2000, seed: int = 42) -> SyntheticStudy:
    """Write the register of the trial. `n_units` is taxpayers."""
    n = max(200, int(n_units))
    rng = np.random.default_rng(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    office, trade = rng.integers(0, len(OFFICES), n), rng.integers(0, len(TRADES), n)
    years = np.clip(np.round(rng.gamma(2.5, 3.0, n)), 1, 40).astype(int)
    turnover = np.round(np.exp(rng.normal(10.2 + 0.25 * trade, 0.6, n)), -2).astype(int)
    late = rng.random(n) < np.clip(0.45 - 0.015 * years, 0.1, 0.9)
    drawn = np.zeros(n, dtype=bool)
    for k in range(len(OFFICES)):
        where = np.flatnonzero(office == k)
        drawn[rng.permutation(where)[: len(where) // 2]] = True
    delivered = drawn & (rng.random(n) < DELIVERED)
    base = 0.62 - 0.22 * late + 0.004 * years + 0.03 * (office - 2)
    on_time = rng.random(n) < np.clip(base + EFFECT_ON_TIME * delivered, 0.02, 0.98)
    days = np.round(rng.normal(12 + 9 * late, 8, n) + EFFECT_DAYS * delivered).astype(int)
    names = [(FIRST[int(a)] + FIRST[int(b)]).capitalize() + " " + LAST[int(c)].capitalize()
             for a, b, c in zip(rng.integers(0, 12, n), rng.integers(0, 12, n), rng.integers(0, 10, n),
                                strict=True)]
    table = pd.DataFrame({
        "Taxpayer number": [f"X{i:06d}" for i in range(n)], "Name": names,
        "Tax office": [OFFICES[k] for k in office], "Trade": [TRADES[k] for k in trade],
        "Years registered": years, "Turnover declared last year": turnover,
        "Filed late last year (1/0)": late.astype(int), "Drawn for the letter (1/0)": drawn.astype(int),
        "Letter delivered (1/0)": delivered.astype(int), "Filed on time (1/0)": on_time.astype(int),
        "Days after the deadline": days})
    files = {"letters": out_dir / "letter_trial_register.csv"}
    table.to_csv(files["letters"], index=False)
    truth = pd.DataFrame({"number": table["Taxpayer number"], "drawn": drawn, "delivered": delivered})
    return SyntheticStudy(out_dir=out_dir, truth=truth, files=files)
