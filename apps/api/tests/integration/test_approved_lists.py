"""`approved_only`, `latest` and `in_force_on` on the record lists (spec 015
T018): the items and the total are the same approved set.

A figure on a screen opens one of these lists, so a list that counts a draft,
an archived company or a second price for one product states a number the
screen does not.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest
from _market_data_fixtures import client, world


@pytest.fixture
async def api(jwks):
    async with client(jwks) as ac:
        yield ac


@pytest.fixture
async def md_world(token_factory):
    """A clean tenant with one approved row of every dimension and role headers."""
    async with world(token_factory) as w:
        yield w


async def _insert_company(op, tenant, name: str, state: str) -> uuid.UUID:
    return await op.fetchval(
        "insert into public.companies (tenant_id, kind, name, method, review_state)"
        " values ($1, 'competitor', $2, 'manual', $3::app.review_state) returning id",
        tenant,
        name,
        state,
    )


async def _insert_product(op, tenant, company, sku: str, state: str) -> uuid.UUID:
    return await op.fetchval(
        "insert into public.products"
        " (tenant_id, company_id, sku, name, method, review_state)"
        " values ($1, $2, $3, $3, 'manual', $4::app.review_state) returning id",
        tenant,
        company,
        sku,
        state,
    )


async def _insert_price(
    op, tenant, product, effective: date, state: str = "approved", currency: str = "SAR"
) -> str:
    return str(
        await op.fetchval(
            "insert into public.prices"
            " (tenant_id, product_id, amount, currency, effective_from, method, review_state)"
            " values ($1, $2, 10, $3, $4, 'manual', $5::app.review_state) returning id",
            tenant,
            product,
            currency,
            effective,
            state,
        )
    )


async def test_approved_only_hides_a_draft_from_items_and_total(api, md_world) -> None:
    """Review finding 2: the filter must reach the items, not only the total."""
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["owner"]
    draft = await _insert_product(
        op, tenant, md_world["refs"]["company"], "DRAFT-1", "draft"
    )
    unfiltered = (
        await api.get("/products", params={"limit": 200}, headers=headers)
    ).json()
    assert str(draft) in [str(i["id"]) for i in unfiltered["items"]], (
        "control: the draft IS visible without the filter, so the assertion below "
        "is about approved_only and not about RLS"
    )

    r = await api.get(
        "/products", params={"approved_only": "true", "limit": 200}, headers=headers
    )
    assert r.status_code == 200, r.text
    body = r.json()
    ids = [str(i["id"]) for i in body["items"]]
    assert str(draft) not in ids, "approved_only must filter the items, not only total"
    assert body["total"] == len(
        ids
    ), "the page covers every approved product, so total must equal the items"


async def test_approved_only_excludes_an_archived_companys_records(
    api, md_world
) -> None:
    """Review finding 3: the total follows the v_approved_* view's archive rule."""
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["owner"]
    company = await _insert_company(op, tenant, "Archived Co", "approved")
    product = await _insert_product(op, tenant, company, "ARCH-1", "approved")
    await op.execute(
        "update public.companies set archived_at = now() where id = $1", company
    )

    r = await api.get(
        "/products", params={"approved_only": "true", "limit": 200}, headers=headers
    )
    assert r.status_code == 200, r.text
    body = r.json()
    ids = [str(i["id"]) for i in body["items"]]
    assert str(product) not in ids, "an archived company's product is not approved data"
    expected = await op.fetchval(
        "select count(*) from public.v_approved_products where tenant_id = $1", tenant
    )
    assert body["total"] == expected, (
        "the total must carry the view's archived-company rule too, not just "
        "review_state = 'approved'"
    )


