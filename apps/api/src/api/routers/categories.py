"""Product categories: `GET /product-categories` (spec 015 T015).

The category table is written only by the product trigger and by
`app.resolve_product_category`; this route is the read surface the comparison
screen uses to fill its category control (contracts/http-api.md §2).

**Only categories in use are listed.** The contract is explicit: "The list
returns only categories used by at least one product or market share record the
caller can read. Unused categories stay stored but hidden." The two EXISTS
clauses are the "in use" half, and RLS is the "the caller can read" half --
`product_categories` carries its own policy, and the subqueries over
`products` / `market_share` run under those tables' policies in the caller's
session. A Viewer therefore sees a category only when an approved product or an
approved share uses it, because that is all a Viewer can read, and a writer
sees every category in use. Neither layer assumes the other (Principle VI).

Read is any member, Field Supervisor included: §2 says "for every member", and
nothing on this route is region-scoped.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

from api.contract import contract
from api.deps.require_role import Member
from api.pagination import (
    DEFAULT_LIMIT,
    Cursor,
    Limit,
    page_of,
    plain_text,
    start_after,
)
from api.schemas.market_data import ProductCategoryPage

router = APIRouter(tags=["market-data"])


@router.get(
    "/product-categories",
    summary="List product categories",
    response_model=ProductCategoryPage,
)
@contract("stable")
async def list_product_categories(
    request: Request,
    tenant: Member,
    cursor: Cursor = None,
    limit: Limit = DEFAULT_LIMIT,
) -> Any:
    after = start_after(request, cursor, key=plain_text)
    rows = await request.state.db.fetch(
        """
        select pc.id, pc.name
          from public.product_categories pc
         where pc.tenant_id = $1
           and (exists (select 1 from public.products p
                         where p.tenant_id = pc.tenant_id and p.category_id = pc.id)
                or exists (select 1 from public.market_share ms
                            where ms.tenant_id = pc.tenant_id and ms.category_id = pc.id))
           and ($2::text is null or (pc.name, pc.id) > ($2::text, $3::uuid))
         order by pc.name, pc.id
         limit $4
        """,
        tenant.tenant_id,
        *after,
        limit + 1,
    )
    items, next_cursor = page_of(
        rows, limit, key=lambda r: r["name"], row_id=lambda r: r["id"]
    )
    return {"items": [dict(r) for r in items], "next_cursor": next_cursor}
