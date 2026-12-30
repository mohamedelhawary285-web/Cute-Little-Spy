"""Sending email through Resend, off the response path (spec 002 R8).

A route NOTES an email on the request (`note_invitation`, `note_ownership`). The
request middleware calls `dispatch` only after the transaction has committed,
so a refused or rolled-back request never sends anything. A background task
then posts the message. For an invitation it records the outcome on the row: `sending` becomes
`sent` or `failed`. A row that a stopped server left in `sending` is reported
as `failed` after two minutes (`py_core.services.invitation_service`). An
email about ownership has no row: a failed one is a warning in the log that
names the team, and the transfer stands (FR-049).

The link secret exists only in the note and in the message (FR-023). There is
no queue for that reason: a queued message would store it. Logs name the
invitation and the status code, never an address, a link or the answer's body.
"""

from __future__ import annotations

import asyncio
import base64
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime
from functools import cache
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

import httpx
from fastapi import Request

from api.mail_texts import (
    LOGO_CONTENT_ID,
    MailContent,
    invitation_email,
    ownership_email,
)
from api.security.security_events import drain_tasks

__all__ = [
    "InvitationMail",
    "OwnershipMail",
    "dispatch",
    "drain",
    "invitation_link",
    "note_invitation",
    "note_ownership",
    "send",
]

log = logging.getLogger("api.mail")

DEFAULT_API_URL = "https://api.resend.com/emails"
#: For the whole call, not for each of its steps.
TIMEOUT_SECONDS = 10.0
#: The HTTP transport; tests put a stand-in here.
transport: httpx.AsyncBaseTransport | None = None

#: Sends still running, held so they are not garbage-collected mid-flight.
_pending: set[asyncio.Task[None]] = set()


@dataclass(frozen=True, slots=True)
class InvitationMail:
    """One invitation email to send. Neither the secret nor the address shows
    in a `repr`, so neither can reach a log by accident."""

    invitation_id: UUID
    tenant_id: UUID
    to: str = field(repr=False)
    locale: str
    tenant_name: str
    inviter_name: str | None = field(repr=False)
    role: str
    expires_at: datetime
    token: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class OwnershipMail:
    """One of the two emails about an ownership transfer. No name or address
    shows in a `repr`."""

    tenant_id: UUID
    reader: Literal["new", "previous"]
    #: None when the account has no address: that is a failed email too.
    to: str | None = field(repr=False)
    locale: str
    tenant_name: str
    new_owner: str = field(repr=False)
    previous_owner: str = field(repr=False)
    other_owner: bool
    at: datetime


def invitation_link(locale: str, token: str) -> str:
    """R4: the secret is in the fragment, which no browser sends to a server."""
    base = os.environ.get("WEB_BASE_URL", "").rstrip("/")
    return f"{base}/{locale}/invite/accept#token={token}"


@cache
def _logo() -> dict[str, str]:
    picture = Path(__file__).with_name("mail_logo.png").read_bytes()
    return {
        "filename": "lccs.png",
        "content": base64.b64encode(picture).decode(),
        "content_id": LOGO_CONTENT_ID,
        "content_type": "image/png",
    }


async def send(to: str, content: MailContent) -> bool:
    """Whether the email service accepted the message. Never raises."""
    return await _send(to, content, "an email")


async def _send(to: str, content: MailContent, about: str) -> bool:
    key = os.environ.get("RESEND_API_KEY")
    sender = os.environ.get("MAIL_FROM")
    if not key or not sender or not os.environ.get("WEB_BASE_URL"):
        log.warning("%s was not sent: email is not configured", about)
        return False
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            async with httpx.AsyncClient(
                transport=transport, timeout=TIMEOUT_SECONDS, follow_redirects=False
            ) as client:
                answer = await client.post(
                    os.environ.get("MAIL_API_URL") or DEFAULT_API_URL,
                    headers={"Authorization": f"Bearer {key}"},
                    json={
                        "from": sender,
                        "to": [to],
                        "subject": content.subject,
                        "html": content.html,
                        "text": content.text,
                        "attachments": [_logo()],
                    },
                )
    except Exception as exc:  # noqa: BLE001 -- the caller marks it as failed
        # The type only: a message may quote the request.
        log.warning("%s was not sent: %s", about, type(exc).__name__)
        return False
    if not answer.is_success:
        log.warning("%s was not sent: status %d", about, answer.status_code)
    return answer.is_success


def note_invitation(request: Request, mail: InvitationMail) -> None:
    """Send this once the request's transaction has committed."""
    _note(request, mail)


def note_ownership(request: Request, mail: OwnershipMail) -> None:
    """Send this once the request's transaction has committed."""
    _note(request, mail)


def _note(request: Request, mail: InvitationMail | OwnershipMail) -> None:
    notes = getattr(request.state, "mail", None)
    if notes is None:
        notes = request.state.mail = []
    notes.append(mail)


def dispatch(request: Request) -> None:
    """Start the noted sends. Called after a successful commit only."""
    notes = getattr(request.state, "mail", None)
    if not notes:
        return
    request.state.mail = []
    actor = request.state.user_id
    for mail in notes:
        send_it = (
            _deliver_ownership(mail)
            if isinstance(mail, OwnershipMail)
            else _deliver(mail, actor)
        )
        task = asyncio.get_running_loop().create_task(send_it)
        _pending.add(task)
        task.add_done_callback(_pending.discard)


async def drain() -> None:
    """Wait for every send to finish. For tests and shutdown."""
    await drain_tasks(_pending, "email sends")


async def _deliver_ownership(mail: OwnershipMail) -> None:
    about = f"the ownership email of tenant {mail.tenant_id} to the {mail.reader} owner"
    if not mail.to:
        log.warning("%s was not sent: the account has no address", about)
        return
    try:
        content = ownership_email(
            locale=mail.locale,
            reader=mail.reader,
            tenant_name=mail.tenant_name,
            new_owner=mail.new_owner,
            previous_owner=mail.previous_owner,
            other_owner=mail.other_owner,
            at=mail.at,
        )
    except Exception as exc:  # noqa: BLE001 -- nobody waits for this task
        log.warning("%s was not sent: %s", about, type(exc).__name__)
        return
    await _send(mail.to, content, about)


async def _deliver(mail: InvitationMail, actor: Any) -> None:
    from api.db import request_connection

    try:
        content = invitation_email(
            locale=mail.locale,
            tenant_name=mail.tenant_name,
            inviter_name=mail.inviter_name,
            role=mail.role,
            email=mail.to,
            link=invitation_link(mail.locale, mail.token),
            expires_at=mail.expires_at,
        )
        sent = await _send(mail.to, content, f"invitation {mail.invitation_id}")
        # As the administrator who sent it, under the same row-level policies.
        async with request_connection(user_id=actor) as conn:
            await conn.execute(
                "update public.invitations set email_status = $3, email_status_at = now()"
                " where tenant_id = $1 and id = $2 and email_status = 'sending'",
                mail.tenant_id,
                mail.invitation_id,
                "sent" if sent else "failed",
            )
    except Exception as exc:  # noqa: BLE001 -- the row then reads as failed
        log.warning(
            "the email status of invitation %s was not saved: %s",
            mail.invitation_id,
            type(exc).__name__,
        )
