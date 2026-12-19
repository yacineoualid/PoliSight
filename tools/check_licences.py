"""Check the licence of every package pinned in a lock file, as installed here.

    python tools/check_licences.py [requirements-runtime.lock]

Prints one count per licence family and PASS or FAIL. A package whose metadata names no
accepted licence fails; the accepted families and the reviewed exceptions are listed below
and in docs/DEPENDENCIES.md.
"""

from __future__ import annotations

import re
import sys
from collections import Counter
from importlib import metadata
from pathlib import Path

ACCEPTED = {
    "MIT": r"\bMIT\b",
    "BSD": r"\bBSD\b",
    "Apache-2.0": r"Apache",
    "PSF": r"Python Software Foundation|\bPSF\b",
    "ISC": r"\bISC\b",
    "MPL-2.0": r"MPL|Mozilla Public",
    "Unlicense": r"Unlicense|\b0BSD\b",
    "HPND": r"HPND|Historical Permission",
    "OFL": r"\bOFL\b|Open Font",
}
# Reviewed by hand: weak copyleft, used unmodified through its public interface, which the
# LGPL allows next to MIT code. Recorded in docs/DEPENDENCIES.md.
EXCEPTIONS = {"psycopg": "LGPL-3.0", "psycopg-binary": "LGPL-3.0"}
NEVER = re.compile(r"\bAGPL|\bGPL|Commons Clause|SSPL|Business Source", re.I)


def licence_text(name: str) -> str:
    meta = metadata.metadata(name)
    parts = [meta.get("License-Expression") or "", (meta.get("License") or "")[:300]]
    parts += [c for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
    return " | ".join(p for p in parts if p)


def main() -> int:
    lock = Path(sys.argv[1] if len(sys.argv) > 1 else "requirements-runtime.lock")
    names = re.findall(r"^([A-Za-z0-9_.\-]+)==", lock.read_text(encoding="utf-8"), flags=re.M)
    families: Counter[str] = Counter()
    problems: list[str] = []
    for name in names:
        if name.lower() in EXCEPTIONS:
            families[f"{EXCEPTIONS[name.lower()]} (reviewed exception)"] += 1
            continue
        try:
            text = licence_text(name)
        except metadata.PackageNotFoundError:
            families["not installed on this platform"] += 1
            continue
        # With "A OR B" the user chooses: one accepted alternative is enough.
        choices = [c for c in re.split(r"\s+OR\s+", text) if not NEVER.search(c)]
        found = [family for family, pattern in ACCEPTED.items()
                 if any(re.search(pattern, choice, re.I) for choice in choices)]
        if not found:
            problems.append(f"{name}: {text[:80] or 'no licence in the metadata'}")
        else:
            families[found[0]] += 1
    for family, count in sorted(families.items()):
        print(f"{count:4d}  {family}")
    for problem in problems:
        print(f"FAIL  {problem}")
    print(f"{len(names)} packages in {lock.name}: " + ("FAIL" if problems else "PASS"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
