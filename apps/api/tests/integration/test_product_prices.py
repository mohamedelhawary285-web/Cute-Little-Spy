"""`GET /product-prices` and `GET /products/{id}/price-history` -- spec 015 T096.

US12, quickstart V21 to V24, contracts/http-api.md §2. Written before the
routes. Where a case is about approval it goes through the real review steps;
the rest seeds rows directly.
"""

from __future__ import annotations

import base64
import json
from datetime import date, timedelta
from typing import Any
from uuid import uuid4

import pytest
from _market_data_fixtures import READ_ONLY, ROLES, WRITERS, client, create, world

PENDING = (
    "draft",
    "submitted",
    "under_review",
    "correction_requested",
    "resubmitted",
)


@pytest.fixture
async def api(jwks):
    async with client(jwks) as ac:
        yield ac


@pytest.fixture
async def w(token_factory):
    async with world(token_factory) as made:
        made["today"] = await made["op"].fetchval(
            "select (now() at time zone timezone)::date from public.tenants where id = $1",
            made["a"],
        )
        yield made


async def _product(w, name: str, *, state="approved", category=None, company=None):
    return await w["op"].fetchval(
        "insert into public.products (tenant_id, company_id, sku, name, category,"
        " method, review_state) values ($1, $2, $3, $4, $5, 'manual',"
        " $6::app.review_state) returning id",
        w["a"],
        company or w["refs"]["company"],
        uuid4().hex,
        name,
        category,
        state,
    )


async def _price(w, product, amount, days: int, *, currency="SAR", state="approved"):
    """A price that starts `days` from the tenant's today."""
    return await w["op"].fetchval(
        "insert into public.prices (tenant_id, product_id, amount, currency,"
        " effective_from, method, review_state) values ($1, $2, $3::text::numeric, $4,"
        " $5, 'manual', $6::app.review_state) returning id",
        w["a"],
        product,
        str(amount),
        currency,
        w["today"] + timedelta(days=days),
        state,
    )


async def _list(api, w, role="analyst", **params: Any) -> dict:
    params.setdefault("company_id", str(w["refs"]["company"]))
    r = await api.get("/product-prices", params=params, headers=w["h"][role])
    assert r.status_code == 200, r.text
    return r.json()


async def _row(api, w, product, role="analyst") -> dict:
    items = (await _list(api, w, role, limit=200))["items"]
    return next(i for i in items if i["product"]["id"] == str(product))


async def _history(api, w, product, role="analyst", **params: Any) -> dict:
    r = await api.get(
        f"/products/{product}/price-history", params=params, headers=w["h"][role]
    )
    assert r.status_code == 200, r.text
    return r.json()


async def _step(api, w, role, price_id, to_state) -> None:
    r = await api.post(
        f"/reviews/prices/{price_id}/transition",
        json={"to_state": to_state},
        headers=w["h"][role],
    )
    assert r.status_code == 200, r.text


async def _approve(api, w, price_id) -> None:
    await _step(api, w, "analyst", price_id, "submitted")
    await _step(api, w, "owner", price_id, "under_review")
    await _step(api, w, "owner", price_id, "approved")


# ---------------------------------------------------------------------------
# V21 to V24, through the real routes
# ---------------------------------------------------------------------------


