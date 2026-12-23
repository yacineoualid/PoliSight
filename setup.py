"""Put the shipped study packs in the package when it is built. Everything else is in `pyproject.toml`."""

from __future__ import annotations

import shutil
from pathlib import Path

from setuptools import setup
from setuptools.command.build_py import build_py


class WithPacks(build_py):
    def run(self) -> None:
        super().run()
        if self.editable_mode:                      # a repository is used in place: its packs are in `packs/`
            return
        target = Path(self.build_lib) / "polisight" / "shipped_packs"
        shutil.rmtree(target, ignore_errors=True)
        shutil.copytree(Path(__file__).resolve().parent / "packs", target)


setup(cmdclass={"build_py": WithPacks})
