"""The sign-in throttle through `POST /auth/sign-in` (spec 001 T053; FR-021,
FR-021a, FR-021b, FR-021c, FR-021d, SC-013).

GoTrue is replaced by an httpx transport (`api.routers.auth.transport`): what is
under test is the API's counting, not the identity provider, and a real
provider would add its own per-IP limits to every assertion. The counters are
the real ones, in the real database, through the real security-definer
functions. Every test uses its own addresses and its own origin, so tests
neither share a counter nor depend on the hour they run in, and each removes
its counter rows afterwards (they hold digests only, never an address).

The escalating delay is recorded, not awaited: `throttle.sleep` is replaced, so
the test proves which delays were applied without spending 23 seconds on them.
"""

from __future__ import annotations

import base64
import ipaddress
import json
import os
import random
import uuid
from typing import Any

import asyncpg
import httpx
import pytest

from api.routers import auth
from api.security import security_events, throttle

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)

RIGHT = "the-right-password"

#: A token-SHAPED placeholder carrying only `{"aal": "aal1"}`, built at runtime
#: so a secret scanner does not read a JWT literal into a test fixture. It is
#: never verified: the route only reads `aal` from it.
_FAKE_TOKEN = ".".join(
    ["h", base64.urlsafe_b64encode(b'{"aal":"aal1"}').decode().rstrip("="), "s"]
)


def _fake_gotrue(known: dict[str, str]) -> httpx.MockTransport:
    """GoTrue's password grant: 200 for a known address and its password, and
    the SAME 400 for a wrong password and for an address with no account."""

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if known.get(body["email"]) == body["password"]:
            return httpx.Response(
                200,
                json={
                    "access_token": _FAKE_TOKEN,
                    "refresh_token": "r",
                    "expires_in": 3600,
                    "token_type": "bearer",
                    "user": {"id": str(uuid.uuid4())},
                },
            )
        return httpx.Response(
            400, json={"code": 400, "error_code": "invalid_credentials", "msg": "x"}
        )

    return httpx.MockTransport(handler)


def _origin() -> str:
    """A documentation-range address of its own for each test."""
    return str(ipaddress.ip_address("2001:db8::") + random.getrandbits(64))


@pytest.fixture
def delays(monkeypatch) -> list[int]:
    recorded: list[int] = []

    async def _record(seconds: float) -> None:
        recorded.append(int(seconds))

    monkeypatch.setattr(throttle, "sleep", _record)
    monkeypatch.setenv("API_AUTH_URL", "http://gotrue.invalid")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "test-publishable-key")
    return recorded


@pytest.fixture
async def sign_in(jwks, delays, monkeypatch):
    """`sign_in(email, password, origin)` against the app, plus cleanup."""
    from api.main import create_app

    app = create_app()
    used: list[tuple[str, str]] = []
    known: dict[str, str] = {}
    monkeypatch.setattr(auth, "transport", _fake_gotrue(known))

    async def _call(email: str, password: str, origin: str) -> httpx.Response:
        used.append((email, origin))
        transport = httpx.ASGITransport(app=app, client=(origin, 50000))
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as c:
            return await c.post(
                "/auth/sign-in", json={"email": email, "password": password}
            )

    _call.known = known  # type: ignore[attr-defined]
    yield _call

    await security_events.drain()
    conn = await asyncpg.connect(ADMIN_DSN)
    try:
        emails = [throttle.email_key(e) for e, _ in used]
        origins = [throttle.origin_key(o) for _, o in used]
        await conn.execute(
            "delete from public.auth_throttle where key_hash = any($1::bytea[])",
            emails + origins,
        )
        await conn.execute(
            "delete from public.auth_throttle_pairs where origin_hash = any($1::bytea[])",
            origins,
        )
    finally:
        await conn.close()


def _addr() -> str:
    return f"t-{uuid.uuid4().hex[:12]}@throttle.example"


