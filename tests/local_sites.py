"""A local copy of the sites that the assistant may reach: small files, the same addresses, redirections and
parts of files. Any other address is recorded, and refused as a connection would be.
"""

from __future__ import annotations

import hashlib
import http.client
import io
import json
import threading
import time
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import yaml

from polisight.setup.sites import Sites

ARCHIVE = "/ollama/ollama/releases/download/v9.9.9/ollama-windows-amd64.zip"
ASSETS, STORE = "release-assets.githubusercontent.com", "stand-in.r2.cloudflarestorage.com"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class _Handler(BaseHTTPRequestHandler):
    server: LocalSites

    def log_message(self, format: str, *args: Any) -> None:
        return

    def do_GET(self) -> None:
        sites, host = self.server, self.headers["Host"]
        sites.asked.append((host, self.path, dict(self.headers)))
        if (host, self.path) in sites.moved:
            self.send_response(302)
            self.send_header("Location", sites.moved[(host, self.path)])
            self.end_headers()
            return
        data = sites.files.get((host, self.path))
        if data is None:
            self.send_error(404)
            return
        start, end, asked = 0, len(data) - 1, self.headers.get("Range")
        if asked and sites.gives_parts:
            first, _, last = asked.removeprefix("bytes=").partition("-")
            start, end = int(first), int(last) if last else end
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(data)}")
        else:
            self.send_response(200)
        body = data[start:end + 1]
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if sites.cut and len(body) > sites.cut:               # the connection is lost on the way
            sites.lost += 1
            body = body[:sites.cut]
        step = max(len(body) // 10, 1)
        for at in range(0, len(body), step):
            self.wfile.write(body[at:at + step])
            time.sleep(sites.pause if len(body) > 1_000_000 else 0)
        self.close_connection = True


class LocalSites(ThreadingHTTPServer):
    """`with LocalSites(tmp_path) as sites:` then `sites.reach()` where the assistant takes its `Sites`."""

    daemon_threads = True

    def __init__(self, folder: Path) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.files: dict[tuple[str, str], bytes] = {}
        self.moved: dict[tuple[str, str], str] = {}
        self.asked: list[tuple[str, str, dict[str, str]]] = []
        self.gives_parts, self.cut, self.lost = True, 0, 0
        self.pause = 0.0                                        # between two tenths of a large file
        self.catalogue = folder / "models.yaml"
        self._fill()

    def _fill(self) -> None:
        parts = {"ollama.exe": b"program" * 500, "lib/ollama/ggml-base.dll": b"library" * 900,
                 "lib/ollama/cuda_v13/ggml-cuda.dll": b"card" * 300_000}
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as archive:           # not compressed, to have a large one
            for name, content in parts.items():
                archive.writestr(name, content)
        kept = [{"path": name, "size": len(parts[name]), "sha256": sha(parts[name])}
                for name in ("ollama.exe", "lib/ollama/ggml-base.dll")]
        self._serve("github.com", ARCHIVE, ASSETS, packed.getvalue())
        models = []
        for name, needs in (("e4b", 14.0), ("e2b", 7.0)):
            blobs = []
            for kind, content in (
                    ("application/vnd.docker.container.image.v1+json", b'{"of": "%s"}' % name.encode()),
                    ("application/vnd.ollama.image.model", name.encode() * 1_000_000),
                    ("application/vnd.ollama.image.license", b"Apache License")):
                blobs.append({"digest": f"sha256:{sha(content)}", "size": len(content), "type": kind})
                self._serve("registry.ollama.ai", f"/v2/library/gemma4/blobs/sha256:{sha(content)}", STORE,
                            content)
            models.append({"id": name, "name": f"Gemma 4 {name.upper()}", "library": "gemma4",
                           "tag": f"{name}-it-qat", "needs_memory_gb": needs, "computer_gb": 16,
                           "uses_memory_gb": 4.0, "licence": "Apache-2.0",
                           "licence_url": "https://www.apache.org/licenses/LICENSE-2.0", "parts": blobs})
        data = {"schema_version": 1, "models": models, "engine": {
            "name": "Ollama", "version": "9.9.9", "licence": "MIT", "windows": {
                "url": f"https://github.com{ARCHIVE}", "size": len(packed.getvalue()),
                "sha256": sha(packed.getvalue()), "program": "ollama.exe", "parts": kept}}}
        self.catalogue.write_text(yaml.safe_dump(data), encoding="utf-8")

    def _serve(self, host: str, path: str, store: str, content: bytes) -> None:
        self.moved[(host, path)] = f"https://{store}/{sha(content)}"
        self.files[(store, f"/{sha(content)}")] = content

    def reach(self) -> Sites:
        port = self.server_address[1]

        class Here(urllib.request.HTTPSHandler):
            """Every HTTPS address is answered by the local copy: nothing leaves this computer."""

            def https_open(self, req: urllib.request.Request) -> Any:
                def connect(host: str, **kwargs: Any) -> http.client.HTTPConnection:
                    return http.client.HTTPConnection("127.0.0.1", port, timeout=kwargs.get("timeout", 30))
                return self.do_open(connect, req)                                   # type: ignore[arg-type]

        return Sites(urllib.request.ProxyHandler({}), Here())

    @property
    def hosts(self) -> set[str]:
        return {host for host, _, _ in self.asked}

    def __enter__(self) -> LocalSites:
        threading.Thread(target=self.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.shutdown()
        self.server_close()


def listed(sites: LocalSites) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(sites.catalogue.read_text(encoding="utf-8"))
    return data


def digest_of(path: Path) -> str:
    return sha(path.read_bytes())


def manifest_of(root: Path, tag: str) -> dict[str, Any]:
    found: dict[str, Any] = json.loads((root / "models/manifests/registry.ollama.ai/library/gemma4" / tag)
                                       .read_text(encoding="utf-8"))
    return found
