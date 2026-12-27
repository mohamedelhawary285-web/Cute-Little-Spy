"""Assignments (spec 001 contract §2.6; T070; FR-033, FR-035, FR-036, FR-038, FR-039).

Who may do what (contract §3, row "Assignments"):

* **Owner, Admin** -- read every row, grant, revoke.
* **Analyst** -- read every row (`R`), nothing else.
* **Field Supervisor** -- read **their own rows only**. The filter is applied
  here AND by RLS (`user_assignments_select`: own rows, or owner/admin/analyst),
  so either layer alone keeps another supervisor's scope out of the answer.
* **Viewer** -- nothing.

`require_scope` is not attached to these operations, on purpose: it places a
caller inside or outside a NAMED region, and no assignments operation names a
region the caller wants to reach. Its exemption list (Owner, Admin, Analyst)
covers every role that may write here, and the one scope-limited role is
narrowed to its own rows instead -- which is the scope rule for this resource.

`scope_type: "location"` is refused here, before the database, with
`assignment_target_not_yet_supported` and `reason: "P2"` -- store-level scope
arrives with the P2 locations model (D40). The request shape is final, so no
client changes when it is enabled (FR-038). `P0008` (the member is not a Field
Supervisor) propagates and is mapped globally to `assignment_role_invalid`.

`DELETE` is a revocation: it sets `revoked_at` and never deletes the row
(FR-036). It takes effect on the subject's next request because
`active_tenant` resolves scope from the database every time (D52). Every grant
and every revocation writes exactly one `audit.write` row in the same
transaction (FR-039).
"""

from __future__ import annotations

import json
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict

from api.contract import contract
from api.deps.active_tenant import TenantContext
from api.deps.require_role import require_role
from api.pagination import DEFAULT_LIMIT, MAX_LIMIT, iso_z, page, parse_cursor
from api.problems import problem
from py_core.repositories.base import TenantRepository

router = APIRouter(tags=["assignments"])

_READERS = ("owner", "admin", "analyst", "field_supervisor")
_WRITERS = ("owner", "admin")

#: The phase that brings store-level scope (D40), named in the refusal.
LOCATION_SCOPE_PHASE = "P2"

_COLUMNS = (
    "id",
    "user_id",
    "scope_type",
    "region_id",
    "location_id",
    "can_submit",
    "assigned_by",
    "created_at",
    "revoked_at",
)


class AssignmentRepository(TenantRepository):
    table = "user_assignments"
    columns = _COLUMNS


class AssignmentCreate(BaseModel):
    """Final shape (FR-038): `location` is accepted here and refused in behaviour."""

    model_config = ConfigDict(extra="forbid")

    user_id: UUID
    scope_type: Literal["region", "location"]
    region_id: UUID | None = None
    location_id: UUID | None = None
    can_submit: bool = True


class AssignmentOut(BaseModel):
    id: UUID
    user_id: UUID
    scope_type: Literal["region", "location"]
    region_id: UUID | None
    location_id: UUID | None
    can_submit: bool
    assigned_by: UUID | None
    created_at: str
    revoked_at: str | None
    # R15 (spec 002): the region's names ride with the row, so a Field
    # Supervisor -- refused by `GET /regions` -- can show "My area" by name.
    # Present on every row; null when the row names no region (a location
    # row, when store-level scope lands, or a region since removed).
    region_name_en: str | None
    region_name_ar: str | None


class AssignmentPage(BaseModel):
    items: list[AssignmentOut]
    next_cursor: str | None  # present on every page, null on the last (http-api §1)


def _out(row: Any) -> dict[str, Any]:
    out = {c: row[c] for c in _COLUMNS}
    out["scope_type"] = str(row["scope_type"])
    out["created_at"] = iso_z(row["created_at"])
    out["revoked_at"] = iso_z(row["revoked_at"])
    # Rows read by the list query carry the names (joined there); rows from
    # an INSERT ... RETURNING do not, until the caller adds them. Either way
    # the keys are present on the wire -- null, never absent (see the model).
    for name in ("region_name_en", "region_name_ar"):
        try:
            out[name] = row[name]
        except (KeyError, IndexError):
            out[name] = None
    return out


async def _audit(
    request: Request, tenant: TenantContext, action: str, row: Any
) -> None:
    meta = {
        "user_id": row["user_id"],
        "scope_type": str(row["scope_type"]),
        "region_id": row["region_id"],
    }
    await request.state.db.execute(
        "select audit.write($1, $2, 'user_assignment', $3, $4::jsonb)",
        tenant.tenant_id,
        action,
        row["id"],
        json.dumps(meta, default=str),
    )


