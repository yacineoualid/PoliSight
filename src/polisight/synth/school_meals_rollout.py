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
N_ANSWERS = 240
WAVES = [2019, 2021, 2023]
# Effect on the attendance rate, in points, by years since entry (0, 1, 2 and more), for each wave.
EFFECT = {2019: [1.0, 1.8, 2.4], 2021: [0.8, 1.5, 2.0], 2023: [0.6, 1.2, 1.2]}
SYLLABLES = ["ash", "bry", "cal", "den", "esk", "fal", "gil", "hav", "ing", "kir", "lin", "mor", "nar",
             "oak", "pel", "ryd", "sel", "tam", "ulm", "var"]
# What parents and teachers write, in two languages, with the codes that a careful reader would give.
ANSWERS: dict[str, list[tuple[str, str, tuple[str, ...]]]] = {
    "parent": [
        ("My daughter no longer leaves at midday and stays for the afternoon.",
         "Ma fille ne rentre plus à midi et reste l'après-midi.", ("attendance",)),
        ("The free meal helps our household at the end of the month.",
         "Le repas gratuit aide notre ménage à la fin du mois.", ("household_budget",)),
        ("The queue is long and children wait most of the break.",
         "La queue est longue et les enfants attendent presque toute la pause.", ("waiting_time",)),
        ("Nobody tells us what is on the menu.",
         "Personne ne nous dit ce qu'il y a au menu.", ("information",)),
        ("We spend less on food, but the queue takes the whole break.",
         "Nous dépensons moins en nourriture, mais la queue prend toute la pause.",
         ("household_budget", "waiting_time")),
        ("Thank you for asking us.", "Merci de nous avoir demandé notre avis.", ()),
    ],
    "teacher": [
        ("Fewer pupils are absent on market days.",
         "Moins d'élèves sont absents les jours de marché.", ("attendance",)),
        ("Supervising the meal takes time from the preparation of lessons.",
         "Surveiller le repas prend du temps sur la préparation des cours.", ("teachers_time",)),
        ("The kitchen lacks staff and the queue is long.",
         "La cuisine manque de personnel et la queue est longue.", ("waiting_time", "kitchen_staff")),
        ("The kitchen needs two more people.",
         "La cuisine a besoin de deux personnes de plus.", ("kitchen_staff",)),
        ("I have nothing to add.", "Je n'ai rien à ajouter.", ()),
    ],
}
# Invented contact details and names, which the preparation has to remove.
SIGNATURES = ("Write to answers@fictional-school.example.", "Call me on 0550 12 34 56.",
              "Ask for Mrs Adlerova.", "")
NAMES = ("Adlerova", "Brysk")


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

    kinds = [str(k) for k in rng.choice(["parent", "teacher"], size=N_ANSWERS, p=[0.65, 0.35])]
    picked = [int(rng.integers(0, len(ANSWERS[kind]))) for kind in kinds]
    french = rng.random(N_ANSWERS) < 0.4
    signed = rng.choice(len(SIGNATURES), size=N_ANSWERS, p=[0.04, 0.04, 0.04, 0.88])
    answers = pd.DataFrame({
        "Answer number": [f"A{i:04d}" for i in range(N_ANSWERS)],
        "Respondent": kinds,
        "Language": ["fr" if f else "en" for f in french],
        "Answer": [f"{ANSWERS[kind][i][1] if f else ANSWERS[kind][i][0]} {SIGNATURES[int(s)]}".strip()
                   for kind, i, f, s in zip(kinds, picked, french, signed, strict=True)],
    })
    files = {"school_years": out_dir / "school_year_records.csv",
             "consultation": out_dir / "consultation_answers.csv",
             "names": out_dir / "names_to_remove.txt"}
    pd.DataFrame(rows).to_csv(files["school_years"], index=False)
    answers.to_csv(files["consultation"], index=False)
    files["names"].write_text("\n".join(NAMES) + "\n", encoding="utf-8")
    return SyntheticStudy(out_dir=out_dir, truth=pd.DataFrame(truth), files=files)