async def test_v21_and_v22_two_approved_prices_then_one_waiting(api, w) -> None:
    product = await _product(w, "Arabica beans 250 g", category="Coffee beans")
    assert (await _row(api, w, product))["current"] is None

    async def add(amount: str, days: int, **extra: Any) -> str:
        made = await create(
            api,
            w,
            "prices",
            product_id=str(product),
            amount=amount,
            effective_from=(w["today"] + timedelta(days=days)).isoformat(),
            **extra,
        )
        return made["id"]

    await _approve(api, w, await add("39.00", -60, source_kind="website"))
    row = await _row(api, w, product)
    assert (row["current"]["amount"], row["previous"], row["change"]) == (
        "39.00",
        None,
        None,
    )

    await _approve(
        api,
        w,
        await add("44.00", -5, source_kind="store_visit", source_locator="Olaya"),
    )
    for role in ROLES:
        row = await _row(api, w, product, role)
        started = (w["today"] - timedelta(days=5)).isoformat()
        assert row["current"] == {
            "id": row["current"]["id"],
            "amount": "44.00",
            "currency": "SAR",
            "effective_from": started,
        }, role
        assert row["previous"] == {"amount": "39.00", "currency": "SAR"}
        assert (row["change"], row["change_pct"]) == ("5.00", "12.8")
        assert row["awaiting_review"] is False
        assert row["product"]["name"] == "Arabica beans 250 g"
        assert row["product"]["category"] == "Coffee beans"

    history = await _history(api, w, product, "viewer")
    assert history["total"] == 2
    assert [
        (
            i["amount"],
            i["change"],
            i["change_pct"],
            i["source_kind"],
            i["source_locator"],
            i["is_current"],
        )
        for i in history["items"]
    ] == [
        ("44.00", "5.00", "12.8", "store_visit", "Olaya", True),
        ("39.00", None, None, "website", None, False),
    ]

    # V22: a third price that nobody has approved.
    await add("46.00", -1)
    for role in WRITERS:
        row = await _row(api, w, product, role)
        assert (row["current"]["amount"], row["awaiting_review"]) == ("44.00", True)
    for role in READ_ONLY:
        row = await _row(api, w, product, role)
        assert (row["current"]["amount"], row["awaiting_review"]) == ("44.00", False)
        assert (await _history(api, w, product, role))["total"] == 2


async def test_v23_two_currencies_show_both_and_no_change(api, w) -> None:
    product = await _product(w, "Imported")
    await _price(w, product, "10.00", -20, currency="USD")
    await _price(w, product, "40.00", -10)
    row = await _row(api, w, product)
    assert row["current"]["currency"] == "SAR"
    assert row["previous"] == {"amount": "10.00", "currency": "USD"}
    assert (row["change"], row["change_pct"]) == (None, None)
    newest = (await _history(api, w, product))["items"][0]
    assert (newest["previous"], newest["change"]) == (
        {"amount": "10.00", "currency": "USD"},
        None,
    )


async def test_v24_a_future_price_is_in_the_history_and_not_current(api, w) -> None:
    product = await _product(w, "Soon")
    await _price(w, product, "10.00", -10)
    await _price(w, product, "12.00", 30)
    assert (await _row(api, w, product))["current"]["amount"] == "10.00"
    assert [
        (i["amount"], i["is_current"], i["upcoming"])
        for i in (await _history(api, w, product))["items"]
    ] == [("12.00", False, True), ("10.00", True, False)]

    only = await _product(w, "Only later")
    await _price(w, only, "9.00", 1)
    row = await _row(api, w, only)
    assert (row["current"], row["change"]) == (None, None), "never a zero"


async def test_the_latest_recorded_wins_one_start_date_on_every_surface(api, w) -> None:
    """The product list, the history and `/prices?in_force_on` agree."""
    product = await _product(w, "Twice")
    first = await _price(w, product, "20.00", -3)
    second = await _price(w, product, "21.00", -3)
    await w["op"].execute(
        "update public.prices set created_at = now() - interval '1 hour' where id = $1",
        second,
    )
    assert (await _row(api, w, product))["current"]["id"] == str(first)
    assert (await _history(api, w, product))["items"][0]["id"] == str(first)
    for extra in ({}, {"review_state": "any", "approved_only": "true"}):
        r = await api.get(
            "/prices",
            params={
                "product_id": str(product),
                "in_force_on": w["today"].isoformat(),
                **extra,
            },
            headers=w["h"]["analyst"],
        )
        assert [i["id"] for i in r.json()["items"]] == [str(first)], extra


# ---------------------------------------------------------------------------
# awaiting review, and who sees what is not approved
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("state", [*PENDING, "rejected"])
async def test_awaiting_review_by_state(api, w, state) -> None:
    product = await _product(w, "Pending price")
    await _price(w, product, "5.00", -1, state=state)
    for role in WRITERS:
        row = await _row(api, w, product, role)
        assert row["awaiting_review"] is (state != "rejected"), (role, state)
        assert row["current"] is None
    for role in READ_ONLY:
        assert (await _row(api, w, product, role))["awaiting_review"] is False


