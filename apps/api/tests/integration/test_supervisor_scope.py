"""A Field Supervisor in their assigned regions (ADR 0020; D78, D79).

The rules are the database's and `574_supervisor_scope.sql` proves them there.
Here: that the API carries them, tells the refusals apart, and leaves the other
roles as they were. The world's stock sits in one region, which the supervisor
holds; `east` is a region of the same tenant that they do not.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from _market_data_fixtures import PATHS, TABLES, client, create, create_body, world

PLACED = ("locations", "store-images", "promotions", "market-share")
CATALOGUE = ("companies", "products", "features", "prices")
COMPANY_WIDE = ("headcount", "messaging", "reviews", "campaigns")
CORRECTION = {
    "locations": {"name": "Right name"},
    "store-images": {"alt_text": "The front"},
    "promotions": {"title": "Right title"},
    "market-share": {"value": "0.3000"},
}


@pytest.fixture
async def api(jwks):
    async with client(jwks) as ac:
        yield ac


@pytest.fixture
async def w(token_factory):
    async with world(token_factory) as made:
        op, a = made["op"], made["a"]
        made["fs"] = made["h"]["field_supervisor"]
        home = made["refs"]["region"]
        made["below"] = await op.fetchval(
            "insert into public.regions (tenant_id, name_en, name_ar, country,"
            " parent_region_id) values ($1, 'Below', 'Below', 'SA', $2) returning id",
            a,
            home,
        )
        made["east"] = await op.fetchval(
            "insert into public.regions (tenant_id, name_en, name_ar, country)"
            " values ($1, 'East', 'East', 'SA') returning id",
            a,
        )
        made["east_shop"] = await op.fetchval(
            "insert into public.locations (tenant_id, region_id, company_id, name,"
            " country, method, review_state) values ($1, $2, $3, 'East shop', 'SA',"
            " 'manual', 'approved') returning id",
            a,
            made["east"],
            made["refs"]["company"],
        )
        await _assign(made, home)
        yield made


async def _assign(w, region, *, can_submit=True) -> None:
    await w["op"].execute(
        "insert into public.user_assignments (tenant_id, user_id, scope_type,"
        " region_id, can_submit) values ($1, $2, 'region', $3, $4)",
        w["a"],
        w["users"]["field_supervisor"],
        region,
        can_submit,
    )


async def _withdraw(w) -> None:
    await w["op"].execute(
        "update public.user_assignments set revoked_at = now()"
        " where tenant_id = $1 and user_id = $2",
        w["a"],
        w["users"]["field_supervisor"],
    )


def _body(w, res: str, side: str = "home") -> dict[str, Any]:
    """A record of `res` with its place in the supervisor's region, or in East."""
    refs = w["refs"]
    region = refs["region"] if side == "home" else w["east"]
    shop = refs["location"] if side == "home" else w["east_shop"]
    if res == "locations":
        return create_body(res, {**refs, "region": region})
    if res == "market-share":
        return create_body(res, {**refs, "region": region}, subject="region")
    if res == "promotions":
        return create_body(res, {"company": refs["company"]}, location_id=str(shop))
    body = create_body(res, refs, location_id=str(shop))
    del body["product_id"]
    return body


async def _state(w, res: str, row_id: str) -> str:
    return await w["op"].fetchval(
        f"select review_state::text from public.{TABLES[res]} where id = $1",
        uuid.UUID(row_id),
    )


async def _move(api, w, res, row_id, role, to_state, reason=None):
    body = {"to_state": to_state, **({"reason": reason} if reason else {})}
    return await api.post(
        f"/reviews/{res}/{row_id}/transition", headers=w["h"][role], json=body
    )


