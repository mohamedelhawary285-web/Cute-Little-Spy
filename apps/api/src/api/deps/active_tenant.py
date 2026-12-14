"""The acting tenant, resolved from the database every request (spec 001 T033).

**No cache (D52 / research RD-05).** Membership and role are read on every
request, because they are exactly the facts that must not be stale: a
revocation has to take effect on the next call, not when a TTL expires. A cache
here would make "remove this person" mean "remove them eventually".

**`profiles.last_tenant_id` is never consulted** (FR-007, FR-008, FR-012), and
neither is a sole membership. A tenant route without `X-Tenant-Id` is
`tenant_header_missing` 400 -- never resolved to a default, however convenient,
because a request that does not say which tenant it means is ambiguous and
guessing would eventually guess wrong.

The four outcomes are distinguished with `app.has_membership` versus
`app.is_member` (D38, T034). The difference is the whole reason both exist:
`has_membership` ignores tenant status, `is_member` requires `active`. So

    has_membership = false  ->  tenant_not_member 403
    has_membership = true, is_member = false  ->  tenant_suspended 423

and a tenant that does not exist takes the SAME path as one the caller is not a
member of (FR-010): no response, status or timing distinguishes them, so a
caller cannot enumerate tenants by probing.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Header, Request

from api.deps.current_user import CurrentUser, current_user
from api.problems import problem
from api.security.security_events import note_refusal

__all__ = ["ActiveTenant", "TenantContext", "active_tenant", "resolve_tenant"]


@dataclass(frozen=True, slots=True)
class TenantContext:
    tenant_id: UUID
    role: str
    #: The Field Supervisor's assigned region ids. Empty for every other role --
    #: they are not scope-limited, and an empty list must never be read as
    #: "no access" for them (see require_scope).
    assignments: tuple[UUID, ...] = field(default=())

    @property
    def is_scope_limited(self) -> bool:
        return self.role == "field_supervisor"


async def resolve_tenant(request: Request, user: CurrentUser) -> TenantContext:
    """Resolve the acting tenant for an already-verified user.

    The body of `active_tenant`, factored out so a route family that must map
    the shared refusals to its own contract slugs (spec 010 §6 names
    `not_a_member` where the frozen catalogue says `tenant_not_member`) can
    call it directly, catch the shared problem, and re-raise its own -- without
    duplicating the D38 membership/status logic that must never drift between
    the two spellings.
    """
    raw = request.headers.get("x-tenant-id")
    if not raw:
        raise problem(request, "tenant_header_missing")
    try:
        tenant_id = UUID(raw)
    except ValueError:
        # A malformed header is not a membership question, and answering
        # `validation_failed` here would tell the caller the id was well-formed
        # in every other case. Same outcome as a tenant they cannot reach.
        note_refusal(request, "not_a_member", target_tenant=None)
        raise problem(request, "tenant_not_member") from None

    conn = request.state.db
    row = await conn.fetchrow(
        """
        select app.has_membership($1) as has_membership,
               app.is_member($1)      as is_member,
               (select m.role::text
                  from public.memberships m
                 where m.tenant_id = $1 and m.user_id = app.current_uid()) as role
        """,
        tenant_id,
    )

    if not row["has_membership"]:
        # Also the answer for a tenant that does not exist (FR-010). Recorded
        # after the response either way, naming the tenant asked for (FR-047).
        note_refusal(request, "not_a_member", target_tenant=tenant_id)
        raise problem(request, "tenant_not_member")
    if not row["is_member"]:
        raise problem(request, "tenant_suspended")
    if not row["role"]:
        # has_membership true with no readable role would mean the membership
        # row is invisible to its own owner -- a policy bug, not a caller
        # error. Refuse rather than proceed with an unknown role.
        raise problem(request, "tenant_not_member")

    assignments: tuple[UUID, ...] = ()
    if row["role"] == "field_supervisor":
        assignments = tuple(
            r["region_id"]
            for r in await conn.fetch(
                "select app.assigned_region_ids($1) as region_id", tenant_id
            )
            if r["region_id"] is not None
        )

    return TenantContext(tenant_id=tenant_id, role=row["role"], assignments=assignments)


#: The acting-tenant header, DECLARED so the OpenAPI document tells a client
#: every tenant-scoped operation needs it. Only documentation: optional at the
#: framework level so a missing header is `tenant_header_missing` and a
#: malformed one `tenant_not_member` (http-api §1), not FastAPI's 422.
TenantHeader = Annotated[
    str | None,
    Header(
        alias="X-Tenant-Id",
        description="The acting tenant's id. Required on every tenant-scoped "
        "operation; missing -> tenant_header_missing (400).",
    ),
]


async def active_tenant(
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
    x_tenant_id: TenantHeader = None,
) -> TenantContext:
    return await resolve_tenant(request, user)


ActiveTenant = Annotated[TenantContext, Depends(active_tenant)]
