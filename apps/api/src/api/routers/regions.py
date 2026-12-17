"""Regions (spec 001 contract §2.5; T069; FR-031, FR-032, FR-039).

Read is Owner, Admin and Analyst; every write is Owner or Admin (contract §3).
A Field Supervisor and a Viewer are absent from the row and are refused.

**The database owns the hierarchy rules.** `app.tg_region_no_cycle` raises
`P0006` (cycle) and `P0007` (depth over eight); both propagate and are mapped
globally to `region_hierarchy_invalid` with their `reason`.

Two refusals are decided here as well, before the write, and each is stated
where it is made:

* **A parent outside the acting tenant.** The composite FK `regions_parent_fk`
  refuses it, but the response must carry `reason: cross_tenant_parent`. The
  check asks only "is this id a region of MY tenant", so an unknown id and
  another tenant's id take the same path and the same body (FR-010's rule).
* **A region still in use.** `regions_parent_fk` (children) and
  `user_assignments_region_fk` (any assignment, live or revoked) are
  `ON DELETE RESTRICT`, but `locations_tenant_region_fkey` and
  `market_share_tenant_region_fkey` are `ON DELETE CASCADE` -- deleting a
  region would silently delete the market data filed under it. All four are
  refused as `region_in_use` here; the RESTRICT keys remain the backstop
  against a concurrent insert.

Every create, rename, re-parent and delete writes exactly one `audit.write`
row in the same transaction as the change (FR-039).
"""

from __future__ import annotations

import json
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, StringConstraints

from api.contract import contract
from api.deps.active_tenant import TenantContext
from api.deps.require_role import require_role
from api.pagination import DEFAULT_LIMIT, MAX_LIMIT, iso_z, page, parse_cursor
from api.problems import problem
from py_core.repositories.base import TenantRepository

router = APIRouter(tags=["regions"])

_READERS = ("owner", "admin", "analyst")
_WRITERS = ("owner", "admin")

_COLUMNS = (
    "id",
    "name_en",
    "name_ar",
    "parent_region_id",
    "country",
    "created_at",
    "updated_at",
)

RegionName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
]
Country = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]


class RegionRepository(TenantRepository):
    table = "regions"
    columns = _COLUMNS


class RegionCreate(BaseModel):
    """Both names are required: the product is fully bilingual (FR-031)."""

    model_config = ConfigDict(extra="forbid")

    name_en: RegionName
    name_ar: RegionName
    parent_region_id: UUID | None = None
    country: Country


class RegionUpdate(BaseModel):
    """Rename and/or re-parent. An explicit `parent_region_id: null` makes the
    region a root; an absent field is left unchanged."""

    model_config = ConfigDict(extra="forbid")

    name_en: RegionName | None = None
    name_ar: RegionName | None = None
    parent_region_id: UUID | None = None
    country: Country | None = None


class RegionOut(BaseModel):
    id: UUID
    name_en: str
    name_ar: str
    parent_region_id: UUID | None
    country: str
    created_at: str
    updated_at: str


class RegionPage(BaseModel):
    items: list[RegionOut]
    next_cursor: str | None  # present on every page, null on the last (http-api §1)


def _out(row: Any) -> dict[str, Any]:
    out = {c: row[c] for c in _COLUMNS}
    out["created_at"] = iso_z(row["created_at"])
    out["updated_at"] = iso_z(row["updated_at"])
    return out


async def _audit(
    request: Request, tenant: TenantContext, action: str, region_id: UUID, meta: dict
) -> None:
    await request.state.db.execute(
        "select audit.write($1, $2, 'region', $3, $4::jsonb)",
        tenant.tenant_id,
        action,
        region_id,
        json.dumps(meta, default=str),
    )


async def _require_parent_in_tenant(
    request: Request, tenant: TenantContext, parent_id: UUID
) -> None:
    """A parent that is not a region of the acting tenant -- unknown or another
    tenant's, deliberately indistinguishable -- is `cross_tenant_parent`."""
    ok = await request.state.db.fetchval(
        "select exists (select 1 from public.regions where tenant_id = $1 and id = $2)",
        tenant.tenant_id,
        parent_id,
    )
    if not ok:
        raise problem(request, "region_hierarchy_invalid", reason="cross_tenant_parent")


@router.get("/regions", summary="List the tenant's regions", response_model=RegionPage)
@contract("stable")
async def list_regions(
    request: Request,
    tenant: Annotated[TenantContext, Depends(require_role(*_READERS))],
    parent_region_id: Annotated[UUID | None, Query()] = None,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
) -> dict[str, Any]:
    """The whole tree, flat, ordered by English name; with `parent_region_id`,
    one level -- that region's direct children only."""
    after_key: str | None = None
    after_id: UUID | None = None
    if cursor is not None:
        decoded = parse_cursor(cursor)
        if decoded is None:
            raise problem(request, "validation_failed")
        after_key, after_id = decoded
    rows = await request.state.db.fetch(
        f"""
        select {", ".join(_COLUMNS)}
          from public.regions
         where tenant_id = $1
           and ($2::uuid is null or parent_region_id = $2)
           and ($3::text is null or (name_en, id) > ($3, $4::uuid))
         order by name_en, id
         limit $5
        """,
        tenant.tenant_id,
        parent_region_id,
        after_key,
        after_id,
        limit + 1,
    )
    result = page([dict(r) for r in rows], limit, "name_en")
    result["items"] = [_out(r) for r in result["items"]]
    return result


