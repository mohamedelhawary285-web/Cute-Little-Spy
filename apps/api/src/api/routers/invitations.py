"""Invitations (contracts/http-api.md "Invitations"; spec 001 T059, spec 002 T045).

Listing, inviting, sending again and revoking are for Owners and Admins. The
rules are `InvitationService`'s and the database's: these handlers check the
body, name the refusals and hand the email over.

* **The link secret never appears in a response.** It exists once, in the email
  link; the row holds its hash. Only `POST /invitations/accept` carries a
  token, and only inbound.
* **An email is noted, not sent, here.** The request middleware sends it after
  the transaction has committed (`api.mail`), so a refused request sends
  nothing, and a new invitation always answers `email_status: "sending"`.
* **`DELETE` is a revocation** (`revoked_at`), and **resend issues a new row**
  that supersedes the old one, because `email`, `role` and `token_hash` are
  immutable on a row.
* **`location` grants are refused before the database**, as `POST /assignments`
  refuses them (FR-038).
* **`POST /invitations/accept` needs no session and no `X-Tenant-Id`** (D39):
  call 1 for a person with no account is made signed out. A bearer token, when
  one is sent, is still verified -- an invalid token is `unauthenticated`
  rather than silently ignored. It has no request transaction (`main._db`):
  the attempt and the record of a new account must be saved whatever follows.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID

import asyncpg
from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from api import mail
from api.contract import contract
from api.db import request_connection
from api.deps.active_tenant import TenantContext
from api.deps.current_user import CurrentUser, optional_current_user
from api.deps.require_role import require_role
from api.pagination import DEFAULT_LIMIT, Cursor, Limit, decode_cursor, page_of
from api.problems import problem
from api.routers.assignments import LOCATION_SCOPE_PHASE
from api.security import invite_throttle
from api.security.client_address import client_address
from api.security.invited_account import (
    AccountServiceError,
    create_account,
    send_password_email,
)
from py_core.domain.roles import MemberRole
from py_core.services.invitation_service import (
    EmailLimit,
    InvitationService,
    Issued,
    NotAllowedNow,
    OwnerOnly,
)

router = APIRouter(tags=["invitations"])

#: The `invitations.email` CHECK, so the API refuses what the database would.
#: NUL as well: Postgres takes none in text, and it would answer 500.
EMAIL_PATTERN = r"^[^@\s\x00]+@[^@\s\x00]+\.[^@\s\x00]+$"
#: Trimmed first, then measured and matched.
Email = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=320, pattern=EMAIL_PATTERN),
]
Locale = Literal["en", "ar"]
Status = Literal["pending", "accepted", "revoked", "superseded", "expired"]

_Manager = Annotated[TenantContext, Depends(require_role("owner", "admin"))]


class PendingAssignment(BaseModel):
    """One scope grant applied when the invitation is accepted.

    Same shape as the `POST /assignments` body (contract §2.6), stored in
    `invitations.pending_assignments`. `location` is part of the final shape
    and refused with `assignment_target_not_yet_supported` until P2.3 (FR-038).
    """

    model_config = ConfigDict(extra="forbid")

    scope_type: Literal["region", "location"]
    region_id: UUID | None = None
    location_id: UUID | None = None
    can_submit: bool = False


class InvitationCreate(BaseModel):
    """`POST /invitations`. The tenant is the `X-Tenant-Id` header, never a field."""

    model_config = ConfigDict(extra="forbid")

    email: Email
    role: MemberRole
    pending_assignments: list[PendingAssignment] = Field(
        default_factory=list, max_length=100
    )
    #: The language of the email. Without it: the tenant's default.
    locale: Locale | None = None


class Invitation(BaseModel):
    """An invitation as its managers see it. Never carries the token or its hash."""

    id: UUID
    email: str
    role: MemberRole
    pending_assignments: list[PendingAssignment]
    #: Derived from the lifecycle columns: `superseded_by`, `revoked_at` and
    #: `accepted_at` decide, then `expires_at` against now.
    status: Status
    invited_by: UUID | None
    expires_at: datetime
    accepted_at: datetime | None
    revoked_at: datetime | None
    superseded_by: UUID | None
    created_at: datetime
    locale: Locale
    #: `failed` also when a send never reported back (R8).
    email_status: Literal["sending", "sent", "failed"]
    #: Null when unknown: no saved name, or the account is gone.
    invited_by_name: str | None
    #: Planned regions that were gone when the person accepted.
    skipped_regions: int
    #: True: `email` is a placeholder; show "address erased" instead.
    email_erased: bool


class InvitationPage(BaseModel):
    """Contract §1 pagination: an opaque cursor, `null` on the last page."""

    items: list[Invitation]
    next_cursor: str | None


class InvitationAccept(BaseModel):
    """`POST /invitations/accept`: the raw token from the email link."""

    model_config = ConfigDict(extra="forbid")

    token: Annotated[str, Field(min_length=1, max_length=512, repr=False)]
    #: Saved when the person has no name yet (`Person.full_name`); an existing
    #: name is never changed. A blank one counts as none: `name_required`.
    full_name: (
        Annotated[
            str,
            StringConstraints(
                strip_whitespace=True, max_length=200, pattern=r"^[^\x00]*$"
            ),
        ]
        | None
    ) = Field(default=None, repr=False)


class InvitationAcceptResult(BaseModel):
    """What the client does next (D39, `invitations.md` §2).

    * `accepted` -- the membership exists; `tenant_id` and `role` name it.
    * `password_setup_sent` -- call 1 for a person with no account: the account
      was created and a set-password link sent; the invitation is still live
      and the person accepts again, signed in, with the same token.
    * `sign_in_required` -- the invited address has an account and the caller
      is not signed in as it.

    Every failure (unknown, expired, revoked, superseded, accepted, wrong
    address) is the one `invitation_invalid` problem, never an outcome here.
    """

    outcome: Literal["accepted", "password_setup_sent", "sign_in_required"]
    tenant_id: UUID | None = None
    role: MemberRole | None = None


@contextmanager
def _refusals(request: Request) -> Iterator[None]:
    """The service's refusals as problems. What the database refuses (an
    address already invited or a member's, bad regions) is mapped globally."""
    try:
        yield
    except OwnerOnly:
        raise problem(request, "forbidden") from None
    except NotAllowedNow:
        raise problem(request, "conflict") from None
    except EmailLimit as limit:
        raise problem(request, "rate_limited", retry_after=limit.retry_after) from None


