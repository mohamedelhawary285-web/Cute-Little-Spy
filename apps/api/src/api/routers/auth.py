"""The sign-in proxy (spec 001 T056, T057; contracts/http-api.md §2.2; D48,
research RD-01; FR-016, FR-019, FR-020, FR-021, FR-021c).

Password and magic-link sign-in traverse the API because FR-021's throttle --
10 failures per address per hour, a per-origin cap, an escalating delay and a
refusal that never reveals whether an address has an account -- cannot be
expressed inside Supabase on this project's plans (plan.md, decision 4). The
browser never calls `signInWithPassword` (ESLint rule, T058); it installs the
session this route returns with `setSession`.

- The grant is performed against GoTrue with the **publishable** key, so the
  service role's confinement is not widened (security.md T9).
- The throttle RESERVES the attempt first (`api.security.throttle`); its counters live
  in their own short transactions, and these routes open NO request
  transaction at all, so an escalating delay holds no database connection.
- One body for a wrong password and an unknown address (`unauthenticated`);
  `204` for magic-link and reset whatever happened to the address.
- The request body is excluded from logging explicitly: the password is a
  `SecretStr`, the models hide their input from validation errors, the
  validation handler never echoes input, and the log-context middleware writes
  `"body": "excluded"` for these paths.
- `session.started` (with `metadata.aal`) and `session.refused` (closed
  reason, no address) are recorded after the response (`note_session`, T057).
"""

from __future__ import annotations

import base64
import json
import logging
import os
from typing import Annotated, Any, Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from api.contract import contract
from api.problems import problem
from api.security import throttle
from api.security.client_address import client_address
from api.security.security_events import note_session

__all__ = [
    "REDIRECT_ALLOW_LIST",
    "SessionResponse",
    "router",
    "session_aal",
]

log = logging.getLogger("api.auth")

router = APIRouter(prefix="/auth", tags=["auth"])

#: FR-020's published, fixed list: EXACT callback URLs, the same four
#: `supabase/config.toml` lists in `additional_redirect_urls`. No pattern, no
#: prefix match: every token issued must land on a URL this project controls.
REDIRECT_ALLOW_LIST: frozenset[str] = frozenset(
    url.strip()
    for url in os.environ.get(
        "AUTH_REDIRECT_ALLOW_LIST",
        "http://localhost:3000/auth/callback,"
        "https://dev.littlecutespy.app/auth/callback,"
        "https://staging.littlecutespy.app/auth/callback,"
        "https://littlecutespy.app/auth/callback",
    ).split(",")
    if url.strip()
)

#: Test seam: an httpx transport standing in for GoTrue. None in production.
transport: httpx.AsyncBaseTransport | None = None

_Email = Annotated[
    str, Field(min_length=3, max_length=320, pattern=r"^[^@\s]+@[^@\s]+$")
]


class _Body(BaseModel):
    # `hide_input_in_errors`: a validation error never carries what was sent.
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class SignInRequest(_Body):
    email: _Email
    password: SecretStr = Field(min_length=1, max_length=1024)


class MagicLinkRequest(_Body):
    email: _Email
    # Optional: the emails open our own `/auth/confirm` page (spec 002 R3), so
    # the web sends none. One that is sent must still be on the list.
    redirect_to: str | None = Field(default=None, max_length=2048)


class PasswordResetRequest(_Body):
    email: _Email


class ConfirmRequest(_Body):
    # A link secret (R3): a `SecretStr`, so neither a repr nor a validation
    # error can carry it; `/auth/*` bodies are excluded from the request log.
    token_hash: SecretStr = Field(min_length=1, max_length=512)
    type: Literal["email", "recovery"]


class SessionUser(BaseModel):
    id: UUID


class SessionResponse(BaseModel):
    access_token: str
    refresh_token: str
    expires_in: int
    token_type: str
    user: SessionUser


