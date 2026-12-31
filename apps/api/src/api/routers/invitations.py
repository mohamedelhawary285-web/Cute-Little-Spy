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
* **`POST /invitations/accept` needs no session and no `X-Tenant-Id`** (D80): a
  person with no account sends the invited address, a name and a password, and
  joins and is signed in with that one call. Without a password a signed-out call changes
  nothing and says what the person needs. A bearer token, when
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
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StringConstraints,
)

from api import mail
from api.contract import contract
from api.db import request_connection
from api.deps.active_tenant import TenantContext
from api.deps.current_user import CurrentUser, optional_current_user
from api.deps.require_role import require_role
from api.pagination import DEFAULT_LIMIT, Cursor, Limit, decode_cursor, page_of
from api.problems import problem
from api.routers.assignments import LOCATION_SCOPE_PHASE
from api.routers.auth import SessionResponse, session_aal
from api.security import invite_throttle
from api.security.client_address import client_address
from api.security.invited_account import (
    AccountServiceError,
    PasswordRefused,
    create_account,
    first_sign_in,
)
from api.security.security_events import note_session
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


def _password_length(value: SecretStr) -> SecretStr:
    """FR-017 in every environment. The sign-in service reads 72 bytes at most."""
    text = value.get_secret_value()
    if len(text) < 10 or len(text.encode("utf-8", "surrogatepass")) > 72:
        raise ValueError("between 10 characters and 72 bytes")
    return value


class InvitationAccept(BaseModel):
    """`POST /invitations/accept`: the raw token from the email link."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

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
    #: Typed by a person with no account: it must be the invited address, which no
    #: answer names. Ignored for anyone else, as the password is.
    email: Annotated[str, Field(max_length=320, repr=False)] | None = None
    #: Of a person with no account, who joins with it. Never used for
    #: anyone else: an invitation does not change an account that exists.
    password: Annotated[SecretStr, AfterValidator(_password_length)] | None = None


class InvitationAcceptResult(BaseModel):
    """What the client does next (D80, `invitations.md` §2).

    * `accepted` -- the membership exists; `tenant_id` and `role` name it.
      For a person who had no account, `session` signs them in.
    * `account_required` -- the invited address has no account. Nothing changed;
      the person accepts with a name and a password of their choice.
    * `sign_in_required` -- the invited address has an account and the caller
      is not signed in as it.

    Every failure (unknown, expired, revoked, superseded, accepted, wrong
    address) is the one `invitation_invalid` problem, never an outcome here.
    """

    outcome: Literal["accepted", "account_required", "sign_in_required"]
    tenant_id: UUID | None = None
    role: MemberRole | None = None
    session: SessionResponse | None = Field(default=None, repr=False)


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
    summary="Accept an invitation (no X-Tenant-Id; signed in, or with a new password)",
    openapi_extra={
        "x-problems": {
            "400": ["invitation_invalid"],
            "422": [
                "name_required",
                "password_refused",
                "invitation_email_mismatch",
            ],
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
            result = await _signed_out(request, token_hash, body, origin)
        else:
            result = await _join(user, token_hash, body.full_name)
    except _Unusable:
        # The one failure that counts, so its attempt stays reserved (R9).
        raise problem(request, "invitation_invalid") from None
    except _OtherAddress:
        # A guess, so it counts as well.
        raise problem(request, "invitation_email_mismatch") from None
    except PasswordRefused:
        await invite_throttle.refund(origin)
        raise problem(request, "password_refused") from None
    except BaseException as exc:
        await invite_throttle.refund(origin)
        if isinstance(exc, AccountServiceError):
            raise problem(request, "internal_error") from None
        raise
    await invite_throttle.refund(origin)
    return result


class _OtherAddress(Exception):
    """Somebody who does not know the invited address."""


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


async def _signed_out(
    request: Request, token_hash: bytes, body: InvitationAccept, origin: str
) -> InvitationAcceptResult:
    """Signed out: a new person joins with a password of their own (R5). No
    connection is held while the sign-in service works."""
    async with request_connection() as conn:
        step, email = await conn.fetchrow(
            "select step, email from app.invitation_next_step($1)", token_hash
        )
        if step == "invalid":
            raise _Unusable
        if step != "create_account":
            # Also an account nobody has used yet: whoever holds the link must
            # not choose the password of an account that exists.
            return InvitationAcceptResult(outcome="sign_in_required")
        if body.password is None:
            return InvitationAcceptResult(outcome="account_required")
        # Stored in lower case.
        if (body.email or "").strip().lower() != email:
            raise _OtherAddress
        if not body.full_name:
            raise problem(request, "name_required")
        # Committed before the account is created (D21).
        with _unusable_links():
            await conn.execute("select app.record_invited_account($1)", token_hash)
    password = body.password.get_secret_value()
    account = await create_account(email, password, origin)
    if account is None:
        return InvitationAcceptResult(outcome="sign_in_required")
    with _unusable_links():
        async with request_connection() as conn:
            await conn.execute(
                "select app.record_invited_account($1, $2)", token_hash, account
            )
    # From here on they are a signed-in person like any other: the service role
    # neither signs them in nor makes them a member.
    session = SessionResponse.model_validate(
        await first_sign_in(email, password, origin)
    )
    aal = session_aal(session.access_token)
    note_session(request, actor=session.user.id, aal=aal)
    user = CurrentUser(user_id=session.user.id, email=email, aal=aal)
    result = await _join(user, token_hash, body.full_name)
    return result.model_copy(update={"session": session})
