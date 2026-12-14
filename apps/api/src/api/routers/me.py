"""The caller's own profile and memberships (spec 001 contract §2.3, T051).

`/me` is one of the two authenticated routes that need no `X-Tenant-Id`: it
depends on `current_user` only, never on `active_tenant`, because it answers
"who am I and where do I belong" -- a question asked before a tenant is chosen.

* Every membership is listed **with its tenant's status**, suspended ones
  included (FR-011), so the client can render the suspension message instead
  of a tenant that silently vanished. The tenant read policy uses
  `has_membership`, not `is_member`, for exactly this.
* No email address is ever returned. The address lives in `auth.users`, which
  this route never reads.
* `last_tenant_id` is a UI default, never an authorization input (FR-007):
  `active_tenant` never reads it. It is still validated on write, so it can
  only ever name a tenant the caller belongs to.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from api.contract import contract
from api.deps.current_user import CurrentUser, current_user
from api.problems import problem
from api.schemas.me import PROFILE_READ_ONLY, ProfilePatch
from api.schemas.patch_body import openapi_body, read_patch

router = APIRouter(tags=["identity"])

#: Whitelist of writable columns; SQL column names come from here, never the body.
_WRITABLE: tuple[str, ...] = ("full_name", "locale", "theme", "last_tenant_id")


async def _me(request: Request) -> dict[str, Any]:
    conn = request.state.db
    # `app.current_uid()`, not the token's `sub`: it is null for an erased
    # account (FR-045a), so an erased person's unexpired token finds nothing.
    profile = await conn.fetchrow(
        """
        select user_id, full_name, locale, theme, last_tenant_id
          from public.profiles
         where user_id = app.current_uid()
        """
    )
    if profile is None:
        raise problem(request, "unauthenticated")
    memberships = await conn.fetch(
        """
        select m.tenant_id, t.name as tenant_name, t.slug as tenant_slug,
               t.status::text as tenant_status, m.role::text as role
          from public.memberships m
          join public.tenants t on t.id = m.tenant_id
         where m.user_id = app.current_uid()
         order by t.name, t.id
        """
    )
    return {**dict(profile), "memberships": [dict(r) for r in memberships]}


@router.get("/me", summary="Read my profile and memberships")
@contract("stable")
async def read_me(
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
) -> dict[str, Any]:
    return await _me(request)


@router.patch(
    "/me",
    summary="Update my profile",
    openapi_extra=openapi_body(ProfilePatch),
)
@contract("stable")
async def update_me(
    request: Request,
    user: Annotated[CurrentUser, Depends(current_user)],
) -> dict[str, Any]:
    body = await read_patch(request, ProfilePatch, read_only=PROFILE_READ_ONLY)
    changes = {k: getattr(body, k) for k in _WRITABLE if k in body.model_fields_set}
    conn = request.state.db

    target = changes.get("last_tenant_id")
    if target is not None:
        # Any membership, suspended included: it is a UI default, and the
        # client renders the suspension message for it like any other.
        # `has_membership` answers false for a tenant that does not exist too,
        # so the response cannot be used to probe for tenants (FR-010).
        if not await conn.fetchval("select app.has_membership($1)", target):
            raise problem(
                request,
                "validation_failed",
                errors=[{"field": "last_tenant_id", "code": "not_a_member"}],
            )

    if changes:
        assignments = ", ".join(
            f"{col} = ${i}" for i, col in enumerate(changes, start=1)
        )
        updated = await conn.execute(
            f"update public.profiles set {assignments}"
            " where user_id = app.current_uid()",
            *changes.values(),
        )
        if updated != "UPDATE 1":
            # No row: an erased account (current_uid() is null), whose
            # profile the update policy also refuses.
            raise problem(request, "unauthenticated")
    return await _me(request)
