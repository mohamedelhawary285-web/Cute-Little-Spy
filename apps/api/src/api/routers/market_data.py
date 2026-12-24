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
from api.pagination import DEFAULT_LIMIT, Cursor, Limit, decode_cursor, page_of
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


@router.get(
    "/prices",
    summary="List approved prices",
    openapi_extra={"x-problems": {"422": ["analysis_period_invalid"]}},
)
@contract("stable")
async def list_prices(
    request: Request,
    tenant: Annotated[TenantContext, _member()],
    company_id: Annotated[UUID | None, Query()] = None,
    product_id: Annotated[UUID | None, Query()] = None,
    category_id: Annotated[UUID | None, Query()] = None,
    uncategorised: Annotated[bool | None, Query()] = None,
    in_force_on: Annotated[date | None, Query()] = None,
    convertible: Annotated[bool | None, Query()] = None,
    approved_only: Annotated[bool | None, Query()] = None,
    period_start: Annotated[str | None, Query()] = None,
    granularity: Annotated[str, Query()] = "month",
    review_state: ReviewStateParam = None,
    cursor: Cursor = None,
    limit: Limit = DEFAULT_LIMIT,
) -> dict[str, Any]:
    """Approved, convertible prices -- the rows behind `figures.prices[id].records`.

    With `review_state` (C18) this is the editing surface instead: the base
    `prices` table under RLS, every state the caller may see (`any`) or one,
    under the SAME company/period/segment predicates, each row in the full
    create/edit shape.

    `limit` and `cursor` page the list (research R15, closing A30) while
    `total` stays the FULL matching count: a page is a window, never a smaller
    list. The sort key is `(effective_from desc, id)`, so the cursor carries a
    date and an id.

    The extra filters are the drill-through's (contracts/http-api.md §3):
    `product_id` and `category_id` narrow by the product,
    `uncategorised=true` keeps products with no category, `in_force_on`
    keeps each product's LATEST price in force on that date (of two with one
    start date, the one recorded last, as `v_approved_price_steps`) and then
    `convertible=true` keeps only those with a usable rate -- so a newest
    price with no rate leaves its product absent, never an older one.
    `approved_only` is accepted on both surfaces and keeps only rows the
    approved views expose: the price in `v_approved_prices` and its product in
    `v_approved_products`, both read under the caller's RLS (so a Viewer's
    check sees only what the Viewer may see); the approved surface is already
    approved.

    The approved source is `v_prices_base_currency`, built FROM
    `v_approved_prices`, which drops an approved price having no FX rate at its
    own effective date -- deliberately, and it is what makes the identity with
    the figure exact (unconvertible rows are reported separately). The
    `in_force_on` pick is made among `v_approved_prices` before that
    conversion, so an unconvertible latest price drops the product.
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

    after = (
        decode_cursor(request, cursor, key=date.fromisoformat, row_id=UUID)
        if cursor is not None
        else None
    )

    if state is not None:
        where = """
               pr.tenant_id = $1
           and ($2::uuid is null or p.company_id = $2)
           and ($3::uuid is null or pr.product_id = $3)
           and ($4::uuid is null or p.category_id = $4)
           and ($5::tstzrange is null
                or (pr.effective_from::timestamp at time zone 'UTC') <@ $5)
           and ($6::app.review_state is null or pr.review_state = $6)
           and ($7::boolean is not true
                or (pr.id in (select ap.id from public.v_approved_prices ap
                               where ap.tenant_id = $1)
                    and p.id in (select ap.id from public.v_approved_products ap
                                  where ap.tenant_id = $1)))
           and ($8::boolean is not true or p.category_id is null)
           and ($9::date is null or pr.id in (
                 select distinct on (p2.id) pr2.id
                   from public.prices pr2
                   join public.products p2
                     on p2.tenant_id = pr2.tenant_id and p2.id = pr2.product_id
                  where pr2.tenant_id = $1 and pr2.effective_from <= $9
                    and ($6::app.review_state is null
                         or pr2.review_state = $6)
                    and ($7::boolean is not true
                         or (pr2.id in (select ap.id from public.v_approved_prices ap
                                         where ap.tenant_id = $1)
                             and p2.id in (select ap.id from public.v_approved_products ap
                                            where ap.tenant_id = $1)))
                  order by p2.id, pr2.effective_from desc,
                           pr2.created_at desc, pr2.id desc))
           and ($10::boolean is not true or exists (
                 select 1 from public.fx_rates f
                  where f.tenant_id = pr.tenant_id and f.currency = pr.currency
                    and f.valid_from <= pr.effective_from))
        """
        source = """from public.prices pr
                    join public.products p
                      on p.tenant_id = pr.tenant_id and p.id = pr.product_id"""
        base_args = [
            tenant.tenant_id,
            company_id,
            product_id,
            category_id,
            bounds,
            _state_arg(state),
            approved_only,
            uncategorised,
            in_force_on,
            convertible,
        ]
        total = await request.state.db.fetchval(
            f"select count(*) {source} where {where}", *base_args
        )
        rows = await request.state.db.fetch(
            f"""
            select {select_list(_PRICES, "pr")}
              {source}
             where {where}
               and ($11::date is null or pr.effective_from < $11
                    or (pr.effective_from = $11 and pr.id > $12::uuid))
             order by pr.effective_from desc, pr.id
             limit $13
            """,
            *base_args,
            after[0] if after else None,
            after[1] if after else None,
            limit + 1,
        )
    else:
        where = """
               bc.tenant_id = $1
           and ($2::uuid is null or p.company_id = $2)
           and ($3::uuid is null or bc.product_id = $3)
           and ($4::uuid is null or p.category_id = $4)
           and ($5::tstzrange is null
                or (bc.effective_from::timestamp at time zone 'UTC') <@ $5)
           and ($6::boolean is not true or p.category_id is null)
           and ($7::date is null or bc.id in (
                 select distinct on (p2.id) ap2.id
                   from public.v_approved_prices ap2
                   join public.v_approved_products p2
                     on p2.tenant_id = ap2.tenant_id and p2.id = ap2.product_id
                  where ap2.tenant_id = $1 and ap2.effective_from <= $7
                  order by p2.id, ap2.effective_from desc,
                           ap2.created_at desc, ap2.id desc))
        """
        source = """from public.v_prices_base_currency bc
                    join public.v_approved_products p
                      on p.tenant_id = bc.tenant_id and p.id = bc.product_id"""
        base_args = [
            tenant.tenant_id,
            company_id,
            product_id,
            category_id,
            bounds,
            uncategorised,
            in_force_on,
        ]
        total = await request.state.db.fetchval(
            f"select count(*) {source} where {where}", *base_args
        )
        rows = await request.state.db.fetch(
            f"""
            select bc.id, bc.product_id, p.company_id, bc.amount, bc.currency,
                   bc.base_amount, bc.effective_from
              {source}
             where {where}
               and ($8::date is null or bc.effective_from < $8
                    or (bc.effective_from = $8 and bc.id > $9::uuid))
             order by bc.effective_from desc, bc.id
             limit $10
            """,
            *base_args,
            after[0] if after else None,
            after[1] if after else None,
            limit + 1,
        )

    if state is not None:
        items = [out(_PRICES, r) for r in rows]
        _, next_cursor = page_of(
            items, limit, key=lambda r: r["effective_from"], row_id=lambda r: r["id"]
        )
    else:
        items = [dict(r) for r in rows]
        _, next_cursor = page_of(
            items, limit, key=lambda r: r["effective_from"], row_id=lambda r: r["id"]
        )
    return {"items": items[:limit], "next_cursor": next_cursor, "total": total}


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
    has_coordinates: Annotated[bool | None, Query()] = None,
    approved_only: Annotated[bool | None, Query()] = None,
    review_state: ReviewStateParam = None,
    cursor: Cursor = None,
    limit: Limit = DEFAULT_LIMIT,
) -> dict[str, Any]:
    """Approved locations -- the rows behind `figures.presence[id].locations`.

    With `review_state` (C18): the base `locations` table under RLS, same
    company and region-plus-descendants predicates, full row shape.

    `region_id` expands to the region AND its descendants, matching the
    aggregate term for term. No period predicate: the presence count applies
    none, so accepting one here would return fewer rows than the figure counted.

    `limit`/`cursor` page the list while `total` stays the full count (research
    R15, A30), sorted by `(name, id)`. `has_coordinates` is the branch map's
    drill-through filter: true keeps placed branches, false the unplaced ones.
    """
    state = _editing_state(request, review_state)
    after = (
        decode_cursor(request, cursor, key=str, row_id=UUID)
        if cursor is not None
        else None
    )

    where = """
           l.tenant_id = $1
       and ($2::uuid is null or l.company_id = $2)
       and ($3::uuid is null
            or l.region_id = $3
            or l.region_id in (select app.region_descendants($1, $3)))
       and ($4::boolean is null or (l.geom is not null) = $4)
    """
    # Without `review_state` this is the approved surface, exactly as before:
    # v_approved_locations, never the base table. The state clauses and the
    # base table belong to C18's editing surface only.
    source = "public.locations" if state is not None else "public.v_approved_locations"
    if state is not None:
        where += """
       and ($5::app.review_state is null or l.review_state = $5)
       and ($6::boolean is not true or l.review_state = 'approved')
        """
        base_args = [
            tenant.tenant_id,
            company_id,
            region_id,
            has_coordinates,
            _state_arg(state),
            approved_only,
        ]
    else:
        base_args = [tenant.tenant_id, company_id, region_id, has_coordinates]

    total = await request.state.db.fetchval(
        f"select count(*) from {source} l where {where}", *base_args
    )
    n = len(base_args) + 1
    rows = await request.state.db.fetch(
        f"""
        select {select_list(_LOCATIONS, "l")}
          from {source} l
         where {where}
           and (${n}::text is null or (l.name, l.id) > (${n}::text, ${n + 1}::uuid))
         order by l.name, l.id
         limit ${n + 2}
        """,
        *base_args,
        after[0] if after else None,
        after[1] if after else None,
        limit + 1,
    )
    items = [out(_LOCATIONS, r) for r in rows]
    page_items, next_cursor = page_of(
        items, limit, key=lambda r: r["name"], row_id=lambda r: r["id"]
    )
    return {"items": page_items, "next_cursor": next_cursor, "total": total}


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