def _gotrue() -> tuple[str, str]:
    base = (
        os.environ.get("API_AUTH_URL") or os.environ.get("SUPABASE_URL") or ""
    ).strip()
    key = (
        os.environ.get("SUPABASE_PUBLISHABLE_KEY")
        or os.environ.get("SUPABASE_ANON_KEY")
        or ""
    ).strip()
    return base.rstrip("/"), key


def _origin(request: Request) -> str:
    # R2: the visitor's address behind the web proxy, never the web server's.
    return client_address(request)


async def _post(
    request: Request,
    path: str,
    payload: dict[str, Any],
    params: dict[str, str] | None = None,
) -> httpx.Response:
    base, key = _gotrue()
    if not base or not key:
        log.error(
            "auth proxy is not configured (API_AUTH_URL/SUPABASE_URL and publishable key)"
        )
        raise httpx.ConnectError("auth proxy not configured")
    async with httpx.AsyncClient(
        base_url=base, transport=transport, timeout=10.0
    ) as client:
        return await client.post(
            path,
            params=params,
            json=payload,
            headers={
                "apikey": key,
                # Lets GoTrue key ITS per-IP limits on the caller, not on this
                # API, where the deployment configures it to read the header.
                "X-Forwarded-For": _origin(request),
            },
        )


async def _admit(request: Request, email: str) -> None:
    """Consult the throttle, refuse if capped, then await any delay -- with no
    database connection held (the consult's transaction has closed)."""
    decision = await throttle.consult(email, _origin(request))
    if not decision.allowed:
        note_session(request, reason="rate_limited")
        raise problem(request, "rate_limited", retry_after=decision.retry_after)
    await throttle.pause(decision)


def session_aal(access_token: str) -> str:
    """The session's assurance level, read from the token GoTrue just issued
    over the server-to-server call. Not a trust decision: every later request
    verifies the token in full (`current_user`)."""
    try:
        payload = access_token.split(".")[1]
        claims = json.loads(
            base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
        )
        aal = str(claims.get("aal") or "aal1")
    except (IndexError, ValueError):
        return "aal1"
    return aal if aal in ("aal1", "aal2", "aal3") else "aal1"


@router.post("/sign-in", response_model=SessionResponse)
@contract("stable")
async def sign_in(body: SignInRequest, request: Request) -> SessionResponse:
    await _admit(request, body.email)
    origin = _origin(request)
    try:
        resp = await _post(
            request,
            "/auth/v1/token",
            {"email": body.email, "password": body.password.get_secret_value()},
            params={"grant_type": "password"},
        )
    except httpx.HTTPError:
        await throttle.refund(body.email, origin)
        note_session(request, reason="provider_unavailable")
        raise problem(request, "internal_error") from None

    if resp.status_code != 400:
        # Only a refused password is a failure; the reserved slot is kept for
        # that one outcome and given back for every other (throttle.py).
        await throttle.refund(body.email, origin)

    if resp.status_code == 200:
        data = resp.json()
        session = SessionResponse(
            access_token=data["access_token"],
            refresh_token=data["refresh_token"],
            expires_in=int(data["expires_in"]),
            token_type=data.get("token_type", "bearer"),
            user=SessionUser(id=data["user"]["id"]),
        )
        note_session(
            request, actor=session.user.id, aal=session_aal(session.access_token)
        )
        return session

    if resp.status_code == 400:
        # GoTrue's `invalid_credentials` (wrong password AND unknown address)
        # and `email_not_confirmed`: one outcome, one body, one count -- the
        # reservation `_admit` made.
        note_session(request, reason="invalid_credentials")
        raise problem(request, "unauthenticated")
    if resp.status_code == 429:
        note_session(request, reason="rate_limited")
        raise problem(request, "rate_limited", retry_after=60)

    log.error("auth provider answered sign-in with HTTP %s", resp.status_code)
    note_session(request, reason="provider_unavailable")
    raise problem(request, "internal_error")


