"""The account of an invited person who has none (spec 002 T053; R5, D21, D80).

`create_account` is the ONLY place where the API uses the service role on the
sign-in service. It takes the invited address and the password the person chose,
and it can only create: an account that exists is never changed. Its caller
records the attempt before it and the result after it
(`app.record_invited_account`). The password is passed on, never kept or logged.

`first_sign_in` needs no such power and uses the publishable key.
"""

from __future__ import annotations

import logging
import os
from typing import Any
from uuid import UUID

import httpx

__all__ = [
    "AccountServiceError",
    "PasswordRefused",
    "create_account",
    "first_sign_in",
]

log = logging.getLogger("api.invited_account")

#: Test seam: an httpx transport standing in for GoTrue. None in production.
transport: httpx.AsyncBaseTransport | None = None


class AccountServiceError(Exception):
    """The sign-in service did not do what it was asked. Carries no detail: the
    message of an HTTP error may hold the address."""


class PasswordRefused(Exception):
    """The sign-in service does not take this password: a leaked one, or weaker
    than its own rule."""


async def _post(path: str, key_name: str, body: dict, origin: str) -> httpx.Response:
    base = os.environ.get("API_AUTH_URL") or os.environ.get("SUPABASE_URL") or ""
    base, key = base.strip().rstrip("/"), os.environ.get(key_name, "").strip()
    if not base or not key:
        log.error("the sign-in service is not configured (its URL and %s)", key_name)
        raise AccountServiceError
    headers = {"apikey": key, "X-Forwarded-For": origin}
    if key_name == "SUPABASE_SERVICE_ROLE_KEY":
        headers["Authorization"] = f"Bearer {key}"
    try:
        async with httpx.AsyncClient(
            base_url=base, transport=transport, timeout=10.0
        ) as client:
            return await client.post(path, json=body, headers=headers)
    except httpx.HTTPError:
        log.error("the sign-in service is unreachable for %s", path)
        raise AccountServiceError from None


async def create_account(email: str, password: str, origin: str) -> UUID | None:
    """Create the account with the password its person chose. None: it exists by
    now, made by a call beside this one, and nothing about it was changed."""
    answer = await _post(
        "/auth/v1/admin/users",
        "SUPABASE_SERVICE_ROLE_KEY",
        {
            "email": email,
            "password": password,
            # The invitation reached this address, which is the proof.
            "email_confirm": True,
            "app_metadata": {"created_by": "invitation"},
        },
        origin,
    )
    if answer.is_success:
        return UUID(answer.json()["id"])
    reason = answer.json().get("error_code") if answer.status_code == 422 else None
    if reason == "email_exists":
        return None
    if reason == "weak_password":
        raise PasswordRefused
    log.error("the sign-in service answered %d to a new account", answer.status_code)
    raise AccountServiceError


async def first_sign_in(email: str, password: str, origin: str) -> dict[str, Any]:
    """The session of the account just made, by its own password."""
    key_name = (
        "SUPABASE_PUBLISHABLE_KEY"
        if os.environ.get("SUPABASE_PUBLISHABLE_KEY")
        else "SUPABASE_ANON_KEY"
    )
    answer = await _post(
        "/auth/v1/token?grant_type=password",
        key_name,
        {"email": email, "password": password},
        origin,
    )
    if not answer.is_success:
        log.error(
            "the sign-in service answered %d to a first sign-in", answer.status_code
        )
        raise AccountServiceError
    return answer.json()
