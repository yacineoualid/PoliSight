"""Where the study packs that come with PoliSight are: in the installed package, or in the repository."""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).resolve().parent


def packs_dir() -> Path:
    """The directory of the shipped packs. An installed copy holds them (`setup.py` puts them there)."""
    installed, repository = HERE / "shipped_packs", HERE.parents[1] / "packs"
    return installed if installed.is_dir() else repository