async def test_approved_only_excludes_an_archived_companys_price(api, md_world) -> None:
    """Review finding 2: approved_only must carry v_approved_prices' archive rule.

    On the editing surface `review_state=any` sees every state, so
    `approved_only=true` is the only thing standing between it and an archived
    company's approved price -- in the items AND in the total.
    """
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["owner"]
    company = await _insert_company(op, tenant, "Archived price Co", "approved")
    product = await _insert_product(op, tenant, company, "ARCH-PRICE-1", "approved")
    archived = await _insert_price(op, tenant, product, date(2026, 12, 3))
    await op.execute(
        "update public.companies set archived_at = now() where id = $1", company
    )

    control = await api.get(
        "/prices", params={"review_state": "any", "limit": 200}, headers=headers
    )
    assert control.status_code == 200, control.text
    assert archived in [str(i["id"]) for i in control.json()["items"]], (
        "control: without approved_only the archived company's price IS visible, "
        "so the assertion below is about the filter and not about RLS"
    )

    r = await api.get(
        "/prices",
        params={"review_state": "any", "approved_only": "true", "limit": 200},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    ids = [str(i["id"]) for i in body["items"]]
    assert archived not in ids, "an archived company's price is not approved data"
    expected = await op.fetchval(
        "select count(*) from public.v_approved_prices where tenant_id = $1", tenant
    )
    assert body["total"] == expected, (
        "the total must carry the view's archived-company rule too, not just "
        f"review_state = 'approved'; got {body['total']}, expected {expected}"
    )


async def test_a_viewer_never_gets_an_invisible_companys_approved_price(
    api, md_world
) -> None:
    """Review 3 finding 1: the approved_only check is the views', not hand-written.

    A Viewer cannot see a draft company, so a hand-written "is the company
    archived?" subquery finds nothing and lets its price through. Membership in
    `v_approved_prices` is answered under the Viewer's own RLS, so a company the
    Viewer cannot see cannot contribute a price.
    """
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["viewer"]
    company = await _insert_company(op, tenant, "Draft archived Co", "draft")
    product = await _insert_product(op, tenant, company, "DRAFT-ARCH-1", "approved")
    price = await _insert_price(op, tenant, product, date(2026, 12, 4))
    await op.execute(
        "update public.companies set archived_at = now() where id = $1", company
    )

    r = await api.get(
        "/prices",
        params={"review_state": "any", "approved_only": "true", "limit": 200},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    ids = [str(i["id"]) for i in body["items"]]
    assert price not in ids, (
        "a Viewer must not receive an approved price whose company is draft and "
        "archived: the Viewer cannot see that company, so a hand-written "
        "archived_at check finds nothing and lets the price through"
    )
    assert str(md_world["refs"]["price"]) in ids, (
        "the stock approved price must still be there -- otherwise the "
        "assertion above would pass on an empty response"
    )
    assert body["total"] == len(ids), "the total must exclude it too"


async def test_approved_only_excludes_a_draft_products_price(api, md_world) -> None:
    """Review 3 finding 2: an approved price is approved data only if its product is.

    `v_approved_prices` does not test the product's approval -- the normal
    approved list joins `v_approved_products` -- so an approved price under a
    draft product must be in neither items nor total here either.
    """
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["owner"]
    draft = await _insert_product(
        op, tenant, md_world["refs"]["company"], "DRAFT-PRICE-1", "draft"
    )
    price = await _insert_price(op, tenant, draft, date(2026, 12, 5))

    control = await api.get(
        "/prices", params={"review_state": "any", "limit": 200}, headers=headers
    )
    assert control.status_code == 200, control.text
    assert price in [str(i["id"]) for i in control.json()["items"]], (
        "control: without approved_only the Owner sees the price, so the "
        "assertion below is about the filter and not about RLS"
    )

    r = await api.get(
        "/prices",
        params={"review_state": "any", "approved_only": "true", "limit": 200},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    ids = [str(i["id"]) for i in body["items"]]
    assert price not in ids, (
        "an approved price of a DRAFT product is not approved data: the normal "
        "approved list only shows it through v_approved_products"
    )
    expected = await op.fetchval(
        "select count(*) from public.v_approved_prices ap"
        " join public.v_approved_products p"
        "   on p.tenant_id = ap.tenant_id and p.id = ap.product_id"
        " where ap.tenant_id = $1",
        tenant,
    )
    assert body["total"] == expected, (
        "the total must apply the product's approval too, not just the price's; "
        f"got {body['total']}, expected {expected}"
    )


async def test_approved_only_excludes_a_draft_products_feature(api, md_world) -> None:
    """Review 4 finding 2: an approved feature is approved data only if its
    product is.

    `v_approved_features` does not test the product's approval -- the normal
    approved list joins `v_approved_products` -- so an approved feature under a
    draft product must be in neither items nor total here either.
    """
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["owner"]
    draft = await _insert_product(
        op, tenant, md_world["refs"]["company"], "DRAFT-FEATURE-1", "draft"
    )
    feature = await op.fetchval(
        "insert into public.features"
        " (tenant_id, product_id, name, method, review_state)"
        " values ($1, $2, 'A draft product feature', 'manual', 'approved')"
        " returning id",
        tenant,
        draft,
    )

    control = await api.get("/features", params={"limit": 200}, headers=headers)
    assert control.status_code == 200, control.text
    assert str(feature) in [str(i["id"]) for i in control.json()["items"]], (
        "control: without approved_only the feature IS listed, so the assertion "
        "below is about the filter and not about RLS"
    )

    r = await api.get(
        "/features", params={"approved_only": "true", "limit": 200}, headers=headers
    )
    assert r.status_code == 200, r.text
    body = r.json()
    ids = [str(i["id"]) for i in body["items"]]
    assert str(feature) not in ids, (
        "an approved feature of a DRAFT product is not approved data: the normal "
        "approved list only shows it through v_approved_products"
    )
    expected = await op.fetchval(
        "select count(*) from public.v_approved_features af"
        " join public.v_approved_products p"
        "   on p.tenant_id = af.tenant_id and p.id = af.product_id"
        " where af.tenant_id = $1",
        tenant,
    )
    assert body["total"] == expected, (
        "the total must apply the product's approval too, not just the feature's; "
        f"got {body['total']}, expected {expected}"
    )


async def test_a_newer_draft_does_not_hide_the_approved_headcount(
    api, md_world
) -> None:
    """Review finding 4: `latest` picks among approved rows when approved_only."""
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["owner"]
    company = md_world["refs"]["company"]
    approved = await op.fetchval(
        "insert into public.headcount"
        " (tenant_id, company_id, count, as_of, method, review_state)"
        " values ($1, $2, 10, '2026-12-02', 'manual', 'approved') returning id",
        tenant,
        company,
    )
    await op.fetchval(
        "insert into public.headcount"
        " (tenant_id, company_id, count, as_of, method, review_state)"
        " values ($1, $2, 20, '2026-12-09', 'manual', 'draft') returning id",
        tenant,
        company,
    )
    r = await api.get(
        "/headcount",
        params={"approved_only": "true", "latest": "true", "limit": 200},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    ids = [str(i["id"]) for i in r.json()["items"]]
    assert ids == [str(approved)], (
        "the newer DRAFT is not approved data: latest must choose among approved "
        f"rows, picking 2026-12-02; got {ids}"
    )


async def test_latest_breaks_an_as_of_tie_by_the_newest_record(api, md_world) -> None:
    """Review finding 9: a tie on as_of goes to created_at, not to a random id.

    The older row is given the LARGER id on purpose: if id were the first
    tie-break the assertion below would fail.
    """
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["owner"]
    company = md_world["refs"]["company"]
    old_id = uuid.UUID("ffffffff-ffff-4fff-8fff-ffffffffffff")
    new_id = uuid.UUID("00000000-0000-4000-8000-000000000001")
    for row_id, age in ((old_id, timedelta(hours=1)), (new_id, timedelta(0))):
        await op.execute(
            "insert into public.headcount"
            " (id, tenant_id, company_id, count, as_of, created_at, method, review_state)"
            " values ($1, $2, $3, 10, '2026-12-05', now() - $4::interval,"
            "         'manual', 'approved')",
            row_id,
            tenant,
            company,
            age,
        )
    r = await api.get(
        "/headcount",
        params={"approved_only": "true", "latest": "true", "limit": 200},
        headers=headers,
    )
    assert r.status_code == 200, r.text
    ids = [str(i["id"]) for i in r.json()["items"]]
    assert ids == [str(new_id)], (
        "on an as_of tie the NEWEST record (created_at, then id) must win; "
        f"got {ids}"
    )


async def test_a_newer_draft_does_not_hide_the_approved_price(api, md_world) -> None:
    """Review finding 5: in_force_on filters by state BEFORE picking the latest."""
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["owner"]
    product = md_world["refs"]["product"]
    approved = await _insert_price(op, tenant, product, date(2026, 12, 2))
    await _insert_price(op, tenant, product, date(2026, 12, 9), state="draft")

    r = await api.get(
        "/prices",
        params={
            "review_state": "approved",
            "in_force_on": "2026-12-10",
            "limit": 200,
        },
        headers=headers,
    )
    assert r.status_code == 200, r.text
    ids = [str(i["id"]) for i in r.json()["items"]]
    assert ids == [approved], (
        "the 2026-12-09 draft is not in force for a caller asking for approved "
        f"rows; the 2026-12-02 approved price is; got {ids}"
    )


async def test_in_force_on_picks_the_latest_price_before_convertible(
    api, md_world
) -> None:
    """Review finding 1: in_force_on is the LATEST price in force, then convertible.

    An older convertible price must never stand in for a newer unconvertible one:
    when a product's newest price has no usable rate, the product has no
    convertible price in force -- on both surfaces.
    """
    op, tenant, headers = md_world["op"], md_world["a"], md_world["h"]["owner"]
    product = md_world["refs"]["product"]
    await _insert_price(op, tenant, product, date(2026, 12, 2))
    # No fx rate for XYZ exists in this tenant, so this row is unconvertible.
    newer = await _insert_price(op, tenant, product, date(2026, 12, 9), currency="XYZ")

    for extra in ({"review_state": "any"}, {}):
        surface = "editing" if extra else "approved"
        r = await api.get(
            "/prices",
            params={
                "convertible": "true",
                "in_force_on": "2026-12-10",
                "limit": 200,
                **extra,
            },
            headers=headers,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["items"] == [], (
            f"the {surface} surface: the 2026-12-09 XYZ price is the latest in "
            "force and has no rate, so nothing is returned -- never an older "
            f"convertible price; got {body['items']}"
        )
        assert body["total"] == 0, (
            f"the {surface} surface: the product has no convertible price in "
            f"force, so the total is 0; got {body['total']}"
        )

    # Without convertible the NEWER price is the one in force, which proves the
    # empty page above came from the rate and not from the latest-price pick.
    r = await api.get(
        "/prices",
        params={
            "review_state": "any",
            "in_force_on": "2026-12-10",
            "limit": 200,
        },
        headers=headers,
    )
    assert r.status_code == 200, r.text
    ids = [str(i["id"]) for i in r.json()["items"]]
    assert ids == [
        newer
    ], f"without convertible the editing surface returns the newer price; got {ids}"


async def test_in_force_on_with_approved_only_matches_the_default_list(
    api, md_world
) -> None:
    """Review 3: the in_force_on pick is made in the same approved set as the filter.

    Every price here has an exchange rate, so conversion cannot explain a
    difference: with approved_only the editing list must hold exactly the ids
    the default (approved) list holds. A price of a draft product is the case a
    hand-written pick lets in -- the default list never shows it.
    """
    op, tenant = md_world["op"], md_world["a"]
    headers = md_world["h"]["owner"]
    draft = await _insert_product(
        op, tenant, md_world["refs"]["company"], "DRAFT-IN-FORCE-1", "draft"
    )
    # SAR, like every price in this tenant: all of them have an exchange rate.
    await _insert_price(op, tenant, draft, date(2026, 12, 9))

    params = {"in_force_on": "2026-12-10", "limit": 200}
    default = await api.get("/prices", params=params, headers=headers)
    assert default.status_code == 200, default.text
    default_ids = [str(i["id"]) for i in default.json()["items"]]

    editing = await api.get(
        "/prices",
        params={**params, "review_state": "any", "approved_only": "true"},
        headers=headers,
    )
    assert editing.status_code == 200, editing.text
    editing_ids = [str(i["id"]) for i in editing.json()["items"]]

    assert default_ids == [str(md_world["refs"]["price"])], (
        "the draft product is not approved data, so the default list holds only "
        f"the stock price; got {default_ids}"
    )
    assert editing_ids == default_ids, (
        "with approved_only the in_force_on pick must be made among approved "
        "rows too: the draft product's price must not enter a list the default "
        f"surface never shows; got {editing_ids} against {default_ids}"
    )
