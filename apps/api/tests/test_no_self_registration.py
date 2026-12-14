"""No one creates their own account, and no anonymous identity is issued
(spec 001 T052; FR-014, FR-015, SC-005).

Every self-service door the deployment exposes is tried -- GoTrue's own
endpoints with the publishable key a browser holds, and the API's proxy -- and
the number of accounts is counted before and after. Zero is the only answer.
Accounts arrive by invitation (spec 002) or from the operator.
"""

from __future__ import annotations

import ipaddress
import os
import random
import uuid

import asyncpg
import httpx

from _gotrue import require_gotrue
from api.security import security_events, throttle

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)


async def _accounts(conn: asyncpg.Connection, since, newcomer: str) -> tuple[int, int]:
    """Accounts this test could have created: the newcomer's address, and any
    anonymous identity minted since it started. Counted narrowly, not as a
    table total, because the local database is shared with other test runs
    that legitimately create accounts of their own."""
    return tuple(
        await conn.fetchrow(
            "select count(*) filter (where email = $2),"
            " count(*) filter (where is_anonymous and created_at >= $1)"
            " from auth.users",
            since,
            newcomer,
        )
    )


async def test_no_self_service_route_creates_an_account(jwks, monkeypatch) -> None:
    url, key = require_gotrue(monkeypatch)
    newcomer = f"newcomer-{uuid.uuid4().hex[:10]}@self.example"
    origin = str(ipaddress.ip_address("2001:db8::") + random.getrandbits(64))
    headers = {"apikey": key}

    conn = await asyncpg.connect(ADMIN_DSN)
    try:
        since = await conn.fetchval("select now()")
        before = await _accounts(conn, since, newcomer)
        assert before == (0, 0)

        # GoTrue directly, as any browser holding the publishable key could.
        attempts = {
            "signup with a password": httpx.post(
                f"{url}/auth/v1/signup",
                headers=headers,
                json={"email": newcomer, "password": "a-perfectly-long-password-1"},
            ),
            "anonymous sign-in": httpx.post(
                f"{url}/auth/v1/signup", headers=headers, json={}
            ),
            "one-time link creating a user": httpx.post(
                f"{url}/auth/v1/otp",
                headers=headers,
                json={"email": newcomer, "create_user": True},
            ),
            "invite without the service role": httpx.post(
                f"{url}/auth/v1/invite", headers=headers, json={"email": newcomer}
            ),
        }
        for door, resp in attempts.items():
            assert resp.status_code >= 400, f"{door} answered {resp.status_code}"
            assert "access_token" not in resp.text, f"{door} issued a session"

        # The API's proxy: both answer 204 (FR-021c) and must create nothing.
        from api.main import create_app

        app = create_app()
        transport = httpx.ASGITransport(app=app, client=(origin, 50000))
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as c:
            link = await c.post(
                "/auth/magic-link",
                json={
                    "email": newcomer,
                    "redirect_to": "http://localhost:3000/auth/callback",
                },
            )
            reset = await c.post("/auth/password-reset", json={"email": newcomer})
            signin = await c.post(
                "/auth/sign-in",
                json={"email": newcomer, "password": "a-perfectly-long-password-1"},
            )
        assert link.status_code == 204 and reset.status_code == 204
        assert signin.status_code == 401

        after = await _accounts(conn, since, newcomer)
        assert after == before, f"accounts went from {before} to {after}"
        assert (
            await conn.fetchval(
                "select count(*) from auth.users where email = $1", newcomer
            )
            == 0
        )
    finally:
        await security_events.drain()
        await conn.execute(
            "delete from public.auth_throttle where key_hash = any($1::bytea[])",
            [throttle.email_key(newcomer), throttle.origin_key(origin)],
        )
        await conn.execute(
            "delete from public.auth_throttle_pairs where origin_hash = $1",
            throttle.origin_key(origin),
        )
        await conn.close()
