"""The program of the assistant: a page in the browser, on this computer only.

It serves the same interface as PoliSight, on its own port, to the browser that holds the code of its address.
It is stopped from its page, or by closing its window.
"""

from __future__ import annotations

import json
import os
import secrets
import threading
import time
import webbrowser
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from polisight.engine import (
    BUSY,
    Engine,
    EngineError,
    assistant_running,
    model_home,
    read_installed,
    write_installed,
)
from polisight.llm.client import Client, LLMError
from polisight.llm.quality import test_model
from polisight.personal import HOST, _hold_mutex, free_port
from polisight.setup.catalogue import catalogue
from polisight.setup.computer import look, recommended
from polisight.setup.fetch import BLOCK, FetchError, StopAsked
from polisight.setup.install import InstallError, Setup

STATIC = Path(__file__).resolve().parents[1] / "api" / "static"
CODE = "x-setup-code"


class ModelBody(BaseModel):
    model: str
    consent: bool = False


class FolderBody(BaseModel):
    folder: str = Field(min_length=1, max_length=1000)
    model: str = ""


class Work:
    """The one thing that the assistant is doing, for the page to show."""

    def __init__(self, setup: Setup) -> None:
        self.setup = setup
        self.engine = Engine(setup.root)
        self.state: dict[str, Any] = {"doing": "", "item": "", "done": 0, "total": 0, "speed": 0.0,
                                      "error": "", "problem": "", "stopped": False}
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()

    @property
    def busy(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def begin(self, what: str, work: Callable[[], None]) -> None:
        with self._lock:
            if self.busy:
                raise HTTPException(409, "something is in progress")
            self.state.update(doing=what, item="", done=0, total=0, speed=0.0, error="", problem="",
                              stopped=False)
            self.setup.stop.clear()
            self._thread = threading.Thread(target=self._run, args=(work,), daemon=True)
            self._thread.start()

    def _run(self, work: Callable[[], None]) -> None:
        try:
            work()
        except StopAsked:
            self.state["stopped"] = True
        except (InstallError, FetchError, EngineError, LLMError, OSError) as exc:
            self.state["error"] = str(exc)
            self.state["problem"] = getattr(exc, "kind", "start" if isinstance(exc, EngineError)
                                            else "answer" if isinstance(exc, LLMError) else "disk")
        except Exception as exc:                            # shown to the person, not lost in a thread
            self.state["error"] = f"{type(exc).__name__}: {exc}"[:500]
        finally:
            self.state["doing"] = ""

    def progress(self) -> Callable[[str, int, int], None]:
        """Speed is that of the last seconds. What an earlier attempt had brought comes at once: it is not
        speed, and would promise an end that does not come."""
        current, since, brought, before = "", 0.0, 0, 0

        def told(item: str, done: int, total: int) -> None:
            nonlocal current, since, brought, before
            now, speed = time.monotonic(), float(self.state["speed"])
            if item != current:
                current, since, brought, before, speed = item, now, 0, done, 0.0
            if 0 < done - before <= 4 * BLOCK:
                brought += done - before
            before = done
            if now - since >= 1:
                rate = brought / (now - since)
                speed, since, brought = 0.7 * speed + 0.3 * rate if speed else rate, now, 0
            self.state.update(item=item, done=done, total=total, speed=speed)

        return told

    def test(self) -> None:
        """Start the engine, run the quality test, keep its verdicts, stop the engine."""
        installed = read_installed(self.setup.root)
        if installed is None:
            raise InstallError("no model is installed", "none")

        def told(done: int, total: int) -> None:
            if self.setup.stop.is_set():
                raise StopAsked
            self.state.update(item="test", done=done, total=total)

        self.engine.start(installed.program)
        try:
            found = test_model(Client(self.engine.config(installed)), told)
        finally:
            self.engine.stop()
        installed.verdicts = found.uses
        installed.tested_at = datetime.now(UTC).isoformat(timespec="seconds")
        installed.report = [{"name": r.name, "value": r.value, "verdict": r.verdict} for r in found.rows] + [
            {"name": f"seconds by request, {use}", "value": f"{seconds:.0f}", "verdict": ""}
            for use, seconds in found.seconds.items()]
        write_installed(self.setup.root, installed)
        (self.setup.root / "test.txt").write_text("\n\n".join(found.notes) + "\n", encoding="utf-8")


def create_setup_app(setup: Setup, code: str, hosts: tuple[str, ...], close: Callable[[], None]) -> FastAPI:
    app = FastAPI(title="PoliSight setup", docs_url=None, redoc_url=None, openapi_url=None)
    work = Work(setup)
    app.state.work = work

    @app.middleware("http")
    async def harden(request: Request, call_next: Callable[[Request], Any]) -> Response:
        if request.headers.get("host", "") not in hosts:
            return JSONResponse({"detail": "unknown host"}, status_code=421)
        if request.url.path.startswith("/api/") and request.url.path != "/api/personal" \
                and not secrets.compare_digest(request.headers.get(CODE, "").encode(), code.encode()):
            return JSONResponse({"detail": "open the address shown in the window of the assistant"},
                                status_code=403)
        response: Response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/api/personal")
    def about() -> dict[str, Any]:
        return {"personal": True, "setup": True}

    @app.get("/api/setup")
    def state() -> dict[str, Any]:
        computer = look(setup.root)
        best = recommended(computer)
        installed = read_installed(setup.root)
        return {
            "computer": asdict(computer), "recommended": best.id if best else None,
            "engine": {"windows": setup.windows, "program": setup.engine_program(),
                       "version": catalogue().engine.version},
            "models": [{"id": m.id, "name": m.name, "size": m.size, "computer_gb": m.computer_gb,
                        "uses_memory_gb": m.uses_memory_gb,
                        "consent": [asdict(item) for item in setup.consent(m)]} for m in catalogue().models],
            "installed": vars(installed) if installed else None, "folder": str(setup.root),
            "used": setup.size(), "work": {**work.state, "busy": work.busy}}

    def model_of(name: str) -> Any:
        try:
            return catalogue().model(name)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/setup/download")
    def download(body: ModelBody) -> dict[str, bool]:
        """Nothing is brought before the person said yes, with the list of what will be."""
        if not body.consent:
            raise HTTPException(400, "the person has not agreed to the download")
        model = model_of(body.model)
        work.begin("download", lambda: void(setup.download(model, work.progress())))
        return {"ok": True}

    def folder_of(body: FolderBody) -> Path:
        """As a person writes it, or copies it from their system, with its quotation marks."""
        return Path(body.folder.strip().strip('"')).expanduser()

    @app.post("/api/setup/from")
    def from_folder(body: FolderBody) -> dict[str, bool]:
        folder = folder_of(body)
        if not folder.is_dir():
            raise HTTPException(400, "this folder does not exist")
        work.begin("copy", lambda: void(setup.install_from(folder, work.progress())))
        return {"ok": True}

    @app.post("/api/setup/prepare")
    def prepare(body: FolderBody) -> dict[str, bool]:
        folder, model = folder_of(body), model_of(body.model)
        if not folder.is_absolute():
            raise HTTPException(400, "give the whole path of the folder")
        work.begin("prepare", lambda: setup.prepare(folder, model, work.progress()))
        return {"ok": True}

    @app.post("/api/setup/test")
    def test() -> dict[str, bool]:
        work.begin("test", work.test)
        return {"ok": True}

    @app.post("/api/setup/stop")
    def stop() -> dict[str, bool]:
        setup.stop.set()
        return {"ok": True}

    @app.post("/api/setup/remove")
    def remove() -> dict[str, bool]:
        work.begin("remove", setup.remove)
        return {"ok": True}

    @app.post("/api/setup/close")
    def finish() -> dict[str, bool]:
        setup.stop.set()
        work.engine.stop()
        close()
        return {"ok": True}

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str) -> FileResponse:
        file = (STATIC / path).resolve()
        if path and file.is_file() and STATIC.resolve() in file.parents:
            return FileResponse(file)
        if path.startswith(("api/", "assets/")) or not (STATIC / "index.html").is_file():
            raise HTTPException(404, "not found")
        return FileResponse(STATIC / "index.html")

    return app


