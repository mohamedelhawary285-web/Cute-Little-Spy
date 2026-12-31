"""Spec 001 members routes (contracts/http-api.md section 2.4; T064, T073).

Read is Owner, Admin and Analyst; every write is Owner or Admin, and the
transfer is Owner only -- each gate names its roles explicitly (FR-025).

**The membership guards are the database's.** An admin acting on an owner
(`42501` -> `forbidden`), the last owner (`P0001` -> `last_owner_protected`)
and a platform admin (`P0005` -> `platform_admin_conflict`) are raised by the
triggers on `public.memberships` and mapped to slugs globally; these handlers
let the error propagate rather than pre-check in Python, so the answer is the
one the guard actually gave. Leaving `field_supervisor` withdraws the member's
assignments in a trigger that audits itself (FR-036a).

A `user_id` that is not a member of the acting tenant -- unknown, or a member
of another tenant -- raises `RecordNotFound` from the repository, which the app
renders as the one `not_found` body (FR-003a). No handler here branches on
which of the two it was.

Spec 002 amends the 001 rule "no email in any body" for the three reading
roles: `GET /members` and the `PATCH` answer gain `email` on `Member` (null
only when the account has none; always present on the wire), and decision
C1 (T067) adds `assignment_count` to the same answers -- current assignments
for a Field Supervisor, 0 otherwise, always present. Request bodies
still carry no address (`RoleChange`/`OwnershipTransfer` forbid extras), and
the 204 DELETE/transfer answers carry no body at all. The router gate below
is the first of three layers; the service joins addresses only for
Owner/Admin/Analyst, and `app.member_emails` (0073) enforces the same.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from api import mail
from api.pagination import DEFAULT_LIMIT, Cursor, Limit, decode_cursor, page_of
from api.contract import contract
from api.deps.active_tenant import TenantContext
from api.deps.require_role import require_role
from api.problems import problem
from py_core.services.membership_service import MemberChanged, MembershipService

router = APIRouter(tags=["members"])

Role = Literal["owner", "admin", "analyst", "field_supervisor", "viewer"]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RoleChange(_Body):
    role: Role
    #: The role the caller saw. Sent, a member who has another by now is a
    #: `conflict` and nothing changes.
    expected_role: Role | None = None


class OwnershipTransfer(_Body):
    to_user_id: UUID


class Member(BaseModel):
    user_id: UUID
    role: Role
    full_name: str | None
    created_at: datetime
    # Spec 002: always present on the wire -- a string when the account has
    # an address, null only when it has none (never absent, never "").
    # Required (no default) so OpenAPI emits `[string, "null"]` in
    # `required`; FastAPI serialises via pydantic-core, so this field, not
    # any `model_dump` behaviour, is what the route actually puts on the wire.
    email: str | None
    # T067 decision C1: always present, never null -- how many current (not
    # revoked) assignments the member holds when they are a Field Supervisor,
    # and 0 for every other role. Required with `ge=0` (no default) so the
    # wire contract is `integer >= 0`, present on every item and on the PATCH
    # answer. Read-model only: it feeds the role-change dialog's sentence;
    # the server guards still decide on confirm.
    assignment_count: int = Field(ge=0)


class MemberPage(BaseModel):
    """http-api §1: `{items, next_cursor}`; `next_cursor` is null on the last page."""

    items: list[Member]
    next_cursor: str | None


@router.get("/members", summary="List the tenant's members")
@contract("stable")
async def list_members(
    request: Request,
    tenant: Annotated[
        TenantContext, Depends(require_role("owner", "admin", "analyst"))
    ],
    limit: Limit = DEFAULT_LIMIT,
    cursor: Cursor = None,
) -> MemberPage:
    service = MembershipService(request.state.db, tenant.tenant_id)
    after = decode_cursor(request, cursor) if cursor else None
    # One extra row says whether a next page exists without a count query.
    rows = await service.list_members(
        limit=limit + 1, after=after, caller_role=tenant.role
    )
    items, next_cursor = page_of(
        rows, limit, key=lambda r: r["created_at"], row_id=lambda r: r["user_id"]
    )
    return MemberPage(items=[Member(**r) for r in items], next_cursor=next_cursor)


@router.patch(
    "/members/{user_id}",
    summary="Change a member's role",
    # An id that is not a member of this tenant answers 404; the contract must
    # say so rather than let the response go undocumented.
    openapi_extra={
        "x-problems": {
            "404": ["not_found"],
            "409": ["conflict", "last_owner_protected"],
        }
    },
)
@contract("stable")
async def change_member_role(
    request: Request,
    user_id: UUID,
    body: RoleChange,
    tenant: Annotated[TenantContext, Depends(require_role("owner", "admin"))],
) -> Member:
    service = MembershipService(request.state.db, tenant.tenant_id)
    try:
        changed = await service.change_role(
            user_id,
            body.role,
            caller_role=tenant.role,
            expected_role=body.expected_role,
        )
    except MemberChanged:
        raise problem(request, "conflict") from None
    return Member(**changed)


@router.delete(
    "/members/{user_id}",
    summary="Remove a member",
    status_code=204,
    response_class=Response,
    openapi_extra={
        "x-problems": {
            "404": ["not_found"],
            "409": ["conflict", "last_owner_protected"],
        }
    },
)
@contract("stable")
async def remove_member(
    request: Request,
    user_id: UUID,
    tenant: Annotated[TenantContext, Depends(require_role("owner", "admin"))],
    expected_role: Role | None = None,
) -> Response:
    service = MembershipService(request.state.db, tenant.tenant_id)
    try:
        await service.remove(user_id, expected_role=expected_role)
    except MemberChanged:
        raise problem(request, "conflict") from None
    return Response(status_code=204)


@router.post(
    "/members/transfer-ownership",
    summary="Transfer ownership to another member",
    status_code=204,
    response_class=Response,
    openapi_extra={"x-problems": {"404": ["not_found"], "409": ["conflict"]}},
)
@contract("stable")
async def transfer_ownership(
    request: Request,
    body: OwnershipTransfer,
    tenant: Annotated[TenantContext, Depends(require_role("owner"))],
) -> Response:
    caller = UUID(str(request.state.user_id))
    if body.to_user_id == caller:
        # Promote-then-demote onto oneself is a demotion with extra steps; the
        # request is malformed rather than a conflict with any state.
        raise problem(request, "validation_failed")
    service = MembershipService(request.state.db, tenant.tenant_id)
    await service.transfer_ownership(caller, body.to_user_id)
    told = await service.transfer_notice(caller, body.to_user_id)
    for reader in ("new", "previous"):
        # Sent after the commit; a failed email never undoes the transfer (FR-049).
        mail.note_ownership(
            request,
            mail.OwnershipMail(
                tenant_id=tenant.tenant_id,
                reader=reader,
                to=told[f"{reader}_email"],
                locale=told[f"{reader}_locale"],
                tenant_name=told["tenant_name"],
                new_owner=told["new_name"],
                previous_owner=told["previous_name"],
                other_owner=told["other_owner"],
                at=told["at"],
            ),
        )
    return Response(status_code=204)
