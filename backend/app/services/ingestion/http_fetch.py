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
    if len(url) > 2048:
        raise UnsafeUrlError("URL exceeds length limit")
    parsed = urlparse(url)
    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise UnsafeUrlError(f"scheme '{parsed.scheme}' is not allowed")
    host = parsed.hostname
    if not host:
        raise UnsafeUrlError("URL has no host")
    try:
        port = parsed.port
    except ValueError as exc:
        raise UnsafeUrlError("invalid URL port") from exc
    if parsed.username or parsed.password or port not in (None, 80, 443):
        raise UnsafeUrlError("URL credentials or nonstandard port are not allowed")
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


def fetch_bytes(url: str, *, timeout: float, max_bytes: int) -> tuple[str, str, bytes]:
    """Fetch a URL safely as raw bytes. Returns (final_url, content_type, data)."""
    if max_bytes <= 0:
        raise ValueError("max_bytes must be positive")
    assert_safe_url(url)
    with httpx.Client(
        timeout=timeout,
        follow_redirects=False,
        trust_env=False,
        headers={"User-Agent": "PromptWavesResearchDesk/0.1"},
    ) as client:
        current = url
        for _ in range(3):
            with client.stream("GET", current) as response:
                if response.status_code in (301, 302, 303, 307, 308):
                    location = response.headers.get("location")
                    if not location:
                        raise UnsafeUrlError("redirect without a location header")
                    next_url = assert_safe_url(str(response.url.join(location)))
                    old_host = (urlparse(current).hostname or "").lower()
                    new_host = (urlparse(next_url).hostname or "").lower()
                    if not (new_host == old_host or new_host.endswith("." + old_host)
                            or old_host.endswith("." + new_host)):
                        raise UnsafeUrlError("cross-domain redirect is not allowed")
                    current = next_url
                    continue
                response.raise_for_status()
                declared = response.headers.get("content-length")
                if declared:
                    try:
                        declared_size = int(declared)
                    except ValueError as exc:
                        raise UnsafeUrlError("invalid response length") from exc
                    if declared_size > max_bytes:
                        raise UnsafeUrlError("response exceeds size limit")
                chunks = bytearray()
                for chunk in response.iter_bytes():
                    chunks.extend(chunk)
                    if len(chunks) > max_bytes:
                        raise UnsafeUrlError("response exceeds size limit")
                content_type = response.headers.get("content-type", "")
                return current, content_type, bytes(chunks)
    raise UnsafeUrlError("too many redirects")


def fetch_text(url: str, *, timeout: float, max_bytes: int) -> tuple[str, str]:
    """Fetch a URL safely. Returns (final_url, text). Raises UnsafeUrlError/httpx errors."""
    final_url, _, raw = fetch_bytes(url, timeout=timeout, max_bytes=max_bytes)
    return final_url, raw.decode("utf-8", errors="replace")