def void(_: object) -> None:
    """The work of a thread returns nothing."""


def start(home: Path, *, port: int | None = None, browser: bool = True, engine: str | None = None,
          say: Callable[[str], None] = print) -> int:
    """Serve the assistant until the person closes it."""
    import uvicorn

    root = model_home(home)
    running = assistant_running(root)
    if running:
        say(f"the assistant is already open: {running}. Use its page.")
        return 0
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    chosen, code = free_port(port, any_port=port is None), secrets.token_urlsafe(24)
    hosts = (f"{HOST}:{chosen}", f"localhost:{chosen}")

    def close() -> None:
        server.should_exit = True

    app = create_setup_app(Setup(root, engine=engine), code, hosts, close)
    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=chosen, access_log=False,
                                           log_level="warning"))
    page = f"http://{HOST}:{chosen}/#/setup/{code}"
    busy = root / BUSY
    busy.write_text(json.dumps({"port": chosen, "pid": os.getpid()}), encoding="utf-8")
    held = _hold_mutex()                            # the installer asks to close the assistant too
    say(f"PoliSight: language model / modèle de langue\n  {page}\n"
        "Keep this window open until you have finished. / Gardez cette fenêtre ouverte jusqu'à la fin.")
    if browser:
        threading.Timer(1.0, webbrowser.open, (page,)).start()
    try:
        server.run()
    finally:
        app.state.work.engine.stop()
        busy.unlink(missing_ok=True)
        del held
    return 0
