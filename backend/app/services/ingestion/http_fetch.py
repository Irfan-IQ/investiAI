"""Guarded HTTP fetch for judge-supplied URLs.

Blocks non-HTTP schemes, private/loopback/link-local destinations and oversized
responses, and refuses redirects that leave the public internet. LLMs never call
this directly with a URL they invented.
"""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

import httpx

ALLOWED_SCHEMES = frozenset({"http", "https"})
BLOCKED_HOST_SUFFIXES = (".local", ".internal", ".localdomain")


class UnsafeUrlError(ValueError):
    """The URL points somewhere we refuse to fetch."""


def _is_public_ip(raw: str) -> bool:
    try:
        ip = ipaddress.ip_address(raw)
    except ValueError:
        return False
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def assert_safe_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise UnsafeUrlError(f"scheme '{parsed.scheme}' is not allowed")
    host = parsed.hostname
    if not host:
        raise UnsafeUrlError("URL has no host")
    lowered = host.lower()
    if lowered == "localhost" or lowered.endswith(BLOCKED_HOST_SUFFIXES):
        raise UnsafeUrlError(f"host '{host}' is not a public address")

    try:
        resolved = {info[4][0] for info in socket.getaddrinfo(host, None)}
    except socket.gaierror as exc:
        raise UnsafeUrlError(f"host '{host}' could not be resolved") from exc
    if not resolved:
        raise UnsafeUrlError(f"host '{host}' could not be resolved")
    for address in resolved:
        if not _is_public_ip(address):
            raise UnsafeUrlError(f"host '{host}' resolves to non-public address")
    return url


def fetch_text(url: str, *, timeout: float, max_bytes: int) -> tuple[str, str]:
    """Fetch a URL safely. Returns (final_url, text). Raises UnsafeUrlError/httpx errors."""
    assert_safe_url(url)
    with httpx.Client(
        timeout=timeout,
        follow_redirects=False,
        headers={"User-Agent": "PromptWavesResearchDesk/0.1"},
    ) as client:
        current = url
        for _ in range(3):
            response = client.get(current)
            if response.status_code in (301, 302, 303, 307, 308):
                location = response.headers.get("location")
                if not location:
                    raise UnsafeUrlError("redirect without a location header")
                current = assert_safe_url(httpx.URL(current).join(location).human_repr())
                continue
            response.raise_for_status()
            body = response.content[:max_bytes]
            return current, body.decode(response.encoding or "utf-8", errors="replace")
    raise UnsafeUrlError("too many redirects")
