"""Products with their current price, and one product's price history
(spec 015 T099, US12, contracts/http-api.md §2).

Both read `v_approved_price_steps` (migration 0063), which decides what is
current, what came before it and what changed. Nothing here recalculates it.

**Who sees what.** Every member may read both. Owners, Admins and Analysts also
see products that are not approved yet, and whether a price awaits review.
RLS already hides unapproved rows from a Viewer but not from a Field
Supervisor, so the route applies that rule itself, for both roles.

An archived company leaves both reads, and an id of another tenant answers
exactly what an unknown one does.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from py_core.repositories.base import RecordNotFound

from api.contract import contract
from api.deps.active_tenant import TenantContext
from api.deps.require_role import require_role
from api.pagination import DEFAULT_LIMIT, Cursor, Limit, decode_cursor, page_of
from api.schemas.product_prices import PriceHistoryPage, ProductPricePage

router = APIRouter(tags=["market-data"])

_EDITORS = frozenset({"owner", "admin", "analyst"})
Member = Annotated[
    TenantContext,
    Depends(require_role(*sorted(_EDITORS), "viewer", "field_supervisor")),
]

#: A NUL cannot be stored in a Postgres text, so it is refused as input here.
Search = Annotated[str | None, Query(max_length=200, pattern=r"^[^\x00]*$")]

#: `change=none` is everything that neither rose nor fell -- unchanged, a first
#: price, another currency, no price -- so the three values make the whole list.
_CHANGE = {
    "up": "s.change > 0",
    "down": "s.change < 0",
    "none": "(s.change is null or s.change = 0)",
}

# The steps are read once per product (`lateral ... limit 1`), which lets the
# product id reach the view's window: filtering the whole view by company
# computed every price of the tenant first (3 s against 0.3 s at 50,000 prices).
_LIST = """
with listed as materialized (
  select p.id, p.name, p.sku, p.category, p.category_id,
         p.review_state::text as review_state,
         s.id as price_id, s.amount, s.currency, s.effective_from,
         s.previous_amount, s.previous_currency, s.change, s.change_pct
    from public.products p
    join public.companies c on c.tenant_id = p.tenant_id and c.id = p.company_id
    left join lateral (
      select v.* from public.v_approved_price_steps v
       where v.tenant_id = p.tenant_id and v.product_id = p.id and v.is_current
       limit 1) s on true
   where p.tenant_id = $1 and p.company_id = $2 and c.archived_at is null
     and ($3::boolean or p.review_state = 'approved')
     and ($4::uuid is null or p.category_id = $4)
     and ($5::text is null
          or pg_catalog.strpos(pg_catalog.lower(p.name), pg_catalog.lower($5)) > 0
          or pg_catalog.strpos(pg_catalog.lower(p.sku), pg_catalog.lower($5)) > 0)
     and {change}
)
select r.*, n.total,
       $3::boolean and exists (
         select 1 from public.prices w
          where w.tenant_id = $1 and w.product_id = r.id
            and w.review_state not in ('approved', 'rejected')) as awaiting_review
  from (select count(*) as total from listed) n
  left join lateral (
    select l.* from listed l
     where $6::text is null or (l.name, l.id) > ($6::text, $7::uuid)
     order by l.name, l.id
     limit $8) r on true
 order by r.name, r.id
"""

_HISTORY = """
select s.id, s.amount, s.currency, s.effective_from, s.created_at,
       s.previous_amount, s.previous_currency, s.change, s.change_pct,
       s.source_kind::text as source_kind, s.source_locator, s.is_current,
       s.effective_from > app.tenant_today($1) as upcoming
  from public.v_approved_price_steps s
 where s.tenant_id = $1 and s.product_id = $2
   and ($3::date is null
        or (s.effective_from, s.created_at, s.id)
           < ($3::date, $4::timestamptz, $5::uuid))
 order by s.effective_from desc, s.created_at desc, s.id desc
 limit $6
"""


def _text(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def _change(row: Any) -> dict[str, Any]:
    """The part both reads share: the price before, and what changed."""
    before = row["previous_amount"]
    return {
        "previous": (
            None
            if before is None
            else {"amount": _text(before), "currency": row["previous_currency"]}
        ),
        "change": _text(row["change"]),
        "change_pct": _text(row["change_pct"]),
    }


def _step_key(value: Any) -> tuple[date, datetime]:
    """The history's sort key out of a cursor: start date and time recorded."""
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError("not a price history cursor")
    return date.fromisoformat(value[0]), datetime.fromisoformat(value[1])


