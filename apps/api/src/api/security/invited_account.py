"""The account of an invited person who has none (spec 002 T053; R5, D21, D39).

`create_account` is the ONLY place where the API uses the service role on the
sign-in service. It takes an address and nothing else: no name, no password. Its
caller records the attempt before it and the result after it
(`app.record_invited_account`).

`send_password_email` needs no such power and uses the publishable key.
"""

from __future__ import annotations

import logging
import os
from uuid import UUID

import httpx

__all__ = ["AccountServiceError", "create_account", "send_password_email"]

log = logging.getLogger("api.invited_account")

#: Test seam: an httpx transport standing in for GoTrue. None in production.
transport: httpx.AsyncBaseTransport | None = None


class AccountServiceError(Exception):
    """The sign-in service did not do what it was asked. Carries no detail: the
    message of an HTTP error may hold the address."""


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


async def create_account(email: str, origin: str) -> UUID | None:
    """Create the account. None: it exists by now, made by a call beside this one."""
    answer = await _post(
        "/auth/v1/admin/users",
        "SUPABASE_SERVICE_ROLE_KEY",
        {
            "email": email,
            # The invitation reached this address, which is the proof.
            "email_confirm": True,
            "app_metadata": {"created_by": "invitation"},
        },
        origin,
    )
    if answer.is_success:
        return UUID(answer.json()["id"])
    if answer.status_code == 422 and answer.json().get("error_code") == "email_exists":
        return None
    log.error("the sign-in service answered %d to a new account", answer.status_code)
    raise AccountServiceError


async def send_password_email(email: str, origin: str) -> None:
    """Ask for the email in which the person chooses a password."""
    key_name = (
        "SUPABASE_PUBLISHABLE_KEY"
        if os.environ.get("SUPABASE_PUBLISHABLE_KEY")
        else "SUPABASE_ANON_KEY"
    )
    answer = await _post("/auth/v1/recover", key_name, {"email": email}, origin)
    # One was sent to this address within the last minute, so there is one to
    # open. The limits of the whole service are 429 too, with the same code for
    # emails, and then none was sent: only the text tells them apart.
    waiting = answer.status_code == 429 and "you can only request this after" in (
        answer.text
    )
    if not answer.is_success and not waiting:
        log.error(
            "the sign-in service answered %d to a password email", answer.status_code
        )
        raise AccountServiceError
