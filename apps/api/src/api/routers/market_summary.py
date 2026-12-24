"""The dashboard (spec 015 T119, US14, contracts/http-api.md §5).

`app.market_summary` and `v_competitor_price_changes` (migration 0067) decide
every figure; nothing here recalculates one. Both read live data.

A Field Supervisor is refused (FR-003). The function leaves `work` out for a
Viewer, and the response keeps it out: an absent key, not a null.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request

from api.contract import contract
from api.pagination import DEFAULT_LIMIT, Cursor, Limit, decode_cursor, page_of
from api.problems import problem
from api.routers.records import AnalysisReader
from api.schemas.market_summary import MarketSummary, PriceChangePage

router = APIRouter(tags=["market-data"])

Month = Annotated[date, Query(description="The first day of the month.")]

# The month's prices in order, each asked whether it is a change, until the page
# is full. Sorting the view itself read every price of the month first (3.7 s
# against 0.1 s at 26,000 prices). `offset 0` keeps the two steps apart.
_CHANGES = """
select v.*, v.effective_from::text as day
  from public.prices o
  join lateral (select c.* from public.v_competitor_price_changes c
                 where c.tenant_id = o.tenant_id and c.id = o.id
                offset 0) v on true
 where o.tenant_id = $1 and o.review_state = 'approved'
   and o.effective_from >= $2::text::date
   and o.effective_from < ($2::text::date + interval '1 month')::date
   and ($3::date is null
        or (o.effective_from, o.created_at, o.id)
           < ($3::date, $4::timestamptz, $5::uuid))
 order by o.effective_from desc, o.created_at desc, o.id desc
 limit $6
"""


def _month(request: Request, month: date) -> str:
    """As text: the driver sends the first date there is as `-infinity`."""
    if month.day != 1:
        raise problem(request, "analysis_period_invalid")
    return month.isoformat()


def _key(value: Any) -> tuple[date, datetime]:
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError("not a price change cursor")
    return date.fromisoformat(value[0]), datetime.fromisoformat(value[1])


@router.get(
    "/market-summary",
    summary="The dashboard's figures for one month",
    response_model=MarketSummary,
    # Everything else is always sent, null or not; only `work` may be absent.
    response_model_exclude_unset=True,
)
@contract("stable")
async def market_summary(
    request: Request, tenant: AnalysisReader, month: Month
) -> dict[str, Any]:
    """Approved records of companies that are not archived, as they are now."""
    found = await request.state.db.fetchval(
        "select app.market_summary($1, $2::text::date)::text",
        tenant.tenant_id,
        _month(request, month),
    )
    return json.loads(found)


@router.get(
    "/price-changes",
    summary="List the price changes of tracked competitors in one month",
    response_model=PriceChangePage,
)
@contract("stable")
async def list_price_changes(
    request: Request,
    tenant: AnalysisReader,
    month: Month,
    cursor: Cursor = None,
    limit: Limit = DEFAULT_LIMIT,
) -> dict[str, Any]:
    """The records behind the dashboard's price changes, newest first.

    `total` is that figure, from the same count.
    """
    after = (
        decode_cursor(request, cursor, key=_key)
        if cursor is not None
        else ((None, None), None)
    )
    conn = request.state.db
    first = _month(request, month)
    total = await conn.fetchval(
        "select up + down from app.price_change_counts($1, $2::text::date)",
        tenant.tenant_id,
        first,
    )
    rows = await conn.fetch(
        _CHANGES, tenant.tenant_id, first, *after[0], after[1], limit + 1
    )
    items, next_cursor = page_of(
        rows,
        limit,
        key=lambda r: [r["day"], r["created_at"].isoformat()],
        row_id=lambda r: r["id"],
    )
    return {
        "items": [
            {
                **{
                    k: r[k]
                    for k in (
                        *("id", "company_id", "company", "product_id", "product"),
                        *("currency", "effective_from"),
                    )
                },
                "amount": format(r["amount"], "f"),
                "previous_amount": format(r["previous_amount"], "f"),
                "change": format(r["change"], "f"),
                "change_pct": (
                    None if r["change_pct"] is None else format(r["change_pct"], "f")
                ),
            }
            for r in items
        ],
        "next_cursor": next_cursor,
        "total": total,
    }
