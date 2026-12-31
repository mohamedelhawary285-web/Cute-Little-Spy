"""The sign-in proxy against the real local GoTrue (spec 001 T054; FR-016,
FR-019, FR-020, SC-010; contracts/http-api.md §2.2).

Seeded accounts sign in with the local-only seed credential
(`supabase/seed.sql`). Each test uses an origin of its own, and removes the
throttle rows it caused, so a failure counted here never refuses a later run.
"""

from __future__ import annotations

import ipaddress
import os
import random
import statistics
import time
import uuid

import asyncpg
import httpx
import pytest

from _gotrue import require_gotrue
from api.security import security_events, throttle

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)
SEED_PASSWORD = "local-dev-password"
SEED_USER = "viewer@globex.example"


def _origin() -> str:
    return str(ipaddress.ip_address("2001:db8::") + random.getrandbits(64))


@pytest.fixture
async def api(jwks, monkeypatch):
    """`api(path, body, origin)` against the app with GoTrue wired in."""
    require_gotrue(monkeypatch)
    from api.main import create_app

    app = create_app()
    touched: list[tuple[str, str]] = []

    async def _post(path: str, body: dict, origin: str) -> httpx.Response:
        if "email" in body:
            touched.append((body["email"], origin))
        transport = httpx.ASGITransport(app=app, client=(origin, 50000))
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as c:
            return await c.post(path, json=body)

    yield _post

    await security_events.drain()
    conn = await asyncpg.connect(ADMIN_DSN)
    try:
        keys = [throttle.email_key(e) for e, _ in touched]
        keys += [throttle.origin_key(o) for _, o in touched]
        await conn.execute(
            "delete from public.auth_throttle where key_hash = any($1::bytea[])", keys
        )
        await conn.execute(
            "delete from public.auth_throttle_pairs where origin_hash = any($1::bytea[])",
            [throttle.origin_key(o) for _, o in touched],
        )
    finally:
        await conn.close()


async def test_wrong_password_and_unknown_address_get_one_body(
    api, problem_json
) -> None:
    origin = _origin()
    ghost = f"nobody-{uuid.uuid4().hex[:8]}@nowhere.example"
    wrong = problem_json(
        await api("/auth/sign-in", {"email": SEED_USER, "password": "not-it"}, origin),
        401,
        "unauthenticated",
        must_not_contain=[SEED_USER],
    )
    unknown = problem_json(
        await api("/auth/sign-in", {"email": ghost, "password": "not-it"}, origin),
        401,
        "unauthenticated",
        must_not_contain=[ghost],
    )
    wrong.pop("instance"), unknown.pop("instance")
    assert wrong == unknown


async def test_redirect_outside_the_allow_list_is_refused(api, problem_json) -> None:
    for target in (
        "https://evil.example/auth/callback",
        "http://localhost:3000/auth/callback/../../steal",
        "https://littlecutespy.app.evil.example/auth/callback",
        "http://localhost:3000/",
    ):
        problem_json(
            await api(
                "/auth/magic-link",
                {"email": SEED_USER, "redirect_to": target},
                _origin(),
            ),
            400,
            "redirect_not_allowed",
        )


async def test_a_sign_in_link_needs_no_callback_address(api) -> None:
    """The emails open our own page (spec 002 R3), so the web sends none."""
    ghost = f"nobody-{uuid.uuid4().hex[:8]}@nowhere.example"
    a = await api("/auth/magic-link", {"email": ghost}, _origin())
    assert a.status_code == 204 and a.content == b"", a.text


async def test_password_reset_answers_204_whether_or_not_the_address_exists(
    api,
) -> None:
    origin = _origin()
    ghost = f"nobody-{uuid.uuid4().hex[:8]}@nowhere.example"
    a = await api("/auth/password-reset", {"email": ghost}, origin)
    assert a.status_code == 204 and a.content == b""


async def test_validation_never_echoes_the_password(api, problem_json) -> None:
    secret = f"pw-{uuid.uuid4().hex}"
    body = problem_json(
        await api(
            "/auth/sign-in", {"email": "not-an-address", "password": secret}, _origin()
        ),
        422,
        "validation_failed",
        must_not_contain=[secret, "not-an-address"],
    )
    assert body["errors"] and all("input" not in e for e in body["errors"])


async def test_sign_in_returns_a_usable_session_and_records_its_strength(api) -> None:
    resp = await api(
        "/auth/sign-in", {"email": SEED_USER, "password": SEED_PASSWORD}, _origin()
    )
    assert resp.status_code == 200, resp.text
    session = resp.json()
    assert set(session) == {
        "access_token",
        "refresh_token",
        "expires_in",
        "token_type",
        "user",
    }
    assert SEED_USER not in resp.text

    # Usable: the identity provider accepts the token it issued.
    url, key = require_gotrue(pytest.MonkeyPatch())
    who = httpx.get(
        f"{url}/auth/v1/user",
        headers={"apikey": key, "Authorization": f"Bearer {session['access_token']}"},
    )
    assert who.status_code == 200 and who.json()["id"] == session["user"]["id"]

    await security_events.drain()
    conn = await asyncpg.connect(ADMIN_DSN)
    try:
        row = await conn.fetchrow(
            "select actor_id, metadata, row_to_json(p)::text as whole"
            " from public.platform_audit_log p"
            " where action = 'session.started' and actor_id = $1"
            " order by id desc limit 1",
            uuid.UUID(session["user"]["id"]),
        )
    finally:
        await conn.close()
    assert row is not None, "no session.started row was written"
    assert '"aal"' in row["metadata"] and "aal1" in row["metadata"]
    assert "@" not in row["whole"], "the audit row carries an address"


async def test_sign_in_median_is_under_one_second(api) -> None:
    """SC-010: 50 sign-ins, median under one second, end to end through the
    proxy (throttle consult, GoTrue grant, response)."""
    origin = _origin()
    timings = []
    for _ in range(50):
        started = time.perf_counter()
        resp = await api(
            "/auth/sign-in", {"email": SEED_USER, "password": SEED_PASSWORD}, origin
        )
        timings.append(time.perf_counter() - started)
        assert resp.status_code == 200, resp.text
    assert statistics.median(timings) < 1.0, f"median {statistics.median(timings):.3f}s"
