"""Paging of the two drill-through lists -- spec 015 T008, research R15.

`GET /prices` and `GET /locations` were the two `stable` lists that still
returned every row (action A30). They gain `limit` and `cursor` while `total`
stays the FULL matching count -- a page is a window on the list, never a
smaller list.

Written before the routes page (spec 015 role rules). Each walk follows
`next_cursor` to exhaustion and asserts the exact identity a keyset page must
keep: every row once, in order, with no repeat and no gap, and the same total
on every page.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any
from uuid import uuid4

import pytest
from api.pagination import encode_cursor
from _market_data_fixtures import client, world


@pytest.fixture
async def api(jwks):
    async with client(jwks) as ac:
        yield ac


@pytest.fixture
async def md_world(token_factory):
    async with world(token_factory) as w:
        yield w


async def _walk(
    api, headers, path: str, params: dict[str, Any]
) -> tuple[list[str], list[int]]:
    """Follow next_cursor to exhaustion; return the ids seen and each total."""
    seen: list[str] = []
    totals: list[int] = []
    cursor: str | None = None
    for _ in range(20):  # a page loop that never ends must fail, not hang
        query = {**params, **({"cursor": cursor} if cursor else {})}
        r = await api.get(path, params=query, headers=headers)
        assert r.status_code == 200, r.text
        body = r.json()
        assert set(body) >= {"items", "next_cursor", "total"}, body
        totals.append(body["total"])
        seen.extend(str(item["id"]) for item in body["items"])
        cursor = body["next_cursor"]
        if cursor is None:
            return seen, totals
    raise AssertionError(f"{path}: next_cursor never became null")


async def _insert_prices(
    op, tenant, product, day: date, n: int, state: str = "approved"
) -> list[str]:
    """`n` prices on ONE date; returns their ids."""
    ids: list[str] = []
    for k in range(n):
        price_id = await op.fetchval(
            "insert into public.prices"
            " (tenant_id, product_id, amount, currency, effective_from, method, review_state)"
            " values ($1, $2, $3, 'SAR', $4, 'manual', $5::app.review_state)"
            " returning id",
            tenant,
            product,
            200 + k,
            day,
            state,
        )
        ids.append(str(price_id))
    return ids


async def test_prices_sharing_one_date_page_in_id_order(api, md_world) -> None:
    """Review finding 1/13: rows sharing a date are neither skipped nor repeated.

    The sort is `(effective_from desc, id ASC)`, so the keyset comparison must be
    `effective_from < d or (effective_from = d and id > i)` -- a row-value
    `(effective_from, id) < (d, i)` compares the id the wrong way and drops every
    row after the cursor on the same date.
    """
    op, tenant = md_world["op"], md_world["a"]
    product, stock_price = md_world["refs"]["product"], md_world["refs"]["price"]
    shared = date(2026, 12, 9)
    approved = await _insert_prices(op, tenant, product, shared, 5)
    draft = await _insert_prices(op, tenant, product, shared, 1, state="draft")

    # The approved surface pages the convertible approved rows only.
    seen, totals = await _walk(api, md_world["h"]["owner"], "/prices", {"limit": 2})
    assert seen == sorted(approved) + [str(stock_price)], (
        "five approved prices on ONE date must come back each exactly once, in id "
        f"order, then the older stock price; got {seen}"
    )
    assert totals == [6, 6, 6], "total is the full count on every page"

    # The editing surface (review_state=any) sees the draft too, same order.
    seen, totals = await _walk(
        api, md_world["h"]["owner"], "/prices", {"limit": 2, "review_state": "any"}
    )
    assert seen == sorted([*approved, *draft]) + [
        str(stock_price)
    ], f"review_state=any must page every visible row once in id order; got {seen}"
    assert totals == [7, 7, 7, 7], "total is the full count on every page"


async def test_locations_sharing_one_name_page_in_id_order(api, md_world) -> None:
    """Review finding 13: the same walk for locations sharing one name."""
    op, tenant = md_world["op"], md_world["a"]
    region, company = md_world["refs"]["region"], md_world["refs"]["company"]
    shared_name = "Shared store"
    for _ in range(5):
        await op.execute(
            "insert into public.locations"
            " (tenant_id, region_id, company_id, name, country, method, review_state)"
            " values ($1, $2, $3, $4, 'SA', 'manual', 'approved')",
            tenant,
            region,
            company,
            shared_name,
        )
    expected = [
        str(r["id"])
        for r in await op.fetch(
            "select id from public.v_approved_locations"
            " where tenant_id = $1 order by name, id",
            tenant,
        )
    ]
    assert len(expected) == 6, "the fixture needs six approved locations"

    seen, totals = await _walk(api, md_world["h"]["owner"], "/locations", {"limit": 2})
    assert seen == expected, (
        "six locations, five sharing one name, must page in (name, id) order "
        f"with no gap or repeat; got {seen}, expected {expected}"
    )
    assert totals == [6, 6, 6], "total is the full count on every page"


async def test_prices_page_without_gaps_or_repeats(api, md_world) -> None:
    op, tenant = md_world["op"], md_world["a"]
    product = md_world["refs"]["product"]
    for offset in range(1, 5):
        await op.execute(
            "insert into public.prices"
            " (tenant_id, product_id, amount, currency, effective_from, method, review_state)"
            " values ($1, $2, $3, 'SAR', $4, 'manual', 'approved')",
            tenant,
            product,
            100 + offset,
            date(2026, 12, 1) + timedelta(days=offset),
        )
    expected = await op.fetchval(
        "select count(*) from public.v_prices_base_currency where tenant_id = $1",
        tenant,
    )
    assert expected == 5, "the fixture needs five convertible approved prices"

    seen, totals = await _walk(api, md_world["h"]["owner"], "/prices", {"limit": 2})
    assert totals == [5, 5, 5], "total is the full count on every page"
    assert (
        len(seen) == 5 and len(set(seen)) == 5
    ), "every row exactly once: no gap, no repeat"


async def test_locations_page_without_gaps_or_repeats(api, md_world) -> None:
    op, tenant = md_world["op"], md_world["a"]
    region, company = md_world["refs"]["region"], md_world["refs"]["company"]
    for n in range(1, 5):
        await op.execute(
            "insert into public.locations"
            " (tenant_id, region_id, company_id, name, country, method, review_state)"
            " values ($1, $2, $3, $4, 'SA', 'manual', 'approved')",
            tenant,
            region,
            company,
            f"Paging store {n}",
        )
    expected = await op.fetchval(
        "select count(*) from public.v_approved_locations where tenant_id = $1", tenant
    )
    assert expected == 5, "the fixture needs five approved locations"

    seen, totals = await _walk(api, md_world["h"]["owner"], "/locations", {"limit": 2})
    assert totals == [5, 5, 5], "total is the full count on every page"
    assert (
        len(seen) == 5 and len(set(seen)) == 5
    ), "every row exactly once: no gap, no repeat"


async def test_a_malformed_cursor_is_validation_failed(api, md_world) -> None:
    r = await api.get(
        "/prices", params={"cursor": "not-a-cursor"}, headers=md_world["h"]["owner"]
    )
    assert r.status_code == 422, r.text
    assert r.json()["type"] == "/problems/validation_failed"


@pytest.mark.parametrize("path", ("/locations", "/product-categories"))
@pytest.mark.parametrize("name", ("a\x00b", 7))
async def test_a_made_up_name_in_a_cursor_is_validation_failed(
    api, md_world, path, name
) -> None:
    """Postgres refuses a NUL in a text, which used to answer 500."""
    r = await api.get(
        path,
        params={"cursor": encode_cursor(name, uuid4())},
        headers=md_world["h"]["owner"],
    )
    assert r.status_code == 422, r.text
    assert r.json()["errors"] == [{"field": "cursor", "code": "invalid_cursor"}]
