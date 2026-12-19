"""Egress guard: the only module of the library that opens a network connection.

Rules (docs/SPEC.md, section 9.2):

- a target is accepted only when every address its host resolves to is loopback,
  private (RFC 1918, RFC 4193) or link-local;
- the connection is opened to the address that was checked, not to the host name, so a
  second DNS answer cannot redirect it (DNS rebinding);
- redirects are refused, not followed;
- proxy environment variables are never read: `http.client` ignores them and no other
  client is used;
- model tags that route to a hosted service are refused.

No other module may import an HTTP client or `socket`; a test enforces it.
"""

from __future__ import annotations

import http.client
import ipaddress
import re
import socket
import ssl
from dataclasses import dataclass
from urllib.parse import urlsplit

ALLOWED_NETWORKS = tuple(ipaddress.ip_network(net) for net in (
    "127.0.0.0/8", "::1/128",                      # loopback
    "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16",  # RFC 1918
    "fc00::/7",                                    # RFC 4193
    "169.254.0.0/16", "fe80::/10",                 # link-local
))

# Tags that a local server forwards to a hosted service.
HOSTED_TAG_PATTERNS = (r"(^|[:\-_/])cloud$",)


class EgressError(RuntimeError):
    """A connection or a model tag that would leave the organisation's network."""


def address_allowed(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address.split("%")[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return any(ip.version == net.version and ip in net for net in ALLOWED_NETWORKS)


@dataclass(frozen=True)
class Target:
    scheme: str
    host: str
    port: int
    path: str


def parse_target(url: str) -> Target:
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"}:
        raise EgressError(f"unsupported scheme in `{url}`: only http and https are accepted")
    if not parts.hostname:
        raise EgressError(f"no host in `{url}`")
    if parts.username or parts.password:
        raise EgressError("credentials in a URL are not accepted")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    path = parts.path + (f"?{parts.query}" if parts.query else "")
    return Target(parts.scheme, parts.hostname, port, path or "/")


def resolve(host: str, port: int) -> list[str]:
    """Addresses of `host`, all of them inside the allowed networks, or an error."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise EgressError(f"host `{host}` cannot be resolved: {exc}") from exc
    addresses = list(dict.fromkeys(str(info[4][0]) for info in infos))
    refused = [a for a in addresses if not address_allowed(a)]
    if refused or not addresses:
        raise EgressError(
            f"target `{host}` is refused: it resolves to {', '.join(refused) or 'nothing'}, which is "
            "outside loopback, private and link-local networks. PoliSight only talks to a model "
            "server inside the organisation's network.")
    return addresses


def check_target(url: str) -> list[str]:
    target = parse_target(url)
    return resolve(target.host, target.port)


def check_model_tag(model: str, extra_patterns: tuple[str, ...] = ()) -> None:
    """Refuse a model tag that a local server would route to a hosted service."""
    for pattern in (*HOSTED_TAG_PATTERNS, *extra_patterns):
        if re.search(pattern, model.strip(), flags=re.IGNORECASE):
            raise EgressError(
                f"model tag `{model}` is refused: it matches the hosted-routing pattern `{pattern}`. "
                "Use a model whose weights are stored on the local server.")


@dataclass(frozen=True)
class Response:
    status: int
    body: bytes


def request(method: str, url: str, body: bytes | None = None, *, timeout: float = 300.0,
            headers: dict[str, str] | None = None) -> Response:
    """One HTTP exchange with a checked target. Redirects are refused."""
    target = parse_target(url)
    address = resolve(target.host, target.port)[0]
    # The socket is opened to the checked address; the host name is not resolved again.
    sock = socket.create_connection((address, target.port), timeout=timeout)
    try:
        if target.scheme == "https":
            sock = ssl.create_default_context().wrap_socket(sock, server_hostname=target.host)
        connection = http.client.HTTPConnection(target.host, target.port, timeout=timeout)
        connection.sock = sock
        send = {"Accept": "application/json", **(headers or {})}
        if body is not None:
            send.setdefault("Content-Type", "application/json")
        connection.request(method, target.path, body=body, headers=send)
        reply = connection.getresponse()
        data = reply.read()
        if 300 <= reply.status < 400:
            raise EgressError(f"the server answered with a redirect ({reply.status}); "
                              "redirects are not followed")
        return Response(reply.status, data)
    finally:
        sock.close()
