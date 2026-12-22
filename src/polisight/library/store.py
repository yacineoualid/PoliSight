"""The library of a run: documents, their text, their passages and the search index.

    library/documents.json      what was loaded: title, type, hash, pages read and unread
    library/files/D-0001.pdf    the file as it was given
    library/text/D-0001.txt     the text read from it
    library/passages.jsonl      passages, in order
    library/vectors.npy         embeddings of the passages, when a model server gives them
    library/index.json          name and dimension of the embedding model, and what it covers
    library/answers.json        questions asked and the answers kept

It is a zone of its own, for analysts and reviewers. Documents are policy texts: a file that holds
personal data does not belong here.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Callable
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from polisight.library.extract import DocumentError, read_document
from polisight.library.passages import Passage, split

Array = NDArray[np.float32]
Embed = Callable[[list[str]], Array]
BATCH = 32
MAX_CHARACTERS = 5_000_000


class Library:
    def __init__(self, run_dir: Path) -> None:
        self.root = run_dir / "library"

    # ---- documents and passages

    @property
    def documents(self) -> list[dict[str, Any]]:
        return self._read("documents.json", [])

    @property
    def passages(self) -> list[Passage]:
        path = self.root / "passages.jsonl"
        if not path.is_file():
            return []
        return [Passage(**json.loads(line)) for line in path.read_text(encoding="utf-8").splitlines()]

    def _read(self, name: str, empty: Any) -> Any:
        path = self.root / name
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else empty

    def _write(self, name: str, content: Any) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        body = json.dumps(content, ensure_ascii=False, indent=1, sort_keys=True)
        (self.root / name).write_text(body + "\n", encoding="utf-8")

    def add(self, path: Path, *, title: str = "", language: str = "", source: str = "",
            ) -> dict[str, Any]:
        """Read a file and append it. The same content is not loaded twice."""
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        documents = self.documents
        known = next((d for d in documents if d["sha256"] == digest), None)
        if known is not None:
            return known
        extracted = read_document(path)
        name = f"D-{len(documents) + 1:04d}"
        if sum(len(b.text) for b in extracted.blocks) > MAX_CHARACTERS:
            raise DocumentError(f"{path.name}: more than {MAX_CHARACTERS // 1_000_000} million characters; "
                                "load it in parts")
        text, passages = split(name, extracted)
        if not passages:
            raise DocumentError(f"{path.name}: no text could be read"
                                + (f" ({extracted.unread_pages} pages without a text layer)"
                                   if extracted.unread_pages else ""))
        entry = {"id": name, "title": title.strip() or extracted.title, "file": path.name,
                 "kind": extracted.kind, "sha256": digest, "language": language, "source": source,
                 "pages": extracted.pages, "unread_pages": extracted.unread_pages, "characters": len(text),
                 "passages": len(passages), "withheld_passages": sum(p.withheld for p in passages)}
        if extracted.kind == "pdf":  # the text of a PDF depends on what reads it
            entry["reader"] = f"pypdf {metadata.version('pypdf')}"
        for folder in ("files", "text"):
            (self.root / folder).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, self.root / "files" / f"{name}{path.suffix.lower()}")
        (self.root / "text" / f"{name}.txt").write_text(text, encoding="utf-8")
        with (self.root / "passages.jsonl").open("a", encoding="utf-8") as out:
            for passage in passages:
                out.write(json.dumps(passage.as_dict(), ensure_ascii=False, sort_keys=True) + "\n")
        self._write("documents.json", [*documents, entry])
        return entry

    # ---- embeddings

    @property
    def index(self) -> dict[str, Any]:
        return self._read("index.json", {})

    def _fingerprint(self) -> str:
        path = self.root / "passages.jsonl"
        return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""

    def embed(self, embed: Embed, model: str) -> dict[str, Any]:
        """Vectors of every passage. Asked again when the passages or the model changed."""
        index = self.index
        if index.get("model") == model and index.get("passages") == self._fingerprint():
            return index
        texts = [p.text for p in self.passages]
        if not texts:
            raise DocumentError("the library holds no document")
        parts = [embed(texts[i:i + BATCH]) for i in range(0, len(texts), BATCH)]
        if len({part.shape[1] for part in parts}) != 1:
            raise DocumentError("the model server gave vectors of different lengths")
        vectors = np.vstack(parts)
        length = np.linalg.norm(vectors, axis=1, keepdims=True)
        np.save(self.root / "vectors.npy", (vectors / np.where(length > 0, length, 1)).astype(np.float32))
        entry = {"model": model, "dimension": int(vectors.shape[1]), "passages": self._fingerprint()}
        self._write("index.json", entry)
        return entry

    def vectors(self, model: str) -> Array | None:
        """Vectors of the passages as they are now, by this model; None when there are none."""
        index, path = self.index, self.root / "vectors.npy"
        if index.get("model") != model or index.get("passages") != self._fingerprint() or not path.is_file():
            return None
        return np.asarray(np.load(path), dtype=np.float32)

    # ---- answers

    @property
    def answers(self) -> list[dict[str, Any]]:
        return self._read("answers.json", [])

    def record(self, answer: dict[str, Any]) -> dict[str, Any]:
        """Append an answer. Nothing is erased: a question asked twice leaves two answers."""
        answers = self.answers
        entry = {"id": f"A-{len(answers) + 1:04d}", "kept": 0,
                 "at": datetime.now(UTC).isoformat(timespec="seconds"), **answer}
        self._write("answers.json", [*answers, entry])
        return entry

    @property
    def kept(self) -> list[dict[str, Any]]:
        """Answers that were kept, in the order in which they were: a later one never renumbers a finding."""
        return sorted((a for a in self.answers if a["kept"]), key=lambda a: int(a["kept"]))

    def keep(self, answer_id: str, by: str) -> dict[str, Any]:
        """An analyst keeps an answer: its claims become findings for the reviewer to decide on."""
        answers = self.answers
        entry = next((a for a in answers if a["id"] == answer_id), None)
        if entry is None:
            raise DocumentError(f"no answer `{answer_id}` in this run")
        if not entry["claims"]:
            raise DocumentError(f"`{answer_id}` states nothing: only an answer with quoted claims is kept")
        if not by.strip():
            raise DocumentError("say who keeps the answer")
        if not entry["kept"]:
            entry.update(kept=1 + max(int(a["kept"]) for a in answers), kept_by=by.strip())
        self._write("answers.json", answers)
        return entry
