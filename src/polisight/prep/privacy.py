"""Pseudonymisation and the vault (§5.5.3).

The vault is a directory apart from the analysis store. It holds the key, the
encrypted correspondence table (study identifier to direct identifiers) and
the encrypted manual review queue. Nothing in the vault is written in clear,
except the key file, which is readable by its owner only.
"""

from __future__ import annotations

import hashlib
import hmac
import io
import os
import stat
from pathlib import Path

import numpy as np
import pandas as pd
from cryptography.fernet import Fernet

KEY_FILE = "vault.key"


class VaultError(RuntimeError):
    """The vault is missing, unsafe, or placed where it must not be."""


def _inside(child: Path, parent: Path) -> bool:
    return child == parent or parent in child.parents


class Vault:
    def __init__(self, path: Path, store: Path) -> None:
        self.path = path.resolve()
        store = store.resolve()
        if _inside(self.path, store) or _inside(store, self.path):
            raise VaultError("the vault and the analysis store must be separate directories")
        self.path.mkdir(parents=True, exist_ok=True)
        key_path = self.path / KEY_FILE
        if not key_path.exists():
            fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as fh:
                fh.write(Fernet.generate_key())
        elif os.name == "posix" and stat.S_IMODE(key_path.stat().st_mode) & 0o077:
            raise VaultError("the vault key is readable by other users; restrict it to its owner")
        self._key = key_path.read_bytes().strip()
        self._fernet = Fernet(self._key)

    def identifier_seed(self, context: str) -> int:
        """Secret seed for study identifiers: stable for one vault, unknown without its key."""
        digest = hmac.new(self._key, f"study-identifiers|{context}".encode(), hashlib.sha256)
        return int.from_bytes(digest.digest()[:8], "big")

    def write_table(self, name: str, table: pd.DataFrame) -> Path:
        buffer = io.StringIO()
        table.to_csv(buffer, index=False)
        target = self.path / f"{name}.csv.enc"
        target.write_bytes(self._fernet.encrypt(buffer.getvalue().encode("utf-8")))
        return target

    def read_table(self, name: str) -> pd.DataFrame:
        token = (self.path / f"{name}.csv.enc").read_bytes()
        return pd.read_csv(io.StringIO(self._fernet.decrypt(token).decode("utf-8")))


def study_identifiers(n: int, prefix: str, width: int, seed: int, legacy: bool) -> list[str]:
    """Study identifiers in a random order unrelated to the order of the source.

    `legacy` reproduces the generator of the original script (SPEC quirk P2). It is
    used in replication mode only: with a public seed the order can be recomputed.
    """
    if legacy:
        order = np.random.RandomState(seed).permutation(n)
    else:
        order = np.random.default_rng(seed).permutation(n)
    width = max(width, len(str(max(n - 1, 0))))
    return [prefix + str(i).zfill(width) for i in order]
