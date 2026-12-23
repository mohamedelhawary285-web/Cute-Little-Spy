"""Product categories over HTTP -- spec 015 T007, contracts/http-api.md §1-§2.

Written before the routes exist (spec 015's role rules: tests first). It
covers, in the order the contract states them:

* `GET /product-categories` answers every member role with
  `{items: [{id, name}], next_cursor}`;
* an unknown OR FOREIGN `product_category_id` is the same `404 not_found` on
  both existing analysis routes -- a 403 would confirm the id exists
  somewhere (contract §4, spec 010 §6);
* a `market-share` record created with a `category` text resolves to a
  category, and the response carries both id and name;
* a category that no product or share uses is not listed, though it stays
  stored.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from _market_data_fixtures import client, world

ROLES = ("owner", "admin", "analyst", "viewer", "field_supervisor")


@pytest.fixture
async def api(jwks):
    async with client(jwks) as ac:
        yield ac


@pytest.fixture
async def md_world(token_factory):
    async with world(token_factory) as w:
        yield w


async def _categories(api, headers) -> dict[str, Any]:
    r = await api.get("/product-categories", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


async def test_every_member_role_can_list_categories(api, md_world) -> None:
    for role in ROLES:
        body = await _categories(api, md_world["h"][role])
        assert set(body) >= {"items", "next_cursor"}, (role, body)
        assert any(
            item["name"] == "widgets" for item in body["items"]
        ), f"{role} cannot see the category of the approved stock product: {body}"
        assert all(set(item) == {"id", "name"} for item in body["items"])


@pytest.mark.parametrize(
    "route",
    ["/analysis/comparison", "/analysis/dashboard/executive"],
)
async def test_unknown_and_foreign_category_are_404_on_analysis(
    api, md_world, route
) -> None:
    headers = md_world["h"]["owner"]
    foreign = await md_world["op"].fetchval(
        "select id from public.product_categories where tenant_id = $1 limit 1",
        md_world["b"],
    )
    assert foreign is not None, "tenant B needs a category for the foreign case"

    base = [
        ("granularity", "month"),
        ("period_start", "2026-12-01"),
    ]
    if route == "/analysis/comparison":
        base.append(("competitor_ids", str(md_world["refs"]["company"])))

    unknown = await api.get(
        route,
        params=[*base, ("product_category_id", str(uuid.uuid4()))],
        headers=headers,
    )
    assert unknown.status_code == 404, unknown.text
    assert unknown.json()["type"] == "/problems/not_found"

    other = await api.get(
        route,
        params=[*base, ("product_category_id", str(foreign))],
        headers=headers,
    )
    assert other.status_code == 404, other.text
    assert other.json()["type"] == "/problems/not_found"


async def test_a_share_created_with_category_text_resolves_to_it(api, md_world) -> None:
    headers = md_world["h"]["analyst"]
    r = await api.post(
        "/market-share",
        headers=headers,
        json={
            "value": "0.1",
            "period": "2026-12",
            "subject_company_id": str(md_world["refs"]["company"]),
            "category": "Snacks Plus",
        },
    )
    assert r.status_code == 201, r.text
    row = r.json()
    assert row["category_id"] is not None
    assert row["category"] == "Snacks Plus"

    listed = {i["name"]: i["id"] for i in (await _categories(api, headers))["items"]}
    assert listed["Snacks Plus"] == row["category_id"]


async def test_an_unused_category_is_not_listed(api, md_world) -> None:
    headers = md_world["h"]["analyst"]
    created = await api.post(
        "/products",
        headers=headers,
        json={
            "company_id": str(md_world["refs"]["company"]),
            "sku": f"UNUSED-{uuid.uuid4().hex[:8]}",
            "name": "Unused category product",
            "category": "Unused Cat",
        },
    )
    assert created.status_code == 201, created.text
    product = created.json()
    names = [i["name"] for i in (await _categories(api, headers))["items"]]
    assert "Unused Cat" in names, "a product using it makes the category listed"

    deleted = await api.delete(f"/products/{product['id']}", headers=headers)
    assert deleted.status_code == 204, deleted.text

    stored = await md_world["op"].fetchval(
        "select count(*) from public.product_categories"
        " where tenant_id = $1 and name = 'Unused Cat'",
        md_world["a"],
    )
    assert stored == 1, "unused categories stay stored"
    names = [i["name"] for i in (await _categories(api, headers))["items"]]
    assert "Unused Cat" not in names, "but they are hidden from the list"
