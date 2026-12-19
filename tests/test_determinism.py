"""Same configuration and seed give identical outputs (SPEC row GN-2)."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from polisight.synth.dz_startup_label import SyntheticStudy, generate
from tests.conftest import PACK_DIR

pytestmark = pytest.mark.determinism


def _hashes(run: Path) -> dict[str, str]:
    out = {}
    for path in sorted(p for p in run.rglob("*") if p.is_file()):
        data = path.read_bytes()
        if path.name == "registry.json":
            registry = json.loads(data)
            registry.pop("created_at")  # the only field that records the time of the run
            data = json.dumps(registry, sort_keys=True).encode()
        out[path.relative_to(run).as_posix()] = hashlib.sha256(data).hexdigest()
    return out


@pytest.mark.parametrize("mode", ["product", "replication"])
def test_determinism(synthetic: SyntheticStudy, tmp_path: Path, mode: str) -> None:
    runs = []
    for name in ("first", "second"):
        out = tmp_path / name
        done = subprocess.run(
            [sys.executable, "-m", "polisight.cli", "prepare", "--pack", str(PACK_DIR),
             "--data", str(synthetic.out_dir), "--out", str(out), "--vault",
             str(tmp_path / "vault"), "--mode", mode],
            capture_output=True, text=True, timeout=600,
        )
        assert done.returncode == 0, done.stderr
        done = subprocess.run(
            [sys.executable, "-m", "polisight.cli", "analyse", "--pack", str(PACK_DIR),
             "--run", str(out)], capture_output=True, text=True, timeout=900,
        )
        assert done.returncode == 0, done.stderr
        done = subprocess.run(
            [sys.executable, "-m", "polisight.cli", "report", "--pack", str(PACK_DIR),
             "--run", str(out)], capture_output=True, text=True, timeout=900,
        )
        assert done.returncode == 0, done.stdout + done.stderr
        runs.append(_hashes(out))
    assert len(runs[0]) >= 25
    assert "findings.json" in runs[0] and "store/segments.csv" in runs[0]
    # HTML and Word reports are identical byte for byte; PDF is not part of this check.
    assert {"exports/manifest.json", "exports/report_en.html", "exports/report_fr.docx"} <= set(runs[0])
    assert runs[0] == runs[1]


def test_synthetic_generator_is_deterministic(tmp_path: Path) -> None:
    a = generate(tmp_path / "a", n_units=150, seed=3)
    b = generate(tmp_path / "b", n_units=150, seed=3)
    c = generate(tmp_path / "c", n_units=150, seed=4)
    assert a.truth.equals(b.truth)
    assert not a.truth.equals(c.truth)
