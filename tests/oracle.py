"""Runs the original preparation script of the thesis as a test oracle.

The script is taken unchanged from `reference/replication_package/code/`. Only
its two path constants are replaced, in a temporary copy, so that it reads
synthetic data and writes to a temporary directory.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "reference" / "replication_package" / "code" / "pipeline_pretraitement.py"


def run_original_pipeline(data_dir: Path, work_dir: Path) -> Path:
    """Run the thesis script on `data_dir`. Returns the directory of its outputs."""
    source = SCRIPT.read_text(encoding="utf-8")
    src_line = 'SRC = "/mnt/project"'
    out_line = 'OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "outputs")'
    if src_line not in source or out_line not in source:
        raise RuntimeError("the reference script no longer has the expected path constants")
    out_dir = work_dir / "outputs"
    patched = source.replace(src_line, f"SRC = {str(data_dir)!r}").replace(
        out_line, f"OUT = {str(out_dir)!r}"
    )
    work_dir.mkdir(parents=True, exist_ok=True)
    script = work_dir / "pipeline_pretraitement.py"
    script.write_text(patched, encoding="utf-8")
    done = subprocess.run(
        [sys.executable, str(script)], capture_output=True, text=True, cwd=work_dir, timeout=600
    )
    if done.returncode != 0:
        raise RuntimeError(f"the reference script failed:\n{done.stderr[-2000:]}")
    return out_dir
