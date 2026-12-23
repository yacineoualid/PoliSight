"""Bring a file and check it. A download that is interrupted goes on from where it stopped.

A file is given its name only once its fingerprint is the recorded one: a wrong or incomplete file is never
found under a right name.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import os
import shutil
import threading
import time
import urllib.error
import zipfile
from collections.abc import Callable
from pathlib import Path

from polisight.setup.catalogue import Archive, Part
from polisight.setup.sites import NotListed, SiteError, Sites

BLOCK = 1 << 20
TRIES = 6
Told = Callable[[int], None]                # bytes that have just been written


class FetchError(RuntimeError):
    """The file could not be brought ("connection"), or is not the one expected ("file")."""

    def __init__(self, message: str, kind: str = "connection") -> None:
        super().__init__(message)
        self.kind = kind


class StopAsked(Exception):
    """The person stopped the download. What was brought is kept, for the next time."""


def fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while block := source.read(BLOCK):
            digest.update(block)
    return digest.hexdigest()


def is_there(path: Path, size: int, sha256: str) -> bool:
    return path.is_file() and path.stat().st_size == size and fingerprint(path) == sha256


def _wait(attempt: int, stop: threading.Event) -> None:
    if stop.wait(min(2 ** attempt, 30)):
        raise StopAsked


def download(sites: Sites, url: str, target: Path, size: int, sha256: str, told: Told,
             stop: threading.Event) -> None:
    """Bring one file whole. `told` also receives what an earlier attempt had already brought."""
    if is_there(target, size, sha256):
        told(size)
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    if partial.exists() and partial.stat().st_size > size:
        partial.unlink()
    have = partial.stat().st_size if partial.exists() else 0
    told(have)
    attempt = 0
    while have < size:
        if stop.is_set():
            raise StopAsked
        before = have
        try:
            answer = sites.open(url, start=have)
            try:
                if have and answer.status != 206:          # the site does not go on: start again
                    told(-have)
                    have = 0
                if answer.total not in (None, size):
                    raise FetchError(f"{target.name}: {answer.total} bytes instead of {size}", "file")
                with partial.open("ab" if have else "wb") as out:
                    while have < size and (block := answer.read(BLOCK)):
                        out.write(block)
                        have += len(block)
                        told(len(block))
                        attempt = 0
                        if stop.is_set():
                            raise StopAsked
            finally:
                answer.close()
            if have == before:
                raise SiteError("the site sent nothing")
        except (OSError, urllib.error.URLError, SiteError) as exc:
            attempt += 1
            if attempt >= TRIES or isinstance(exc, NotListed):
                raise FetchError(f"{target.name}: {exc}") from exc
            _wait(attempt, stop)
    if fingerprint(partial) != sha256:
        partial.unlink()
        told(-have)
        raise FetchError(f"{target.name}: the fingerprint is not the recorded one; the file was deleted",
                         "file")
    os.replace(partial, target)


class _Distant(io.RawIOBase):
    """A distant file read by parts, so that an archive gives a few files without being brought whole."""

    def __init__(self, sites: Sites, url: str, size: int, stop: threading.Event) -> None:
        self.sites, self.url, self.size, self.stop, self.at = sites, url, size, stop, 0

    def seekable(self) -> bool:
        return True

    def readable(self) -> bool:
        return True

    def seek(self, offset: int, whence: int = 0) -> int:
        self.at = {0: offset, 1: self.at + offset, 2: self.size + offset}[whence]
        return self.at

    def tell(self) -> int:
        return self.at

    def readinto(self, buffer: bytearray) -> int:                                 # type: ignore[override]
        if self.at >= self.size:
            return 0
        end = min(self.at + len(buffer), self.size) - 1
        for attempt in range(1, TRIES + 1):
            if self.stop.is_set():
                raise StopAsked
            try:
                answer = self.sites.open(self.url, self.at, end)
                try:
                    if answer.status != 206:
                        raise FetchError("the site does not give parts of a file")
                    if answer.total != self.size:
                        raise FetchError(f"the archive has {answer.total} bytes instead of {self.size}",
                                         "file")
                    data = b""
                    while block := answer.read(end + 1 - self.at - len(data)):
                        data += block
                finally:
                    answer.close()
                buffer[:len(data)] = data
                self.at += len(data)
                return len(data)
            except (OSError, urllib.error.URLError, SiteError) as exc:
                if attempt == TRIES or isinstance(exc, NotListed):
                    raise FetchError(f"the archive of the engine: {exc}") from exc
                _wait(attempt, self.stop)
        return 0


def _keep(data: bytes, part: Part, folder: Path) -> None:
    if len(data) != part.size or hashlib.sha256(data).hexdigest() != part.sha256:
        raise FetchError(f"{part.path}: the fingerprint is not the recorded one", "file")
    target = folder / part.path
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    partial.write_bytes(data)
    os.replace(partial, target)


def unpack(sites: Sites, archive: Archive, folder: Path, told: Told, stop: threading.Event) -> None:
    """Bring the recorded parts of an archive, and nothing else of it. Each part is checked alone."""
    missing = []
    for part in archive.parts:
        if is_there(folder / part.path, part.size, part.sha256):
            told(part.size)
        else:
            missing.append(part)
    if not missing:
        return
    distant = _Distant(sites, archive.url, archive.size, stop)
    try:
        with zipfile.ZipFile(io.BufferedReader(distant, 8 * BLOCK)) as content:                  # type: ignore[type-var]
            for part in missing:
                _keep(content.read(part.path), part, folder)
                told(part.size)
    except (zipfile.BadZipFile, KeyError) as exc:
        raise FetchError(f"the archive of the engine is not the one expected: {exc}", "file") from exc


def copy(source: Path, target: Path, size: int, sha256: str, told: Told, stop: threading.Event) -> None:
    """Copy one file from a folder prepared elsewhere, and check it."""
    if is_there(target, size, sha256):
        told(size)
        return
    if not source.is_file() or source.stat().st_size != size:
        raise FetchError(f"{source.name} is missing from the folder, or incomplete", "file")
    target.parent.mkdir(parents=True, exist_ok=True)
    partial, digest = target.with_name(target.name + ".part"), hashlib.sha256()
    with source.open("rb") as given, partial.open("wb") as out:
        while block := given.read(BLOCK):
            if stop.is_set():
                raise StopAsked
            digest.update(block)
            out.write(block)
            told(len(block))
    if digest.hexdigest() != sha256:
        partial.unlink()
        raise FetchError(f"{source.name}: the fingerprint is not the recorded one", "file")
    os.replace(partial, target)


def size_of(folder: Path) -> int:
    """Bytes of the files of a folder. Files may go while they are counted, when the model is deleted."""
    total = 0
    for place, _, names in os.walk(folder):                 # a folder that has gone is passed over
        for name in names:
            with contextlib.suppress(OSError):
                total += os.stat(os.path.join(place, name)).st_size
    return total


def delete(folder: Path) -> None:
    """Delete a folder of the assistant. On Windows, a program that has just stopped may hold it a moment."""
    for _ in range(20):
        shutil.rmtree(folder, ignore_errors=True)
        if not folder.exists():
            return
        time.sleep(0.25)
    raise FetchError(f"{folder} could not be deleted: a program still uses it", "delete")
