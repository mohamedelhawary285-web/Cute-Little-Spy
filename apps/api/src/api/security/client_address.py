"""The visitor's address behind the web proxy (spec 002 T005, R2; FR-021b).

Sign-in runs on the web server (R1), so `request.client.host` at the API is the
web container. Every visitor would otherwise share one throttle and one blanket
rate-limit quota: twenty people signing in within an hour would lock out the
twenty-first. The web sends `X-Client-Address` together with
`X-Web-Proxy-Secret`; the API honours the address only when the secret matches
in constant time AND the value is a valid IP address. Otherwise it falls back
to the connecting address. `X-Forwarded-For` and other visitor-supplied headers
are never read, and neither header is logged.

One helper serves all three consumers: `routers/auth.py` (the throttle),
`security_events.py` (the audit `inet` column) and `main.py` (the blanket
limiter).
"""

from __future__ import annotations

import hmac
import ipaddress
import os

from fastapi import Request

__all__ = ["client_address", "client_ip"]

_HEADER_ADDRESS = "x-client-address"
_HEADER_SECRET = "x-web-proxy-secret"


def _canonical_ip(raw: str) -> str | None:
    """A canonical IP usable both as a throttle key and as a Postgres `inet`.

    Scoped IPv6 (`fe80::1%eth0`) is refused: Postgres rejects a zone id. An
    IPv4-mapped IPv6 address is normalised to IPv4 so one visitor cannot split
    their quota across two keys.
    """
    if not raw or "%" in raw:
        return None
    try:
        parsed = ipaddress.ip_address(raw)
    except ValueError:
        return None
    if isinstance(parsed, ipaddress.IPv6Address) and parsed.ipv4_mapped is not None:
        return str(parsed.ipv4_mapped)
    return str(parsed)


def _verified(request: Request) -> str | None:
    """The proxy-supplied address, only with the right secret and a valid IP."""
    secret = os.environ.get("WEB_PROXY_SECRET", "")
    supplied_secret = request.headers.get(_HEADER_SECRET, "")
    if not secret or not hmac.compare_digest(
        supplied_secret.encode("utf-8"), secret.encode("utf-8")
    ):
        return None
    return _canonical_ip(request.headers.get(_HEADER_ADDRESS, "").strip())


def client_address(request: Request) -> str:
    """The visitor's address for throttling, or the connecting address."""
    connected = (request.client.host if request.client else "") or "unknown"
    return _verified(request) or connected


def client_ip(request: Request) -> str | None:
    """A valid IP for an audit row, or None when there is none.

    `client_address` falls back to a label like `"testclient"` so a throttle has
    a key; `security_events` writes the value to an `inet` column, which accepts
    only a real address.
    """
    verified = _verified(request)
    candidate = verified or (request.client.host if request.client else None)
    return _canonical_ip(candidate) if candidate else None
