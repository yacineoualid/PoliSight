"""A stand-in for the engine: the same command, the same line in its log, the same routes, and no model.

It serves the models whose list of parts is in its folder, as the real one does, and refuses to start when one
of the parts is missing. `write_engine` puts it on the disk as a program of the system.
"""

from __future__ import annotations

import json
import os
import signal
import sys
from pathlib import Path


def write_engine(folder: Path, *, cloud: str = "true") -> str:
    """`cloud`: what its log says of the online models being disabled. "silent": it says nothing."""
    folder.mkdir(parents=True, exist_ok=True)
    repo = Path(__file__).resolve().parents[1]
    if sys.platform == "win32":
        program = folder / "ollama.cmd"
        program.write_text(f'@set FAKE_CLOUD={cloud}\n@set PYTHONPATH={repo}\n'
                           f'@"{sys.executable}" "{__file__}" %*\n', encoding="utf-8")
    else:
        program = folder / "ollama"
        program.write_text(f'#!/bin/sh\nexport FAKE_CLOUD={cloud} PYTHONPATH={repo}\n'
                           f'exec "{sys.executable}" "{__file__}" "$@"\n', encoding="utf-8")
        program.chmod(0o755)
    return str(program)


def known_models(folder: Path) -> list[str]:
    found = []
    for manifest in (folder / "manifests").glob("registry.ollama.ai/library/*/*"):
        data = json.loads(manifest.read_text(encoding="utf-8"))
        for part in (data["config"], *data["layers"]):
            blob = folder / "blobs" / part["digest"].replace(":", "-")
            if blob.stat().st_size != part["size"]:
                raise SystemExit(f"{blob.name} has not the right size")
        found.append(f"{manifest.parent.name}:{manifest.name}")
    return found


def main() -> None:
    if "--version" in sys.argv:
        print("ollama version is 0.0.0-stand-in")
        return
    from polisight.llm.stub import StubServer

    folder = Path(os.environ["OLLAMA_MODELS"])
    with StubServer(int(os.environ["OLLAMA_HOST"].rsplit(":", 1)[1]), ollama=True,
                    models=known_models(folder), window=int(os.environ["OLLAMA_CONTEXT_LENGTH"])):
        said = os.environ.get("FAKE_CLOUD", "true")
        (folder.parent / "environment.json").write_text(json.dumps(dict(os.environ)), encoding="utf-8")
        if said != "silent":
            print(f'level=INFO msg="Ollama cloud disabled: {said}"', flush=True)
        if sys.platform == "win32":
            import time

            while True:
                time.sleep(3600)
        signal.pause()


if __name__ == "__main__":
    main()
