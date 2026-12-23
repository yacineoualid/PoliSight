"""Build the Windows installer: a private Python, the locked libraries, the interface, the packs.

Run on Windows, with the Python version that `installer/windows/python.json` names, after `npm run build` in
`web/`. Needs Inno Setup 6. The private Python is checked against its fingerprint, and the libraries against
those of `requirements-personal.lock`.

    python tools/build_windows.py [--out dist]
"""

from __future__ import annotations

import argparse
import compileall
import hashlib
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
HERE = REPO / "installer" / "windows"
SITE = Path("Lib") / "site-packages"
COMPILERS = (r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe", r"C:\Program Files\Inno Setup 6\ISCC.exe")


def run(*command: str | Path) -> None:
    subprocess.run([str(part) for part in command], check=True, cwd=REPO)


def fetch(url: str, sha256: str, target: Path) -> Path:
    if not target.is_file():
        with urllib.request.urlopen(url, timeout=120) as response, target.open("wb") as out:  # noqa: S310
            shutil.copyfileobj(response, out)
    found = hashlib.sha256(target.read_bytes()).hexdigest()
    if found != sha256:
        target.unlink()
        raise SystemExit(f"{target.name}: the fingerprint is {found}, not the one recorded")
    return target


def version() -> str:
    found = re.search(r'^version = "([^"]+)"', (REPO / "pyproject.toml").read_text(encoding="utf-8"), re.M)
    assert found is not None
    return found.group(1)


def private_python(work: Path, target: Path) -> None:
    """The embeddable Python: it ignores the Python, the variables and the packages of the computer."""
    wanted = json.loads((HERE / "python.json").read_text(encoding="utf-8"))
    here = ".".join(str(n) for n in sys.version_info[:2])
    if not wanted["version"].startswith(here + "."):
        raise SystemExit(f"build with Python {wanted['version']}: pip chooses the libraries for its own "
                         f"version ({here})")
    archive = fetch(wanted["url"], wanted["sha256"], work / Path(wanted["url"]).name)
    with zipfile.ZipFile(archive) as content:
        content.extractall(target)
    path = next(target.glob("python*._pth"))
    path.write_text(f"{path.stem}.zip\n.\n{SITE}\n", encoding="utf-8")


def libraries(work: Path, target: Path) -> None:
    site = target / SITE
    pip = [sys.executable, "-m", "pip"]
    run(*pip, "install", "--quiet", "--no-compile", "--require-hashes", "--only-binary", ":all:",
        "--target", site, "-r", "requirements-personal.lock")
    wheels = work / "wheel"
    shutil.rmtree(wheels, ignore_errors=True)
    run(*pip, "wheel", "--quiet", "--no-deps", "--wheel-dir", wheels, REPO)
    run(*pip, "install", "--quiet", "--no-compile", "--no-deps", "--target", site, next(wheels.glob("*.whl")))
    if not (site / "polisight" / "api" / "static" / "index.html").is_file():
        raise SystemExit("the interface is not built: npm ci && npm run build, in web/")
    # The tests of the libraries take a third of the space and are never run here.
    for folder in [p for p in site.rglob("tests") if p.is_dir()]:
        shutil.rmtree(folder, ignore_errors=True)
    shutil.rmtree(site / "bin", ignore_errors=True)
    compileall.compile_dir(site, quiet=2, force=True,
                           invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="dist")
    args = parser.parse_args()
    if sys.platform != "win32":
        raise SystemExit("the installer is built on Windows")
    out = (REPO / args.out).resolve()
    work, source = out / "work", out / "work" / "source"
    shutil.rmtree(source, ignore_errors=True)
    source.mkdir(parents=True)
    private_python(work, source / "python")
    libraries(work, source / "python")
    for name in ("LICENSE",):
        shutil.copy2(REPO / name, source / name)
    shutil.copy2(HERE / "polisight.ico", source / "polisight.ico")
    size = sum(p.stat().st_size for p in source.rglob("*") if p.is_file())
    compiler = os.environ.get("ISCC") or next((c for c in COMPILERS if Path(c).is_file()), None)
    if compiler is None:
        raise SystemExit("Inno Setup 6 is not installed (or give its compiler in ISCC)")
    numbers = (re.findall(r"\d+", version()) + ["0"] * 4)[:4]
    run(compiler, "/Qp", f"/DVersion={version()}", f"/DFileVersion={'.'.join(numbers)}", f"/DSource={source}",
        f"/DOutput={out}", HERE / "polisight.iss")
    installer = out / f"PoliSight-{version()}-windows-x64.exe"
    digest = hashlib.sha256(installer.read_bytes()).hexdigest()
    installer.with_suffix(".exe.sha256").write_text(f"{digest}  {installer.name}\n", encoding="utf-8")
    print(f"installed size: {size / 1e6:.0f} MB")
    print(f"{installer.name}: {installer.stat().st_size / 1e6:.0f} MB  sha256 {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
