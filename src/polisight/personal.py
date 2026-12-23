"""PoliSight on one computer, for one person (docs/SPEC_PHASE3.md, section 5.1).

The application listens on the loopback address only and answers only to that name, so that a page of another
site cannot reach it through a name that points here. Everything is kept in the user's profile. The first
start asks for the account; a one-time code in the address opened by this program proves that whoever answers
is the person who started it, and not another user of the same computer.
"""

from __future__ import annotations

import json
import os
import secrets
import socket
import sys
import threading
import time
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from polisight.engine import Keeper, assistant_running, model_home
from polisight.llm.egress import request

HOST = "127.0.0.1"
PORT = 8790                         # another free port is taken when this one is in use
RUNNING = "running.json"
MUTEX = "PoliSightPersonal"         # also in installer/windows/polisight.iss


class PersonalError(RuntimeError):
    """PoliSight cannot start on this computer."""


def default_home() -> Path:
    """The folder of the user's profile where the studies are."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "PoliSight"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "PoliSight"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "polisight"


@dataclass
class Instance:
    """What the routes of the personal mode need to know, and what they may do: stop the program."""

    home: Path
    port: int
    code: str = field(default_factory=lambda: secrets.token_urlsafe(24))     # of the first start, once
    stop: Callable[[], None] = lambda: None
    keeper: Keeper | None = None                # of the private engine, once the program serves

    @property
    def address(self) -> str:
        return f"http://{HOST}:{self.port}"

    @property
    def hosts(self) -> tuple[str, ...]:
        return (f"{HOST}:{self.port}", f"localhost:{self.port}")


def _answers(address: str) -> bool:
    """Whether PoliSight answers at this address of this computer, asked through the egress guard."""
    try:
        found = json.loads(request("GET", f"{address}/api/personal", timeout=3).body)
    except Exception:                       # another program, or nothing: this is not PoliSight
        return False
    return isinstance(found, dict) and bool(found.get("personal"))


def already_running(home: Path) -> str | None:
    """The address of the copy that serves this folder, when there is one."""
    try:
        port = int(json.loads((home / RUNNING).read_text(encoding="utf-8"))["port"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    address = f"http://{HOST}:{port}"
    return address if _answers(address) else None


def free_port(wanted: int | None = None, *, any_port: bool = False) -> int:
    """The usual port, or any other when it is taken. A port that was asked for is not replaced."""
    for port in (wanted,) if wanted else (0,) if any_port else (PORT, 0):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            if sys.platform != "win32":       # there, it would take the port of a program that runs
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind((HOST, port))
            except OSError:
                continue
            return int(probe.getsockname()[1])
    raise PersonalError(f"port {wanted} is in use on this computer")


def _open_when_ready(address: str, page: str, *, seconds: float = 60.0) -> bool:
    """Open the browser once the program answers: on a slow computer, sooner would show an error page."""
    deadline = time.monotonic() + seconds
    while not _answers(address):
        if time.monotonic() > deadline:
            return False
        time.sleep(0.3)
    return webbrowser.open(page)


def _hold_mutex() -> object | None:
    """On Windows, a name that the installer looks for: it asks to stop PoliSight before it replaces it."""
    if sys.platform != "win32":
        return None
    import ctypes

    handle: object = ctypes.windll.kernel32.CreateMutexW(None, False, MUTEX)
    return handle


def start(home: Path, *, port: int | None = None, browser: bool = True,
          say: Callable[[str], None] = print) -> int:
    """Serve until the person stops the program, in the application, in the window or by closing it."""
    import uvicorn

    from polisight.api.app import Settings, create_app
    from polisight.jobs.queue import own_server, set_private_model
    from polisight.shipped import packs_dir
    from polisight.store.db import first_start

    running = already_running(home)
    if running:
        say(f"PoliSight is already running: {running}")
        if browser:
            webbrowser.open(running)
        return 0
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    instance = Instance(home=home, port=free_port(port))
    app = create_app(Settings(home=home, packs_dirs=[packs_dir()], data_roots=[Path.home()], personal=True,
                              allowed_hosts=instance.hosts, instance=instance))
    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=instance.port, access_log=False,
                                           log_level="warning"))

    def ask_to_stop() -> None:
        server.should_exit = True

    instance.stop = ask_to_stop
    root = model_home(home)
    instance.keeper = Keeper(root, lambda url, found: set_private_model(app.state.db, url, found),
                             lambda: own_server(app.state.db) or assistant_running(root) is not None)
    held = _hold_mutex()
    opened = instance.address + (f"/#/welcome/{instance.code}" if first_start(app.state.db) else "")
    file = home / RUNNING
    file.write_text(json.dumps({"port": instance.port, "pid": os.getpid()}), encoding="utf-8")
    say(f"PoliSight  {instance.address}\n"
        f"Studies / Études : {home}\n"
        "Keep this window open while you work. To stop: Ctrl+C, or close it.\n"
        "Gardez cette fenêtre ouverte pendant votre travail. Pour arrêter : Ctrl+C, ou fermez-la.\n"
        "Forgotten password / Mot de passe oublié :\n"
        f"  \"{sys.executable}\" -m polisight.cli personal --new-password NAME")
    if "#" in opened:                               # the browser may not open: the address is the only way in
        say(f"First start / Premier démarrage : {opened}")
    if browser:
        threading.Thread(target=_open_when_ready, args=(instance.address, opened), daemon=True).start()
    instance.keeper.start()
    try:
        server.run()
    finally:
        instance.keeper.stop()
        file.unlink(missing_ok=True)
        del held
    return 0
