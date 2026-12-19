"""Preparation journal and quality audit (transparency principle).

The journal has one entry per transformation. Its content is deterministic: no
timestamp is stored here (the run registry holds the time of the run).
Entries hold counts and parameters only, never values taken from a row.
"""

from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class JournalEntry:
    seq: int
    step: str
    source: str
    operation: str
    message: str
    counts: dict[str, int | float] = field(default_factory=dict)
    params: dict[str, Any] = field(default_factory=dict)


class Journal:
    """Ordered record of transformations and audit checkpoints."""

    def __init__(self) -> None:
        self.entries: list[JournalEntry] = []
        self.checkpoints: dict[str, int | float] = {}

    def log(
        self,
        step: str,
        source: str,
        operation: str,
        message: str,
        counts: dict[str, int | float] | None = None,
        params: dict[str, Any] | None = None,
    ) -> None:
        self.entries.append(
            JournalEntry(
                seq=len(self.entries) + 1,
                step=step,
                source=source,
                operation=operation,
                message=message,
                counts=dict(counts or {}),
                params=dict(params or {}),
            )
        )

    def audit(self, checkpoint: str, value: int | float) -> None:
        """Record a quality checkpoint. A checkpoint identifier is written once."""
        if checkpoint in self.checkpoints:
            raise ValueError(f"audit checkpoint recorded twice: {checkpoint}")
        self.checkpoints[checkpoint] = value

    def write(self, run_dir: Path, name: str = "journal", audit: bool = True) -> None:
        with (run_dir / f"{name}.jsonl").open("w", encoding="utf-8") as fh:
            for entry in self.entries:
                fh.write(json.dumps(asdict(entry), ensure_ascii=False, sort_keys=True) + "\n")
        if not audit:
            return
        with (run_dir / "audit.csv").open("w", encoding="utf-8", newline="") as fh:
            writer = csv.writer(fh, lineterminator="\n")
            writer.writerow(["checkpoint", "value"])
            for name, value in self.checkpoints.items():
                writer.writerow([name, value])
