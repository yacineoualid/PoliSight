"""Synthetic data generators, one per shipped study pack.

These modules are the only place of the library where case-specific names are
allowed: a generator has to know the structure of the files it imitates.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any


def generators() -> dict[str, Callable[..., Any]]:
    from polisight.synth import (
        clean_air_regulation,
        dz_startup_label,
        reminder_letter_trial,
        school_meals_rollout,
        study_grant_threshold,
        training_jobseekers,
    )

    return {"clean_air_regulation": clean_air_regulation.generate,
            "dz_startup_label": dz_startup_label.generate,
            "reminder_letter_trial": reminder_letter_trial.generate,
            "school_meals_rollout": school_meals_rollout.generate,
            "study_grant_threshold": study_grant_threshold.generate,
            "training_jobseekers": training_jobseekers.generate}


def registry_packs() -> list[str]:
    """Shipped packs whose study has a unit registry: the ones the web demonstration can show."""
    return ["dz_startup_label", "reminder_letter_trial", "study_grant_threshold", "training_jobseekers"]


def generate(pack_id: str, out_dir: Path, *, n_units: int, seed: int) -> Any:
    return generators()[pack_id](out_dir, n_units=n_units, seed=seed)
