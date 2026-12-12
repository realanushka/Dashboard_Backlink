"""Block uploaded / requested URLs that point at private or internal addresses."""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse


class UnsafeURLError(ValueError):
    pass


_BLOCKED_HOSTS = {
    "localhost",
    "metadata.google.internal",
    "metadata",
}


def _is_private_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return any(
        [
            ip.is_private,
            ip.is_loopback,
            ip.is_link_local,
            ip.is_multicast,
            ip.is_reserved,
            ip.is_unspecified,
        ]
    )


def assert_safe_public_url(url: str, *, allow_http: bool = True) -> str:
    raw = (url or "").strip()
    if not raw:
        raise UnsafeURLError("URL is empty")

    parsed = urlparse(raw if "://" in raw else f"https://{raw}")
    if parsed.scheme not in (("http", "https") if allow_http else ("https",)):
        raise UnsafeURLError("Only http(s) URLs are allowed")
    if not parsed.hostname:
        raise UnsafeURLError("URL has no hostname")

    host = parsed.hostname.lower().rstrip(".")
    if host in _BLOCKED_HOSTS or host.endswith(".local") or host.endswith(".internal"):
        raise UnsafeURLError("Internal hostnames are blocked")

    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise UnsafeURLError(f"Hostname could not be resolved: {exc}") from exc

    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if _is_private_ip(ip):
            raise UnsafeURLError("URL resolves to a private or internal address")

    return parsed.geturl()
