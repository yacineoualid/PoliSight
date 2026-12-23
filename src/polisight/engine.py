"""The private engine of a personal computer: PoliSight's own copy of the model server
(docs/SPEC_PHASE3.md, section 5.2).

Installed by the assistant (`polisight setup`), started and stopped by PoliSight. It listens on the loopback
address only, on a port of its own, with online models switched off, which its log has to confirm. An engine
that somebody installed for another use is never changed. Nothing here downloads.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from polisight.llm.client import LLMConfig
from polisight.llm.egress import request

HOST = "127.0.0.1"
INSTALLED, BUSY, LOG = "installed.json", "assistant.json", "engine.log"
WINDOW = 8192                       # tokens: what PoliSight counts on
START_SECONDS = 60.0
CLOUD_OFF, CLOUD_ON = "cloud disabled: true", "cloud disabled: false"
USES = ("texts", "documents", "open_answers")
GOOD, CLOSE, NOT = "good", "close", "not"        # good enough; wording only, read closely; not offered
OFFERED = (GOOD, CLOSE)


class EngineError(RuntimeError):
    """The private engine cannot be used."""


def model_home(home: Path) -> Path:
    """The folder of the engine and of the model: beside the studies, which stay light to copy."""
    return home.with_name(home.name + "-model")


@dataclass
class Installed:
    """What the assistant installed, and what its test found."""

    model: str                                  # tag, as the engine knows it
    name: str                                   # for people: "Gemma 4 E4B"
    model_id: str
    program: str                                # path of the engine
    engine_version: str
    origin: str                                 # "downloaded", or "found" on the computer
    window: int = WINDOW
    verdicts: dict[str, str] = field(default_factory=dict)     # by use; empty: not tested
    tested_at: str = ""
    report: list[dict[str, Any]] = field(default_factory=list)

    @property
    def uses(self) -> dict[str, str]:
        """Uses that may be offered. Before the test, none is."""
        return {use: self.verdicts[use] for use in USES if self.verdicts.get(use) in OFFERED}


def read_installed(root: Path) -> Installed | None:
    try:
        data = json.loads((root / INSTALLED).read_text(encoding="utf-8"))
        return Installed(**data)
    except (OSError, ValueError, TypeError):
        return None


def write_installed(root: Path, installed: Installed) -> None:
    root.mkdir(parents=True, exist_ok=True)
    partial = root / (INSTALLED + ".part")
    partial.write_text(json.dumps(vars(installed), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(partial, root / INSTALLED)


def assistant_running(root: Path) -> str | None:
    """The address of the assistant that works on this folder, when there is one."""
    from polisight.personal import _answers

    try:
        port = int(json.loads((root / BUSY).read_text(encoding="utf-8"))["port"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    address = f"http://{HOST}:{port}"
    return address if _answers(address) else None


def _free_port() -> int:
    from polisight.personal import free_port

    return free_port(any_port=True)


def _die_with_parent() -> None:
    """On Linux, the engine is stopped by the system if PoliSight disappears."""
    import ctypes

    ctypes.CDLL(None).prctl(1, signal.SIGTERM)


def _bind_to_job(process: subprocess.Popen[bytes]) -> object | None:
    """On Windows, the engine and its children belong to a job that ends with PoliSight, however it ends."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_longlong), ("b", ctypes.c_longlong), ("flags", wintypes.DWORD),
                    ("c", ctypes.c_size_t), ("d", ctypes.c_size_t), ("e", wintypes.DWORD),
                    ("f", ctypes.c_size_t), ("g", wintypes.DWORD), ("h", wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_ulonglong * 6), ("i", ctypes.c_size_t),
                    ("j", ctypes.c_size_t), ("k", ctypes.c_size_t), ("l", ctypes.c_size_t)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    limits = Extended()
    limits.basic.flags = 0x2000                                     # end every process when the job is closed
    kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
    kernel.AssignProcessToJobObject(job, wintypes.HANDLE(int(process._handle)))
    handle: object = job
    return handle


def says_offline(root: Path) -> bool:
    """Whether the engine that was started last wrote that its online models are off."""
    try:
        said = (root / LOG).read_text(encoding="utf-8", errors="replace").lower()
    except OSError:
        return False
    return CLOUD_OFF in said and CLOUD_ON not in said


