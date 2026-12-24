"""`GET /market-summary` and `GET /price-changes` -- spec 015 T116.

US14, quickstart V30 to V32, contracts/http-api.md §5. The rules of each figure
are held by `supabase/tests/540_market_summary.sql`; what is held here is who
may read them, and that each figure is the length of the list behind it.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any
from uuid import uuid4

import pytest
from _market_data_fixtures import WRITERS, client, world

from api.deps.require_role import ANALYSIS_READERS

PENDING = ("submitted", "under_review", "resubmitted")


@pytest.fixture
async def api(jwks):
    async with client(jwks) as ac:
        yield ac


@pytest.fixture
async def w(token_factory):
    async with world(token_factory) as made:
        made["today"] = await made["op"].fetchval(
            "select app.tenant_today($1)", made["a"]
        )
        yield made


async def _get(api, w, path: str, role: str = "analyst", **params: Any) -> dict:
    r = await api.get(path, headers=w["h"][role], params=params)
    assert r.status_code == 200, f"{path} {params}: {r.text}"
    return r.json()


async def _summary(api, w, role: str = "analyst", month: str = "2026-03-01") -> dict:
    return await _get(api, w, "/market-summary", role, month=month)


async def _add(w, table: str, state: str = "approved", **values: Any) -> Any:
    """A row written as the operator: approved without the review steps."""
    columns = {"tenant_id": w["a"], "method": "manual", **values}
    names = ", ".join(columns)
    holes = ", ".join(f"${n}" for n in range(1, len(columns) + 1))
    return await w["op"].fetchval(
        f"insert into public.{table} ({names}, review_state)"
        f" values ({holes}, '{state}') returning id",
        *columns.values(),
    )


async def _company(w, name: str, kind: str = "competitor", state="approved") -> Any:
    return await _add(w, "companies", state, kind=kind, name=name, country="SA")


async def _product(w, company, name: str) -> Any:
    return await _add(w, "products", company_id=company, name=name, sku=uuid4().hex)


async def _prices(w, product, *steps: tuple[int, date], state="approved") -> None:
    for amount, day in steps:
        await _add(
            w,
            "prices",
            state,
            product_id=product,
            amount=amount,
            currency="SAR",
            effective_from=day,
        )


async def _market(w) -> dict[str, Any]:
    """Two competitors and ourselves, beside the fixture's own competitor."""
    alpha, beta = await _company(w, "Alpha"), await _company(w, "Beta")
    own = await _company(w, "Ours", "own")
    bean, milk = await _product(w, alpha, "Bean"), await _product(w, beta, "Milk")
    await _prices(
        w,
        bean,
        (39, date(2026, 2, 1)),
        (44, date(2026, 3, 1)),
        (40, date(2026, 3, 31)),
    )
    await _prices(w, milk, (5, date(2026, 3, 2)), (6, date(2026, 3, 9)))
    region = w["refs"]["region"]
    for company, name in ((alpha, "A1"), (alpha, "A2"), (beta, "B1"), (own, "O1")):
        await _add(
            w,
            "locations",
            company_id=company,
            name=name,
            region_id=region,
            country="SA",
        )
    for company, start, end in (
        (alpha, -5, None),
        (alpha, -5, 0),
        (alpha, -5, -1),
        (beta, 1, None),
        (own, -1, None),
    ):
        await _add(
            w,
            "campaigns",
            company_id=company,
            name=f"{start} {end}",
            channel="Radio",
            starts_on=w["today"] + timedelta(days=start),
            ends_on=None if end is None else w["today"] + timedelta(days=end),
        )
    return {"alpha": alpha, "beta": beta, "own": own, "bean": bean, "milk": milk}


# ---------------------------------------------------------------------------
# V30: who reads them, and the work list
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("path", ["/market-summary", "/price-changes"])
async def test_v30_a_field_supervisor_is_refused(api, w, problem_json, path) -> None:
    r = await api.get(
        path, headers=w["h"]["field_supervisor"], params={"month": "2026-03-01"}
    )
    problem_json(r, 403, "role_not_permitted")


async def test_only_an_editor_gets_the_work_list(api, w) -> None:
    for role in ANALYSIS_READERS:
        body = await _summary(api, w, role)
        assert ("work" in body) is (role in WRITERS), role
    figures = {k: v for k, v in body.items() if k not in ("work", "as_of")}
    viewer = await _summary(api, w, "viewer")
    assert {k: v for k, v in viewer.items() if k != "as_of"} == figures


# ---------------------------------------------------------------------------
# V31: every figure is the length of its list
# ---------------------------------------------------------------------------


async def test_v31_each_figure_has_its_records(api, w) -> None:
    made = await _market(w)
    body = await _summary(api, w)

    changes = await _get(api, w, "/price-changes", month="2026-03-01")
    assert body["price_changes"] == {"up": 2, "down": 1, "records": 3}
    assert changes["total"] == len(changes["items"]) == 3
    assert [(i["product"], i["change_pct"]) for i in changes["items"]] == [
        ("Bean", "-9.1"),
        ("Milk", "20.0"),
        ("Bean", "12.8"),
    ]

    branches = running = 0
    for company in body["companies"]:
        ref = {"company_id": company["id"]}
        products = await _get(api, w, "/product-prices", "viewer", **ref)
        assert products["total"] == company["products"]
        found = await _get(api, w, "/branches", "viewer", **ref)
        assert len(found["items"]) == company["branches"]
        campaigns = await _get(api, w, "/campaigns", "viewer", status="running", **ref)
        assert len(campaigns["items"]) == company["running_campaigns"]
        branches += len(found["items"])
        running += len(campaigns["items"])
    assert branches == body["competitor_branches"]["records"] >= 3
    assert running == body["running_campaigns"]["records"] >= 2
    assert body["running_campaigns"]["upcoming"] == 1
    assert body["competitor_branches"]["own"] == 1
    names = [c["name"] for c in body["companies"]]
    assert "Alpha" in names and "Ours" not in names

    alpha = next(c for c in body["companies"] if c["id"] == str(made["alpha"]))
    latest = alpha["latest_price_change"]
    assert latest.pop("change") == "-4"
    assert latest == {
        "product_id": str(made["bean"]),
        "product": "Bean",
        "change_pct": "-9.1",
        "currency": "SAR",
        "on": "2026-03-31",
    }