def _same_but_instance(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return {k: v for k, v in a.items() if k != "instance"} == {
        k: v for k, v in b.items() if k != "instance"
    }


async def test_eleventh_attempt_is_refused_and_the_delay_escalates_after_the_fifth(
    sign_in, delays, problem_json
) -> None:
    email, origin = _addr(), _origin()
    sign_in.known[email] = RIGHT

    for _ in range(10):
        problem_json(await sign_in(email, "wrong", origin), 401, "unauthenticated")
    # No delay for the first five attempts; 1-2-4-8 after the fifth failure,
    # holding at 8.
    assert delays == [1, 2, 4, 8, 8]

    eleventh = await sign_in(email, RIGHT, origin)
    problem_json(eleventh, 429, "rate_limited", must_not_contain=[email])
    retry = int(eleventh.headers["Retry-After"])
    assert 1 <= retry <= 3600
    # Refused even with the right password: the cap is on the address.


async def test_no_response_reveals_whether_the_address_exists(
    sign_in, problem_json
) -> None:
    origin = _origin()
    real, ghost = _addr(), _addr()
    sign_in.known[real] = RIGHT

    real_401 = problem_json(
        await sign_in(real, "wrong", origin), 401, "unauthenticated"
    )
    ghost_401 = problem_json(
        await sign_in(ghost, "wrong", origin), 401, "unauthenticated"
    )
    assert _same_but_instance(real_401, ghost_401)

    for _ in range(9):
        await sign_in(real, "wrong", origin)
        await sign_in(ghost, "wrong", origin)
    real_429 = await sign_in(real, "wrong", origin)
    ghost_429 = await sign_in(ghost, "wrong", origin)
    a = problem_json(real_429, 429, "rate_limited", must_not_contain=[real])
    b = problem_json(ghost_429, 429, "rate_limited", must_not_contain=[ghost])
    assert _same_but_instance(a, b)
    assert real_429.headers.keys() == ghost_429.headers.keys()


async def test_twenty_first_distinct_address_from_one_origin_is_refused(
    sign_in, problem_json
) -> None:
    origin = _origin()
    for _ in range(20):
        problem_json(await sign_in(_addr(), "wrong", origin), 401, "unauthenticated")
    twenty_first = await sign_in(_addr(), "wrong", origin)
    problem_json(twenty_first, 429, "rate_limited")
    # Another origin is unaffected: the cap is per origin.
    problem_json(await sign_in(_addr(), "wrong", _origin()), 401, "unauthenticated")


async def test_a_shared_office_is_not_locked_out(sign_in, problem_json) -> None:
    """Twelve attempts across six addresses from one connection: a bad morning
    at a shared office, not an attack. None is refused (SC-013)."""
    origin = _origin()
    people = [_addr() for _ in range(6)]
    for person in people:
        sign_in.known[person] = RIGHT
    for person in people:
        problem_json(await sign_in(person, "typo", origin), 401, "unauthenticated")
        assert (await sign_in(person, RIGHT, origin)).status_code == 200


async def test_hundred_failures_from_one_origin_close_it(sign_in, problem_json) -> None:
    """The attempt cap, counted separately from the distinct-address cap: ten
    addresses (well under twenty) failing ten times each reach 100."""
    origin = _origin()
    for _ in range(10):
        email = _addr()
        for _ in range(10):
            problem_json(await sign_in(email, "wrong", origin), 401, "unauthenticated")
    problem_json(await sign_in(_addr(), "wrong", origin), 429, "rate_limited")


async def test_the_refusal_clears_by_itself(sign_in, problem_json) -> None:
    """No administrator, support request or reset (FR-021a): once the window
    the failures were counted in is over, the next attempt is admitted. The
    hour is simulated by moving this address's window back by one."""
    email, origin = _addr(), _origin()
    sign_in.known[email] = RIGHT
    for _ in range(10):
        await sign_in(email, "wrong", origin)
    problem_json(await sign_in(email, RIGHT, origin), 429, "rate_limited")

    conn = await asyncpg.connect(ADMIN_DSN)
    try:
        moved = await conn.execute(
            "update public.auth_throttle set window_start = window_start - interval '1 hour'"
            " where key_hash = any($1::bytea[])",
            [throttle.email_key(email), throttle.origin_key(origin)],
        )
    finally:
        await conn.close()
    assert moved == "UPDATE 2"
    assert (await sign_in(email, RIGHT, origin)).status_code == 200


async def test_no_counter_holds_an_address_or_an_origin_in_the_clear(sign_in) -> None:
    email, origin = _addr(), _origin()
    await sign_in(email, "wrong", origin)
    conn = await asyncpg.connect(ADMIN_DSN)
    try:
        rows = await conn.fetch(
            "select key_hash from public.auth_throttle where key_hash = any($1::bytea[])",
            [throttle.email_key(email), throttle.origin_key(origin)],
        )
        clear = await conn.fetchval(
            "select count(*) from public.auth_throttle"
            " where position($1::bytea in key_hash) > 0 or position($2::bytea in key_hash) > 0",
            email.encode(),
            origin.encode(),
        )
    finally:
        await conn.close()
    assert len(rows) == 2 and all(len(r["key_hash"]) == 32 for r in rows)
    assert clear == 0


async def test_a_concurrent_burst_is_not_admitted_past_the_cap(
    sign_in, monkeypatch, problem_json
) -> None:
    """Eleven wrong passwords at once, the provider slow to answer: every
    attempt is in flight before any failure could be recorded. The cap still
    holds -- at most ten reach the password check -- because each attempt
    reserves its slot atomically before the provider is called (0054)."""
    import asyncio

    calls = 0

    async def slow(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.5)
        return httpx.Response(400, json={"error_code": "invalid_credentials"})

    monkeypatch.setattr(auth, "transport", httpx.MockTransport(slow))
    email = _addr()
    # Distinct origins, so only the per-address cap is in play.
    responses = await asyncio.gather(
        *(sign_in(email, "wrong", _origin()) for _ in range(11))
    )
    statuses = sorted(r.status_code for r in responses)
    assert calls <= 10, f"{calls} attempts reached the password check"
    assert statuses.count(429) >= 1 and set(statuses) <= {401, 429}


async def test_a_right_password_signs_in_even_when_the_attempt_cannot_be_given_back(
    sign_in, monkeypatch, caplog
) -> None:
    """The password was right: an error would refuse a person who may come in."""
    real = throttle.own_transaction

    async def no_refund(sql: str, *args):
        if "refund" in sql:
            raise ConnectionError("the database went away")
        return await real(sql, *args)

    monkeypatch.setattr(throttle, "own_transaction", no_refund)
    email = _addr()
    sign_in.known[email] = RIGHT
    r = await sign_in(email, RIGHT, _origin())
    assert r.status_code == 200, r.text
    assert r.json()["access_token"] == _FAKE_TOKEN
    assert "could not be given back" in caplog.text
    assert email not in caplog.text
