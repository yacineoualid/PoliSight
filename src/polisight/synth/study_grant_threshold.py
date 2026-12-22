"""Synthetic data for the `study_grant_threshold` study pack.

Households at or below a yearly income are entitled to a grant; most entitled
applicants claim it, a few above the threshold receive it by derogation. The effect
of the grant on enrolment and on credits is planted. Nothing here describes a real
scheme or a real person.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

CUTOFF = 12000
TAKE_UP_BELOW, TAKE_UP_ABOVE = 0.85, 0.03
EFFECT_ENROLMENT = 0.12        # probability of enrolling in a second year, for grant holders
EFFECT_CREDITS = 4.0
PROVINCES = ["Northfold", "Eastmere", "Westvale", "Southreach", "Midland"]
FIRST = ["al", "be", "ca", "da", "el", "fa", "ga", "ha", "il", "jo", "ka", "le", "mi", "no", "or", "pa"]
LAST = ["berg", "dale", "field", "ford", "hart", "lund", "mont", "ness", "port", "stad", "wick"]


@dataclass
class SyntheticStudy:
    out_dir: Path
    truth: pd.DataFrame
    files: dict[str, Path]


def generate(out_dir: Path, *, n_units: int = 2000, seed: int = 42) -> SyntheticStudy:
    """Write the file of applications. `n_units` is applicants."""
    n = max(200, int(n_units))
    rng = np.random.default_rng(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    income = np.round(rng.lognormal(mean=np.log(12500), sigma=0.45, size=n), 0)
    size = rng.integers(1, 7, size=n)
    grade = np.clip(rng.normal(12.5, 2.2, size=n), 5, 20).round(1)
    age = rng.integers(17, 24, size=n)
    eligible = income <= CUTOFF
    paid = rng.random(n) < np.where(eligible, TAKE_UP_BELOW, TAKE_UP_ABOVE)
    # Enrolment rises with the grade and, smoothly, with income: no jump of its own at the threshold.
    base = 0.30 + 0.035 * (grade - 12.5) + 0.10 * np.tanh((income - CUTOFF) / 9000)
    enrolled = rng.random(n) < np.clip(base + EFFECT_ENROLMENT * paid, 0.02, 0.98)
    credits = np.clip(38 + 2.2 * (grade - 12.5) + 3.0 * np.tanh((income - CUTOFF) / 9000)
                      + EFFECT_CREDITS * paid + rng.normal(0, 7, size=n), 0, 60).round(0)
    names = ["".join(FIRST[int(i)] for i in rng.integers(0, len(FIRST), size=2)).capitalize() + " "
             + (FIRST[int(rng.integers(0, len(FIRST)))] + LAST[int(rng.integers(0, len(LAST)))]).capitalize()
             for _ in range(n)]
    table = pd.DataFrame({
        "Application number": [f"G{2022 + int(y)}-{i:05d}" for i, y in enumerate(rng.integers(0, 2, size=n))],
        "Applicant name": names,
        "Sex": rng.choice(["F", "M"], size=n, p=[0.55, 0.45]),
        "Province": rng.choice(PROVINCES, size=n, p=[0.3, 0.2, 0.2, 0.15, 0.15]),
        "Age at application": age,
        "Household income (yearly)": income.astype(int),
        "Household size": size,
        "Upper-secondary final grade": grade,
        "Grant paid (1/0)": paid.astype(int),
        "Enrolled in second year (1/0)": enrolled.astype(int),
        "Credits earned in first year": credits.astype(int),
    })
    table.insert(2, "Year of the call", table["Application number"].str[1:5].astype(int))
    files = {"applications": out_dir / "grant_applications.csv"}
    table.to_csv(files["applications"], index=False)
    truth = pd.DataFrame({"number": table["Application number"], "eligible": eligible, "paid": paid,
                          "effect_enrolment": EFFECT_ENROLMENT * paid,
                          "effect_credits": EFFECT_CREDITS * paid})
    return SyntheticStudy(out_dir=out_dir, truth=truth, files=files)
