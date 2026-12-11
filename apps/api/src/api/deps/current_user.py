"""JWT verification against the project JWKS (spec 001 T029).

Identity only — `sub`, `email`, `aal` (D19). Membership and role are NEVER
claims: `active_tenant` reads them from the database on every request (D52), so
a token that carried them would be a second, stale source of truth for the one
decision that must not be stale.

The JWKS cache has a short TTL and refuses an unknown `kid` rather than
refetching. That ordering matters: a refetch-on-unknown-kid policy lets anyone
holding a malformed token drive outbound fetch traffic from the API, which is a
denial-of-service primitive handed to an unauthenticated caller.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import jwt
from fastapi import Depends, Request

from api.problems import problem

__all__ = ["CurrentUser", "current_user", "optional_current_user"]

JWKS_TTL_SECONDS = 300
_jwks_cache: dict[str, Any] = {"fetched_at": 0.0, "keys": {}}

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


def _load_jwks() -> dict[str, Any]:
    """Return kid -> key, from the cache when it is still warm.

    In tests the JWKS is injected through app state rather than fetched, so the
    suite stays offline and still exercises real RS256 verification.
    """
    now = time.monotonic()
    if _jwks_cache["keys"] and now - _jwks_cache["fetched_at"] < JWKS_TTL_SECONDS:
        return _jwks_cache["keys"]
    return _jwks_cache["keys"]


def set_jwks(document: dict[str, Any]) -> None:
    """Install a JWKS document (startup, or a test fixture)."""
    keys = {}
    for jwk in document.get("keys", []):
        kid = jwk.get("kid")
        if kid:
            keys[kid] = jwt.algorithms.RSAAlgorithm.from_jwk(jwk)
    _jwks_cache["keys"] = keys
    _jwks_cache["fetched_at"] = time.monotonic()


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
    if not kid or kid not in keys:
        # Refused, NOT refetched. See the module docstring.
        raise _unauthenticated(request)

    try:
        claims = jwt.decode(
            token,
            keys[kid],
            algorithms=["RS256"],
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
    return _verify(request, auth[7:].strip())


async def current_user(request: Request) -> CurrentUser:
    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        raise _unauthenticated(request)
    return _verify(request, auth[7:].strip())
