"""`POST /auth/confirm`: the link of a sign-in or password email (spec 002 T019;
R3, R9; FR-006, FR-007, FR-008; contracts/http-api.md).

The first half runs against the real local GoTrue, with links written straight
into its tables: no email is sent, and a link can be made two hours old. The
second half replaces GoTrue with an httpx transport, because what it proves is
the API's own counting, and a real provider has limits of its own.

Every test uses its own origin and removes the counter rows it caused.
"""

from __future__ import annotations

import base64
import datetime as dt
import ipaddress
import logging
import os
import random
import re
import secrets
import uuid
from pathlib import Path

import asyncpg
import httpx
import pytest
from _gotrue import require_gotrue
from api.routers import auth
from api.security import security_events, throttle

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)
SEED_USER = "viewer@globex.example"
TEMPLATES = Path(__file__).resolve().parents[3] / "supabase" / "templates"
KINDS = ("email", "recovery")

#: Token-shaped, built at runtime so no scanner reads a JWT into this file.
_FAKE_TOKEN = ".".join(
    ["h", base64.urlsafe_b64encode(b'{"aal":"aal1"}').decode().rstrip("="), "s"]
)


def _origin() -> str:
    return str(ipaddress.ip_address("2001:db8::") + random.getrandbits(64))


@pytest.fixture
async def op():
    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        yield conn
    finally:
        await conn.close()


@pytest.fixture
async def confirm(jwks, op):
    """`confirm(token_hash, kind, origin)` against the app, plus cleanup."""
    from api.main import create_app

    app = create_app()
    origins: list[str] = []

    async def _call(token_hash: str, kind: str, origin: str) -> httpx.Response:
        origins.append(origin)
        transport = httpx.ASGITransport(app=app, client=(origin, 50000))
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as c:
            return await c.post(
                "/auth/confirm", json={"token_hash": token_hash, "type": kind}
            )

    yield _call

    await security_events.drain()
    await op.execute(
        "delete from public.auth_throttle where key_hash = any($1::bytea[])",
        [throttle.origin_key(o) for o in origins],
    )


async def _link(op, sent_ago: dt.timedelta = dt.timedelta()) -> str:
    """A link for the seeded viewer, as GoTrue stores one it has emailed."""
    token_hash = secrets.token_hex(28)
    uid = await op.fetchval("select id from auth.users where email = $1", SEED_USER)
    async with op.transaction():
        await op.execute("delete from auth.one_time_tokens where user_id = $1", uid)
        await op.execute(
            "insert into auth.one_time_tokens"
            " (id, user_id, token_type, token_hash, relates_to)"
            " values (gen_random_uuid(), $1, 'recovery_token', $2, $3)",
            uid,
            token_hash,
            SEED_USER,
        )
        await op.execute(
            "update auth.users set recovery_token = $2,"
            " recovery_sent_at = now() - $3::interval where id = $1",
            uid,
            token_hash,
            sent_ago,
        )
    return token_hash


async def _failures(op, origin: str) -> int:
    return (
        await op.fetchval(
            "select coalesce(sum(failure_count), 0)::int from public.auth_throttle"
            " where scope = 'origin' and key_hash = $1",
            throttle.origin_key(origin),
        )
        or 0
    )


async def _last_event_id(op) -> int:
    # Outcomes are written after the response: wait for the earlier ones.
    await security_events.drain()
    return await op.fetchval(
        "select coalesce(max(id), 0) from public.platform_audit_log"
    )


async def _events_after(op, last: int) -> list[asyncpg.Record]:
    await security_events.drain()
    return await op.fetch(
        "select action, actor_id, metadata::text as metadata,"
        " row_to_json(p)::text as whole from public.platform_audit_log p"
        " where id > $1 and action in ('session.started', 'session.refused')"
        " order by id",
        last,
    )


# ---------------------------------------------------------------------------
# Real GoTrue
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("kind", KINDS)
async def test_a_fresh_link_gives_the_same_session_as_a_password(
    confirm, op, monkeypatch, kind
) -> None:
    url, key = require_gotrue(monkeypatch)
    origin = _origin()
    last = await _last_event_id(op)
    resp = await confirm(await _link(op), kind, origin)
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

    who = httpx.get(
        f"{url}/auth/v1/user",
        headers={"apikey": key, "Authorization": f"Bearer {session['access_token']}"},
    )
    assert who.status_code == 200 and who.json()["email"] == SEED_USER

    assert await _failures(op, origin) == 0, "a success used up an attempt"
    (event,) = await _events_after(op, last)
    assert event["action"] == "session.started"
    assert str(event["actor_id"]) == session["user"]["id"]
    assert '"aal"' in event["metadata"]


@pytest.mark.parametrize("kind", KINDS)
async def test_used_old_and_unknown_links_are_answered_alike(
    confirm, op, monkeypatch, problem_json, kind
) -> None:
    require_gotrue(monkeypatch)
    origin = _origin()

    used = await _link(op)
    assert (await confirm(used, kind, origin)).status_code == 200
    last = await _last_event_id(op)

    answers = [await confirm(used, kind, origin)]
    old = await _link(op, sent_ago=dt.timedelta(hours=1, minutes=1))
    answers.append(await confirm(old, kind, origin))
    unknown = secrets.token_hex(28)
    answers.append(await confirm(unknown, kind, origin))

    bodies = []
    for resp, token_hash in zip(answers, (used, old, unknown), strict=True):
        body = problem_json(
            resp, 401, "unauthenticated", must_not_contain=[token_hash, SEED_USER]
        )
        body.pop("instance")
        bodies.append(body)
    assert bodies[0] == bodies[1] == bodies[2]

    assert await _failures(op, origin) == 3
    events = await _events_after(op, last)
    assert [e["action"] for e in events] == ["session.refused"] * 3
    for event in events:
        assert "invalid_credentials" in event["metadata"]
        assert "@" not in event["whole"]
        for token_hash in (used, old, unknown):
            assert token_hash not in event["whole"]