async def test_a_product_that_is_not_approved_is_for_editors_only(api, w) -> None:
    product = await _product(w, "Draft product", state="draft")
    for role in WRITERS:
        row = await _row(api, w, product, role)
        assert row["product"]["review_state"] == "draft"
        assert (await _history(api, w, product, role))["total"] == 0
    for role in READ_ONLY:
        body = await _list(api, w, role, limit=200)
        assert str(product) not in {i["product"]["id"] for i in body["items"]}
        assert body["total"] == 1, "nor is it counted"
        r = await api.get(f"/products/{product}/price-history", headers=w["h"][role])
        assert r.status_code == 404, role


async def test_an_archived_company_leaves_both(api, w) -> None:
    await w["op"].execute(
        "update public.companies set archived_at = now() where id = $1",
        w["refs"]["company"],
    )
    body = await _list(api, w, "owner")
    assert (body["items"], body["total"]) == ([], 0)
    r = await api.get(
        f"/products/{w['refs']['product']}/price-history", headers=w["h"]["owner"]
    )
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# filters and paging
# ---------------------------------------------------------------------------


async def test_filters(api, w) -> None:
    up = await _product(w, "Up 100% Arabica", category="Beans")
    await _price(w, up, 10, -20)
    await _price(w, up, 11, -10)
    down = await _product(w, "down_blend", category="Beans")
    await _price(w, down, 10, -20)
    await _price(w, down, 9, -10)
    flat = await _product(w, "Flat", category="Tools")
    await _price(w, flat, 10, -20)
    await _price(w, flat, 10, -10)
    first = await _product(w, "First only")
    await _price(w, first, 10, -20)
    bare = await _product(w, "Bare")
    stock = w["refs"]["product"]
    beans = await w["op"].fetchval(
        "select category_id from public.products where id = $1", up
    )

    async def ids(**params: Any) -> set[str]:
        body = await _list(api, w, limit=200, **params)
        assert body["total"] == len(body["items"]), params
        return {i["product"]["id"] for i in body["items"]}

    def those(*products: Any) -> set[str]:
        return {str(p) for p in products}

    assert await ids(change="up") == those(up)
    assert await ids(change="down") == those(down)
    # Everything that neither rose nor fell, so the three make the whole list.
    assert await ids(change="none") == those(flat, first, bare, stock)
    assert await ids(category_id=str(beans)) == those(up, down)
    assert await ids(category_id=str(beans), change="down") == those(down)
    assert await ids(q="ARABICA") == those(up), "case does not matter"
    assert await ids(q="  flat ") == those(flat), "nor do spaces around it"
    assert await ids(q="100%") == those(up), "% and _ are letters, not wildcards"
    assert await ids(q="_") == those(down)
    assert await ids(q="   ") == await ids(), "a blank search is no search"
    assert await ids(q="nothing like it") == set()

    sku = await w["op"].fetchval("select sku from public.products where id = $1", bare)
    assert await ids(q=sku[:12]) == those(bare), "the product code is searched too"


async def test_the_list_pages_without_gaps(api, w) -> None:
    # Five share one name, so only the id can order them.
    made = [await _product(w, "Same name") for _ in range(5)]
    seen: list[str] = []
    cursor: str | None = None
    for _ in range(10):
        body = await _list(api, w, limit=2, **({"cursor": cursor} if cursor else {}))
        assert body["total"] == 6, "the full count on every page"
        seen += [i["product"]["id"] for i in body["items"]]
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert len(seen) == 6
    assert set(seen) == {str(p) for p in (*made, w["refs"]["product"])}


async def test_the_history_pages_without_gaps_across_one_start_date(api, w) -> None:
    product = await _product(w, "Long history")
    made = [await _price(w, product, 10 + n, -7) for n in range(5)]
    # One instant for three of them: the id must settle those.
    await w["op"].execute(
        "update public.prices set created_at = now() where id = any($1::uuid[])",
        made[:3],
    )
    made.append(await _price(w, product, 9, -30))
    whole = await _history(api, w, product, limit=200)
    assert len(whole["items"]) == whole["total"] == 6

    seen: list[dict] = []
    cursor: str | None = None
    for _ in range(10):
        body = await _history(
            api, w, product, limit=2, **({"cursor": cursor} if cursor else {})
        )
        assert body["total"] == 6
        seen += body["items"]
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert seen == whole["items"], "same rows, same order, same changes as one page"
    assert {i["id"] for i in seen} == {str(p) for p in made}


