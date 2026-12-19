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

import pytest

from polisight.llm.stub import StubServer
from polisight.synth.dz_startup_label import SyntheticStudy
from tests.conftest import PACK_DIR, REPO

SCRIPT = REPO / "web" / "e2e" / "demo.cjs"
STATIC = REPO / "src" / "polisight" / "api" / "static"
PASSWORD = "synthetic-password-1"

pytestmark = pytest.mark.e2e


def _playwright_available(node: str) -> bool:
    done = subprocess.run([node, "-e", "require('playwright')"], cwd=SCRIPT.parent, capture_output=True)
    return done.returncode == 0


def test_demonstration_study_in_the_browser(synthetic: SyntheticStudy, tmp_path: Path) -> None:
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
                              data_roots=[synthetic.out_dir]))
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
            env = {**os.environ, "BASE_URL": f"http://127.0.0.1:{port}", "DATA_DIR": str(synthetic.out_dir),
                   "PASSWORD": PASSWORD, "STUB_URL": stub.base_url, "SHOTS": shots}
            done = subprocess.run([node, str(SCRIPT)], cwd=SCRIPT.parent, env=env, capture_output=True,
                                  text=True, timeout=900)
    finally:
        server.should_exit = True
        thread.join(timeout=20)
        app.state.db.engine.dispose()
    assert done.returncode == 0, done.stderr[-3000:]
    summary = json.loads(done.stdout.strip().splitlines()[-1])
    assert summary["ok"] and summary["foreign_requests"] == 0 and summary["page_errors"] == 0
    assert summary["steps"] >= 30
