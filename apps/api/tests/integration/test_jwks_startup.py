"""A29 regression: the startup JWKS source, and ES256 beside RS256.

Before A29 the API had no way to load keys outside a test fixture: nothing in
`apps/api/src` called `set_jwks`, `_load_jwks` never fetched, and there was no
JWKS URL anywhere -- so a deployed instance held an empty key set and answered
401 to every caller, valid token or not. The suite stayed green throughout,
because every integration test injects its own JWKS. These tests close that
hole: they exercise the loader itself rather than the fixture around it.

Offline by construction. The fetch path is driven through a stub transport
rather than a live issuer, so the suite keeps its no-network property.
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any

import pytest


def _ec_jwk(kid: str = "ec-test-1") -> tuple[Any, dict[str, Any]]:
    """An EC P-256 key and its public JWK -- the shape Supabase local serves."""
    import jwt
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    jwk = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(key.public_key()))
    jwk.update({"kid": kid, "use": "sig", "alg": "ES256"})
    return key, jwk


def test_an_ec_key_installs_instead_of_raising():
    """The exact defect A29 names: `set_jwks` fed every JWK to RSAAlgorithm.

    Supabase local signs ES256, so the old code did not merely reject the
    project's own key -- it raised on it. Installing one EC key must now
    succeed and must pair it with ES256, chosen from the KEY rather than from
    any token.
    """
    from api.deps.current_user import _jwks_cache, set_jwks

    _, jwk = _ec_jwk()
    set_jwks({"keys": [jwk]})

    entry = _jwks_cache["keys"]["ec-test-1"]
    assert (
        entry[1] == "ES256"
    ), f"expected ES256 from the key's kty/crv, got {entry[1]!r}"


def test_an_es256_token_verifies_end_to_end(monkeypatch):
    """ES256 alongside RS256, asserted through `_verify` rather than the library."""
    import jwt

    from api.deps.current_user import _verify, set_jwks

    key, jwk = _ec_jwk("ec-verify")
    set_jwks({"keys": [jwk]})

    user_id = uuid.uuid4()
    now = int(time.time())
    token = jwt.encode(
        {
            "sub": str(user_id),
            "aud": "authenticated",
            "iat": now,
            "exp": now + 300,
        },
        key,
        algorithm="ES256",
        headers={"kid": "ec-verify"},
    )

    class _Req:
        headers: dict[str, str] = {}

    caller = _verify(_Req(), token)
    assert str(caller.user_id) == str(user_id)


def test_the_key_not_the_token_decides_the_algorithm(signing_key):
    """Algorithm confusion is unrepresentable, not merely unlikely.

    The algorithm is pinned per `kid` from the INSTALLED KEY, so a token that
    arrives under a kid holding an EC key is checked as ES256 whatever it says
    about itself. Here an RS256 token is presented under exactly that kid: a
    verifier that trusted the token's own header would reach for RSA and might
    succeed; one that trusts the key refuses.

    (The more direct construction -- signing ES256 and relabelling the header
    ES512 -- is not buildable: PyJWT refuses to sign a P-256 key as ES512,
    because the curve and the algorithm must agree at signing time too.)
    """
    import jwt

    from api.deps.current_user import _verify, set_jwks

    _, ec_jwk = _ec_jwk("shared-kid")
    set_jwks({"keys": [ec_jwk]})

    now = int(time.time())
    rsa_token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "aud": "authenticated",
            "iat": now,
            "exp": now + 300,
        },
        signing_key,
        algorithm="RS256",
        headers={"kid": "shared-kid"},
    )

    class _Req:
        headers: dict[str, str] = {}

    with pytest.raises(Exception):
        _verify(_Req(), rsa_token)


def test_an_unusable_key_is_skipped_and_the_previous_set_survives():
    """A bad document at the issuer must not become an outage here."""
    from api.deps.current_user import _jwks_cache, jwks_ready, set_jwks

    _, good = _ec_jwk("ec-keep")
    set_jwks({"keys": [good]})
    assert jwks_ready()

    # Every key unusable: no kid, an unknown kty, and a malformed EC key.
    installed = set_jwks(
        {
            "keys": [
                {"kty": "EC", "crv": "P-256"},
                {"kid": "x", "kty": "OKP", "crv": "Ed25519"},
                {"kid": "y", "kty": "EC", "crv": "P-256", "x": "!", "y": "!"},
            ]
        }
    )
    assert installed == 0, "no key in that document is usable"
    assert (
        "ec-keep" in _jwks_cache["keys"]
    ), "a refresh yielding nothing usable must leave the working key set in place"


async def test_readyz_reports_unavailable_while_the_key_set_is_empty(monkeypatch):
    """A29's readiness gate: an instance that cannot verify anything is not ready.

    `/readyz` already refuses when Postgres is unreachable, for the stated
    reason that a process which is up but cannot serve "makes a rolling deploy
    route traffic into a broken replica". An empty key set is that condition.
    """
    from httpx import ASGITransport, AsyncClient

    from api.deps.current_user import _jwks_cache
    from api.main import create_app

    # `/readyz` RETRIES the fetch before answering, so with an issuer
    # configured this case would reach the network and answer 200 -- it would
    # pass only because the suite happens to run with these unset, and would
    # break the moment a developer or CI exported the project's own
    # `SUPABASE_URL`. Unset explicitly: the empty key set is the condition
    # under test, not an accident of the environment.
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("API_JWKS_URL", raising=False)

    saved = dict(_jwks_cache["keys"])
    saved_at = _jwks_cache["fetched_at"]
    _jwks_cache["keys"] = {}
    _jwks_cache["fetched_at"] = 0.0
    try:
        app = create_app()
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as ac:
            r = await ac.get("/readyz")
        assert r.status_code == 503, r.text
        assert r.json() == {"status": "unavailable"}, (
            "the body must stay bare: a readiness response is unauthenticated, "
            "so it may not name which dependency failed"
        )
    finally:
        # Both fields restored: leaving `fetched_at` at 0.0 would make the next
        # test's cache look stale and invite a refresh this one caused.
        _jwks_cache["keys"] = saved
        _jwks_cache["fetched_at"] = saved_at


async def test_ensure_jwks_installs_what_the_issuer_serves(monkeypatch):
    """The startup path itself, driven offline through a stub transport."""
    import httpx

    from api.deps import current_user as cu

    _, jwk = _ec_jwk("ec-fetched")
    document = {"keys": [jwk]}

    def _handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/auth/v1/.well-known/jwks.json"), request.url
        return httpx.Response(200, json=document)

    class _StubClient(httpx.AsyncClient):
        def __init__(self, *a: Any, **kw: Any) -> None:
            kw["transport"] = httpx.MockTransport(_handler)
            super().__init__(*a, **kw)

    monkeypatch.setenv("SUPABASE_URL", "http://issuer.invalid")
    monkeypatch.setattr(httpx, "AsyncClient", _StubClient)

    cu._jwks_cache["keys"] = {}
    cu._jwks_cache["fetched_at"] = 0.0
    assert await cu.ensure_jwks(force=True) is True
    assert cu._jwks_cache["keys"]["ec-fetched"][1] == "ES256"
