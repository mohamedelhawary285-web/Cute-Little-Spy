"""The visitor's address behind the web proxy (spec 002 T004, R2; FR-021b).

With sign-in running on the web server (R1), the API's own `request.client.host`
is the web container. Without a verified pass-through, every visitor would share
one sign-in limit -- twenty people signing in within an hour would lock out the
twenty-first. The web sends `X-Client-Address` with `X-Web-Proxy-Secret`; the
API honours it only when the secret matches in constant time and the value is a
valid IP address, and otherwise falls back to the connecting address.

`X-Forwarded-For` from a visitor is never trusted, and the header is never
logged. All three consumers (the auth throttle, the security-event audit writer
and the blanket rate limiter) use this one helper.
"""

from __future__ import annotations

import pytest
from starlette.requests import Request

SECRET = "proxy-shared-secret"


def _request(
    headers: dict[str, str] | None = None, *, host: str = "10.0.0.5"
) -> Request:
    raw = [
        (name.lower().encode("latin-1"), value.encode("latin-1"))
        for name, value in (headers or {}).items()
    ]
    return Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/auth/sign-in",
            "headers": raw,
            "client": (host, 50000),
            "scheme": "http",
            "server": ("testserver", 80),
            "query_string": b"",
        }
    )


@pytest.fixture
def proxy_secret(monkeypatch) -> None:
    monkeypatch.setenv("WEB_PROXY_SECRET", SECRET)


def test_right_secret_uses_the_visitor_address(proxy_secret) -> None:
    from api.security.client_address import client_address, client_ip

    request = _request(
        {"X-Web-Proxy-Secret": SECRET, "X-Client-Address": "203.0.113.7"}
    )
    assert client_address(request) == "203.0.113.7"
    assert client_ip(request) == "203.0.113.7"


def test_wrong_secret_ignores_the_supplied_address(proxy_secret) -> None:
    from api.security.client_address import client_address, client_ip

    for supplied in ("", "wrong", "proxy-shared-secret "):
        request = _request(
            {"X-Web-Proxy-Secret": supplied, "X-Client-Address": "203.0.113.7"}
        )
        assert client_address(request) == "10.0.0.5"
        assert client_ip(request) == "10.0.0.5"


def test_ipv4_mapped_ipv6_is_one_visitor(proxy_secret) -> None:
    from api.security.client_address import client_address, client_ip

    request = _request(
        {"X-Web-Proxy-Secret": SECRET, "X-Client-Address": "::ffff:203.0.113.7"}
    )
    assert client_address(request) == "203.0.113.7"
    assert client_ip(request) == "203.0.113.7"


def test_no_secret_set_ignores_the_supplied_address(monkeypatch) -> None:
    from api.security.client_address import client_address, client_ip

    monkeypatch.delenv("WEB_PROXY_SECRET", raising=False)
    request = _request(
        {"X-Web-Proxy-Secret": SECRET, "X-Client-Address": "203.0.113.7"}
    )
    assert client_address(request) == "10.0.0.5"
    assert client_ip(request) == "10.0.0.5"


def test_invalid_address_falls_back_to_the_connecting_address(proxy_secret) -> None:
    from api.security.client_address import client_address, client_ip

    for bad in (
        "",
        "not-an-ip",
        "203.0.113.7:443",
        "203.0.113.7, 198.51.100.2",
        "fe80::1%eth0",  # Postgres inet rejects a zone id
    ):
        request = _request(
            {"X-Web-Proxy-Secret": SECRET, "X-Client-Address": bad}
        )
        assert client_address(request) == "10.0.0.5", bad
        assert client_ip(request) == "10.0.0.5", bad

    # A non-IP connecting address (the ASGI test client) yields no audit IP.
    request = _request(
        {"X-Web-Proxy-Secret": SECRET, "X-Client-Address": "bad"}, host="testclient"
    )
    assert client_ip(request) is None


async def test_two_visitors_behind_one_web_server_get_separate_limits(
    proxy_secret, monkeypatch
) -> None:
    """Two visitors through the same web container must not share a quota."""
    from api import main
    from api.routers import auth
    from api.security.client_address import client_address as visitor_address
    from api.security import throttle

    main._hits.clear()
    headers = {"X-Web-Proxy-Secret": SECRET}
    a = _request({**headers, "X-Client-Address": "203.0.113.7"})
    b = _request({**headers, "X-Client-Address": "203.0.113.8"})

    # The auth proxy and the blanket limiter both read the visitor's address,
    # not the web server's.
    assert auth._origin(a) == "203.0.113.7"
    assert auth._origin(b) == "203.0.113.8"
    assert throttle.origin_key(auth._origin(a)) != throttle.origin_key(auth._origin(b))

    async def allow(_request: Request):
        from starlette.responses import Response

        return Response(status_code=204)

    for _ in range(main.RATE_LIMIT_PER_MINUTE):
        assert await main._rate_limit(a, allow) is not None
    # A's quota is spent, but B behind the same web server still has its own.
    assert (await main._rate_limit(a, allow)).status_code == 429
    assert (await main._rate_limit(b, allow)).status_code == 204
    assert sorted(main._hits) == ["203.0.113.7", "203.0.113.8"]
    assert visitor_address(a) == "203.0.113.7"
    main._hits.clear()
