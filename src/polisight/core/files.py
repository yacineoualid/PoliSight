"""Files that only their owner reads."""

from __future__ import annotations

import os
from pathlib import Path
from typing import BinaryIO


def create_private(path: Path) -> BinaryIO:
    """A new file, readable by its owner only, open for writing bytes. An existing file is refused.

    `open` chooses the flags: on Windows, a descriptor opened without `O_BINARY` turns every line feed into
    two bytes, which would corrupt a spreadsheet. There, the rights are those of the user's profile.
    """
    return open(path, "xb", opener=lambda name, flags: os.open(name, flags, 0o600))