class Engine:
    """One private engine, for one folder. `start` returns once it answers, with online models off."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.process: subprocess.Popen[bytes] | None = None
        self.port = 0
        self._job: object | None = None
        self._lock = threading.RLock()

    @property
    def base_url(self) -> str:
        return f"http://{HOST}:{self.port}/v1"

    @property
    def running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def environment(self) -> dict[str, str]:
        """What the engine is told. Nothing of the computer that would let it go out, or change its place."""
        kept = {k: v for k, v in os.environ.items()
                if not k.upper().startswith("OLLAMA") and k.upper() not in {
                    "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"}}
        return {**kept, "OLLAMA_HOST": f"{HOST}:{self.port}", "OLLAMA_MODELS": str(self.root / "models"),
                "OLLAMA_NO_CLOUD": "1", "OLLAMA_CONTEXT_LENGTH": str(WINDOW), "OLLAMA_NUM_PARALLEL": "1",
                "OLLAMA_MAX_LOADED_MODELS": "1", "OLLAMA_KEEP_ALIVE": "10m", "OLLAMA_NOPRUNE": "1"}

    def start(self, program: str) -> None:
        with self._lock:
            if self.running:
                return
            if not Path(program).is_file():
                raise EngineError(f"the engine is not there any more: {program}")
            self.root.mkdir(parents=True, exist_ok=True)
            self.port = _free_port()
            log = self.root / LOG
            options: dict[str, Any] = {}
            if sys.platform == "win32":
                options["creationflags"] = 0x08000000                       # no second window
            elif sys.platform == "linux":
                options["preexec_fn"] = _die_with_parent
            with log.open("wb") as out:
                self.process = subprocess.Popen(
                    [program, "serve"], env=self.environment(), cwd=self.root, stdin=subprocess.DEVNULL,
                    stdout=out, stderr=subprocess.STDOUT, **options)
            self._job = _bind_to_job(self.process)
            try:
                self._wait(log)
            except EngineError:
                self.stop()
                raise

    def _wait(self, log: Path) -> None:
        """Until it answers, and says that online models are off. Without that line, it is not used."""
        deadline = time.monotonic() + START_SECONDS
        while time.monotonic() < deadline:
            if not self.running:
                raise EngineError("the engine stopped as soon as it was started: "
                                  + self.last_words(log))
            said = log.read_text(encoding="utf-8", errors="replace").lower()
            if CLOUD_ON in said:
                raise EngineError("the engine kept its online models: it is not used")
            if CLOUD_OFF in said and self.answers():
                return
            time.sleep(0.2)
        raise EngineError("the engine did not confirm in time that its online models are off")

    @staticmethod
    def last_words(log: Path) -> str:
        lines = log.read_text(encoding="utf-8", errors="replace").strip().split("\n") if log.is_file() else []
        return lines[-1][-300:] if lines else "(nothing in its log)"

    def answers(self) -> bool:
        try:
            return request("GET", f"http://{HOST}:{self.port}/api/version", timeout=3).status == 200
        except Exception:                               # not there yet
            return False

    def config(self, installed: Installed) -> LLMConfig:
        return LLMConfig(base_url=self.base_url, model=installed.model, context_tokens=installed.window)

    def stop(self) -> None:
        with self._lock:
            process, self.process = self.process, None
            if process is not None and process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=15)
            if self._job is not None and sys.platform == "win32":
                import ctypes

                ctypes.windll.kernel32.CloseHandle(self._job)       # its children end with it
            self._job = None


class Keeper:
    """Starts the engine when a model is installed and was tested, and says where it is.

    `tell` receives the address and what is installed, or no address when there is no engine to use. The
    engine stays stopped as long as `leave` says so: the assistant works on it, or another server was
    declared."""

    def __init__(self, root: Path, tell: Callable[[str | None, Installed | None], None],
                 leave: Callable[[], bool]) -> None:
        self.engine, self.root = Engine(root), root
        self.tell, self.leave = tell, leave
        self.problem = ""
        self.in_use = False                 # the engine answers, and the application knows its address
        self._seen: tuple[float, bool] | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="polisight-engine")

    def _state(self) -> tuple[float, bool]:
        file = self.root / INSTALLED
        return (file.stat().st_mtime if file.is_file() else 0.0, self.leave())

    def refresh(self) -> None:
        with self._lock:
            state = self._state()
            if state == self._seen and (self.engine.running or self.engine.process is None):
                return
            self._seen = state
            installed = read_installed(self.root)
            self.engine.stop()
            self.problem, self.in_use = "", False
            if installed is None or state[1] or not installed.uses:
                self.tell(None, installed)
                return
            try:
                self.engine.start(installed.program)
            except (EngineError, OSError) as exc:
                self.problem = str(exc)
                self.tell(None, installed)
                return
            self.tell(self.engine.base_url, installed)
            self.in_use = True

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.refresh()
            except Exception as exc:                # said on the page; tried again at the next turn
                self.problem, self._seen = str(exc), None
            self._stop.wait(2.0)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=START_SECONDS)
        self.engine.stop()
        self.tell(None, None)                       # the next start does not begin with a dead address