# ---------------------------------------------------------------------------
# The API's own rules, with GoTrue replaced
# ---------------------------------------------------------------------------


@pytest.fixture
def provider(monkeypatch):
    """A stand-in for GoTrue: `provider["status"]` is its next answer."""
    monkeypatch.setenv("API_AUTH_URL", "http://gotrue.invalid")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "test-publishable-key")
    state: dict = {"status": 200, "calls": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        state["calls"] += 1
        if state["status"] == "down":
            raise httpx.ConnectError("refused", request=request)
        if state["status"] != 200:
            return httpx.Response(state["status"], json={"error_code": "otp_expired"})
        return httpx.Response(
            200,
            json={
                "access_token": _FAKE_TOKEN,
                "refresh_token": "r",
                "expires_in": 3600,
                "token_type": "bearer",
                "user": {"id": str(state["user"])},
            },
        )

    monkeypatch.setattr(auth, "transport", httpx.MockTransport(handler))
    return state


async def _use_up(op, origin: str, count: int) -> None:
    await op.execute(
        "insert into public.auth_throttle"
        " (scope, key_hash, window_start, failure_count, last_failure_at)"
        " values ('origin', $1, date_trunc('hour', now()), $2, now())",
        throttle.origin_key(origin),
        count,
    )


async def test_failures_are_limited_per_visitor(
    confirm, op, provider, problem_json
) -> None:
    provider["status"] = 403
    busy, other = _origin(), _origin()
    await _use_up(op, busy, throttle.ORIGIN_FAILURE_LIMIT - 1)

    # The hundredth failure is still answered; the next try is not made.
    problem_json(await confirm("a" * 56, "email", busy), 401, "unauthenticated")
    last = await _last_event_id(op)
    refused = await confirm("a" * 56, "email", busy)
    problem_json(refused, 429, "rate_limited")
    assert 1 <= int(refused.headers["retry-after"]) <= 3600
    assert provider["calls"] == 1, "a refused attempt reached the provider"
    (event,) = await _events_after(op, last)
    assert event["action"] == "session.refused" and "rate_limited" in event["metadata"]

    # Another visitor is not affected.
    problem_json(await confirm("a" * 56, "email", other), 401, "unauthenticated")


@pytest.mark.parametrize("answer", ["down", 500, 429])
async def test_a_provider_problem_is_not_the_visitors_failure(
    confirm, op, provider, answer
) -> None:
    provider["status"] = answer
    origin = _origin()
    last = await _last_event_id(op)
    resp = await confirm("b" * 56, "recovery", origin)
    # Never "this link no longer works": the link was not judged.
    assert resp.status_code == (429 if answer == 429 else 500), resp.text
    assert await _failures(op, origin) == 0
    (event,) = await _events_after(op, last)
    assert event["action"] == "session.refused"
    assert "invalid_credentials" not in event["metadata"]


@pytest.mark.parametrize(
    "kind", ["signup", "invite", "magiclink", "email_change", "", "EMAIL"]
)
async def test_only_the_two_link_types_are_accepted(
    confirm, provider, problem_json, kind
) -> None:
    secret = secrets.token_hex(28)
    problem_json(
        await confirm(secret, kind, _origin()),
        422,
        "validation_failed",
        must_not_contain=[secret],
    )
    assert provider["calls"] == 0


@pytest.mark.parametrize("status", [200, 403, 500, "down"])
async def test_nothing_secret_is_logged(confirm, op, provider, caplog, status) -> None:
    provider["status"] = status
    # A real account: `session.started` refers to one.
    provider["user"] = await op.fetchval(
        "select id from auth.users where email = $1", SEED_USER
    )
    token_hash = secrets.token_hex(28)
    with caplog.at_level(logging.DEBUG):
        resp = await confirm(token_hash, "email", _origin())
        await security_events.drain()
    assert resp.status_code in (200, 401, 500), resp.text
    # The test's own HTTP client logs the address it calls, never a body.
    logged = "\n".join(
        f"{record.getMessage()} {vars(record)}" for record in caplog.records
    )
    assert logged, "nothing was captured, so this proved nothing"
    assert token_hash not in logged
    assert _FAKE_TOKEN not in logged


# ---------------------------------------------------------------------------
# The emails that carry these links (R3)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("template", "kind"), [("magic-link.html", "email"), ("recovery.html", "recovery")]
)
def test_the_emails_link_to_our_own_page(template: str, kind: str) -> None:
    """Supabase's own address is used up by email scanners that open it."""
    html = (TEMPLATES / template).read_text(encoding="utf-8")
    links = [link.replace("&amp;", "&") for link in re.findall(r'href="([^"]+)"', html)]
    assert links == [
        f"{{{{ .SiteURL }}}}/{locale}/auth/confirm"
        f"?token_hash={{{{ .TokenHash }}}}&type={kind}"
        for locale in ("en", "ar")
    ]


async def test_a_link_works_even_when_the_attempt_cannot_be_given_back(
    confirm, provider, monkeypatch, caplog
) -> None:
    """The link is spent by then, so an error would leave the person without one."""
    real = throttle.own_transaction

    async def no_refund(sql: str, *args):
        if "refund" in sql:
            raise ConnectionError("the database went away")
        return await real(sql, *args)

    monkeypatch.setattr(throttle, "own_transaction", no_refund)
    provider.update(status=200, user=uuid.uuid4())
    resp = await confirm("c" * 56, "recovery", _origin())
    assert resp.status_code == 200, resp.text
    assert "could not be given back" in caplog.text