@router.post("/confirm", response_model=SessionResponse)
@contract("stable")
async def confirm(body: ConfirmRequest, request: Request) -> SessionResponse:
    """Exchange an email link (R3): `200` the session `sign-in` returns.

    The visitor's origin slot is reserved FIRST and given back on a success
    or a provider problem; only a dead link keeps it, so failures are counted
    per visitor (`throttle.consult_origin`). Used, old and unknown links are
    one `401` body and one `invalid_credentials` audit reason: the answer
    never says which. The outcome is recorded as a password sign-in is
    (`note_session`); the body -- the token hash -- is never logged.
    """
    origin = _origin(request)
    decision = await throttle.consult_origin(origin)
    if not decision.allowed:
        note_session(request, reason="rate_limited")
        raise problem(request, "rate_limited", retry_after=decision.retry_after)
    try:
        resp = await _post(
            request,
            "/auth/v1/verify",
            {
                "type": body.type,
                "token_hash": body.token_hash.get_secret_value(),
            },
        )
    except httpx.HTTPError:
        await throttle.refund_origin(origin)
        note_session(request, reason="provider_unavailable")
        raise problem(request, "internal_error") from None

    if resp.status_code == 200:
        await throttle.refund_origin(origin)
        data = resp.json()
        session = SessionResponse(
            access_token=data["access_token"],
            refresh_token=data["refresh_token"],
            expires_in=int(data["expires_in"]),
            token_type=data.get("token_type", "bearer"),
            user=SessionUser(id=data["user"]["id"]),
        )
        note_session(
            request, actor=session.user.id, aal=session_aal(session.access_token)
        )
        return session

    if resp.status_code == 429:
        # The provider's own cap, not this visitor's failure: slot given back.
        await throttle.refund_origin(origin)
        note_session(request, reason="rate_limited")
        raise problem(request, "rate_limited", retry_after=60)

    if 400 <= resp.status_code < 500:
        # GoTrue refuses a used, old or unknown link with a 4xx (400/403):
        # one body, one count -- the reservation kept above.
        note_session(request, reason="invalid_credentials")
        raise problem(request, "unauthenticated")

    log.error("auth provider answered confirm with HTTP %s", resp.status_code)
    await throttle.refund_origin(origin)
    note_session(request, reason="provider_unavailable")
    raise problem(request, "internal_error")


@router.post("/magic-link", status_code=204, response_class=Response)
@contract("stable")
async def magic_link(body: MagicLinkRequest, request: Request) -> Response:
    if body.redirect_to is not None and body.redirect_to not in REDIRECT_ALLOW_LIST:
        raise problem(request, "redirect_not_allowed")
    await _admit(request, body.email)
    try:
        resp = await _post(
            request,
            "/auth/v1/otp",
            # `create_user: false`: a link is never a way to make an account.
            {"email": body.email, "create_user": False},
            params={"redirect_to": body.redirect_to} if body.redirect_to else None,
        )
        if resp.status_code >= 500:
            log.error(
                "auth provider answered magic-link with HTTP %s", resp.status_code
            )
    except httpx.HTTPError:
        log.error("auth provider unreachable for magic-link")
    # Not a password guess: the reserved attempt is given back.
    await throttle.refund(body.email, _origin(request))
    # 204 whatever happened to the address: an error for an unknown one would
    # say which addresses have accounts (FR-021c).
    return Response(status_code=204)


@router.post("/password-reset", status_code=204, response_class=Response)
@contract("stable")
async def password_reset(body: PasswordResetRequest, request: Request) -> Response:
    await _admit(request, body.email)
    try:
        resp = await _post(request, "/auth/v1/recover", {"email": body.email})
        if resp.status_code >= 500:
            log.error(
                "auth provider answered password-reset with HTTP %s", resp.status_code
            )
    except httpx.HTTPError:
        log.error("auth provider unreachable for password-reset")
    await throttle.refund(body.email, _origin(request))
    return Response(status_code=204)
