"""End-to-end browser test of the demonstration study, in English and French (milestone 5).

The server runs here, on synthetic data, with the stub model server; a headless browser
drives the built interface (`web/e2e/demo.cjs`). The test is skipped when Node, Playwright
or the built interface is missing: build it with `npm ci && npm run build` in `web/`.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from polisight.llm.stub import StubServer
from polisight.synth import generate
from polisight.synth.dz_startup_label import SyntheticStudy
from tests.conftest import PACK_DIR, REPO

SCRIPT = REPO / "web" / "e2e" / "demo.cjs"
STATIC = REPO / "src" / "polisight" / "api" / "static"
PASSWORD = "synthetic-password-1"

pytestmark = pytest.mark.e2e


def _playwright_available(node: str) -> bool:
    done = subprocess.run([node, "-e", "require('playwright')"], cwd=SCRIPT.parent, capture_output=True)
    return done.returncode == 0


def _drive(script: str, tmp_path: Path, data: list[Path]) -> dict[str, Any]:
    """Serve an instance on synthetic data and run a browser script against it."""
    node = shutil.which("node")
    required = os.environ.get("POLISIGHT_REQUIRE_E2E") == "1"      # set by CI: a skip there is a failure
    if node is None or not (STATIC / "index.html").is_file():
        assert not required, "the interface is not built"
        pytest.skip("needs Node and the built interface (npm ci && npm run build in web/)")
    if not _playwright_available(node):
        assert not required, "Playwright is not installed"
        pytest.skip("needs Playwright (npm ci in web/e2e, then npx playwright install chromium)")
    import uvicorn

    from polisight.api.app import Settings, create_app
    from polisight.store.db import create_user

    app = create_app(Settings(home=tmp_path / "home", packs_dirs=[PACK_DIR.parent],
                              data_roots=data))
    for name, role in (("admin", "administrator"), ("analyst", "analyst"), ("reviewer", "reviewer"),
                       ("decider", "decision_maker")):
        create_user(app.state.db, name, role, PASSWORD)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning",
                                           access_log=False))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 20
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    assert server.started
    shots = os.environ.get("POLISIGHT_E2E_SHOTS", "")
    try:
        with StubServer(ollama=True) as stub:
            env = {**os.environ, "BASE_URL": f"http://127.0.0.1:{port}", "DATA_DIR": str(data[0]),
                   **{f"DATA_DIR_{i}": str(path) for i, path in enumerate(data[1:], start=2)},
                   "PASSWORD": PASSWORD, "STUB_URL": stub.base_url, "SHOTS": shots}
            done = subprocess.run([node, str(SCRIPT.parent / script)], cwd=SCRIPT.parent, env=env,
                                  capture_output=True, text=True, timeout=900)
    finally:
        server.should_exit = True
        thread.join(timeout=20)
        app.state.db.engine.dispose()
    assert done.returncode == 0, done.stderr[-3000:]
    summary: dict[str, Any] = json.loads(done.stdout.strip().splitlines()[-1])
    assert summary["ok"] and summary["foreign_requests"] == 0 and summary["page_errors"] == 0
    return summary


def test_demonstration_study_in_the_browser(synthetic: SyntheticStudy, tmp_path: Path) -> None:
    assert _drive("demo.cjs", tmp_path, [synthetic.out_dir])["steps"] >= 30


def test_effects_in_the_browser(tmp_path: Path) -> None:
    """A plan is locked and run, an effect is reviewed, a result that is not credible is shown, and
    three studies without a list of units show the chart of their design. A simulation and, once their
    effect is accepted, cost results are shown."""
    data = [generate(pack, tmp_path / pack, n_units=units, seed=42).out_dir
            for pack, units in (("reminder_letter_trial", 1200), ("training_jobseekers", 700),
                                ("school_meals_rollout", 200), ("study_grant_threshold", 2000),
                                ("clean_air_regulation", 40))]
    assert _drive("effects.cjs", tmp_path, data)["steps"] >= 26
