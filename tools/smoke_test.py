#!/usr/bin/env python3
"""Smoke test of a running PoliSight instance that serves the demonstration.

    POLISIGHT_PASSWORD=... python tools/smoke_test.py --base-url http://127.0.0.1:8000

It signs in as the demonstration analyst, reads the first finished run and, with
`--new-run`, starts another one and waits for it. It prints counts and PASS or FAIL,
nothing else. Standard library only, so it runs on the server itself.
"""

from __future__ import annotations

import argparse
import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Any


class Client:
    def __init__(self, base: str) -> None:
        self.base = base.rstrip("/")
        # No proxy: the instance is on this machine or on the organisation's network.
        self.opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, method: str, path: str, body: Any = None) -> tuple[int, dict[str, str], bytes]:
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.base + path, data=data, method=method)  # noqa: S310
        request.add_header("X-Requested-With", "polisight")
        if data is not None:
            request.add_header("Content-Type", "application/json")
        try:
            with self.opener.open(request, timeout=30) as response:
                return response.status, dict(response.headers), response.read()
        except urllib.error.HTTPError as error:
            return error.code, dict(error.headers), error.read()

    def json(self, method: str, path: str, body: Any = None) -> Any:
        status, _, raw = self.call(method, path, body)
        if status != 200:
            raise SystemExit(f"FAIL: {method} {path} answered {status}")
        return json.loads(raw)


def check(condition: bool, message: str) -> None:
    print(f"{'ok  ' if condition else 'FAIL'}  {message}")
    if not condition:
        raise SystemExit(1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--username", default="analyst")
    parser.add_argument("--new-run", action="store_true", help="also start a run and wait for it")
    parser.add_argument("--no-login", action="store_true",
                        help="stop after the checks that need no account (a fresh installation)")
    parser.add_argument("--wait", type=int, default=120, help="seconds to wait for the server to answer")
    args = parser.parse_args()
    password = os.environ.get("POLISIGHT_PASSWORD", "")
    if not password and not args.no_login:
        print("set POLISIGHT_PASSWORD to the password of the demonstration accounts", file=sys.stderr)
        return 2
    client = Client(args.base_url)

    deadline = time.monotonic() + args.wait
    while True:
        try:
            status, _, raw = client.call("GET", "/api/health")
            if status == 200:
                break
        except OSError:
            pass
        if time.monotonic() > deadline:
            print("FAIL  the server did not answer in time")
            return 1
        time.sleep(2)
    check(json.loads(raw)["status"] == "ok", "the server answers and reaches its database")

    status, headers, page = client.call("GET", "/")
    check(status == 200 and b'id="root"' in page, "the interface is served")
    policy = {k.lower(): v for k, v in headers.items()}.get("content-security-policy", "")
    check("default-src 'self'" in policy, "the content security policy allows this origin only")
    check(client.call("GET", "/api/studies")[0] == 401, "study content needs a signed-in user")
    if args.no_login:
        print("PASS")
        return 0

    status, _, _ = client.call("POST", "/api/auth/login", {"username": args.username, "password": password})
    check(status == 200, "the demonstration analyst signs in")
    studies = client.json("GET", "/api/studies")
    runs = [run for study in studies for run in study["runs"] if run["status"] == "done"]
    check(bool(runs), f"the demonstration study has a finished run ({len(studies)} studies)")
    overview = client.json("GET", f"/api/runs/{runs[0]['id']}")
    check(overview["summary"]["units"] > 0 and overview["min_cell"] >= 5,
          f"overview: {overview['summary']['units']} units, minimum cell {overview['min_cell']}")
    check(len(overview["tables"]) >= 10, f"{len(overview['tables'])} protected tables")
    table = client.json("GET", f"/api/runs/{runs[0]['id']}/tables/{overview['tables'][0]}")
    check(bool(table["rows"]), "a table is returned")
    findings = client.json("GET", f"/api/runs/{runs[0]['id']}/findings")["findings"]
    check(len(findings) >= 10, f"{len(findings)} findings")
    status, headers, body = client.call("GET", f"/api/runs/{runs[0]['id']}/reports/{overview['reports'][0]}")
    check(status == 200 and len(body) > 1000, f"a report downloads ({len(overview['reports'])} files)")

    if args.new_run:
        started = client.json("POST", f"/api/studies/{studies[0]['id']}/runs", {"seed": 7})
        deadline = time.monotonic() + 600
        while True:
            job = client.json("GET", f"/api/jobs/{started['job']}")
            if job["status"] in {"done", "failed"} or time.monotonic() > deadline:
                break
            time.sleep(3)
        check(job["status"] == "done", "a new run goes through the job queue and finishes")
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
