"""Run registry: what is needed to reproduce a run."""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Any

from polisight import __version__

LIBRARIES = ("pandas", "numpy", "scikit-learn", "scipy", "openpyxl", "pyyaml", "pydantic",
             "cryptography", "umap-learn", "statsmodels")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_files(paths: list[Path], root: Path) -> str:
    """Hash of a set of files: relative names and contents, in sorted order."""
    digest = hashlib.sha256()
    for path in sorted(paths):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(sha256_file(path).encode())
    return digest.hexdigest()


def library_versions() -> dict[str, str]:
    versions = {}
    for name in LIBRARIES:
        try:
            versions[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            versions[name] = "not installed"
    return versions


def code_version() -> str:
    """Package version, completed by the git commit when the code runs from a checkout."""
    root = Path(__file__).resolve().parents[3]
    if (root / ".git").exists():
        try:
            out = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "--short=12", "HEAD"],  # noqa: S607
                capture_output=True,
                text=True,
                check=True,
                timeout=10,
            )
            return f"{__version__}+{out.stdout.strip()}"
        except (OSError, subprocess.SubprocessError):
            pass
    return __version__


def build_registry(
    *,
    pack_id: str,
    pack_version: str,
    pack_hash: str,
    data_hash: str,
    mode: str,
    seed: int,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    code = code_version()
    identity = "|".join([pack_id, pack_version, pack_hash, data_hash, code, mode, str(seed)])
    registry: dict[str, Any] = {
        "run_id": hashlib.sha256(identity.encode()).hexdigest()[:16],
        "pack": {"id": pack_id, "version": pack_version, "hash": pack_hash},
        "data_hash": data_hash,
        "code_version": code,
        "mode": mode,
        "seed": seed,
        "libraries": library_versions(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        # The only non-deterministic field of a run directory.
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    registry.update(extra or {})
    return registry


def write_registry(registry: dict[str, Any], run_dir: Path) -> None:
    (run_dir / "registry.json").write_text(
        json.dumps(registry, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
    )
