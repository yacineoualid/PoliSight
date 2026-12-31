"""Try an update as a person lives it: a study made with the version that they have, opened with the new one.

    python tools/smoke_upgrade.py --old <python of the old version> --new <python of the new one>

Both are installations of their own, away from the repository. The old one makes a study, reviews it and signs
it off, and leaves another one waiting. The new one opens the same folder: nothing may be lost nor changed,
and both studies can go on. The old one must then refuse the folder in words if the database changed,
and open it as it was if not. Prints counts only.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from smoke_personal import PASSWORD, Program

PERSON = {"username": "smoke", "password": PASSWORD}
PAGES = ("", "/findings", "/plan", "/advice", "/questions", "/readings?lang=fr", "/quality", "/drafts",
         "/library")


def start(python: str, home: Path, first: bool = False) -> Program:
    """The program on this folder, with somebody signed in."""
    program = Program(python, home)
    if first:
        code = program.wait_for_address()
        program.call("POST", "/api/personal/first-start", {"code": code, **PERSON})
        return program
    for _ in range(240):
        if program.process.poll() is not None:
            break
        found = re.search(r"http://127\.0\.0\.1:\d+", program.said())
        if found:
            program.address = found[0]
            try:
                program.call("POST", "/api/auth/login", PERSON)
                return program
            except urllib.error.HTTPError:
                raise
            except (urllib.error.URLError, OSError):
                pass
        time.sleep(0.5)
    return program


def stop(program: Program) -> None:
    program.call("POST", "/api/personal/stop")
    assert program.process.wait(timeout=60) == 0, "the program did not stop properly"
    program.out.close()


def review(program: Program, run: int) -> None:
    found = program.call("GET", f"/api/runs/{run}/findings")
    checklist = {item: {"answer": "yes", "comment": ""} for item in found.get("checklist", {})}
    for finding in found["findings"]:
        if finding["status"] == "candidate":
            program.call("POST", f"/api/runs/{run}/findings/{finding['id']}/review", {
                "decision": "accepted", "checklist": checklist if finding.get("impact") else None})
    program.call("POST", f"/api/runs/{run}/signoff")


def study(program: Program, pack: str) -> int:
    started = program.call("POST", "/api/personal/demonstration", {"pack": pack})
    program.finish(started["job"])
    plan = program.call("POST", f"/api/runs/{started['run']}/plan")
    if plan.get("job"):
        program.finish(plan["job"])
    return int(started["run"])


def seen(program: Program, run: int) -> dict[str, Any]:
    """What a person would notice if it changed."""
    overview = program.call("GET", f"/api/runs/{run}")
    findings = program.call("GET", f"/api/runs/{run}/findings")["findings"]
    return {"results": {f["id"]: (f["status"], f["statement"]["text"]["en"]) for f in findings},
            "signed": overview["signoff"], "same": overview["same_person"], "tables": overview["tables"],
            "reports": overview["reviewed_reports"],
            "texts": {q: t["state"] for q, t in program.call(
                "GET", f"/api/runs/{run}/readings?lang=en")["readings"].items()}}


def schema(python: str) -> int:
    asked = "from polisight.store.db import SCHEMA_VERSION; print(SCHEMA_VERSION)"
    said = subprocess.run([python, "-c", asked], capture_output=True, text=True, check=True,
                          cwd=tempfile.gettempdir())
    return int(said.stdout)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old", required=True)
    parser.add_argument("--new", required=True)
    parser.add_argument("--home", default=None)
    args = parser.parse_args()
    home = Path(args.home) if args.home else Path(tempfile.mkdtemp()) / "home"
    home.parent.mkdir(parents=True, exist_ok=True)
    program = start(args.old, home, first=True)
    try:
        before = program.call("GET", "/api/health")["version"]
        done, waiting = study(program, "reminder_letter_trial"), study(program, "school_meals_rollout")
        review(program, done)
        kept = {run: seen(program, run) for run in (done, waiting)}
        draft = program.call("POST", "/api/drafts", {"title": "A study being declared"})["id"]
        stop(program)

        program = start(args.new, home)
        after = program.call("GET", "/api/health")["version"]
        for run in (done, waiting):
            now = seen(program, run)
            changed = [name for name in now if now[name] != kept[run][name]]
            assert not changed, f"run {run}: {changed} changed with the update"
            for page in PAGES:
                program.call("GET", f"/api/runs/{run}{page}")
        assert draft in [d["id"] for d in program.call("GET", "/api/drafts")], "a draft was lost"
        for name in kept[done]["reports"]:
            program.opener.open(f"{program.address}/api/runs/{done}/reviewed-reports/{name}",
                                timeout=60).read()
        review(program, waiting)                                    # what was started goes on
        number = program.call("GET", f"/api/runs/{done}")["study"]["id"]
        again = program.call("POST", f"/api/studies/{number}/runs", {})
        program.finish(again["job"])
        results = sum(len(k["results"]) for k in kept.values())
        print(f"{before} to {after}: 2 studies, {results} results, their decisions, reports and texts are "
              "unchanged; the review of one and a new run of the other go on: PASS")
        stop(program)

        program = start(args.old, home)
        if schema(args.old) == schema(args.new):
            assert seen(program, done)["results"] == kept[done]["results"], "going back changed a study"
            stop(program)
            print(f"the database is the same: {before} still opens this folder, unchanged: PASS")
        else:
            said = program.said()
            assert program.process.poll() not in (None, 0), f"{before} opened what {after} had updated"
            assert "schema" in said, "the old version does not say why it refuses"
            program.out.close()
            print(f"{before} then refuses this folder, and says why: PASS")
        program = start(args.new, home)
        assert seen(program, done)["results"] == kept[done]["results"]
        stop(program)
    finally:
        if program.process.poll() is None:
            program.process.kill()
        program.process.wait(timeout=30)
        program.out.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