def _regions(request: Request, grants: list[PendingAssignment]) -> list[dict[str, Any]]:
    """The planned regions as they are stored, without empty keys."""
    if any(grant.scope_type == "location" for grant in grants):
        # Whatever else the body says, as `POST /assignments` answers.
        raise problem(
            request,
            "assignment_target_not_yet_supported",
            reason=LOCATION_SCOPE_PHASE,
        )
    if any(g.region_id is None or g.location_id is not None for g in grants):
        raise problem(request, "validation_failed")
    return [grant.model_dump(mode="json", exclude_none=True) for grant in grants]


def _issued(request: Request, tenant: TenantContext, issued: Issued) -> Invitation:
    """The answer, with its email noted for after the commit."""
    made = Invitation(**issued.invitation)
    mail.note_invitation(
        request,
        mail.InvitationMail(
            invitation_id=made.id,
            tenant_id=tenant.tenant_id,
            to=made.email,
            locale=made.locale,
            tenant_name=issued.tenant_name,
            inviter_name=issued.inviter_name,
            role=made.role.value,
            expires_at=made.expires_at,
            token=issued.token,
        ),
    )
    return made


@router.get("/invitations", summary="List the tenant's invitations")
@contract("stable")
async def list_invitations(
    request: Request,
    tenant: _Manager,
    status: Annotated[Status | None, Query()] = None,
    limit: Limit = DEFAULT_LIMIT,
    cursor: Cursor = None,
) -> InvitationPage:
    """Newest first."""
    after = decode_cursor(request, cursor) if cursor else None
    rows = await InvitationService(request.state.db, tenant.tenant_id).list(
        limit=limit + 1, status=status, after=after
    )
    items, next_cursor = page_of(
        rows, limit, key=lambda r: r["created_at"], row_id=lambda r: r["id"]
    )
    return InvitationPage(
        items=[Invitation(**r) for r in items], next_cursor=next_cursor
    )


@router.post(
    "/invitations",
    summary="Invite a person to the tenant",
    status_code=201,
    openapi_extra={
        "x-problems": {
            "403": ["forbidden"],
            "409": ["invitation_exists", "already_member"],
            "422": ["assignment_target_not_yet_supported", "planned_regions_invalid"],
            "429": ["rate_limited"],
        }
    },
)
@contract("stable")
async def create_invitation(
    request: Request, tenant: _Manager, body: InvitationCreate
) -> Invitation:
    regions = _regions(request, body.pending_assignments)
    with _refusals(request):
        issued = await InvitationService(request.state.db, tenant.tenant_id).create(
            email=body.email,
            role=body.role.value,
            locale=body.locale,
            regions=regions,
            actor_role=tenant.role,
        )
    return _issued(request, tenant, issued)


