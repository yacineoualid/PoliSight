"""Synthetic data generators, one per shipped study pack.

These modules are the only place of the library where case-specific names are
allowed: a generator has to know the structure of the files it imitates.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any


def generators() -> dict[str, Callable[..., Any]]:
    from polisight.synth import dz_startup_label, training_jobseekers

    return {"dz_startup_label": dz_startup_label.generate,
            "training_jobseekers": training_jobseekers.generate}


def generate(pack_id: str, out_dir: Path, *, n_units: int, seed: int) -> Any:
    return generators()[pack_id](out_dir, n_units=n_units, seed=seed)
