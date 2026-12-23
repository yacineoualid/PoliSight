"""Try an installed PoliSight as a person would: first start, demonstration, answers, stop.

Used by the continuous integration on the wheel (Linux) and on the installed program (Windows). It opens no
connection but to the program that it starts on this computer, and prints counts only.

    python tools/smoke_personal.py --python <python of the installation> [--home <folder>]
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

PASSWORD = "smoke-test-only-password"          # noqa: S105


class Program:
    """`personal`, or `setup`: the assistant of the language model."""

    def __init__(self, python: str, home: Path, command: str = "personal") -> None:
        # Run away from the repository, so that only the installed copy can answer.
        env = {k: v for k, v in os.environ.items() if k not in {"PYTHONPATH", "PYTHONHOME"}}
        self.log = home.parent / f"window-{command}.txt"
        self.mark = {"personal": "/#/welcome/", "setup": "/#/setup/"}[command]
        self.code = ""
        self.out = self.log.open("w", encoding="utf-8")
        self.process = subprocess.Popen(
            [python, "-m", "polisight.cli", command, "--home", str(home), "--no-browser"],
            cwd=home.parent, stdout=self.out, stderr=subprocess.STDOUT,
            env={**env, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"})
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.address = ""

    def said(self) -> str:
        return self.log.read_text(encoding="utf-8", errors="replace")

    def wait_for_address(self) -> str:
        """The code of the address, once the window shows it and the program answers."""
        for _ in range(240):
            if self.process.poll() is not None:
                raise SystemExit(f"the program stopped:\n{self.said()}")
            if self.mark in self.said():
                line = next(x for x in self.said().split() if self.mark in x)
                self.address, self.code = line.split(self.mark)
                try:
                    if self.call("GET", "/api/personal")["personal"]:
                        return self.code
                except (urllib.error.URLError, OSError):
                    pass
            time.sleep(0.5)
        raise SystemExit(f"the program did not answer:\n{self.said()}")

    def call(self, method: str, path: str, body: Any = None) -> Any:
        request = urllib.request.Request(          # noqa: S310
            self.address + path, method=method, data=None if body is None else json.dumps(body).encode(),
            headers={"X-Requested-With": "polisight", "Content-Type": "application/json",
                     "X-Setup-Code": self.code})
        with self.opener.open(request, timeout=60) as response:
            text = response.read().decode()
        return json.loads(text) if text[:1] in "{[" else text

    def finish(self, job: int) -> None:
        for _ in range(1200):
            found = self.call("GET", f"/api/jobs/{job}")
            if found["status"] in {"done", "failed"}:
                if found["status"] == "failed":
                    raise SystemExit(f"a job failed: {found['error']}")
                return
            time.sleep(0.5)
        raise SystemExit("a job did not end")


def try_the_assistant(python: str, home: Path) -> None:
    """It opens, says what it would download, and closes. Nothing is downloaded."""
    program = Program(python, home, "setup")
    try:
        program.wait_for_address()
        state = program.call("GET", "/api/setup")
        assert "assets/" in program.call("GET", "/"), "the page of the assistant is not in the installation"
        sizes = [sum(item["size"] for item in model["consent"]) / 1e9 for model in state["models"]]
        assert state["computer"]["memory_gb"] and state["installed"] is None and min(sizes) > 3
        print(f"assistant: {len(sizes)} models offered, {', '.join(f'{s:.1f}' for s in sizes)} GB, "
              f"advised here: {state['recommended']}")
        program.call("POST", "/api/setup/close")
        assert program.process.wait(timeout=60) == 0, "the assistant did not stop properly"
        print("the assistant opens, downloads nothing, and closes: PASS")
    finally:
        if program.process.poll() is None:
            program.process.kill()
        program.process.wait(timeout=30)
        program.out.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", default=sys.executable)
    parser.add_argument("--home", default=None)
    parser.add_argument("--pack", default="reminder_letter_trial")
    args = parser.parse_args()
    home = Path(args.home) if args.home else Path(tempfile.mkdtemp()) / "home"
    home.parent.mkdir(parents=True, exist_ok=True)
    program = Program(args.python, home)
    try:
        code = program.wait_for_address()
        print("the program answers on this computer")
        program.call("POST", "/api/personal/first-start",
                     {"code": code, "username": "smoke", "password": PASSWORD})
        page = program.call("GET", "/")
        assert "<html" in page.lower() and "assets/" in page, "the interface is not in the installation"
        started = program.call("POST", "/api/personal/demonstration", {"pack": args.pack})
        program.finish(started["job"])
        run = started["run"]
        plan = program.call("POST", f"/api/runs/{run}/plan")
        if plan.get("job"):
            program.finish(plan["job"])
        found = program.call("GET", f"/api/runs/{run}/findings")
        checklist = {item: {"answer": "yes", "comment": ""} for item in found.get("checklist", {})}
        for finding in found["findings"]:
            if finding["status"] == "candidate":
                program.call("POST", f"/api/runs/{run}/findings/{finding['id']}/review", {
                    "decision": "accepted", "checklist": checklist if finding.get("impact") else None})
        program.call("POST", f"/api/runs/{run}/signoff")
        overview = program.call("GET", f"/api/runs/{run}")
        same = overview["same_person"]
        assert same and same["people"] == ["smoke"], "the reports do not say that one person did both"
        texts = program.call("GET", f"/api/runs/{run}/readings?lang=fr")["readings"]
        answered = sum(t["state"] == "answered" for t in texts.values())
        print(f"demonstration: {len(found['findings'])} results, {same['accepted']} accepted, "
              f"{answered} of {len(texts)} questions answered, {len(overview['reviewed_reports'])} reports")
        assert answered and overview["reviewed_reports"]
        program.call("POST", "/api/personal/stop")
        assert program.process.wait(timeout=60) == 0, "the program did not stop properly"
        print("the program stops from the application: PASS")
    finally:
        if program.process.poll() is None:
            program.process.kill()
        program.process.wait(timeout=30)
        program.out.close()
    try_the_assistant(args.python, home)
    return 0


if __name__ == "__main__":
    sys.exit(main())