@router.get("/assignments", summary="List assignments", response_model=AssignmentPage)
@contract("stable")
async def list_assignments(
    request: Request,
    tenant: Annotated[TenantContext, Depends(require_role(*_READERS))],
    user_id: Annotated[UUID | None, Query()] = None,
    include_revoked: Annotated[bool, Query()] = False,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
) -> dict[str, Any]:
    """Every row for Owner, Admin and Analyst; a Field Supervisor's own rows.

    A supervisor's `user_id` filter is ANDed with "own rows", so naming
    somebody else yields an empty page -- never their rows, never a refusal
    that would confirm they exist.
    """
    after_key: str | None = None
    after_id: UUID | None = None
    if cursor is not None:
        decoded = parse_cursor(cursor)
        if decoded is None:
            raise problem(request, "validation_failed")
        after_key, after_id = decoded
    rows = await request.state.db.fetch(
        f"""
        select {", ".join("ua." + c for c in _COLUMNS)},
               region.name_en as region_name_en,
               region.name_ar as region_name_ar
          from public.user_assignments ua
          left join public.regions region
            on region.id = ua.region_id
           and region.tenant_id = ua.tenant_id
         where ua.tenant_id = $1
           and (not $2::boolean or ua.user_id = app.current_uid())
           and ($3::uuid is null or ua.user_id = $3)
           and ($4::boolean or ua.revoked_at is null)
           and ($5::text is null or (ua.created_at, ua.id) > ($5::timestamptz, $6::uuid))
         order by ua.created_at, ua.id
         limit $7
        """,
        tenant.tenant_id,
        tenant.is_scope_limited,
        user_id,
        include_revoked,
        after_key,
        after_id,
        limit + 1,
    )
    result = page([dict(r) for r in rows], limit, "created_at")
    result["items"] = [_out(r) for r in result["items"]]
    return result


@router.post(
    "/assignments",
    summary="Grant an assignment",
    status_code=201,
    response_model=AssignmentOut,
    openapi_extra={
        "x-problems": {
            "422": ["assignment_target_not_yet_supported", "assignment_role_invalid"]
        }
    },
)
@contract("stable")
async def create_assignment(
    request: Request,
    body: AssignmentCreate,
    tenant: Annotated[TenantContext, Depends(require_role(*_WRITERS))],
) -> dict[str, Any]:
    if body.scope_type == "location":
        # Before the database, whatever else the body says: the refusal names
        # the phase, and the CHECK underneath would only say "invalid".
        raise problem(
            request,
            "assignment_target_not_yet_supported",
            reason=LOCATION_SCOPE_PHASE,
        )
    if body.region_id is None or body.location_id is not None:
        raise problem(request, "validation_failed")
    row = await request.state.db.fetchrow(
        f"""
        insert into public.user_assignments
               (tenant_id, user_id, scope_type, region_id, can_submit, assigned_by)
        values ($1, $2, 'region', $3, $4, app.current_uid())
        returning {", ".join(_COLUMNS)}
        """,
        tenant.tenant_id,
        body.user_id,
        body.region_id,
        body.can_submit,
    )
    await _audit(request, tenant, "assignment.granted", row)
    # The 201 answers the same shape as a list row (R15): look the region's
    # names up in this tenant, so the granted row never answers null names
    # for a region that exists.
    names = await request.state.db.fetchrow(
        "select name_en, name_ar from public.regions"
        " where tenant_id = $1 and id = $2",
        tenant.tenant_id,
        body.region_id,
    )
    out = _out(row)
    out["region_name_en"] = names["name_en"] if names else None
    out["region_name_ar"] = names["name_ar"] if names else None
    return out


@router.delete("/assignments/{id}", summary="Revoke an assignment", status_code=204)
@contract("stable")
async def revoke_assignment(
    request: Request,
    id: UUID,
    tenant: Annotated[TenantContext, Depends(require_role(*_WRITERS))],
) -> Response:
    """Sets `revoked_at`; the row stays as the record of the scope once held.

    Revoking a row already revoked changes nothing, so it answers 204 and
    writes no second audit row -- one row per change, not per request.
    """
    row = await AssignmentRepository(request.state.db, tenant.tenant_id).get(
        id, for_write=True
    )
    if row["revoked_at"] is None:
        revoked = await request.state.db.fetchrow(
            f"""
            update public.user_assignments set revoked_at = now()
             where tenant_id = $1 and id = $2
            returning {", ".join(_COLUMNS)}
            """,
            tenant.tenant_id,
            id,
        )
        await _audit(request, tenant, "assignment.revoked", revoked)
    return Response(status_code=204)


__all__ = ["AssignmentRepository", "LOCATION_SCOPE_PHASE", "router"]
