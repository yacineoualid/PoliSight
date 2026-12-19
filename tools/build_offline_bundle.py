#!/usr/bin/env python3
"""Build the offline installation bundle (docs/ADMIN_GUIDE.md, docs/ADMIN_GUIDE.fr.md).

Run on a connected machine of the same architecture as the target server:

    python tools/build_offline_bundle.py --out dist-offline

The bundle holds everything an isolated server needs and nothing else:

    images.tar            the application image and the PostgreSQL image (`docker load`)
    wheelhouse/           the locked Python wheels, for an installation without Docker
    polisight-*.whl       PoliSight itself, with the built interface
    compose.yaml, packs/, docs/, requirements-runtime.lock
    SHA256SUMS            checksum of every file above

No data, no secret and no model weights enter the bundle.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
POSTGRES_IMAGE = "postgres:17-alpine"


def run(*command: str, cwd: Path = REPO) -> None:
    print("+", " ".join(command))
    subprocess.run(command, cwd=cwd, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--out", default="dist-offline")
    parser.add_argument("--version", default="local", help="tag of the application image")
    parser.add_argument("--no-images", action="store_true", help="skip the container images")
    parser.add_argument("--no-wheels", action="store_true", help="skip the Python wheelhouse")
    args = parser.parse_args()
    out = (REPO / args.out).resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    static = REPO / "src" / "polisight" / "api" / "static" / "index.html"
    if not static.is_file():
        print("the interface is not built: run `npm ci && npm run build` in web/ first", file=sys.stderr)
        return 2
    run(sys.executable, "-m", "pip", "wheel", "--no-deps", "--wheel-dir", str(out), ".")
    if not args.no_wheels:
        run(sys.executable, "-m", "pip", "download", "--require-hashes", "-r", "requirements-runtime.lock",
            "--dest", str(out / "wheelhouse"))
    if not args.no_images:
        image = f"polisight:{args.version}"
        run("docker", "build", "-t", image, ".")
        run("docker", "pull", POSTGRES_IMAGE)
        run("docker", "save", "-o", str(out / "images.tar"), image, POSTGRES_IMAGE)

    for name in ("compose.yaml", "requirements-runtime.lock", "LICENSE", "README.md"):
        shutil.copy2(REPO / name, out / name)
    shutil.copytree(REPO / "packs", out / "packs")
    shutil.copytree(REPO / "docs", out / "docs",
                    ignore=shutil.ignore_patterns("PROJECT_BRIEF.md", "PROGRESS.md"))
    shutil.copy2(REPO / "tools" / "smoke_test.py", out / "smoke_test.py")

    lines = []
    for path in sorted(p for p in out.rglob("*") if p.is_file()):
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                digest.update(chunk)
        lines.append(f"{digest.hexdigest()}  {path.relative_to(out).as_posix()}")
    (out / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    print(f"bundle written to {out}: {len(lines)} files, {size / 1e6:.0f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
