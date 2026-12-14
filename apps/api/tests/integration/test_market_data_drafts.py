"""Reading drafts of `prices` and `locations`: the opt-in `review_state`
parameter (spec 004 http-api.md, C18), and the locations point.

http-api.md "Reading drafts of `prices` and `locations`": "`GET /prices`,
`GET /prices/{id}`, `GET /locations` and `GET /locations/{id}` **without**
`review_state` are unchanged: they read the `v_approved_*` views ... With
`review_state` they become the **editing surface** and read the base table
under RLS instead: `review_state=<state>` -- one of the seven
`app.review_state` values; rows in that state. `review_state=any` -- every
state the caller's own policy lets it see. A Viewer asking for `draft`
therefore gets an empty list (0032), never a widened one, and an unknown value
is `validation_failed` 422."

http-api.md §Dimensions, `locations`: "optional `{lat, long}` maps to `geom` as
a WGS84 point built **longitude-first** -- `ST_SetSRID(ST_MakePoint(long,
lat), 4326)::geography` ...; omitted => null geom." Read here as two
top-level body fields `lat` and `long`, echoed the same way.

Written first, against the contract; paths from `_market_data_fixtures.py`.
"""

from __future__ import annotations

import uuid

import pytest
from _market_data_fixtures import PATHS, TABLES, client, create, world

EDITABLE = ("prices", "locations")


@pytest.fixture
async def api(jwks):
    async with client(jwks) as ac:
        yield ac


@pytest.fixture
async def md_world(token_factory):
    async with world(token_factory) as w:
        yield w


async def _pair(api, w: dict, res: str) -> tuple[str, str]:
    """(approved id, draft id): both created by the analyst through the API,
    the first then approved as the table owner (the transition path's context)."""
    approved = (await create(api, w, res))["id"]
    await w["op"].execute(
        f"update public.{TABLES[res]} set review_state = 'approved' where id = $1",
        uuid.UUID(approved),
    )
    return approved, (await create(api, w, res))["id"]


async def _list(api, h, res: str, **params) -> list[str]:
    r = await api.get(PATHS[res], headers=h, params=params)
    assert r.status_code == 200, f"GET {PATHS[res]} {params}: {r.text}"
    return [i["id"] for i in r.json()["items"]]


@pytest.mark.parametrize("res", EDITABLE)
async def test_without_review_state_only_approved_rows_are_read(
    api, md_world, problem_json, res
) -> None:
    w, h = md_world, md_world["h"]["analyst"]
    approved, draft = await _pair(api, w, res)
    ids = await _list(api, h, res)
    assert approved in ids
    assert draft not in ids, "a draft reached the drill-through surface"
    assert (await api.get(f"{PATHS[res]}/{approved}", headers=h)).status_code == 200
    problem_json(await api.get(f"{PATHS[res]}/{draft}", headers=h), 404, "not_found")


@pytest.mark.parametrize("res", EDITABLE)
async def test_review_state_opens_the_editing_surface(api, md_world, res) -> None:
    w, h = md_world, md_world["h"]["analyst"]
    approved, draft = await _pair(api, w, res)

    ids = await _list(api, h, res, review_state="draft")
    assert draft in ids and approved not in ids
    ids = await _list(api, h, res, review_state="approved")
    assert approved in ids and draft not in ids
    ids = await _list(api, h, res, review_state="any")
    assert {approved, draft} <= set(ids)
    assert await _list(api, h, res, review_state="submitted") == []

    for state in ("draft", "any"):
        r = await api.get(
            f"{PATHS[res]}/{draft}", headers=h, params={"review_state": state}
        )
        assert r.status_code == 200, r.text
        assert r.json()["id"] == draft and r.json()["review_state"] == "draft"


@pytest.mark.parametrize("res", EDITABLE)
async def test_a_viewer_asking_for_drafts_gets_an_empty_list(
    api, md_world, problem_json, res
) -> None:
    w, h = md_world, md_world["h"]["viewer"]
    approved, draft = await _pair(api, w, res)
    assert await _list(api, h, res, review_state="draft") == []
    seen = await _list(api, h, res, review_state="any")
    assert approved in seen and draft not in seen
    r = await api.get(
        f"{PATHS[res]}/{draft}", headers=h, params={"review_state": "any"}
    )
    problem_json(r, 404, "not_found")


@pytest.mark.parametrize("res", EDITABLE)
async def test_an_unknown_review_state_is_a_validation_failure(
    api, md_world, problem_json, res
) -> None:
    h = md_world["h"]["analyst"]
    for value in ("bogus", "DRAFT"):
        r = await api.get(PATHS[res], headers=h, params={"review_state": value})
        problem_json(r, 422, "validation_failed")


# ---------------------------------------------------------------------------
# locations: {lat, long} round-trips, stored longitude-first
# ---------------------------------------------------------------------------

LAT, LONG = 24.7136, 46.6753  # Riyadh: lat != long, so a swap cannot pass


async def test_a_location_point_round_trips_longitude_first(api, md_world) -> None:
    w, h = md_world, md_world["h"]["analyst"]
    row = await create(api, w, "locations", lat=LAT, long=LONG)
    assert (row["lat"], row["long"]) == pytest.approx((LAT, LONG))

    x, y = await w["op"].fetchrow(
        "select extensions.st_x(geom::extensions.geometry),"
        " extensions.st_y(geom::extensions.geometry) from public.locations where id = $1",
        uuid.UUID(row["id"]),
    )
    assert (x, y) == pytest.approx((LONG, LAT)), "geom is not (x = long, y = lat)"

    r = await api.get(
        f"{PATHS['locations']}/{row['id']}", headers=h, params={"review_state": "any"}
    )
    assert (r.json()["lat"], r.json()["long"]) == pytest.approx((LAT, LONG))

    r = await api.patch(
        f"{PATHS['locations']}/{row['id']}", headers=h, json={"lat": 21.5, "long": 39.2}
    )
    assert r.status_code == 200, r.text
    x, y = await w["op"].fetchrow(
        "select extensions.st_x(geom::extensions.geometry),"
        " extensions.st_y(geom::extensions.geometry) from public.locations where id = $1",
        uuid.UUID(row["id"]),
    )
    assert (x, y) == pytest.approx((39.2, 21.5))


async def test_a_location_without_a_point_has_a_null_geom(api, md_world) -> None:
    w = md_world
    row = await create(api, w, "locations")
    assert row.get("lat") is None and row.get("long") is None
    assert (
        await w["op"].fetchval(
            "select geom is null from public.locations where id = $1",
            uuid.UUID(row["id"]),
        )
        is True
    )
