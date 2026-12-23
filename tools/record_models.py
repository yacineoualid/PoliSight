"""Record in `src/polisight/setup/models.yaml` the engine and the models that this version is tested with.

A new version of the engine or of a model is a change of that file: reviewed, then tested by the workflow
`real-gemma`. The engine for Windows is read from its official archive, whose own fingerprint is checked first
against the one that its publisher gives; the models, from the list of parts that their library serves.

    python tools/record_models.py --engine 0.40.25 --archive ollama-windows-amd64.zip --sha256 <published>
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import yaml

TARGET = Path(__file__).resolve().parents[1] / "src" / "polisight" / "setup" / "models.yaml"
LIBRARY = "https://registry.ollama.ai/v2/library"
# Parts of the engine for graphics cards: 99 % of its size, and of no use on the reference computer.
CARDS = ("cuda", "rocm", "vulkan", "mlx")
# Parts of a model that PoliSight uses. The one that reads images (1 GB) is not among them.
PARTS = ("image.model", "image.license", "image.params", "image.template", "image.system")
APACHE = {"licence": "Apache-2.0", "licence_url": "https://www.apache.org/licenses/LICENSE-2.0"}
MODELS: list[dict[str, Any]] = [
    {"id": "e4b", "name": "Gemma 4 E4B", "library": "gemma4", "tag": "e4b-it-qat", "needs_memory_gb": 14,
     "computer_gb": 16, "uses_memory_gb": 6.0, **APACHE},
    {"id": "e2b", "name": "Gemma 4 E2B", "library": "gemma4", "tag": "e2b-it-qat", "needs_memory_gb": 7,
     "computer_gb": 8, "uses_memory_gb": 3.9, **APACHE}]


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while block := source.read(1 << 22):
            digest.update(block)
    return digest.hexdigest()


def engine(version: str, archive: Path, published: str) -> dict[str, Any]:
    found = _sha(archive)
    if found != published:
        raise SystemExit(f"the archive has the fingerprint {found}, not the published one")
    parts = []
    with zipfile.ZipFile(archive) as content:
        for item in content.infolist():
            if item.is_dir() or any(card in item.filename for card in CARDS):
                continue
            parts.append({"path": item.filename, "size": item.file_size,
                          "sha256": hashlib.sha256(content.read(item)).hexdigest()})
    return {"name": "Ollama", "version": version, "licence": "MIT", "windows": {
        "url": f"https://github.com/ollama/ollama/releases/download/v{version}/{archive.name}",
        "size": archive.stat().st_size, "sha256": published, "program": "ollama.exe", "parts": parts}}


def model(wanted: dict[str, Any]) -> dict[str, Any]:
    address = f"{LIBRARY}/{wanted['library']}/manifests/{wanted['tag']}"
    with urllib.request.urlopen(address, timeout=60) as answer:                            # noqa: S310
        manifest = json.loads(answer.read())
    kept = [part for part in [manifest["config"], *manifest["layers"]]
            if part is manifest["config"] or part["mediaType"].endswith(PARTS)]
    return {**wanted, "parts": [{"digest": p["digest"], "size": p["size"], "type": p["mediaType"]}
                                for p in kept]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", required=True)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    data = {"schema_version": 1, "engine": engine(args.engine, args.archive, args.sha256),
            "models": [model(m) for m in MODELS]}
    head = ("# Written by tools/record_models.py: the engine and the models that this version is tested "
            "with.\n# Sizes in bytes. A file whose fingerprint differs is refused.\n")
    TARGET.write_text(head + yaml.safe_dump(data, sort_keys=False, width=110), encoding="utf-8")
    size = sum(p["size"] for p in data["engine"]["windows"]["parts"])
    print(f"engine {args.engine}: {len(data['engine']['windows']['parts'])} parts, {size / 1e6:.0f} MB")
    for m in data["models"]:
        print(f"{m['name']}: {len(m['parts'])} parts, {sum(p['size'] for p in m['parts']) / 1e9:.2f} GB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
