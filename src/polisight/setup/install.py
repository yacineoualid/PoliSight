"""Install the engine and a model: from the internet, or from a folder prepared on another computer.

What is installed goes in one folder, beside the studies, and can be deleted whole. Every file is checked
against the recorded fingerprint, wherever it comes from.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from polisight.engine import INSTALLED, Installed, read_installed, write_installed
from polisight.setup import fetch
from polisight.setup.catalogue import ModelInfo, catalogue
from polisight.setup.computer import SPARE_DISK
from polisight.setup.sites import Sites

PREPARED = "polisight-model.json"
README = """PoliSight: engine and language model for a computer without internet access

Copy this whole folder to a USB key. On the other computer, start "PoliSight: language model" from the menu,
choose "I have it on a USB key", and give the place of this folder. Every file is checked before it is used.

PoliSight : moteur et modèle de langue pour un ordinateur sans accès à internet

Copiez ce dossier entier sur une clé USB. Sur l'autre ordinateur, démarrez « PoliSight : modèle de langue »
depuis le menu, choisissez « Je l'ai sur une clé USB » et donnez l'emplacement de ce dossier. Chaque fichier
est vérifié avant d'être utilisé.
"""
Progress = Callable[[str, int, int], None]                      # what, bytes done, bytes in all


class InstallError(RuntimeError):
    """The installation cannot go on: too little disk, a folder that is something else, no engine."""

    def __init__(self, message: str, kind: str) -> None:
        super().__init__(message)
        self.kind = kind


@dataclass(frozen=True)
class Item:
    """One line of the consent: what will be brought, from where, how much, under which licence."""

    name: str
    site: str
    size: int
    licence: str
    licence_url: str


def found_engine() -> str | None:
    """An engine that the person installed on this computer. It is used from its place, never changed."""
    return shutil.which("ollama")


def _version_of(program: str) -> str:
    try:
        done = subprocess.run([program, "--version"], capture_output=True, text=True, timeout=30,
                              env={**os.environ, "OLLAMA_HOST": "127.0.0.1:9"})
    except (OSError, subprocess.SubprocessError):
        return ""
    words = [w for w in (done.stdout + done.stderr).split() if w[:1].isdigit() and "." in w]
    return words[-1] if words else ""


class Setup:
    """The work of the assistant on one folder. One thing at a time; everything can be repeated."""

    def __init__(self, root: Path, *, sites: Sites | None = None, windows: bool | None = None,
                 engine: str | None = None) -> None:
        self.root = root
        self.sites = sites or Sites()
        self.windows = sys.platform == "win32" if windows is None else windows
        self.given_engine = engine
        self.stop = threading.Event()

    # ---- what would be done ----------------------------------------------------------

    @property
    def engine_folder(self) -> Path:
        return self.root / "engine" / catalogue().engine.version

    def engine_program(self) -> str | None:
        """The engine that would be used, without bringing anything."""
        if self.given_engine:
            return self.given_engine
        if self.windows:
            program = self.engine_folder / catalogue().engine.windows.program
            return str(program) if program.is_file() else None
        return found_engine()

    def consent(self, model: ModelInfo) -> list[Item]:
        items = []
        engine = catalogue().engine
        if self.windows and not self.given_engine:
            items.append(Item(f"{engine.name} {engine.version}", "github.com/ollama",
                              sum(p.size for p in engine.windows.parts), engine.licence,
                              "https://github.com/ollama/ollama/blob/main/LICENSE"))
        items.append(Item(model.name, "registry.ollama.ai", model.size, model.licence, model.licence_url))
        return items

    @staticmethod
    def _there(model: ModelInfo, blobs: Path) -> int:
        """Bytes of a model that an earlier attempt has already brought."""
        files = [blobs / (blob.filename + end) for blob in model.parts for end in ("", ".part")]
        return sum(file.stat().st_size for file in files if file.is_file())

    def _room(self, needed: int, folder: Path) -> None:
        place = next(p for p in (folder, *folder.parents) if p.exists())
        free = shutil.disk_usage(place).free
        if free < needed + SPARE_DISK:
            raise InstallError(f"{(needed + SPARE_DISK) / 1e9:.0f} GB of free disk are needed in {place}, "
                               f"and {free / 1e9:.0f} GB are free", "disk")

    # ---- bringing --------------------------------------------------------------------

    def _counter(self, name: str, total: int, progress: Progress) -> Callable[[int], None]:
        done = 0

        def told(more: int) -> None:
            nonlocal done
            done += more
            progress(name, min(done, total), total)

        progress(name, 0, total)
        return told

    def download(self, model: ModelInfo, progress: Progress) -> Installed:
        """Bring the engine and the model from their sites. Called only after the person said yes."""
        self.stop.clear()
        archive = catalogue().engine.windows
        with_engine = self.windows and not self.given_engine
        self._room(model.size - self._there(model, self._blobs)
                   + (sum(p.size for p in archive.parts) if with_engine else 0), self.root)
        if with_engine:
            told = self._counter(catalogue().engine.name, sum(p.size for p in archive.parts), progress)
            fetch.unpack(self.sites, archive, self.engine_folder, told, self.stop)
        self._engine_or_error()
        told = self._counter(model.name, model.size, progress)
        for blob in model.parts:
            fetch.download(self.sites, model.url(blob), self._blobs / blob.filename, blob.size, blob.sha256,
                           told, self.stop)
        return self._finish(model)

    def install_from(self, folder: Path, progress: Progress, model: ModelInfo | None = None) -> Installed:
        """The same, from a folder prepared elsewhere. No connection is opened."""
        self.stop.clear()
        chosen = model or self.in_folder(folder)
        archive = catalogue().engine.windows
        self._room(chosen.size - self._there(chosen, self._blobs), self.root)
        if self.windows and not self.given_engine:
            told = self._counter(catalogue().engine.name, sum(p.size for p in archive.parts), progress)
            for part in archive.parts:
                fetch.copy(folder / "engine" / part.path, self.engine_folder / part.path, part.size,
                           part.sha256, told, self.stop)
        self._engine_or_error()
        told = self._counter(chosen.name, chosen.size, progress)
        for blob in chosen.parts:
            fetch.copy(folder / "blobs" / blob.filename, self._blobs / blob.filename, blob.size, blob.sha256,
                       told, self.stop)
        return self._finish(chosen)

    def in_folder(self, folder: Path) -> ModelInfo:
        """The model that a prepared folder holds. Its list is only a hint: the files are what is checked."""
        try:
            name = str(json.loads((folder / PREPARED).read_text(encoding="utf-8"))["model"])
            return catalogue().model(name)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise InstallError(f"{folder} is not a folder prepared by this version of PoliSight",
                               "folder") from exc

    def prepare(self, folder: Path, model: ModelInfo, progress: Progress) -> None:
        """Write a folder for a Windows computer without internet access: engine, model, licences."""
        self.stop.clear()
        archive = catalogue().engine.windows
        self._room(model.size - self._there(model, folder / "blobs")
                   + sum(p.size for p in archive.parts), folder)
        folder.mkdir(parents=True, exist_ok=True)
        told = self._counter(catalogue().engine.name, sum(p.size for p in archive.parts), progress)
        fetch.unpack(self.sites, archive, folder / "engine", told, self.stop)
        told = self._counter(model.name, model.size, progress)
        for blob in model.parts:
            here, target = self._blobs / blob.filename, folder / "blobs" / blob.filename
            if here.is_file():                          # this computer has it already
                fetch.copy(here, target, blob.size, blob.sha256, told, self.stop)
            else:
                fetch.download(self.sites, model.url(blob), target, blob.size, blob.sha256, told, self.stop)
        (folder / "README.txt").write_text(README, encoding="utf-8")
        listed: dict[str, Any] = {
            "schema_version": 1, "engine": catalogue().engine.version, "model": model.id,
            "licences": {catalogue().engine.name: catalogue().engine.licence, model.name: model.licence}}
        (folder / PREPARED).write_text(json.dumps(listed, indent=1) + "\n", encoding="utf-8")

    # ---- end of an installation, and removal -------------------------------------------

    @property
    def _blobs(self) -> Path:
        return self.root / "models" / "blobs"

    def _engine_or_error(self) -> str:
        program = self.engine_program()
        if program is None or not Path(program).is_file():
            raise InstallError("the engine is missing. On this system, install Ollama first (ollama.com), "
                               "then start the assistant again: it will use it without changing it", "engine")
        return program

    def _finish(self, model: ModelInfo) -> Installed:
        """The engine finds the model by its list of parts. Another model that was there is removed."""
        program = self._engine_or_error()
        manifests = self.root / "models" / "manifests"
        shutil.rmtree(manifests, ignore_errors=True)
        place = manifests / "registry.ollama.ai" / "library" / model.library / model.tag
        place.parent.mkdir(parents=True)
        place.write_text(model.manifest(), encoding="utf-8")
        wanted = {blob.filename for blob in model.parts}
        for other in self._blobs.iterdir():
            if other.name.removesuffix(".part") not in wanted:
                other.unlink()
        downloaded = self.windows and not self.given_engine
        for other in (self.root / "engine").iterdir() if downloaded else ():
            if other != self.engine_folder:                         # of an earlier version of PoliSight
                fetch.delete(other)
        version = catalogue().engine.version if downloaded else _version_of(program)
        installed = Installed(model=model.full_tag, name=model.name, model_id=model.id, program=program,
                              engine_version=version, origin="downloaded" if downloaded else "found")
        before = read_installed(self.root)
        if before is not None and (before.model_id, before.engine_version) == (
                installed.model_id, installed.engine_version):
            installed.verdicts, installed.tested_at, installed.report = (
                before.verdicts, before.tested_at, before.report)
        write_installed(self.root, installed)
        return installed

    def size(self) -> int:
        return fetch.size_of(self.root)

    def remove(self) -> None:
        """Delete everything that the assistant installed. An engine found on the computer is left alone."""
        (self.root / INSTALLED).unlink(missing_ok=True)
        for name in ("models", "engine"):
            fetch.delete(self.root / name)