@router.get(
    "/product-prices",
    summary="List a company's products with their current price",
    response_model=ProductPricePage,
)
@contract("stable")
async def list_product_prices(
    request: Request,
    tenant: Member,
    company_id: Annotated[UUID, Query()],
    category_id: Annotated[UUID | None, Query()] = None,
    q: Search = None,
    change: Annotated[Literal["up", "down", "none"] | None, Query()] = None,
    cursor: Cursor = None,
    limit: Limit = DEFAULT_LIMIT,
) -> dict[str, Any]:
    """One row per product, by name. `q` searches the name and the code.

    `total` is the full count under the same filters, on every page.
    """
    after = (
        decode_cursor(request, cursor, key=_name_key, row_id=UUID)
        if cursor is not None
        else None
    )
    rows = await request.state.db.fetch(
        _LIST.format(change=_CHANGE[change] if change else "true"),
        tenant.tenant_id,
        company_id,
        tenant.role in _EDITORS,
        category_id,
        (q or "").strip() or None,
        after[0] if after else None,
        after[1] if after else None,
        limit + 1,
    )
    # One row of nulls carries the total when there is nothing to list.
    found = [r for r in rows if r["id"] is not None]
    items, next_cursor = page_of(
        found, limit, key=lambda r: r["name"], row_id=lambda r: r["id"]
    )
    return {
        "items": [
            {
                "product": {
                    k: r[k]
                    for k in (
                        "id",
                        "name",
                        "sku",
                        "category",
                        "category_id",
                        "review_state",
                    )
                },
                "current": (
                    None
                    if r["price_id"] is None
                    else {
                        "id": r["price_id"],
                        "amount": _text(r["amount"]),
                        "currency": r["currency"],
                        "effective_from": r["effective_from"],
                    }
                ),
                **_change(r),
                "awaiting_review": r["awaiting_review"],
            }
            for r in items
        ],
        "next_cursor": next_cursor,
        "total": rows[0]["total"],
    }


def _name_key(value: Any) -> str:
    if not isinstance(value, str) or "\x00" in value:
        raise ValueError("not a product list cursor")
    return value


@router.get(
    "/products/{id}/price-history",
    summary="List a product's approved prices, newest first",
    response_model=PriceHistoryPage,
)
@contract("stable")
async def product_price_history(
    request: Request,
    id: UUID,
    tenant: Member,
    cursor: Cursor = None,
    limit: Limit = DEFAULT_LIMIT,
) -> dict[str, Any]:
    """Every approved price with its change and where it was seen.

    A price that starts later is included, marked `upcoming`.
    """
    after = (
        decode_cursor(request, cursor, key=_step_key, row_id=UUID)
        if cursor is not None
        else None
    )
    conn = request.state.db
    known = await conn.fetchval(
        """
        select true from public.products p
          join public.companies c on c.tenant_id = p.tenant_id and c.id = p.company_id
         where p.tenant_id = $1 and p.id = $2 and c.archived_at is null
           and ($3::boolean or p.review_state = 'approved')
        """,
        tenant.tenant_id,
        id,
        tenant.role in _EDITORS,
    )
    if not known:
        # The one refusal path, so a cross-tenant probe is still recorded.
        raise RecordNotFound("products", id, tenant.tenant_id, write=False)

    total = await conn.fetchval(
        "select count(*) from public.v_approved_price_steps"
        " where tenant_id = $1 and product_id = $2",
        tenant.tenant_id,
        id,
    )
    rows = await conn.fetch(
        _HISTORY,
        tenant.tenant_id,
        id,
        after[0][0] if after else None,
        after[0][1] if after else None,
        after[1] if after else None,
        limit + 1,
    )
    items, next_cursor = page_of(
        rows,
        limit,
        key=lambda r: [r["effective_from"].isoformat(), r["created_at"].isoformat()],
        row_id=lambda r: r["id"],
    )
    return {
        "items": [
            {
                "id": r["id"],
                "amount": _text(r["amount"]),
                "currency": r["currency"],
                "effective_from": r["effective_from"],
                **_change(r),
                "source_kind": r["source_kind"],
                "source_locator": r["source_locator"],
                "is_current": r["is_current"],
                "upcoming": r["upcoming"],
            }
            for r in items
        ],
        "next_cursor": next_cursor,
        "total": total,
    }
