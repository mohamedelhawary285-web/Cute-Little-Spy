"""Invitations (spec 001 contract §2.8, T059) -- shape frozen, behaviour spec 002.

The five operations are declared `stable` with their FINAL request and
response shapes and answer `501 Not Implemented` until spec `002` builds the
workflow (`docs/architecture/invitations.md`). They stay listed in
`contracts/not_implemented.txt`; `contract(..., implemented=False)` is what
keeps the contract test counting them as a declared gap.

The shapes come from `public.invitations` (data-model §4.5) and the workflow
document:

* **The token never appears in a response.** The raw token exists once, in the
  email link; `token_hash` is not even granted to `authenticated` at column
  level. Only `POST /invitations/accept` carries a token, and only inbound.
* **`DELETE` is a revocation** (`revoked_at`), and **resend issues a new row**
  that supersedes the old one, because `email`, `role` and `token_hash` are
  immutable on a row.
* **`POST /invitations/accept` needs no session and no `X-Tenant-Id`** (D39):
  call 1 for a person with no account is made signed out. A bearer token, when
  one is sent, is still verified -- an invalid token is `unauthenticated`
  rather than silently ignored.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field

from api.contract import contract
from api.deps.active_tenant import TenantContext
from api.deps.current_user import CurrentUser, optional_current_user
from api.deps.require_role import require_role
from api.problems import not_implemented
from py_core.domain.roles import MemberRole

router = APIRouter(tags=["invitations"])

#: The `invitations.email` CHECK, so the API refuses what the database would.
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"

_NOT_IMPLEMENTED = {
    501: {
        "description": "Declared; the behaviour ships with spec 002.",
        "content": {"application/problem+json": {}},
    }
}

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

    email: Annotated[str, Field(max_length=320, pattern=EMAIL_PATTERN)]
    role: MemberRole
    pending_assignments: list[PendingAssignment] = Field(
        default_factory=list, max_length=100
    )


class Invitation(BaseModel):
    """An invitation as its managers see it. Never carries the token or its hash."""

    id: UUID
    email: str
    role: MemberRole
    pending_assignments: list[PendingAssignment]
    #: Derived from the lifecycle columns: `superseded_by`, `revoked_at` and
    #: `accepted_at` decide, then `expires_at` against now.
    status: Literal["pending", "accepted", "revoked", "superseded", "expired"]
    invited_by: UUID | None
    expires_at: datetime
    accepted_at: datetime | None
    revoked_at: datetime | None
    superseded_by: UUID | None
    created_at: datetime


class InvitationPage(BaseModel):
    """Contract §1 pagination: an opaque cursor, `null` on the last page."""

    items: list[Invitation]
    next_cursor: str | None


class InvitationAccept(BaseModel):
    """`POST /invitations/accept`: the raw token from the email link."""

    model_config = ConfigDict(extra="forbid")

    token: Annotated[str, Field(min_length=1, max_length=512)]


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


@router.get(
    "/invitations",
    summary="List the tenant's invitations",
    response_model=InvitationPage,
    responses=_NOT_IMPLEMENTED,
)
@contract("stable", implemented=False)
async def list_invitations(
    request: Request,
    tenant: _Manager,
    status: Annotated[
        Literal["pending", "accepted", "revoked", "superseded", "expired"] | None,
        Query(),
    ] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
):
    return not_implemented(request)


@router.post(
    "/invitations",
    summary="Invite a person to the tenant",
    status_code=201,
    response_model=Invitation,
    responses=_NOT_IMPLEMENTED,
)
@contract("stable", implemented=False)
async def create_invitation(request: Request, tenant: _Manager, body: InvitationCreate):
    return not_implemented(request)


@router.post(
    "/invitations/{id}/resend",
    summary="Supersede an invitation with a fresh one and resend it",
    status_code=201,
    response_model=Invitation,
    responses=_NOT_IMPLEMENTED,
)
@contract("stable", implemented=False)
async def resend_invitation(request: Request, tenant: _Manager, id: UUID):
    return not_implemented(request)


@router.delete(
    "/invitations/{id}",
    summary="Revoke an invitation",
    status_code=204,
    responses=_NOT_IMPLEMENTED,
)
@contract("stable", implemented=False)
async def revoke_invitation(request: Request, tenant: _Manager, id: UUID):
    return not_implemented(request)


@router.post(
    "/invitations/accept",
    summary="Accept an invitation (no X-Tenant-Id; a session only for call 2)",
    response_model=InvitationAcceptResult,
    responses=_NOT_IMPLEMENTED,
)
@contract("stable", implemented=False)
async def accept_invitation(
    request: Request,
    user: Annotated[CurrentUser | None, Depends(optional_current_user)],
    body: InvitationAccept,
):
    return not_implemented(request)
