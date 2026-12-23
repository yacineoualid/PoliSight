"""The only place of PoliSight that reaches the internet, for the assistant alone.

A closed list of addresses, over HTTPS: the publisher of the engine and the library of the models, with the
stores that they point to. A redirection to any other address is refused. What is sent is the name of the file
that is asked for. The proxy and the certificates of the computer are used.
"""

from __future__ import annotations

import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import IO, Any
from urllib.parse import urlsplit

# Each site, and the stores where it may send for its files. A store is never asked directly.
SITES = {"github.com": ("release-assets.githubusercontent.com",),
         "registry.ollama.ai": (".r2.cloudflarestorage.com",)}
TIMEOUT = 60.0


class SiteError(RuntimeError):
    """An address that is not on the list, or a site that does not answer as expected."""


class NotListed(SiteError):
    """Refused before anything was sent."""


def check(url: str, sent_by: str = "") -> None:
    """Refuse an address that is not on the list. `sent_by`: the site that redirects to it."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    stores = SITES.get(sent_by, ())
    listed = host in SITES or any(host == s or (s.startswith(".") and host.endswith(s)) for s in stores)
    if parts.scheme != "https" or parts.port not in (None, 443) or parts.username or not listed:
        raise NotListed(f"this address is not on the list: {parts.scheme}://{host or '?'}")


class _Listed(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: urllib.request.Request, fp: IO[bytes], code: int, msg: str, headers: Any,
                         newurl: str) -> urllib.request.Request | None:
        check(newurl, sent_by=(urlsplit(req.full_url).hostname or "").lower())
        return super().redirect_request(req, fp, code, msg, headers, newurl)


@dataclass(frozen=True)
class Answer:
    status: int                             # 200, or 206 for a part of the file
    total: int | None                       # size of the whole file
    read: Callable[[int], bytes]
    close: Callable[[], None]


class Sites:
    """Opens a file, or a part of it, at a listed address."""

    def __init__(self, *handlers: urllib.request.BaseHandler) -> None:
        self.opener = urllib.request.build_opener(_Listed(), *handlers)

    def open(self, url: str, start: int = 0, end: int | None = None) -> Answer:
        check(url)
        headers = {"User-Agent": "PoliSight-setup", "Accept-Encoding": "identity"}
        if start or end is not None:
            headers["Range"] = f"bytes={start}-{'' if end is None else end}"
        try:
            wanted = urllib.request.Request(url, headers=headers)                          # noqa: S310
            found = self.opener.open(wanted, timeout=TIMEOUT)
        except urllib.error.HTTPError as exc:
            raise SiteError(f"{urlsplit(url).hostname} answered {exc.code}") from exc
        spread = str(found.headers.get("Content-Range") or "")
        length = found.headers.get("Content-Length")
        total = int(spread.rsplit("/", 1)[1]) if spread.rsplit("/", 1)[-1].isdigit() else (
            int(length) if length and found.status == 200 else None)
        return Answer(status=found.status, total=total, read=found.read, close=found.close)
