"""What this version of PoliSight is tested with: the engine, the models, their sizes and fingerprints."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict

FILE = Path(__file__).parent / "models.yaml"
LIBRARY = "https://registry.ollama.ai/v2/library"
MANIFEST = "application/vnd.docker.distribution.manifest.v2+json"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Part(_Model):
    path: str
    size: int
    sha256: str


class Archive(_Model):
    """The official archive of the engine, and the parts of it that a computer without graphics card needs."""

    url: str
    size: int
    sha256: str
    program: str
    parts: tuple[Part, ...]


class EngineInfo(_Model):
    name: str
    version: str
    licence: str
    windows: Archive


class Blob(_Model):
    digest: str
    size: int
    type: str

    @property
    def sha256(self) -> str:
        return self.digest.removeprefix("sha256:")

    @property
    def filename(self) -> str:
        return self.digest.replace(":", "-")


class ModelInfo(_Model):
    id: str
    name: str
    library: str
    tag: str
    needs_memory_gb: float              # of the computer, as it is read: part of it is often reserved
    computer_gb: int                    # the same, as computers are sold
    uses_memory_gb: float               # by the model
    licence: str
    licence_url: str
    parts: tuple[Blob, ...]

    @property
    def size(self) -> int:
        return sum(part.size for part in self.parts)

    @property
    def full_tag(self) -> str:
        return f"{self.library}:{self.tag}"

    def url(self, blob: Blob) -> str:
        return f"{LIBRARY}/{self.library}/blobs/{blob.digest}"

    def manifest(self) -> str:
        """The list of parts as the engine reads it, without the part for images."""
        def entry(blob: Blob) -> dict[str, Any]:
            return {"mediaType": blob.type, "digest": blob.digest, "size": blob.size}

        config, *layers = self.parts
        return json.dumps({"schemaVersion": 2, "mediaType": MANIFEST, "config": entry(config),
                           "layers": [entry(layer) for layer in layers]}, separators=(",", ":"))


class Catalogue(_Model):
    schema_version: int
    engine: EngineInfo
    models: tuple[ModelInfo, ...]

    def model(self, name: str) -> ModelInfo:
        found = next((m for m in self.models if m.id == name), None)
        if found is None:
            raise ValueError(f"unknown model: {name}")
        return found


@lru_cache(maxsize=1)
def catalogue() -> Catalogue:
    return Catalogue.model_validate(yaml.safe_load(FILE.read_text(encoding="utf-8")))
