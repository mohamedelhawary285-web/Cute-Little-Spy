"""Market-data dimension reads (spec 004 contract SSDimensions; spec 010 T029).

The flat shape C15 ruled on 2026-12-12: `GET /{dimension}` narrowed by
`?company_id=`, never a `/companies/{id}/{dimension}` sub-resource.

**Only `prices` and `locations` are served here**, because only those two
dimensions carry a per-company record count for SC-004's identity to reach
(C16); `market-share` is a `FIGURE_DIMENSIONS` target but has no such count,
and the remaining eight stay unopened under spec 004 T042.

Each dimension is registered as its own concrete path rather than a literal
`@router.get("/{dimension}")`. A path parameter at the API root would shadow
`/tenant`, `/healthz` and `/readyz` by router order, and would publish one
useless `/{dimension}` operation to the generated client. It also settles the
unknown-dimension answer without a judgement call: an unknown slug matches no
route and 404s, where a 422 would have confirmed the vocabulary is a closed set
worth probing.

**A dimension accepts ONLY the predicates its own figure applied**, which is
spec 004 T042's partial discharge and the whole reason this file exists:

- `prices` is counted over `v_prices_base_currency` joined to
  `v_approved_products`, scoped by company and by `effective_from` containment
  in `app.analysis_period_bounds(...)`. It applies **no region predicate**.
- `locations` is counted over `v_approved_locations`, scoped by company and by
  `region_id` **plus its descendants**. It applies **no period predicate**.

`drill_through_target` emits a uniform five-parameter bag for every figure, so
it sends `region_id` to prices and `period_start` to locations. Those are
deliberately NOT declared here: the figure never filtered by them, so ignoring
them is what reproduces the count. Declaring them would make the list
under-return and break the identity in the opposite direction.

Reads go through the `v_approved_*` views, never the base tables. FR-011 wants
"the list of approved records ... read with the caller's own permissions, never
widened", and the views are `security_invoker = true`, so RLS stays in the
path. A `review_state=approved` parameter over a base table would NOT be
equivalent: `v_approved_prices` also excludes archived companies, while
`v_approved_locations` has no archive join.

**C18 (14 Dec 2026): the opt-in `review_state` parameter.** Without it the
four reads here behave exactly as above. With `review_state=<state>|any` they
become the editing surface and read the BASE table under RLS -- writers see
every state, a Viewer only what 0032's policy lets it -- with the same
company/period/region predicates, so a filter means the same in both modes.
An unknown value is `validation_failed`. The writes for both dimensions live in
`records.py`.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from api.contract import contract
from api.deps.active_tenant import TenantContext
from api.deps.require_role import require_role
from api.problems import problem
from api.schemas.market_data import out
from py_core.domain.market_data import REVIEW_STATES, Dimension, by_slug
from py_core.repositories.base import RecordNotFound
from py_core.repositories.market_data import select_list

router = APIRouter(tags=["market-data"])

#: Read is any member: `contracts/http-api.md:9` grants every dimension read to
#: every role, "(Viewer and Field Supervisor included)", and spec 004 restricts
#: only WRITES by those two (FR-008, SC-008). `require_scope` is deliberately
#: NOT used: it refuses a scope-limited caller on any route naming no
#: `region_id`, which would 403 every Field Supervisor on `prices`.
#:
#: **A Field Supervisor therefore reads locations across their whole tenant,
#: not only their assigned regions.** RLS on `locations` enforces
#: `app.is_member(tenant_id)` plus the viewer/approved rule and NOTHING about
#: assignments, so the route is the only place that could narrow it. That is
#: the written contract rather than an oversight: assignment scope governs
#: spec 008 field operations, and no router uses `require_scope` today.
#: Raised in review 13 Dec 2026 and checked against the live policy before
#: being left as-is -- narrowing it is a product decision, not a code fix.
_READ_ROLES = ("owner", "admin", "analyst", "viewer", "field_supervisor")

_GRANULARITIES = frozenset({"month", "quarter", "year"})

#: C18's opt-in parameter (http-api.md, "Reading drafts of prices and
#: locations"): one of the seven `app.review_state` values, or `any`.
_REVIEW_STATE_VALUES = frozenset({*REVIEW_STATES, "any"})

_PRICES = by_slug("prices")
_LOCATIONS = by_slug("locations")

ReviewStateParam = Annotated[str | None, Query(max_length=32)]


def _member() -> Any:
    return Depends(require_role(*_READ_ROLES))


def _editing_state(request: Request, review_state: str | None) -> str | None:
    """The base-table state predicate, or None for the approved surface.

    Returns `"any"` or one state; refuses an unknown value as
    `validation_failed` rather than reading it as "no filter".
    """
    if review_state is None:
        return None
    if review_state not in _REVIEW_STATE_VALUES:
        raise problem(
            request,
            "validation_failed",
            errors=[{"field": "review_state", "code": "invalid"}],
        )
    return review_state


def _state_arg(state: str) -> str | None:
    """The `$n::app.review_state` bind: null means every visible state."""
    return None if state == "any" else state


@router.get("/prices", summary="List approved prices")
@contract("stable")
async def list_prices(
    request: Request,
    tenant: Annotated[TenantContext, _member()],
    company_id: Annotated[UUID | None, Query()] = None,
    period_start: Annotated[str | None, Query()] = None,
    granularity: Annotated[str, Query()] = "month",
    review_state: ReviewStateParam = None,
) -> dict[str, Any]:
    """Approved, convertible prices -- the rows behind `figures.prices[id].records`.

    With `review_state` (C18) this is the editing surface instead: the base
    `prices` table under RLS, every state the caller may see (`any`) or one,
    under the SAME company and period predicates, each row in the full
    create/edit shape.

    The source is `v_prices_base_currency`, which is built FROM
    `v_approved_prices` and drops an approved price having no FX rate at its own
    effective date. That is deliberate and is what makes the identity exact: the
    figure counts the same view, so a price this route omits is a price the
    figure did not count either (it is reported separately as
    `unconvertible_prices`).
    """
    if granularity not in _GRANULARITIES:
        raise problem(request, "validation_failed")
    state = _editing_state(request, review_state)

    bounds = None
    if period_start is not None:
        try:
            # Parsed HERE rather than handed to Postgres as a string: asyncpg
            # binds a `::date` parameter from a `date` object and refuses a
            # str outright, and validating at the boundary turns a malformed
            # date into the caller's 422 instead of a server-side DataError.
            start = date.fromisoformat(period_start)
        except ValueError as exc:
            raise problem(request, "validation_failed") from exc
        bounds = await request.state.db.fetchval(
            "select app.analysis_period_bounds($1, $2::app.analysis_period_granularity, $3::date)",
            tenant.tenant_id,
            granularity,
            start,
        )

    if state is not None:
        rows = await request.state.db.fetch(
            f"""
            select {select_list(_PRICES, "pr")}
              from public.prices pr
             where pr.tenant_id = $1
               and ($2::uuid is null or pr.product_id in (
                     select p.id from public.products p
                      where p.tenant_id = $1 and p.company_id = $2))
               and ($3::tstzrange is null
                    or (pr.effective_from::timestamp at time zone 'UTC') <@ $3)
               and ($4::app.review_state is null or pr.review_state = $4)
             order by pr.effective_from desc, pr.id
            """,
            tenant.tenant_id,
            company_id,
            bounds,
            _state_arg(state),
        )
        items = [out(_PRICES, r) for r in rows]
        return {"items": items, "total": len(items)}

    rows = await request.state.db.fetch(
        """
        select bc.id, bc.product_id, p.company_id, bc.amount, bc.currency,
               bc.base_amount, bc.effective_from
          from public.v_prices_base_currency bc
          join public.v_approved_products p
            on p.tenant_id = bc.tenant_id and p.id = bc.product_id
         where bc.tenant_id = $1
           and ($2::uuid is null or p.company_id = $2)
           and ($3::tstzrange is null
                or (bc.effective_from::timestamp at time zone 'UTC') <@ $3)
         order by bc.effective_from desc, bc.id
        """,
        tenant.tenant_id,
        company_id,
        bounds,
    )
    items = [dict(r) for r in rows]
    return {"items": items, "total": len(items)}


@router.get("/prices/{price_id}", summary="Read one approved price")
@contract("stable")
async def read_price(
    request: Request,
    price_id: UUID,
    tenant: Annotated[TenantContext, _member()],
    review_state: ReviewStateParam = None,
) -> dict[str, Any]:
    state = _editing_state(request, review_state)
    if state is not None:
        return await _read_base(request, tenant, _PRICES, price_id, state)
    row = await request.state.db.fetchrow(
        """
        select bc.id, bc.product_id, p.company_id, bc.amount, bc.currency,
               bc.base_amount, bc.effective_from
          from public.v_prices_base_currency bc
          join public.v_approved_products p
            on p.tenant_id = bc.tenant_id and p.id = bc.product_id
         where bc.tenant_id = $1 and bc.id = $2
        """,
        tenant.tenant_id,
        price_id,
    )
    if row is None:
        # Byte-identical to another tenant's id (spec 004): any difference
        # between "no such row" and "not yours" confirms the row exists.
        raise problem(request, "not_found")
    return dict(row)


@router.get("/locations", summary="List approved locations")
@contract("stable")
async def list_locations(
    request: Request,
    tenant: Annotated[TenantContext, _member()],
    company_id: Annotated[UUID | None, Query()] = None,
    region_id: Annotated[UUID | None, Query()] = None,
    review_state: ReviewStateParam = None,
) -> dict[str, Any]:
    """Approved locations -- the rows behind `figures.presence[id].locations`.

    With `review_state` (C18): the base `locations` table under RLS, same
    company and region-plus-descendants predicates, full row shape.

    `region_id` expands to the region AND its descendants, matching the
    aggregate term for term. No period predicate: the presence count applies
    none, so accepting one here would return fewer rows than the figure counted.
    """
    state = _editing_state(request, review_state)
    if state is not None:
        rows = await request.state.db.fetch(
            f"""
            select {select_list(_LOCATIONS, "l")}
              from public.locations l
             where l.tenant_id = $1
               and ($2::uuid is null or l.company_id = $2)
               and ($3::uuid is null
                    or l.region_id = $3
                    or l.region_id in (select app.region_descendants($1, $3)))
               and ($4::app.review_state is null or l.review_state = $4)
             order by l.name, l.id
            """,
            tenant.tenant_id,
            company_id,
            region_id,
            _state_arg(state),
        )
        items = [out(_LOCATIONS, r) for r in rows]
        return {"items": items, "total": len(items)}
    rows = await request.state.db.fetch(
        """
        select l.id, l.company_id, l.region_id, l.name, l.address, l.country
          from public.v_approved_locations l
         where l.tenant_id = $1
           and ($2::uuid is null or l.company_id = $2)
           and ($3::uuid is null
                or l.region_id = $3
                or l.region_id in (select app.region_descendants($1, $3)))
         order by l.name, l.id
        """,
        tenant.tenant_id,
        company_id,
        region_id,
    )
    items = [dict(r) for r in rows]
    return {"items": items, "total": len(items)}


@router.get("/locations/{location_id}", summary="Read one approved location")
@contract("stable")
async def read_location(
    request: Request,
    location_id: UUID,
    tenant: Annotated[TenantContext, _member()],
    review_state: ReviewStateParam = None,
) -> dict[str, Any]:
    state = _editing_state(request, review_state)
    if state is not None:
        return await _read_base(request, tenant, _LOCATIONS, location_id, state)
    row = await request.state.db.fetchrow(
        """
        select l.id, l.company_id, l.region_id, l.name, l.address, l.country
          from public.v_approved_locations l
         where l.tenant_id = $1 and l.id = $2
        """,
        tenant.tenant_id,
        location_id,
    )
    if row is None:
        raise problem(request, "not_found")
    return dict(row)


async def _read_base(
    request: Request,
    tenant: TenantContext,
    dim: Dimension,
    entity_id: UUID,
    state: str,
) -> dict[str, Any]:
    """One base-table row in the requested state, or `not_found` -- the same
    answer for an unknown id, another tenant's id, a row RLS hides and a row
    in another state."""
    row = await request.state.db.fetchrow(
        f"""
        select {select_list(dim, "t")}
          from public.{dim.table} t
         where t.tenant_id = $1 and t.id = $2
           and ($3::app.review_state is null or t.review_state = $3)
        """,
        tenant.tenant_id,
        entity_id,
        _state_arg(state),
    )
    if row is None:
        # The one refusal path, so a cross-tenant probe is still recorded.
        raise RecordNotFound(dim.table, entity_id, tenant.tenant_id, write=False)
    return out(dim, row)