@router.post(
    "/invitations/{id}/resend",
    summary="Supersede an invitation with a fresh one and resend it",
    status_code=201,
    openapi_extra={
        "x-problems": {
            "403": ["forbidden"],
            "404": ["not_found"],
            # The last two: since it was sent, the address was invited again
            # or its person became a member.
            "409": ["conflict", "invitation_exists", "already_member"],
            "429": ["rate_limited"],
        }
    },
)
@contract("stable")
async def resend_invitation(request: Request, tenant: _Manager, id: UUID) -> Invitation:
    with _refusals(request):
        issued = await InvitationService(request.state.db, tenant.tenant_id).resend(
            id, actor_role=tenant.role
        )
    return _issued(request, tenant, issued)


@router.delete(
    "/invitations/{id}",
    summary="Revoke an invitation",
    status_code=204,
    response_class=Response,
    openapi_extra={
        "x-problems": {
            "403": ["forbidden"],
            "404": ["not_found"],
            "409": ["conflict"],
        }
    },
)
@contract("stable")
async def revoke_invitation(request: Request, tenant: _Manager, id: UUID) -> Response:
    with _refusals(request):
        await InvitationService(request.state.db, tenant.tenant_id).revoke(
            id, actor_role=tenant.role
        )
    return Response(status_code=204)


@router.post(
    "/invitations/accept",
    summary="Accept an invitation (no X-Tenant-Id; a session only for call 2)",
    openapi_extra={
        "x-problems": {
            "400": ["invitation_invalid"],
            "422": ["name_required"],
            "429": ["rate_limited"],
        }
    },
)
@contract("stable")
async def accept_invitation(
    request: Request,
    user: Annotated[CurrentUser | None, Depends(optional_current_user)],
    body: InvitationAccept,
) -> InvitationAcceptResult:
    origin = client_address(request)
    decision = await invite_throttle.reserve(origin)
    if not decision.allowed:
        raise problem(request, "rate_limited", retry_after=decision.retry_after)
    token_hash = hashlib.sha256(body.token.encode("utf-8")).digest()
    try:
        if user is None:
            result = await _first_call(token_hash, origin)
        else:
            result = await _join(user, token_hash, body.full_name)
    except _Unusable:
        # The one failure that counts, so its attempt stays reserved (R9).
        raise problem(request, "invitation_invalid") from None
    except BaseException as exc:
        await invite_throttle.refund(origin)
        if isinstance(exc, AccountServiceError):
            raise problem(request, "internal_error") from None
        raise
    await invite_throttle.refund(origin)
    return result


class _Unusable(Exception):
    """A link that cannot be used: one answer, whatever the reason (FR-028)."""


@contextmanager
def _unusable_links() -> Iterator[None]:
    """P0002, and P0005 for a platform operator, who never joins a tenant."""
    try:
        yield
    except asyncpg.PostgresError as exc:
        if exc.sqlstate in ("P0002", "P0005"):
            raise _Unusable from None
        raise


async def _join(
    user: CurrentUser, token_hash: bytes, full_name: str | None
) -> InvitationAcceptResult:
    """The signed-in person joins: one database function, all or nothing (R6)."""
    with _unusable_links():
        async with request_connection(
            user_id=user.user_id, email=user.email, aal=user.aal
        ) as conn:
            tenant_id = await conn.fetchval(
                "select app.accept_invitation($1, $2)", token_hash, full_name
            )
            role = await conn.fetchval(
                "select role::text from public.memberships"
                " where tenant_id = $1 and user_id = $2",
                tenant_id,
                user.user_id,
            )
    return InvitationAcceptResult(outcome="accepted", tenant_id=tenant_id, role=role)


async def _first_call(token_hash: bytes, origin: str) -> InvitationAcceptResult:
    """Signed out: an account if there is none, and the password email (R5). No
    connection is held while the sign-in service works."""
    async with request_connection() as conn:
        step, email = await conn.fetchrow(
            "select step, email from app.invitation_next_step($1)", token_hash
        )
        if step == "invalid":
            raise _Unusable
        if step == "sign_in":
            return InvitationAcceptResult(outcome="sign_in_required")
        if step == "create_account":
            # Committed before the account is created (D21).
            with _unusable_links():
                await conn.execute("select app.record_invited_account($1)", token_hash)
    if step == "create_account":
        account = await create_account(email, origin)
        if account is not None:
            with _unusable_links():
                async with request_connection() as conn:
                    await conn.execute(
                        "select app.record_invited_account($1, $2)", token_hash, account
                    )
    await send_password_email(email, origin)
    return InvitationAcceptResult(outcome="password_setup_sent")
