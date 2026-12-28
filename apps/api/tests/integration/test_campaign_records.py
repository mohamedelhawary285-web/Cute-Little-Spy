"""Campaigns and promotions over HTTP (spec 015 T034; US2, V5, V6, V30).

Contract: `specs/015-r2-scope/contracts/http-api.md` §4. The shared record
rules (draft on create, `review_state` refused, roles that write, audit) are
covered for both by the parametrised market-data tests; this file holds what
only these two have.
"""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Any

import pytest
from _market_data_fixtures import client, create, create_body, world


@pytest.fixture
async def api(jwks):
    async with client(jwks) as ac:
        yield ac


@pytest.fixture
async def w(token_factory):
    async with world(token_factory) as made:
        yield made


async def _list(api, w, path: str, role: str = "analyst", **params: Any) -> dict:
    r = await api.get(path, headers=w["h"][role], params={"limit": 200, **params})
    assert r.status_code == 200, f"{path} {params}: {r.text}"
    return r.json()


async def _titles(api, w, path: str, **params: Any) -> set[str]:
    key = "name" if path == "/campaigns" else "title"
    return {i[key] for i in (await _list(api, w, path, **params))["items"]}


def _month(start: str) -> dict[str, str]:
    return {"granularity": "month", "period_start": start}


# ---------------------------------------------------------------------------
# V30: who reads them
# ---------------------------------------------------------------------------


async def test_a_field_supervisor_is_refused_campaigns_before_anything_is_said(
    api, w, problem_json
) -> None:
    # Offers have a region, so ADR 0020 opened them: test_supervisor_scope.py.
    path = "/campaigns"
    h = w["h"]["field_supervisor"]
    problem_json(await api.get(path, headers=h), 403, "role_not_permitted")
    # An id that exists and one that does not get the same answer.
    key = path.strip("/").removesuffix("s")
    for some in (w["refs"][key], uuid.uuid4()):
        r = await api.get(f"{path}/{some}", headers=h)
        problem_json(r, 403, "role_not_permitted")
    # Nor does a review step tell them that a record is there.
    for some in (w["refs"][key], uuid.uuid4()):
        r = await api.post(
            f"/reviews{path}/{some}/transition",
            headers=h,
            json={"to_state": "submitted"},
        )
        problem_json(r, 404, "not_found")


@pytest.mark.parametrize("res", ["campaigns", "promotions"])
async def test_a_viewer_sees_the_approved_ones(api, w, res) -> None:
    made = await create(api, w, res)
    seen = {i["id"] for i in (await _list(api, w, f"/{res}", "viewer"))["items"]}
    assert str(w["refs"][res.removesuffix("s")]) in seen
    assert made["id"] not in seen


# ---------------------------------------------------------------------------
# Periods (FR-018), V5
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("res", "label"), [("campaigns", "name"), ("promotions", "title")]
)
async def test_a_record_is_in_every_period_its_dates_touch(api, w, res, label) -> None:
    async def make(text: str, start: str, end: str | None) -> None:
        dates = {"starts_on": start, "ends_on": end}
        await create(api, w, res, **{label: text}, **dates)

    await make("Jan and Feb", "2026-01-20", "2026-02-10")
    await make("Open", "2026-02-15", None)
    await make("Last day", "2026-01-01", "2026-01-31")
    await make("First day", "2026-03-01", "2026-03-01")
    ours = {"Jan and Feb", "Open", "Last day", "First day"}

    async def during(granularity: str, start: str) -> set[str]:
        found = await _titles(
            api, w, f"/{res}", granularity=granularity, period_start=start
        )
        return found & ours

    assert await during("month", "2025-12-01") == set()
    assert await during("month", "2026-01-01") == {"Jan and Feb", "Last day"}
    assert await during("month", "2026-02-01") == {"Jan and Feb", "Open"}
    assert await during("month", "2026-03-01") == {"Open", "First day"}
    assert await during("month", "2030-07-01") == {"Open"}
    assert await during("quarter", "2026-01-01") == ours
    assert await during("year", "2025-01-01") == set()


