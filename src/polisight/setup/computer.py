"""What this computer can run: memory, processor, disk. Nothing of it leaves the computer."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from polisight.setup.catalogue import ModelInfo, catalogue

SPARE_DISK = 2_000_000_000                  # left free on the disk after the installation


@dataclass(frozen=True)
class Computer:
    memory_gb: float | None                 # None: could not be read
    cores: int
    free_disk: int
    card: str                               # name of an NVIDIA card, or empty. This version does not use it


@lru_cache(maxsize=1)
def _memory() -> float | None:
    """Memory of the computer, in GB (10^9 bytes)."""
    try:
        if sys.platform == "win32":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
                            *((name, ctypes.c_ulonglong) for name in (
                                "total", "available", "total_page", "available_page", "total_virtual",
                                "available_virtual", "extended"))]

            status = Status()
            status.length = ctypes.sizeof(Status)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return None
            return float(status.total) / 1e9
        if sys.platform == "darwin":
            done = subprocess.run(["/usr/sbin/sysctl", "-n", "hw.memsize"], capture_output=True, text=True,
                                  timeout=10, check=True)
            return int(done.stdout) / 1e9
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1e9
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return None


@lru_cache(maxsize=1)                       # the page asks every second while something is in progress
def _card() -> str:
    program = shutil.which("nvidia-smi")
    if program is None:
        return ""
    try:
        done = subprocess.run([program, "--query-gpu=name", "--format=csv,noheader"], capture_output=True,
                              text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.strip().split("\n")[0][:80] if done.returncode == 0 else ""


def look(folder: Path) -> Computer:
    place = next(p for p in (folder, *folder.parents) if p.exists())
    return Computer(memory_gb=_memory(), cores=os.cpu_count() or 1, free_disk=shutil.disk_usage(place).free,
                    card=_card())


def recommended(computer: Computer) -> ModelInfo | None:
    """The best model that this memory allows. None: PoliSight is better used without a model."""
    if computer.memory_gb is None:
        return None
    fitting = [m for m in catalogue().models if computer.memory_gb >= m.needs_memory_gb]
    return max(fitting, key=lambda m: m.size, default=None)
