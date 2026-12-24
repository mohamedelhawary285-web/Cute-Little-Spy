"""The two readings of the price list (spec 010 T029, spec 015 T017).

`approved_prices` is the drill-through of the comparison's figures: it reads
`v_prices_base_currency`, so it holds exactly the rows a figure counted.
`prices_under_review` is the editing surface (C18): the base table under the
caller's own row level security, in every review state the caller may see.

Both take the same `PriceFilter`, so a filter means the same in either, and
answer the full matching count beside one page of it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Sequence
from uuid import UUID

from py_core.domain.market_data import DIMENSIONS
from py_core.repositories.base import Connection
from py_core.repositories.market_data import select_list

__all__ = [
    "PriceFilter",
    "approved_price",
    "approved_prices",
    "prices_under_review",
]

#: The start date and id of the last row already shown; nulls for the first page.
After = tuple[date | None, UUID | None]


@dataclass(frozen=True)
class PriceFilter:
    company_id: UUID | None = None
    product_id: UUID | None = None
    category_id: UUID | None = None
    #: Only products that have no category.
    uncategorised: bool | None = None
    #: What `app.analysis_period_bounds` returned for the asked period.
    bounds: Any = None
    #: Each product's latest price in force on this day.
    in_force_on: date | None = None
    #: Only prices with a usable exchange rate; approved ones always have it.
    convertible: bool | None = None
    #: Only what the approved views expose; approved prices always are.
    approved_only: bool | None = None


_APPROVED_COLUMNS = """bc.id, bc.product_id, p.company_id, bc.amount, bc.currency,
       bc.base_amount, bc.effective_from"""

_APPROVED_FROM = """from public.v_prices_base_currency bc
  join public.v_approved_products p
    on p.tenant_id = bc.tenant_id and p.id = bc.product_id"""

_APPROVED_WHERE = """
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

_REVIEW_FROM = """from public.prices pr
  join public.products p
    on p.tenant_id = pr.tenant_id and p.id = pr.product_id"""

_REVIEW_WHERE = """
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


async def _page_and_total(
    conn: Connection,
    *,
    columns: str,
    source: str,
    where: str,
    alias: str,
    args: Sequence[Any],
    after: After,
    limit: int,
) -> tuple[list[Any], int]:
    """`limit + 1` rows after the cursor, newest first, and the count of all.

    Every piece of SQL is a constant of this module; values are bound."""
    total = await conn.fetchval(f"select count(*) {source} where {where}", *args)
    n = len(args) + 1
    rows = await conn.fetch(
        f"""
        select {columns}
          {source}
         where {where}
           and (${n}::date is null or {alias}.effective_from < ${n}
                or ({alias}.effective_from = ${n} and {alias}.id > ${n + 1}::uuid))
         order by {alias}.effective_from desc, {alias}.id
         limit ${n + 2}
        """,
        *args,
        *after,
        limit + 1,
    )
    return rows, int(total)


async def approved_prices(
    conn: Connection, tenant_id: UUID, wanted: PriceFilter, after: After, limit: int
) -> tuple[list[Any], int]:
    return await _page_and_total(
        conn,
        columns=_APPROVED_COLUMNS,
        source=_APPROVED_FROM,
        where=_APPROVED_WHERE,
        alias="bc",
        args=(
            tenant_id,
            wanted.company_id,
            wanted.product_id,
            wanted.category_id,
            wanted.bounds,
            wanted.uncategorised,
            wanted.in_force_on,
        ),
        after=after,
        limit=limit,
    )


async def prices_under_review(
    conn: Connection,
    tenant_id: UUID,
    wanted: PriceFilter,
    state: str | None,
    after: After,
    limit: int,
) -> tuple[list[Any], int]:
    """`state` is one review state, or None for every one the caller may see."""
    return await _page_and_total(
        conn,
        columns=select_list(DIMENSIONS["prices"], "pr"),
        source=_REVIEW_FROM,
        where=_REVIEW_WHERE,
        alias="pr",
        args=(
            tenant_id,
            wanted.company_id,
            wanted.product_id,
            wanted.category_id,
            wanted.bounds,
            state,
            wanted.approved_only,
            wanted.uncategorised,
            wanted.in_force_on,
            wanted.convertible,
        ),
        after=after,
        limit=limit,
    )


async def approved_price(conn: Connection, tenant_id: UUID, price_id: UUID) -> Any:
    """One row of `approved_prices`, or None."""
    return await conn.fetchrow(
        f"select {_APPROVED_COLUMNS} {_APPROVED_FROM}"
        " where bc.tenant_id = $1 and bc.id = $2",
        tenant_id,
        price_id,
    )