@pytest.mark.parametrize("path", ["/campaigns", "/promotions"])
@pytest.mark.parametrize(
    ("params", "slug"),
    [
        ({"granularity": "month"}, "validation_failed"),
        ({"period_start": "2026-01-01"}, "validation_failed"),
        ({"granularity": "month", "period_start": "soon"}, "validation_failed"),
        (
            {"granularity": "week", "period_start": "2026-01-05"},
            "analysis_granularity_invalid",
        ),
        (_month("2026-01-02"), "analysis_period_invalid"),
    ],
)
async def test_a_period_that_makes_no_sense_is_refused(
    api, w, problem_json, path, params, slug
) -> None:
    r = await api.get(path, headers=w["h"]["analyst"], params=params)
    problem_json(r, 422, slug)


# ---------------------------------------------------------------------------
# Channel and status
# ---------------------------------------------------------------------------


async def test_status_and_channel_filters(api, w, problem_json) -> None:
    today: date = await w["op"].fetchval("select app.tenant_today($1)", w["a"])

    async def make(name: str, start: int, end: int | None, channel: str) -> None:
        await create(
            api,
            w,
            "campaigns",
            name=name,
            channel=channel,
            starts_on=(today + timedelta(days=start)).isoformat(),
            ends_on=None if end is None else (today + timedelta(days=end)).isoformat(),
        )

    await make("ends today", -5, 0, "TV")
    await make("starts today", 0, None, "Radio")
    await make("tomorrow", 1, 9, "TV")
    await make("yesterday", -9, -1, "TV")
    here = {"ends today", "starts today", "tomorrow", "yesterday"}

    async def found(**params: str) -> set[str]:
        return await _titles(api, w, "/campaigns", **params) & here

    assert await found(status="running") == {"ends today", "starts today"}
    assert await found(status="upcoming") == {"tomorrow"}
    assert await found(status="ended") == {"yesterday"}
    assert await found(channel="TV") == here - {"starts today"}
    assert await found(channel="TV", status="running") == {"ends today"}
    r = await api.get(
        "/campaigns", headers=w["h"]["analyst"], params={"status": "paused"}
    )
    problem_json(r, 422, "validation_failed")


async def test_approved_only_counts_the_whole_list(api, w) -> None:
    first = await create(api, w, "campaigns", starts_on="2026-01-01")
    await create(api, w, "campaigns", starts_on="2026-01-01")
    await w["op"].execute(
        "update public.campaigns set review_state = 'approved' where id = $1",
        uuid.UUID(first["id"]),
    )
    body = await _list(api, w, "/campaigns", approved_only=True, limit=1)
    assert (len(body["items"]), body["total"]) == (1, 2)  # with the stock one
    body = await _list(api, w, "/campaigns", approved_only=True, **_month("2026-01-01"))
    assert [i["id"] for i in body["items"]] == [first["id"]]
    assert body["total"] == 1


# ---------------------------------------------------------------------------
# V6 and the other refusals
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("res", ["campaigns", "promotions"])
async def test_an_end_before_the_start_is_refused(api, w, problem_json, res) -> None:
    h = w["h"]["analyst"]
    body = create_body(res, w["refs"], starts_on="2026-02-01", ends_on="2026-01-31")
    r = await api.post(f"/{res}", headers=h, json=body)
    problem_json(r, 422, "date_range_invalid")
    made = await create(api, w, res, starts_on="2026-02-01", ends_on="2026-02-01")
    r = await api.patch(
        f"/{res}/{made['id']}", headers=h, json={"starts_on": "2026-02-02"}
    )
    problem_json(r, 422, "date_range_invalid")


async def test_what_a_promotion_names_belongs_to_its_company(
    api, w, problem_json
) -> None:
    h, op, a = w["h"]["analyst"], w["op"], w["a"]
    company = await op.fetchval(
        "insert into public.companies (tenant_id, kind, name, method)"
        " values ($1, 'competitor', 'Second', 'manual') returning id",
        a,
    )
    for field in ("product", "campaign", "location"):
        body = create_body(
            "promotions", {"company": company}, **{f"{field}_id": str(w["refs"][field])}
        )
        r = await api.post("/promotions", headers=h, json=body)
        problem_json(r, 422, "company_mismatch")
    # A region belongs to no company, but it does belong to a tenant.
    for refs, status in ((w["refs"], 201), (w["b_refs"], 422)):
        body = create_body(
            "promotions", {"company": company}, region_id=str(refs["region"])
        )
        r = await api.post("/promotions", headers=h, json=body)
        assert r.status_code == status, r.text