# ---------------------------------------------------------------------------
# refusals and isolation
# ---------------------------------------------------------------------------


async def test_bad_input_is_refused(api, w) -> None:
    company = str(w["refs"]["company"])
    history = f"/products/{w['refs']['product']}/price-history"

    def cursor(value: Any) -> str:
        return base64.urlsafe_b64encode(json.dumps(value).encode()).decode()

    some = str(uuid4())
    for path, params in (
        ("/product-prices", {}),
        ("/product-prices", {"company_id": "nope"}),
        ("/product-prices", {"company_id": company, "change": "sideways"}),
        ("/product-prices", {"company_id": company, "limit": 201}),
        ("/product-prices", {"company_id": company, "cursor": "%%%"}),
        ("/product-prices", {"company_id": company, "cursor": cursor([5, some])}),
        ("/product-prices", {"company_id": company, "q": "x" * 201}),
        ("/product-prices", {"company_id": company, "q": "a\x00b"}),
        (history, {"cursor": "%%%"}),
        (history, {"cursor": cursor(["2026-12-01", some])}),
        (history, {"cursor": cursor([["2026-12-01"], some])}),
        (history, {"cursor": cursor([{"a": 1}, some])}),
        (history, {"cursor": cursor([["2026-12-01", 7], some])}),
    ):
        r = await api.get(path, params=params, headers=w["h"]["owner"])
        assert r.status_code == 422, (path, params, r.status_code, r.text)
        assert r.json()["type"] == "/problems/validation_failed"


async def test_another_tenants_ids_tell_nothing(api, w) -> None:
    for foreign in (w["b_refs"]["company"], uuid4()):
        body = await _list(api, w, "owner", company_id=str(foreign))
        assert body == {"items": [], "next_cursor": None, "total": 0}
    answers = []
    for foreign in (w["b_refs"]["product"], uuid4()):
        r = await api.get(f"/products/{foreign}/price-history", headers=w["h"]["owner"])
        assert r.status_code == 404
        answers.append({k: v for k, v in r.json().items() if k != "instance"})
    assert answers[0] == answers[1]


# ---------------------------------------------------------------------------
# source_kind on the existing price routes
# ---------------------------------------------------------------------------


async def test_a_price_carries_where_it_was_seen(api, w) -> None:
    made = await create(api, w, "prices", product_id=str(w["refs"]["product"]))
    assert made["source_kind"] is None, "it may be left out"
    url = f"/prices/{made['id']}"
    r = await api.patch(url, json={"source_kind": "flyer"}, headers=w["h"]["analyst"])
    assert (r.status_code, r.json()["source_kind"]) == (200, "flyer")
    r = await api.patch(url, json={"source_kind": None}, headers=w["h"]["analyst"])
    assert (r.status_code, r.json()["source_kind"]) == (200, None)
    r = await api.patch(url, json={"source_kind": "rumour"}, headers=w["h"]["analyst"])
    assert r.status_code == 422
    assert r.json()["errors"][0]["field"] == "source_kind"

    # And through the controlled edit of an approved price.
    approved = w["refs"]["price"]
    r = await api.patch(
        f"/prices/{approved}",
        json={"source_kind": "campaign", "reason": "saw the leaflet"},
        headers=w["h"]["analyst"],
    )
    assert (r.status_code, r.json()["source_kind"]) == (200, "campaign"), r.text


async def test_a_new_price_never_overwrites_an_earlier_one(api, w) -> None:
    """FR-064: same product, same start date -- still two records."""
    body = {
        "product_id": str(w["refs"]["product"]),
        "effective_from": date(2026, 12, 1).isoformat(),
    }
    before = await w["count"]("prices")
    await create(api, w, "prices", **body)
    await create(api, w, "prices", **body)
    assert await w["count"]("prices") == before + 2
