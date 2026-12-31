"""Pytest fixtures for the FastAPI authorization pipeline (spec 001, task T004).

The two things this file gets right on purpose
----------------------------------------------
**1. The session is a real transaction.** `set local` and
``set_config(..., is_local => true)`` last until the end of the *current
transaction*. asyncpg autocommits a bare ``execute``, so each statement ends
its own implicit transaction and both settings are discarded before the next
query runs. An earlier draft did exactly that, and every RLS assertion would
have passed without a single policy being evaluated. Here the claims and the
role are set inside one explicit transaction that spans the test and is rolled
back afterwards.

**2. The connection is not a superuser.** RLS is not applied to a table's owner
and is bypassed outright by ``BYPASSRLS``, so a suite connected as ``postgres``
cannot fail an isolation test. `db_session` asserts it is running as a role with
neither property before it yields, so pointing the suite at the wrong DSN is a
loud error rather than a silent green.

Fixtures
--------
``db_session``   an RLS-scoped asyncpg connection in a rolled-back transaction
``set_claims``   installs ``request.jwt.claims`` and the ``authenticated`` role
``signing_key``  session-scoped RSA keypair standing in for the project's keys
``jwks``         the public half, in JWKS form, for ``current_user()`` to verify
``token_factory`` builds an RS256 bearer token for a given user id
``client``       httpx client against the app factory
``problem_json`` asserts an RFC 9457 response, including what must NOT be in it
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from typing import Any, Callable

import pytest
from _secret_watch import SecretWatch

# The api_user credentials are runtime-supplied: `create_api_user.sql` (P0.9)
# takes the password as a parameter so it never enters the change history.
# The fallback is the local stack's conventional port with a local-only
# password - the one `create_api_user.sql` was run with on this machine - and
# the assertions in `db_session` are what actually keep the suite honest,
# whatever DSN is used.
DEFAULT_DSN = "postgresql://api_user:local_dev_password@localhost:54322/postgres"

TEST_KID = "spec-001-test-key"


@pytest.fixture(autouse=True)
def secret_watch(monkeypatch):
    """No test may put an invitation secret in an answer or a log (SC-007)."""
    watch, root, ours = SecretWatch(), logging.getLogger(), logging.getLogger("api")
    watch.install(monkeypatch)
    level = ours.level
    root.addHandler(watch)
    ours.setLevel(logging.DEBUG)
    yield watch
    root.removeHandler(watch)
    ours.setLevel(level)
    assert not watch.leaks(), watch.leaks()


@pytest.fixture(autouse=True)
def isolated_rate_limit():
    """Give every test a fresh blanket rate-limit window.

    ``api.main._hits`` is module-level, keyed on the client address, and every
    test client shares one address -- so without this the whole suite draws on
    a single 600-per-minute quota. That passes on a slow machine and fails on
    a fast one: CI ran the suite in six minutes and every request after the
    600th in a rolling minute came back 429, failing tests that never meant to
    exercise the limiter. It is the same cross-test leak ``isolated_pool``
    closes for the connection pool. The limiter itself is unchanged; its own
    tests (``test_api_rate_limiter``, ``test_api_middleware_order``) still
    drive it past the cap within a single test.
    """
    from api import main

    main._hits.clear()
    yield
    main._hits.clear()


@pytest.fixture(autouse=True)
async def isolated_pool():
    """Close and reset ``api.db._pool`` around every test.

    ``api/db.py`` holds the pool in a module-level ``_pool``, and
    pytest-asyncio creates a fresh event loop per test. An asyncpg pool is
    bound to the loop that created it, so a pool left over from the previous
    test belongs to a loop that no longer exists: every test after the first
    inherits dead shared state and fails with ``Event loop is closed`` or
    ``another operation is in progress`` — each test passing in isolation and
    failing in the suite, which is exactly the symptom this suite showed
    before this fixture existed.

    The close runs AFTER the test, inside the same loop that created the pool —
    the only place an ``await`` on the pool's transport is legal. The
    before-test close is defensive (a test that dies mid-request could leave a
    pool behind from a loop already gone, where awaiting its close would be
    meaningless), so it tolerates any failure and resets the module state
    instead. The app's own shutdown path (``api.main``) closes the same pool;
    this fixture exists for the test loop lifecycle, not to replace it.
    """
    from api import db

    try:
        await db.close_pool()
    except Exception:
        db._pool = None
    yield
    await db.close_pool()


@pytest.fixture(scope="session")
def signing_key():
    """An RSA keypair for the lifetime of the test session.

    Asymmetric on purpose. The project signs with asymmetric keys and the API
    verifies against the project JWKS (D19), so a symmetric HS256 token proves
    nothing about `current_user()` — and a verifier willing to accept one would
    have an algorithm-confusion hole. Generating a throwaway keypair keeps the
    tests offline without weakening what they exercise.
    """
    from cryptography.hazmat.primitives.asymmetric import rsa

    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture(scope="session")
def jwks(signing_key) -> dict[str, Any]:
    """The public half of `signing_key`, shaped like a project JWKS document."""
    import jwt

    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(signing_key.public_key()))
    jwk.update({"kid": TEST_KID, "use": "sig", "alg": "RS256"})
    return {"keys": [jwk]}


@pytest.fixture
async def db_session():
    """An RLS-scoped connection inside a transaction that is always rolled back.

    Every test therefore starts from the seeded state and leaves nothing behind,
    and `set_claims` has a transaction to install its settings into.
    """
    import asyncpg

    dsn = os.environ.get("SUPABASE_API_DB_URL", DEFAULT_DSN)
    # statement_cache_size=0 is required behind Supavisor in transaction mode
    # and is harmless against a direct connection, so the tests run the same
    # way in CI as in production.
    conn = await asyncpg.connect(dsn, statement_cache_size=0)
    try:
        role, is_super, bypass = await conn.fetchrow(
            """
            select current_user::text,
                   rolsuper,
                   rolbypassrls
              from pg_roles
             where rolname = current_user
            """
        )
        assert not is_super, (
            f"refusing to run: connected as superuser {role!r}. Row-level "
            "security is not enforced for a superuser, so every isolation "
            "assertion would pass without engaging a policy. Point "
            "SUPABASE_API_DB_URL at api_user."
        )
        assert not bypass, (
            f"refusing to run: {role!r} holds BYPASSRLS (FR-052 forbids it on "
            "any application role)."
        )

        # RLS is also not enforced against a table's OWNER, so a suite connected as
        # the role that owns the application tables would pass every isolation
        # assertion without a policy ever being consulted — the same silent green
        # the superuser check above guards against. Refuse that too.
        owns_tables = await conn.fetchval(
            """
            select exists (
              select 1
                from pg_class c
                join pg_namespace n on n.oid = c.relnamespace
               where n.nspname = 'public'
                 and c.relkind = 'r'
                 and c.relowner = (select oid from pg_roles where rolname = current_user)
            )
            """
        )
        assert not owns_tables, (
            f"refusing to run: {role!r} owns application tables in public, and RLS "
            "is not enforced for a table's owner. Point SUPABASE_API_DB_URL at "
            "api_user."
        )

        tx = conn.transaction()
        await tx.start()
        try:
            yield conn
        finally:
            await tx.rollback()
    finally:
        await conn.close()


@pytest.fixture
def set_claims(db_session) -> Callable[..., Any]:
    """Make the open transaction act as one person.

    Usage::

        await set_claims(user_id=alice)

    `sub` carries the user's **UUID**: `app.current_uid()` reads it as a uuid,
    so an email there fails the cast at the first policy check. The role switch
    is last and is what engages RLS for the rest of the transaction.
    """

    async def _set(
        *,
        user_id: uuid.UUID | str,
        email: str | None = None,
        aal: str = "aal1",
        extra: dict[str, Any] | None = None,
    ) -> None:
        claims: dict[str, Any] = {
            "sub": str(user_id),
            "role": "authenticated",
            "aal": aal,
        }
        if email:
            claims["email"] = email
        if extra:
            claims.update(extra)

        await db_session.execute(
            "select set_config('request.jwt.claims', $1, true)",
            json.dumps(claims),
        )
        await db_session.execute("set local role authenticated")

        # Prove the switch took effect. If this ever fails, the transaction
        # above was lost and the suite would have been reporting false passes.
        who = await db_session.fetchval("select current_user::text")
        assert who == "authenticated", (
            f"expected to be acting as 'authenticated', got {who!r} — the "
            "session is not inside a transaction, so SET LOCAL was discarded."
        )

    return _set


@pytest.fixture
def token_factory(signing_key) -> Callable[..., str]:
    """Build an RS256 bearer token carrying identity only.

    Identity only, per D19: `sub`, `email` and `aal`. Membership and role are
    never claims — `active_tenant()` reads them from the database on every
    request (D52), so a token that carried them would be testing the wrong
    thing.
    """
    import jwt

    def _make(
        *,
        user_id: uuid.UUID | str,
        email: str | None = None,
        aal: str = "aal1",
        kid: str = TEST_KID,
        expires_in: int = 3600,
    ) -> str:
        import time

        now = int(time.time())
        payload: dict[str, Any] = {
            "sub": str(user_id),
            "role": "authenticated",
            # The issuer's access tokens carry `aud: "authenticated"`, and
            # the API verifies it. A test token without the claim is not the
            # token a deployment sends, and it is what let a decode that
            # refused every `aud`-bearing token pass the whole suite.
            "aud": "authenticated",
            "aal": aal,
            "iat": now,
            "exp": now + expires_in,
        }
        if email:
            payload["email"] = email
        return jwt.encode(payload, signing_key, algorithm="RS256", headers={"kid": kid})

    return _make


@pytest.fixture
async def client(jwks):
    """An httpx client against the FastAPI app factory.

    The import is inside the fixture deliberately. At module scope it would run
    during collection, so until `apps/api/src/api/main.py` exists (T027) *every*
    test in the suite would error at import time, including those that touch
    nothing but the database.
    """
    from httpx import ASGITransport, AsyncClient

    from api.main import create_app  # noqa: PLC0415 — see docstring

    app = create_app()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as ac:
        yield ac


@pytest.fixture
def problem_json() -> Callable[..., dict[str, Any]]:
    """Assert an RFC 9457 `application/problem+json` response, and return it.

    ``must_not_contain`` is the part that matters. A refusal must not disclose
    anything about what was refused, and the only way to check that is to pass
    in the specific strings that would constitute a leak — the other tenant's
    id, its name, the address that was probed, the token. Searching the body
    for the word "tenant" instead, as an earlier draft did, cannot detect any
    of those and gives false assurance.

    Usage::

        body = problem_json(
            response, 404, "not_found",
            must_not_contain=[str(other_tenant_id), "Acme", probed_email],
        )
    """

    def _assert(
        response,
        expected_status: int,
        expected_slug: str | None = None,
        *,
        must_not_contain: list[str] | None = None,
    ) -> dict[str, Any]:
        assert response.status_code == expected_status, (
            f"expected {expected_status}, got {response.status_code}: "
            f"{response.text}"
        )

        content_type = response.headers.get("content-type", "")
        assert (
            "application/problem+json" in content_type
        ), f"expected application/problem+json, got {content_type!r}"

        body = response.json()
        for field in ("type", "title", "status", "instance"):
            assert field in body, f"problem document is missing {field!r}"
        assert body["status"] == expected_status, (
            f"body status {body['status']} disagrees with HTTP "
            f"{response.status_code}"
        )
        if expected_slug is not None:
            assert (
                body["type"] == f"/problems/{expected_slug}"
            ), f"expected /problems/{expected_slug}, got {body['type']!r}"

        if must_not_contain:
            # Search the decoded strings — every key and every string value,
            # recursively — not the JSON-serialised body. Serialisation escapes
            # characters (a quote, a backslash, a non-ASCII letter), so a secret
            # containing one could slip past a substring check against the encoded
            # text while sitting in plain sight in a decoded field.
            def _strings(node: Any):
                if isinstance(node, dict):
                    for key, value in node.items():
                        yield key
                        yield from _strings(value)
                elif isinstance(node, list):
                    for item in node:
                        yield from _strings(item)
                elif isinstance(node, str):
                    yield node

            haystack = list(_strings(body))
            for secret in must_not_contain:
                leaked = next((s for s in haystack if secret in s), None)
                assert (
                    leaked is None
                ), f"problem document leaks {secret!r} in field value {leaked!r}"

        return body

    return _assert