@pytest.mark.parametrize(
    ("res", "over"),
    [
        ("campaigns", {"name": " "}),
        ("campaigns", {"name": "x" * 201}),
        ("campaigns", {"channel": "x" * 101}),
        ("campaigns", {"objective": "x" * 501}),
        ("campaigns", {"description": "x" * 4001}),
        ("campaigns", {"spend_estimate": "-1", "currency": "SAR"}),
        ("campaigns", {"spend_estimate": "1.00001", "currency": "SAR"}),
        ("campaigns", {"spend_estimate": "5"}),
        ("campaigns", {"currency": "SAR"}),
        ("promotions", {"title": "x" * 201}),
        ("promotions", {"mechanic": "raffle"}),
        ("promotions", {"value": "0"}),
        ("promotions", {"value": "100.01"}),
        ("promotions", {"value": None}),
        ("promotions", {"value_kind": "amount"}),
        ("promotions", {"currency": "SAR"}),
        ("promotions", {"region_id": "region", "location_id": "location"}),
    ],
)
async def test_a_value_outside_its_rule_is_refused(
    api, w, problem_json, res, over
) -> None:
    over = {
        k: str(w["refs"][v]) if k in ("region_id", "location_id") else v
        for k, v in over.items()
    }
    body = create_body(res, w["refs"], **over)
    r = await api.post(f"/{res}", headers=w["h"]["analyst"], json=body)
    problem_json(r, 422, "validation_failed")


async def test_the_company_is_fixed_and_a_named_record_stays(
    api, w, problem_json
) -> None:
    h = w["h"]["analyst"]
    campaign = await create(api, w, "campaigns")
    r = await api.patch(
        f"/campaigns/{campaign['id']}",
        headers=h,
        json={"company_id": str(w["refs"]["company"])},
    )
    problem_json(r, 422, "validation_failed")
    offer = await create(api, w, "promotions", campaign_id=campaign["id"])
    gone = f"/campaigns/{campaign['id']}"
    problem_json(await api.delete(gone, headers=h), 409, "conflict")
    r = await api.patch(
        f"/promotions/{offer['id']}", headers=h, json={"campaign_id": None}
    )
    assert r.status_code == 200, r.text
    assert r.json()["campaign_id"] is None
    assert (await api.delete(gone, headers=h)).status_code == 204


async def test_every_field_comes_back_and_an_approved_one_can_be_edited(api, w) -> None:
    spend = {"spend_estimate": "250000.5000", "currency": "SAR"}
    words = {"objective": "Awareness", "description": "Seen on TV"}
    campaign = await create(api, w, "campaigns", ends_on="2026-12-20", **spend, **words)
    assert {k: campaign[k] for k in (*spend, *words)} == {**spend, **words}
    offer = await create(
        api,
        w,
        "promotions",
        value="5.2500",
        value_kind="amount",
        currency="SAR",
        location_id=str(w["refs"]["location"]),
    )
    assert (offer["value"], offer["location_id"]) == (
        "5.2500",
        str(w["refs"]["location"]),
    )
    for res, row, change in (
        ("campaigns", campaign, {"ends_on": "2026-12-28", "spend_estimate": "9.5"}),
        ("promotions", offer, {"mechanic": "gift", "ends_on": "2026-12-28"}),
    ):
        await w["op"].execute(
            f"update public.{res} set review_state = 'approved' where id = $1",
            uuid.UUID(row["id"]),
        )
        r = await api.patch(
            f"/{res}/{row['id']}",
            headers=w["h"]["owner"],
            json={**change, "reason": "Seen again"},
        )
        assert r.status_code == 200, r.text
        assert {k: r.json()[k] for k in change} == change