@router.post(
    "/regions",
    summary="Create a region",
    status_code=201,
    response_model=RegionOut,
    openapi_extra={"x-problems": {"422": ["region_hierarchy_invalid"]}},
)
@contract("stable")
async def create_region(
    request: Request,
    body: RegionCreate,
    tenant: Annotated[TenantContext, Depends(require_role(*_WRITERS))],
) -> dict[str, Any]:
    if body.parent_region_id is not None:
        await _require_parent_in_tenant(request, tenant, body.parent_region_id)
    row = await request.state.db.fetchrow(
        f"""
        insert into public.regions
               (tenant_id, name_en, name_ar, parent_region_id, country, created_by)
        values ($1, $2, $3, $4, $5, app.current_uid())
        returning {", ".join(_COLUMNS)}
        """,
        tenant.tenant_id,
        body.name_en,
        body.name_ar,
        body.parent_region_id,
        body.country,
    )
    await _audit(
        request,
        tenant,
        "region.created",
        row["id"],
        {"parent_region_id": row["parent_region_id"], "country": row["country"]},
    )
    return _out(row)


@router.patch(
    "/regions/{id}",
    summary="Rename or re-parent a region",
    openapi_extra={"x-problems": {"422": ["region_hierarchy_invalid"]}},
)
@contract("stable")
async def update_region(
    request: Request,
    id: UUID,
    body: RegionUpdate,
    tenant: Annotated[TenantContext, Depends(require_role(*_WRITERS))],
) -> RegionOut:
    fields = body.model_fields_set
    # Names and country are NOT NULL: an explicit null is a bad request, not
    # an instruction. Only `parent_region_id` may be set to null (a root).
    if not fields or any(
        getattr(body, f) is None for f in fields if f != "parent_region_id"
    ):
        raise problem(request, "validation_failed")

    before = await RegionRepository(request.state.db, tenant.tenant_id).get(
        id, for_write=True
    )
    if "parent_region_id" in fields and body.parent_region_id is not None:
        await _require_parent_in_tenant(request, tenant, body.parent_region_id)

    # Column names come from the model's own field names, never from input.
    ordered = [
        f for f in ("name_en", "name_ar", "parent_region_id", "country") if f in fields
    ]
    assignments = ", ".join(f"{f} = ${i + 3}" for i, f in enumerate(ordered))
    row = await request.state.db.fetchrow(
        f"""
        update public.regions set {assignments}
         where tenant_id = $1 and id = $2
        returning {", ".join(_COLUMNS)}
        """,
        tenant.tenant_id,
        id,
        *(getattr(body, f) for f in ordered),
    )
    changes = {
        f: {"from": before[f], "to": row[f]} for f in ordered if before[f] != row[f]
    }
    if changes:
        # A PATCH that changes nothing is not a change, and writes no row --
        # as PATCH /tenant and a same-role member PATCH do (FR-039).
        await _audit(request, tenant, "region.updated", id, {"changes": changes})
    return RegionOut(**_out(row))


@router.delete(
    "/regions/{id}",
    summary="Delete a region",
    status_code=204,
    # A region with children or assignments is a RESTRICT refusal.
    openapi_extra={"x-problems": {"409": ["region_in_use"]}},
)
@contract("stable")
async def delete_region(
    request: Request,
    id: UUID,
    tenant: Annotated[TenantContext, Depends(require_role(*_WRITERS))],
) -> Response:
    row = await RegionRepository(request.state.db, tenant.tenant_id).get(
        id, for_write=True
    )
    in_use = await request.state.db.fetchval(
        """
        select exists (select 1 from public.regions
                        where tenant_id = $1 and parent_region_id = $2)
            or exists (select 1 from public.user_assignments
                        where tenant_id = $1 and region_id = $2)
            or exists (select 1 from public.locations
                        where tenant_id = $1 and region_id = $2)
            or exists (select 1 from public.market_share
                        where tenant_id = $1 and subject_region_id = $2)
        """,
        tenant.tenant_id,
        id,
    )
    if in_use:
        raise problem(request, "region_in_use")
    await request.state.db.execute(
        "delete from public.regions where tenant_id = $1 and id = $2",
        tenant.tenant_id,
        id,
    )
    await _audit(
        request,
        tenant,
        "region.deleted",
        id,
        {"name_en": row["name_en"], "parent_region_id": row["parent_region_id"]},
    )
    return Response(status_code=204)


__all__ = ["RegionRepository", "router"]
