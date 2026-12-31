"""The pair of keys of an installation, made when it first answers or asks for a review.

A signature shows that an answer comes from the computer that holds the key, and that nobody changed it. It
does not show who that person is, nor that they are independent of the analyst: the report never says so.
"""

from __future__ import annotations

import base64
import hashlib
import os
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
    load_pem_private_key,
)

FOLDER, FILE = "identity", "review.pem"


class KeyFileError(ValueError):
    """The key of this installation cannot be read."""


def _path(home: Path) -> Path:
    return home / FOLDER / FILE


def private_key(home: Path) -> Ed25519PrivateKey:
    """The key of this installation. Made once, readable by its account only, and never put in a file."""
    path = _path(home)
    if not path.is_file():
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        made = Ed25519PrivateKey.generate().private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
        try:
            handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:             # made a moment ago by another request
            return private_key(home)
        with os.fdopen(handle, "wb") as file:
            file.write(made)
    try:
        key = load_pem_private_key(path.read_bytes(), password=None)
    except ValueError as exc:
        raise KeyFileError(f"the key of this computer cannot be read: {path}") from exc
    if not isinstance(key, Ed25519PrivateKey):
        raise KeyFileError(f"the key of this computer is of another kind: {path}")
    return key


def public_key(home: Path) -> str:
    raw = private_key(home).public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return base64.b64encode(raw).decode("ascii")


def own(home: Path, key: str) -> bool:
    """Whether a public key is that of this installation. An installation without a key signed nothing."""
    return _path(home).is_file() and public_key(home) == key


def sign(home: Path, content: bytes) -> str:
    return base64.b64encode(private_key(home).sign(content)).decode("ascii")


def valid(key: str, signature: str, content: bytes) -> bool:
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(key, validate=True)).verify(
            base64.b64decode(signature, validate=True), content)
    except (InvalidSignature, ValueError, TypeError):
        return False
    return True


def code_of(key: str) -> str:
    """The key in sixteen letters and digits, to be compared by telephone: 80 bits of its hash."""
    letters = base64.b32encode(hashlib.sha256(key.encode("ascii", "replace")).digest()).decode("ascii")[:16]
    return "-".join(letters[i:i + 4] for i in range(0, 16, 4))