async def _ids(api, w, path, role="field_supervisor", **params) -> set[str]:
    r = await api.get(path, headers=w["h"][role], params={"limit": 200, **params})
    assert r.status_code == 200, r.text
    return {i["id"] for i in r.json()["items"]}


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("res", PLACED)
async def test_reads_the_approved_records_of_their_regions_only(
    api, w, problem_json, res
) -> None:
    ids = {}
    for side in ("home", "east"):
        r = await api.post(
            PATHS[res], headers=w["h"]["analyst"], json=_body(w, res, side)
        )
        assert r.status_code == 201, r.text
        ids[side] = r.json()["id"]
    draft = (
        await api.post(PATHS[res], headers=w["h"]["analyst"], json=_body(w, res))
    ).json()["id"]
    await w["op"].execute(
        f"update public.{TABLES[res]} set review_state = 'approved' where id = any($1)",
        [uuid.UUID(i) for i in ids.values()],
    )
    seen = await _ids(api, w, PATHS[res])
    assert ids["home"] in seen
    assert not {ids["east"], draft} & seen
    r = await api.get(f"{PATHS[res]}/{ids['home']}", headers=w["fs"])
    assert r.status_code == 200, r.text
    for hidden in (ids["east"], draft, str(uuid.uuid4())):
        r = await api.get(f"{PATHS[res]}/{hidden}", headers=w["fs"])
        problem_json(r, 404, "not_found")
    # The other readers still see both sides.
    for role in ("owner", "admin", "analyst", "viewer"):
        assert set(ids.values()) <= await _ids(api, w, PATHS[res], role), role


async def test_a_region_below_theirs_counts_and_an_empty_scope_does_not(api, w) -> None:
    below = await w["op"].fetchval(
        "insert into public.locations (tenant_id, region_id, name, country, method,"
        " review_state) values ($1, $2, 'Below', 'SA', 'manual', 'approved')"
        " returning id",
        w["a"],
        w["below"],
    )
    assert str(below) in await _ids(api, w, "/locations")
    assert await _ids(api, w, "/locations", region_id=str(w["east"])) == set()
    # Every state is still only what they may see.
    every = await _ids(api, w, "/locations", review_state="any")
    assert str(w["east_shop"]) not in every
    await _withdraw(w)
    assert await _ids(api, w, "/locations") == set()


@pytest.mark.parametrize("res", CATALOGUE)
async def test_reads_the_approved_catalogue(api, w, problem_json, res) -> None:
    key = {"companies": "company", "products": "product"}.get(res, res[:-1])
    draft = (await create(api, w, res))["id"]
    seen = await _ids(api, w, PATHS[res])
    assert str(w["refs"][key]) in seen and draft not in seen
    r = await api.get(f"{PATHS[res]}/{draft}", headers=w["fs"])
    problem_json(r, 404, "not_found")


@pytest.mark.parametrize("res", COMPANY_WIDE)
async def test_is_refused_what_belongs_to_no_region(api, w, problem_json, res) -> None:
    r = await api.get(PATHS[res], headers=w["fs"])
    problem_json(r, 403, "role_not_permitted")


async def test_branches_with_distances_stop_at_the_region(api, w) -> None:
    r = await api.get(
        "/branches", headers=w["fs"], params={"company_id": str(w["refs"]["company"])}
    )
    assert r.status_code == 200, r.text
    assert {i["id"] for i in r.json()["items"]} == {str(w["refs"]["location"])}


