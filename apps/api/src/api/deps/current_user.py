"""JWT verification against the project JWKS (spec 001 T029; startup source, A29).

Identity only - `sub`, `email`, `aal` (D19). Membership and role are NEVER
claims: `active_tenant` reads them from the database on every request (D52), so
a token that carried them would be a second, stale source of truth for the one
decision that must not be stale.

The JWKS cache has a short TTL and refuses an unknown `kid` rather than
refetching. That ordering matters: a refetch-on-unknown-kid policy lets anyone
holding a malformed token drive outbound fetch traffic from the API, which is a
denial-of-service primitive handed to an unauthenticated caller. Refresh is
driven by the CLOCK (`ensure_jwks`), never by the content of a token.

The startup source (A29)
------------------------
Before this, nothing in `apps/api/src` ever called `set_jwks` - every caller
was a test fixture - so a normally started server held an empty key set and
answered 401 to every caller, valid or not. The whole suite passed because
every integration test injects a JWKS through the `jwks` fixture, which is why
the gap was invisible to the gates by construction.

`set_jwks` remains the single installation seam. The startup fetch is a
separate call that feeds that same seam, so the two in-process callers - the
pytest `jwks` fixture and `scripts/live_api_server.py`, which mints its own
RS256 pair - keep working untouched, and the suite still performs no network
I/O (with no `SUPABASE_URL` configured, `ensure_jwks` is a no-op).

Algorithms
----------
RS256 and ES256 are both accepted, because the project's own JWKS may serve
either: hosted Supabase signs RS256 while the local stack's
`/auth/v1/.well-known/jwks.json` serves a single ES256 EC key. The algorithm is
chosen from the KEY's `kty`/`crv` at install time and pinned per `kid` - it is
never read from the token's own `alg` header, which is attacker-controlled.

Two consequences are deliberate. An `alg` the key cannot support is refused
rather than negotiated, so a token cannot talk the verifier down to a weaker
algorithm. And no HMAC algorithm is reachable at all: handing a public key to
`HS256` as its shared secret is the classic key-confusion forgery, and the
allowlist below is what forecloses it.

`set_jwks` SKIPS a key it cannot build rather than raising. Before A29 it fed
every JWK to `RSAAlgorithm.from_jwk` guarded only by `if kid:`, so one EC key
in the document raised and installed nothing - a mixed or rotated JWKS would
have taken the whole key set down.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import jwt
from fastapi import Depends, Request

from api.problems import problem

__all__ = [
    "CurrentUser",
    "current_user",
    "ensure_jwks",
    "jwks_ready",
    "jwks_url",
    "optional_current_user",
    "set_jwks",
]

log = logging.getLogger("api.auth")

JWKS_TTL_SECONDS = 300

#: How long to wait on the issuer before giving up. Short and bounded: this
#: runs inside a request's own readiness path, so an unbounded fetch would
#: hold the event loop's task open against a hanging issuer.
JWKS_FETCH_TIMEOUT_SECONDS = 5.0

#: The floor between two fetch ATTEMPTS, as opposed to two successful fetches.
#: Without it, a key set that has aged out while the issuer is unreachable
#: would start one outbound fetch per inbound request - turning an issuer
#: outage into an outbound traffic amplifier, the same hazard the no-refetch
#: -on-unknown-kid rule above exists to prevent.
JWKS_RETRY_SECONDS = 30.0

#: `kid` -> (verification key, the ONE algorithm that key may be used with).
#: `fetched_at` dates the newest successful install; `attempted_at` dates the
#: last attempt, successful or not, and only the retry floor reads it.
_jwks_cache: dict[str, Any] = {"fetched_at": 0.0, "attempted_at": 0.0, "keys": {}}

#: Created lazily: a module-level `asyncio.Lock()` would bind to whichever
#: event loop happened to import this module, and the suite runs a fresh loop
#: per test.
_refresh_lock: asyncio.Lock | None = None

#: `kty` -> the PyJWT algorithm class that can build such a key.
_KEY_CLASSES: dict[str, Any] = {
    "RSA": jwt.algorithms.RSAAlgorithm,
    "EC": jwt.algorithms.ECAlgorithm,
}

#: EC keys are curve-bound: an ES256 verifier cannot check a P-384 signature,
#: so the curve picks the algorithm rather than a blanket "EC means ES256".
_EC_ALGORITHMS: dict[str, str] = {
    "P-256": "ES256",
    "P-384": "ES384",
    "P-521": "ES512",
}

#: Every asymmetric algorithm this API will verify with. HMAC is absent BY
#: DESIGN - see the module docstring - and so is `none`. A JWKS that names an
#: algorithm outside this set has that key skipped, not honoured.
ALLOWED_ALGORITHMS = frozenset(
    {"RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512"}
)

#: The audience an access token must carry, and it is REQUIRED rather than
#: merely checked when present. The issuer's access tokens carry
#: `aud: "authenticated"` (Supabase documents the claim as required), and
#: PyJWT refuses a token that HAS an `aud` claim when no audience is
#: expected -- `InvalidAudienceError` -- so a decode that names no audience
#: refuses every valid user of a real deployment while every test still
#: passes, because the suite's tokens carried no `aud` at all. Naming the
#: audience is what the claim is FOR: a token minted for another audience
#: (a refresh token, a service key, a token from a different issuer that
#: somehow shares the key) is refused.
EXPECTED_AUDIENCE = os.environ.get("API_JWT_AUDIENCE", "authenticated")


@dataclass(frozen=True, slots=True)
class CurrentUser:
    user_id: UUID
    email: str | None
    aal: str


def jwks_url() -> str | None:
    """The project JWKS endpoint, or None when no issuer is configured.

    Derived from `SUPABASE_URL` rather than carried as its own setting, so the
    issuer and its key set cannot drift apart in configuration. None is the
    local and test posture: the in-process `set_jwks` seam is then the only
    source, and nothing here reaches the network.
    """
    base = os.environ.get("SUPABASE_URL", "").strip()
    if not base:
        return None
    return f"{base.rstrip('/')}/auth/v1/.well-known/jwks.json"


def _algorithm_for(jwk: dict[str, Any]) -> str | None:
    """The one algorithm this key may verify with, or None if unusable.

    The key's own `alg` is honoured when it names something this API allows
    AND the key type can actually perform it; otherwise the algorithm is
    derived from `kty`/`crv`. A JWK whose `alg` is outside `ALLOWED_ALGORITHMS`
    is rejected outright rather than silently downgraded to the derived value,
    because a document asking for `HS256` is either broken or hostile and
    guessing a safer intent for it would be the wrong kind of helpful.
    """
    kty = jwk.get("kty")
    if kty == "RSA":
        derived = "RS256"
    elif kty == "EC":
        derived = _EC_ALGORITHMS.get(str(jwk.get("crv", "")))
    else:
        return None
    declared = jwk.get("alg")
    if declared is None:
        return derived
    declared = str(declared)
    if declared not in ALLOWED_ALGORITHMS:
        return None
    if kty == "RSA" and not declared.startswith(("RS", "PS")):
        return None
    if kty == "EC" and not declared.startswith("ES"):
        return None
    return declared


def _load_jwks() -> dict[str, Any]:
    """Return `kid` -> (key, algorithm) as currently installed.

    Freshness is `ensure_jwks`'s job, awaited by the dependencies below before
    this is read. This function previously carried a TTL comparison whose two
    branches returned the same expression, so it expired nothing; the dead
    branch is gone rather than left to read as a guarantee it never gave.
    """
    return _jwks_cache["keys"]


def _fresh() -> bool:
    """Whether a usable key set is installed and still inside its TTL."""
    if not _jwks_cache["keys"]:
        return False
    return time.monotonic() - _jwks_cache["fetched_at"] < JWKS_TTL_SECONDS


def jwks_ready() -> bool:
    """Whether any verification key is installed (A29, read by `/readyz`).

    An empty key set is not a degraded mode, it is a total authentication
    outage: `_verify` takes the unknown-`kid` branch for every token, so every
    authenticated request 401s. `/readyz` reports that, for the same reason it
    reports an unreachable database - a process that is up but cannot
    authenticate anyone is not ready, and reporting otherwise makes a rolling
    deploy route traffic into a replica that refuses every caller.
    """
    return bool(_jwks_cache["keys"])


def set_jwks(document: dict[str, Any]) -> int:
    """Install a JWKS document (startup fetch, or a test fixture).

    The single installation seam, and the only writer of the key cache.
    Returns the number of keys installed.

    A key is skipped, never fatal, when it has no `kid`, is not a signing key,
    has a `kty` this API cannot verify, names a disallowed algorithm, or fails
    to parse. An install that yields nothing usable leaves the PREVIOUS key set
    in place: replacing working keys with an empty set on a malformed refresh
    would convert a bad document at the issuer into an outage here.
    """
    keys: dict[str, tuple[Any, str]] = {}
    skipped = 0
    for jwk in document.get("keys", []):
        if not isinstance(jwk, dict):
            skipped += 1
            continue
        kid = jwk.get("kid")
        use = jwk.get("use")
        # `use` is optional; when present, anything but signing is not ours.
        if not kid or (use is not None and use != "sig"):
            skipped += 1
            continue
        algorithm = _algorithm_for(jwk)
        key_class = _KEY_CLASSES.get(str(jwk.get("kty")))
        if algorithm is None or key_class is None:
            skipped += 1
            continue
        try:
            keys[str(kid)] = (key_class.from_jwk(jwk), algorithm)
        except Exception:
            # One unparseable key must not take the document down with it.
            skipped += 1
            continue
    if not keys:
        log.warning(
            json.dumps({"event": "jwks_install_empty", "skipped": skipped})
        )
        return 0
    _jwks_cache["keys"] = keys
    _jwks_cache["fetched_at"] = time.monotonic()
    log.info(
        json.dumps(
            {"event": "jwks_installed", "keys": len(keys), "skipped": skipped}
        )
    )
    return len(keys)


async def _fetch_jwks(url: str) -> bool:
    """Fetch and install the key set. Never raises; returns usability.

    Async `httpx`, so a slow issuer cannot block the event loop.

    A failed refresh KEEPS the existing keys rather than clearing them: an
    issuer that is briefly unreachable would otherwise take authentication down
    across the fleet at the moment the TTL happened to lapse. The log line
    names the exception TYPE only - a message or URL could carry a token or a
    host detail into an operator's log aggregator.
    """
    import httpx

    _jwks_cache["attempted_at"] = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=JWKS_FETCH_TIMEOUT_SECONDS) as client:
            response = await client.get(url)
            response.raise_for_status()
            document = response.json()
    except Exception as exc:
        log.warning(
            json.dumps({"event": "jwks_fetch_failed", "error": type(exc).__name__})
        )
        return jwks_ready()
    if not isinstance(document, dict):
        log.warning(json.dumps({"event": "jwks_fetch_malformed"}))
        return jwks_ready()
    set_jwks(document)
    return jwks_ready()


async def ensure_jwks(*, force: bool = False) -> bool:
    """Make sure a usable key set is installed, refetching when it has aged out.

    Awaited at startup and on each authenticated request. Returns whether the
    API can verify a token at all.

    With no issuer configured this is a no-op over the in-process seam, which
    is what keeps the pytest suite and `scripts/live_api_server.py` offline.

    Startup failure is NOT fatal by design: a transient network fault at boot
    would otherwise become a crash-loop, which is a worse outage than the one
    it reports. The instance starts, logs, and tells `/readyz` it is
    unavailable while the key set is empty, so an orchestrator holds traffic
    back; it then heals on a later attempt without a restart.
    """
    url = jwks_url()
    if url is None:
        return jwks_ready()
    if not force and _fresh():
        return True
    global _refresh_lock
    if _refresh_lock is None:
        _refresh_lock = asyncio.Lock()
    async with _refresh_lock:
        # Re-checked under the lock: concurrent requests all arriving after the
        # TTL lapsed would otherwise each fetch, N times over for one refresh.
        if not force and _fresh():
            return True
        since = time.monotonic() - _jwks_cache["attempted_at"]
        if not force and since < JWKS_RETRY_SECONDS:
            return jwks_ready()
        return await _fetch_jwks(url)


def _unauthenticated(request: Request) -> Exception:
    # One body for every token failure -- missing, malformed, expired, unknown
    # kid, bad signature. Distinguishing them would tell an attacker which part
    # of a forged token to fix next.
    return problem(request, "unauthenticated")


def _verify(request: Request, token: str) -> CurrentUser:
    try:
        header = jwt.get_unverified_header(token)
    except Exception as exc:
        raise _unauthenticated(request) from exc

    kid = header.get("kid")
    keys = _load_jwks()
    entry = keys.get(str(kid)) if kid else None
    if entry is None:
        # Refused, NOT refetched. See the module docstring.
        raise _unauthenticated(request)
    key, algorithm = entry

    try:
        claims = jwt.decode(
            token,
            key,
            # Exactly one algorithm, fixed by the KEY, so the token's own `alg`
            # header cannot select it.
            algorithms=[algorithm],
            audience=EXPECTED_AUDIENCE,
            options={"require": ["exp", "sub"]},
        )
    except Exception as exc:
        raise _unauthenticated(request) from exc

    try:
        user_id = UUID(str(claims["sub"]))
    except Exception as exc:
        # `sub` carries the user's UUID: app.current_uid() reads it as a uuid,
        # so an email there fails the cast at the first policy check -- better
        # to refuse here than to serve a request whose every policy errors.
        raise _unauthenticated(request) from exc

    return CurrentUser(
        user_id=user_id,
        email=claims.get("email"),
        aal=str(claims.get("aal", "aal1")),
    )


async def optional_current_user(request: Request) -> CurrentUser | None:
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        return None
    await ensure_jwks()
    return _verify(request, auth[7:].strip())


async def current_user(request: Request) -> CurrentUser:
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        raise _unauthenticated(request)
    await ensure_jwks()
    return _verify(request, auth[7:].strip())
