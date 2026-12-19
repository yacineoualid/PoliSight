"""Synthetic data for the pack `training_jobseekers` (a fictional programme).

Individuals as units, three CSV files. Four latent profiles are planted so that a
segmentation has something to find; the files carry the defects a register usually
has (spelling variants, values out of list, duplicated numbers, partial follow-up).
Every name is generated from syllables: no real person is described.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

COHORTS = [2021, 2022, 2023, 2024, 2025]
COHORT_WEIGHTS = np.array([0.20, 0.22, 0.24, 0.24, 0.10])     # 2025 is a partial year
DISTRICTS = {
    "Capital": ["Central", "Riverside", "Old Town"],
    "North": ["Northgate", "Highfield", "Millbrook"],
    "South": ["Southmoor", "Lowvale", "Eastmarsh"],
    "Coast": ["Harbour", "Seacliff", "Bayview"],
}
EDUCATION = ["No qualification", "Lower secondary", "Upper secondary", "Higher education"]
EDUCATION_VARIANTS = {"No qualification": "None", "Upper secondary": "Secondary",
                      "Higher education": "University"}
FIRST = ["al", "be", "ca", "do", "el", "fa", "gi", "ha", "il", "jo", "ka", "le", "mi", "no", "or", "pa"]
LAST = ["ban", "der", "fin", "gar", "hol", "kin", "lor", "mar", "nel", "pov", "ras", "sel", "tor", "ven"]

# profile -> (weights of fields, goal vocabulary)
PROFILES: list[dict[str, Any]] = [
    {   # school leavers
        "fields": {"Construction": 0.45, "Logistics": 0.35, "Hospitality": 0.20},
        "words": ["apprenticeship", "site", "forklift", "licence", "warehouse", "trade", "tools",
                  "first", "experience", "driving"],
    },
    {   # long-term unemployed adults
        "fields": {"Care": 0.45, "Hospitality": 0.25, "Logistics": 0.30},
        "words": ["return", "stable", "confidence", "years", "elderly", "support", "routine",
                  "kitchen", "cleaning", "health"],
    },
    {   # graduates moving to digital occupations
        "fields": {"Digital": 0.75, "Administration": 0.25},
        "words": ["software", "data", "web", "developer", "programming", "cloud", "analysis",
                  "portfolio", "python", "design"],
    },
    {   # career changers
        "fields": {"Administration": 0.45, "Care": 0.35, "Digital": 0.20},
        "words": ["office", "accounting", "change", "career", "childcare", "payroll", "customers",
                  "bookkeeping", "reception", "schedule"],
    },
]
CONNECTORS = ["I want to", "My goal is to", "I would like to", "The aim is to", "I am looking for"]


@dataclass
class SyntheticStudy:
    out_dir: Path
    truth: pd.DataFrame
    files: dict[str, Path]


def _pick(rng: np.random.Generator, weights: dict[str, float]) -> str:
    keys = list(weights)
    p = np.array([weights[k] for k in keys])
    return keys[int(rng.choice(len(keys), p=p / p.sum()))]


def _name(rng: np.random.Generator, used: set[str]) -> str:
    while True:
        first = "".join(FIRST[int(i)] for i in rng.integers(0, len(FIRST), size=2)).capitalize()
        last = "".join(LAST[int(i)] for i in rng.integers(0, len(LAST), size=2)).capitalize()
        name = f"{first} {last}"
        if name not in used:
            used.add(name)
            return name


def _goal(rng: np.random.Generator, profile: int, cohort: int) -> str:
    words = list(PROFILES[profile]["words"])
    # Planted trend: digital vocabulary gains ground with each intake.
    if rng.random() < 0.05 + 0.07 * (cohort - 2021):
        words = list(PROFILES[2]["words"])
    chosen = [words[int(i)] for i in rng.choice(len(words), size=int(rng.integers(4, 7)), replace=False)]
    start = CONNECTORS[int(rng.integers(0, len(CONNECTORS)))]
    return f"{start} work with {chosen[0]} and {chosen[1]}, for a job in {' '.join(chosen[2:])}."


def generate(out_dir: Path, *, n_units: int = 900, seed: int = 42) -> SyntheticStudy:
    """Write the three synthetic files into `out_dir` and return the planted truth."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    used: set[str] = set()
    cohort = rng.choice(COHORTS, size=n_units, p=COHORT_WEIGHTS / COHORT_WEIGHTS.sum())
    rows, attendance, followup, truth = [], [], [], []
    numbers = rng.permutation(np.arange(10000, 10000 + 4 * n_units))[:n_units]
    for i in range(n_units):
        year = int(cohort[i])
        weights = np.array([0.30, 0.27, 0.20, 0.23])
        if year >= 2024:                                  # planted shift of the intake
            weights = np.array([0.22, 0.20, 0.36, 0.22])
        p = int(rng.choice(4, p=weights))
        if p == 0:
            age, months = rng.integers(17, 24), rng.gamma(2, 2)
            edu = rng.choice([0, 1, 2], p=[0.3, 0.5, 0.2])
            woman, capital, hours, allowance = 0.30, 0.25, rng.normal(420, 60), 0.75
            certified, attendance_rate, followed, employed = 0.62, rng.normal(78, 10), 0.35, 0.55
        elif p == 1:
            age, months = rng.integers(38, 58), rng.gamma(6, 7)
            edu = rng.choice([0, 1, 2], p=[0.35, 0.45, 0.2])
            woman, capital, hours, allowance = 0.50, 0.15, rng.normal(300, 50), 0.55
            certified, attendance_rate, followed, employed = 0.48, rng.normal(70, 12), 0.30, 0.35
        elif p == 2:
            age, edu, months = rng.integers(23, 34), rng.choice([2, 3], p=[0.2, 0.8]), rng.gamma(2, 3)
            woman, capital, hours, allowance = 0.40, 0.65, rng.normal(640, 70), 0.20
            certified, attendance_rate, followed, employed = 0.80, rng.normal(88, 7), 0.55, 0.72
        else:
            age, months = rng.integers(30, 46), rng.gamma(3, 5)
            edu = rng.choice([1, 2, 3], p=[0.2, 0.5, 0.3])
            woman, capital, hours, allowance = 0.78, 0.30, rng.normal(360, 55), 0.40
            certified, attendance_rate, followed, employed = 0.70, rng.normal(84, 8), 0.45, 0.60
        territory = "Capital" if rng.random() < capital else str(rng.choice(["North", "South", "Coast"]))
        district = str(rng.choice(DISTRICTS[territory]))
        name = _name(rng, used)
        number = f"TN-{int(numbers[i])}"
        gender = "F" if rng.random() < woman else "M"
        education = EDUCATION[int(edu)]
        is_certified = int(rng.random() < certified)
        row = {
            "Intake year": year,
            "Trainee number": number,
            "Full name": name,
            "Training goal (free text)": _goal(rng, p, year),
            "Gender": gender if rng.random() > 0.2 else {"F": "female", "M": "Male"}[gender],
            "District of residence": district if rng.random() > 0.15 else f" {district.lower()} ",
            "Date of birth": f"{year - int(age)}-{int(rng.integers(1, 13)):02d}-"
                             f"{int(rng.integers(1, 28)):02d}",
            "Highest education level": EDUCATION_VARIANTS.get(education, education)
            if rng.random() < 0.12 else education,
            "Months registered as unemployed": round(float(max(0.0, months))),
            "Training field": _pick(rng, PROFILES[p]["fields"]),
            "Course length (hours)": int(max(80, hours)),
            "Allowance granted": "yes" if rng.random() < allowance else "no",
        }
        rows.append(row)
        if year < 2025 or rng.random() < 0.5:             # records of the last intake are incomplete
            attendance.append({"Trainee number": number.replace("-", " ") if rng.random() < 0.1 else number,
                               "Attendance rate (%)": round(float(np.clip(attendance_rate, 5, 100)), 1),
                               "Certificate obtained (1/0)": is_certified})
        if year < 2025 and rng.random() < followed:
            got_job = int(rng.random() < employed + 0.15 * is_certified)
            spelling = name.upper() if rng.random() < 0.3 else f"Ms {name}" if rng.random() < 0.1 else name
            followup.append({"Name of the respondent": spelling,
                             "In employment six months after the course (1/0)": got_job,
                             "Months before the first job": round(float(rng.gamma(2, 1.6)), 1)
                             if got_job else None})
        truth.append({"number": number, "profile": p, "cohort": year})

    register = pd.DataFrame(rows)
    # Defects of a register: values out of list, a non-numeric duration, duplicated numbers,
    # a few implausible birth dates, and a handful of atypical records.
    defects = rng.choice(n_units, size=max(6, n_units // 60), replace=False)
    for k, i in enumerate(defects):
        if k % 3 == 0:
            register.loc[i, "Highest education level"] = "see file"
        elif k % 3 == 1:
            months_column = "Months registered as unemployed"
            register[months_column] = register[months_column].astype(object)
            register.loc[i, months_column] = "unknown"
        else:
            register.loc[i, "Date of birth"] = "1900-01-01"
    for i in rng.choice(n_units, size=max(3, n_units // 150), replace=False):
        register.loc[i, "Trainee number"] = register.loc[(i + 5) % n_units, "Trainee number"]
    for k, i in enumerate(rng.choice(n_units, size=max(8, n_units // 60), replace=False)):
        if k % 2:
            register.loc[i, "Course length (hours)"] = int(rng.integers(1000, 1500))
        else:
            register.loc[i, "Months registered as unemployed"] = int(rng.integers(90, 160))

    files = {"enrolment": out_dir / "enrolment_register.csv",
             "attendance": out_dir / "attendance_certification.csv",
             "followup": out_dir / "placement_followup.csv"}
    register.to_csv(files["enrolment"], index=False)
    pd.DataFrame(attendance).to_csv(files["attendance"], index=False)
    pd.DataFrame(followup).to_csv(files["followup"], index=False)
    return SyntheticStudy(out_dir=out_dir, truth=pd.DataFrame(truth), files=files)