# ---------------------------------------------------------------------------
# Sending in, and the review that follows
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("res", PLACED)
async def test_a_record_goes_in_as_submitted_and_through_a_correction(
    api, w, problem_json, res
) -> None:
    r = await api.post(PATHS[res], headers=w["fs"], json=_body(w, res))
    assert r.status_code == 201, r.text
    made = r.json()
    assert made["review_state"] == "submitted"
    url = f"{PATHS[res]}/{made['id']}"
    fix = CORRECTION[res]

    async def move(role, to_state, reason=None):
        return await _move(api, w, res, made["id"], role, to_state, reason)

    # It waits: its sender sees it, and neither changes, judges nor removes it.
    extra = {"review_state": "any"} if res == "locations" else {}
    assert made["id"] in await _ids(api, w, PATHS[res], **extra)
    problem_json(await api.patch(url, headers=w["fs"], json=fix), 403, "forbidden")
    problem_json(await move("field_supervisor", "under_review"), 403, "forbidden")
    problem_json(await api.delete(url, headers=w["fs"]), 403, "forbidden")

    assert (await move("analyst", "under_review")).status_code == 200
    problem_json(await move("field_supervisor", "approved"), 403, "forbidden")
    r = await move("analyst", "correction_requested", "look again")
    assert r.status_code == 200, r.text

    r = await api.patch(url, headers=w["fs"], json=fix)
    assert r.status_code == 200, r.text
    assert {k: r.json()[k] for k in fix} == fix
    r = await move("field_supervisor", "resubmitted")
    assert r.status_code == 200, r.text
    problem_json(await move("field_supervisor", "approved"), 403, "forbidden")
    assert (await move("admin", "approved")).status_code == 200
    problem_json(await api.patch(url, headers=w["fs"], json=fix), 403, "forbidden")
    assert await _state(w, res, made["id"]) == "approved"


@pytest.mark.parametrize("res", PLACED)
async def test_nothing_goes_in_outside_their_regions(api, w, problem_json, res) -> None:
    before = await w["count"](res)
    r = await api.post(PATHS[res], headers=w["fs"], json=_body(w, res, "east"))
    problem_json(r, 403, "out_of_scope")
    await _withdraw(w)
    r = await api.post(PATHS[res], headers=w["fs"], json=_body(w, res))
    problem_json(r, 403, "out_of_scope")
    await _assign(w, w["refs"]["region"], can_submit=False)
    r = await api.post(PATHS[res], headers=w["fs"], json=_body(w, res))
    problem_json(r, 403, "out_of_scope")
    assert await w["count"](res) == before


async def test_another_tenants_region_answers_like_one_elsewhere(
    api, w, problem_json
) -> None:
    body = create_body("locations", {"region": w["b_refs"]["region"]})
    r = await api.post("/locations", headers=w["fs"], json=body)
    problem_json(r, 403, "out_of_scope")


@pytest.mark.parametrize("res", ("market-share", "promotions", "store-images"))
async def test_a_record_without_a_region_is_refused(api, w, problem_json, res) -> None:
    refs = {k: w["refs"][k] for k in ("company", "product")}
    r = await api.post(PATHS[res], headers=w["fs"], json=create_body(res, refs))
    problem_json(r, 403, "out_of_scope")


async def test_a_correction_cannot_leave_the_region_or_outlive_it(
    api, w, problem_json
) -> None:
    r = await api.post("/locations", headers=w["fs"], json=_body(w, "locations"))
    row = r.json()["id"]
    await _move(api, w, "locations", row, "analyst", "under_review")
    await _move(api, w, "locations", row, "analyst", "correction_requested", "again")
    url = f"/locations/{row}"
    r = await api.patch(url, headers=w["fs"], json={"region_id": str(w["east"])})
    problem_json(r, 403, "out_of_scope")
    r = await api.patch(url, headers=w["fs"], json={"region_id": str(w["below"])})
    assert r.status_code == 200, r.text
    await _withdraw(w)
    r = await api.patch(url, headers=w["fs"], json={"name": "Late"})
    problem_json(r, 403, "out_of_scope")
    r = await _move(api, w, "locations", row, "field_supervisor", "resubmitted")
    problem_json(r, 403, "forbidden")
    r = await api.get(url, headers=w["fs"], params={"review_state": "any"})
    assert (r.status_code, r.json()["name"] != "Late") == (200, True)


async def test_an_out_of_scope_attempt_is_recorded(api, w) -> None:
    from api.security import security_events

    await api.post("/locations", headers=w["fs"], json=_body(w, "locations", "east"))
    await security_events.drain()
    kinds = await w["op"].fetch(
        "select kind from public.security_events where actor_id = $1",
        w["users"]["field_supervisor"],
    )
    assert [k["kind"] for k in kinds] == ["out_of_scope"]