async def test_the_work_list_counts_what_the_review_list_shows(api, w) -> None:
    made = await _market(w)
    before = (await _summary(api, w))["work"]
    for state in (*PENDING, "draft", "correction_requested", "rejected"):
        await _prices(w, made["bean"], (90, date(2026, 5, 1)), state=state)
    await _company(w, "New", state="submitted")
    await _product(w, made["beta"], "No price")
    work = (await _summary(api, w))["work"]
    assert work["awaiting_review"] == before["awaiting_review"] + 4
    assert work["awaiting_companies"] == 1
    assert work["products_without_price"] == before["products_without_price"] + 1
    at = {c["name"]: c for c in work["companies"]}
    assert at["Alpha"]["awaiting_products"] == 3
    assert at["Beta"]["products_without_price"] == 1

    listed = 0
    for state in PENDING:
        queue = await _get(api, w, "/reviews/queue", state=state, limit=200)
        listed += len(queue["items"])
    assert listed == work["awaiting_review"]
    by_place = work["awaiting_companies"] + work["awaiting_elsewhere"]
    for c in work["companies"]:
        by_place += (
            c["awaiting_products"] + c["awaiting_branches"] + c["awaiting_campaigns"]
        )
    assert by_place == work["awaiting_review"], "every record has one place"


async def test_the_latest_changes_say_what_happened(api, w) -> None:
    made = await _market(w)
    await _add(
        w,
        "store_images",
        product_id=made["bean"],
        url="https://x.example/p.jpg",
        taken_on=w["today"],
    )
    news = (await _summary(api, w))["latest_changes"]
    assert 0 < len(news) <= 10
    assert [n["on"] for n in news] == sorted((n["on"] for n in news), reverse=True)
    picture = next(n for n in news if n["kind"] == "picture")
    assert picture["company"] == "Alpha"
    assert picture["text_data"]["name"] == "Bean"
    assert picture["text_data"]["product_id"] == str(made["bean"])
    assert "Ours" not in {n["company"] for n in news}


# ---------------------------------------------------------------------------
# V32, other tenants, months and pages
# ---------------------------------------------------------------------------


async def test_v32_an_archived_competitor_leaves_every_figure(api, w) -> None:
    made = await _market(w)
    await w["op"].execute(
        "update public.companies set archived_at = now() where id = $1", made["alpha"]
    )
    body = await _summary(api, w)
    assert body["price_changes"] == {"up": 1, "down": 0, "records": 1}
    assert body["running_campaigns"]["upcoming"] == 1
    assert "Alpha" not in str(body)
    changes = await _get(api, w, "/price-changes", month="2026-03-01")
    assert [i["product"] for i in changes["items"]] == ["Milk"]


async def test_another_tenant_sees_none_of_it(api, w, problem_json) -> None:
    made = await _market(w)
    other = await _summary(api, w, "owner_b")
    for name in ("alpha", "beta", "own", "bean", "milk"):
        assert str(made[name]) not in str(other)
    assert other["price_changes"]["records"] == 0
    # A member of one tenant naming the other.
    headers = {**w["h"]["owner_b"], "X-Tenant-Id": str(w["a"])}
    for path in ("/market-summary", "/price-changes"):
        mine = await api.get(path, headers=headers, params={"month": "2026-03-01"})
        nobody = await api.get(
            path,
            headers={**headers, "X-Tenant-Id": str(uuid4())},
            params={"month": "2026-03-01"},
        )
        assert mine.status_code == nobody.status_code >= 400
        assert mine.json()["type"] == nobody.json()["type"]


@pytest.mark.parametrize("path", ["/market-summary", "/price-changes"])
async def test_a_month_starts_on_its_first_day(api, w, problem_json, path) -> None:
    h = w["h"]["viewer"]
    r = await api.get(path, headers=h, params={"month": "2026-03-02"})
    problem_json(r, 422, "analysis_period_invalid")
    for params in ({}, {"month": "March"}):
        r = await api.get(path, headers=h, params=params)
        problem_json(r, 422, "validation_failed")
    # The ends of the calendar are months too.
    for month in ("0001-01-01", "9999-12-01"):
        r = await api.get(path, headers=h, params={"month": month})
        assert r.status_code == 200, r.text


async def test_price_changes_come_in_pages(api, w, problem_json) -> None:
    await _market(w)
    seen, cursor = [], None
    for _ in range(3):
        params = {"month": "2026-03-01", "limit": 1}
        page = await _get(
            api, w, "/price-changes", **params, **({"cursor": cursor} if cursor else {})
        )
        assert page["total"] == 3
        seen += [i["id"] for i in page["items"]]
        cursor = page["next_cursor"]
    assert cursor is None and len(set(seen)) == 3
    r = await api.get(
        "/price-changes",
        headers=w["h"]["viewer"],
        params={"month": "2026-03-01", "cursor": "bm90IGl0"},
    )
    problem_json(r, 422, "validation_failed")
