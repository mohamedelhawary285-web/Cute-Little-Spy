"""Market-data CRUD over HTTP (spec 004 T026; FR-006, US8 sc.1, T042).

tasks.md T026: "pytest `apps/api/tests/test_market_data_crud.py`: `POST
/{dimension}` creates at `review_state='draft'`; a body setting `review_state`
-> `review_state_not_writable` 422; `GET`/`PATCH`/`DELETE` round-trip (FR-006;
US8 sc.1; `contracts/http-api.md`)."

Written FIRST, against `contracts/http-api.md`, before the routes exist
(tasks.md "write first, confirm failing"). Paths come from the one table in
`_market_data_fixtures.py`. Also covers the list surface: `{items,
next_cursor}` cursor paging (spec 001 http-api §1) and the T042 filter tables,
including "a parameter not in a dimension's row is not declared, and so
ignored".

`prices` and `locations` read the approved views unless `review_state` is sent
(C18), so their draft round-trip reads with `review_state=any`.
"""

from __future__ import annotations

import json
import uuid
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import pytest
from _market_data_fixtures import (
    DIMENSIONS,
    FILTERS,
    PATHS,
    RESOURCES,
    TABLES,
    UNDECLARED,
    client,
    create,
    create_body,
    delete_headers,
    patch_body,
    world,
)

CONTRACTS = Path(__file__).resolve().parents[4] / "contracts"

#: C18: without `review_state` these two read `v_approved_*`, so an analyst's
#: fresh draft is invisible there; the editing surface is `review_state=any`.
EDITING = {"prices": {"review_state": "any"}, "locations": {"review_state": "any"}}
PAGED = tuple(r for r in RESOURCES if r not in EDITING)
#: Rows whose `company_id` filter resolves through `products.company_id`.
THROUGH_PRODUCT = {
    "features",
    "reviews",
    "messaging",
    "store-images",
    "prices",
}


@pytest.fixture
async def api(jwks):
    async with client(jwks) as ac:
        yield ac


@pytest.fixture
async def md_world(token_factory):
    async with world(token_factory) as w:
        yield w


_WRITE_ONLY = {"method", "expected_base_currency", "lat", "long"}


def _same(a: Any, b: Any) -> bool:
    try:
        return Decimal(str(a)) == Decimal(str(b))
    except (InvalidOperation, ValueError):
        return a == b


def _echoes(row: dict[str, Any], body: dict[str, Any]) -> None:
    for key, sent in body.items():
        if key not in _WRITE_ONLY:
            assert _same(
                row.get(key), sent
            ), f"{key}: sent {sent!r}, got {row.get(key)!r}"


# ---------------------------------------------------------------------------
# POST lands at draft; review_state is never client-writable (FR-006)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("res", RESOURCES)
async def test_create_lands_at_draft(api, md_world, res) -> None:
    # http-api.md: "Server forces `review_state='draft'`"
    body = create_body(res, md_world["refs"])
    r = await api.post(PATHS[res], headers=md_world["h"]["analyst"], json=body)
    assert r.status_code == 201, r.text
    row = r.json()
    assert row["review_state"] == "draft"
    _echoes(row, body)
    stored = await md_world["op"].fetchval(
        f"select review_state::text from public.{TABLES[res]} where id = $1",
        uuid.UUID(row["id"]),
    )
    assert stored == "draft"


@pytest.mark.parametrize("value", ["draft", "approved"])
@pytest.mark.parametrize("res", RESOURCES)
async def test_review_state_in_a_body_is_refused(
    api, md_world, problem_json, res, value
) -> None:
    # http-api.md: "`review_state` in the body is rejected
    # (`review_state_not_writable` 422)" -- any value, 'draft' included.
    w, h = md_world, md_world["h"]["analyst"]
    before = await w["count"](res)
    body = create_body(res, w["refs"], review_state=value)
    r = await api.post(PATHS[res], headers=h, json=body)
    problem_json(r, 422, "review_state_not_writable")
    assert await w["count"](res) == before

    if res == "prices":
        # The published 422 must admit the slug the route really answers.
        # Before wave 5a it published only the validation shape, so this
        # response matched neither branch. (The workspace has no standalone
        # JSON-Schema validator; the schema text is the assertion.)
        doc = json.loads((CONTRACTS / "openapi.foundation.json").read_text("utf-8"))
        published = json.dumps(doc["paths"]["/prices"]["post"]["responses"]["422"])
        assert "/problems/review_state_not_writable" in published

    # PATCH: "`review_state` not editable here (spec `005`)" -- same slug.
    row = await create(api, w, res)
    r = await api.patch(
        f"{PATHS[res]}/{row['id']}",
        headers=h,
        json={**patch_body(res), "review_state": value},
    )
    problem_json(r, 422, "review_state_not_writable")
    (state,) = await w["op"].fetchrow(
        f"select review_state::text from public.{TABLES[res]} where id = $1",
        uuid.UUID(row["id"]),
    )
    assert state == "draft"


# ---------------------------------------------------------------------------
# GET / PATCH / DELETE round-trip
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("res", RESOURCES)
async def test_get_patch_delete_round_trip(api, md_world, res) -> None:
    w, h = md_world, md_world["h"]["analyst"]
    q = EDITING.get(res, {})
    created = await create(api, w, res)
    url = f"{PATHS[res]}/{created['id']}"

    got = await api.get(url, headers=h, params=q)
    assert got.status_code == 200, got.text
    assert got.json()["id"] == created["id"]
    _echoes(got.json(), {k: v for k, v in created.items() if k != "updated_at"})

    edit = patch_body(res)
    r = await api.patch(url, headers=h, json=edit)  # http-api.md: PATCH -> 200
    assert r.status_code == 200, r.text
    _echoes(r.json(), edit)
    assert r.json()["review_state"] == "draft"
    again = await api.get(url, headers=h, params=q)
    _echoes(again.json(), edit)

    r = await api.delete(url, headers=delete_headers(res, h))  # DELETE -> 204
    assert r.status_code == 204, r.text
    assert (await api.get(url, headers=h, params=q)).status_code == 404
    assert (
        await w["op"].fetchval(
            f"select count(*) from public.{TABLES[res]} where id = $1",
            uuid.UUID(created["id"]),
        )
        == 0
    )


@pytest.mark.parametrize("res", RESOURCES)
async def test_unknown_and_other_tenant_ids_are_byte_identical(
    api, md_world, problem_json, res
) -> None:
    # http-api.md: "Unknown or other-tenant id -> `not_found` 404, byte-identical"
    w = md_world
    foreign = w["b_rows"][res]
    leaks = [str(w["b"]), str(foreign)]
    rid = f"md-nf-{uuid.uuid4()}"
    h = {**w["h"]["owner"], "X-Request-Id": rid}

    async def pair(send) -> None:
        cross, blind = await send(foreign), await send(uuid.uuid4())
        problem_json(cross, 404, "not_found", must_not_contain=leaks)
        assert (
            cross.status_code,
            cross.headers.get("content-type"),
            cross.content,
        ) == (
            blind.status_code,
            blind.headers.get("content-type"),
            blind.content,
        )

    base = PATHS[res]
    await pair(lambda i: api.get(f"{base}/{i}", headers=h))
    if res in EDITING:
        await pair(lambda i: api.get(f"{base}/{i}", headers=h, params=EDITING[res]))
    await pair(lambda i: api.patch(f"{base}/{i}", headers=h, json=patch_body(res)))
    await pair(lambda i: api.delete(f"{base}/{i}", headers=delete_headers(res, h)))
    # And the foreign row is untouched.
    assert (
        await w["op"].fetchval(
            f"select count(*) from public.{TABLES[res]} where id = $1", foreign
        )
        == 1
    )


# ---------------------------------------------------------------------------
# Lists: {items, next_cursor}, opaque cursor, limit <= 200, newest first
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("res", PAGED)
async def test_list_pages_by_cursor_newest_first(
    api, md_world, problem_json, res
) -> None:
    # http-api.md (nine dimensions): "cursor pagination of spec 001 http-api §1
    # (`limit` <= 200, opaque `cursor`, response `{items, next_cursor}`), ordered
    # newest first by `(created_at, id)`".
    w, h = md_world, md_world["h"]["analyst"]
    made = [(await create(api, w, res))["id"] for _ in range(3)]
    seen, cursor = [], None
    for _ in range(10):
        params = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        r = await api.get(PATHS[res], headers=h, params=params)
        assert r.status_code == 200, r.text
        body = r.json()
        assert set(body) >= {"items", "next_cursor"}
        assert len(body["items"]) <= 2
        seen += [i["id"] for i in body["items"]]
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert len(seen) == len(set(seen)), "a page repeated a row"
    stored = {
        str(x["id"])
        for x in await w["op"].fetch(
            f"select id from public.{TABLES[res]} where tenant_id = $1", w["a"]
        )
    }
    assert set(seen) == stored
    assert [i for i in seen if i in made] == made[::-1], "not newest first"

    for bad in ({"cursor": "not-a-cursor"}, {"limit": 201}, {"limit": 0}):
        problem_json(
            await api.get(PATHS[res], headers=h, params=bad), 422, "validation_failed"
        )


# ---------------------------------------------------------------------------
# T042 filters: declared parameters narrow, undeclared ones are ignored
# ---------------------------------------------------------------------------


async def _alt_parents(w: dict) -> dict[str, Any]:
    """A second company/product/region in tenant A, plus a child region."""
    op, a, tag = w["op"], w["a"], w["tag"]
    company = await op.fetchval(
        "insert into public.companies (tenant_id, kind, name, method)"
        " values ($1, 'competitor', $2, 'manual') returning id",
        a,
        f"alt-{tag}",
    )
    product = await op.fetchval(
        "insert into public.products (tenant_id, company_id, sku, name, method)"
        " values ($1, $2, 'ALT-1', 'alt', 'manual') returning id",
        a,
        company,
    )
    region = await op.fetchval(
        "insert into public.regions (tenant_id, name_en, name_ar, country)"
        " values ($1, $2, $2, 'SA') returning id",
        a,
        f"alt-{tag}",
    )
    child = await op.fetchval(
        "insert into public.regions (tenant_id, name_en, name_ar, country,"
        " parent_region_id) values ($1, $2, $2, 'SA', $3) returning id",
        a,
        f"alt-child-{tag}",
        region,
    )
    return {"company": company, "product": product, "region": region, "child": child}


async def _ids(api, h, res: str, params: dict[str, Any]) -> list[str]:
    r = await api.get(PATHS[res], headers=h, params={"limit": 200, **params})
    assert r.status_code == 200, f"GET {PATHS[res]} {params}: {r.text}"
    return [i["id"] for i in r.json()["items"]]


@pytest.mark.parametrize("res", DIMENSIONS)
async def test_declared_filters_narrow_and_undeclared_are_ignored(
    api, md_world, res
) -> None:
    w, h = md_world, md_world["h"]["analyst"]
    alt = await _alt_parents(w)
    q = EDITING.get(res, {})
    mine_refs = {k: w["refs"][k] for k in ("company", "product", "region")}
    for param, kind in FILTERS[res].items():
        sub = {"subject": kind} if res == "market-share" else {}
        mine_with, other_with = mine_refs, {**mine_refs, kind: alt.get(kind)}
        value: Any = mine_refs.get(kind)
        if kind == "currency":  # fx-rates: "`fx_rates.currency = $1`"
            mine_with = other_with = {}
            sub, value = {"currency": "EUR"}, "EUR"
        elif res == "locations" and kind == "region":
            # "`region_id` **plus its descendants** via `app.region_descendants`"
            mine_with = {**mine_refs, "region": alt["child"]}
            other_with, value = mine_refs, alt["region"]
        elif res == "promotions":
            # What a promotion names belongs to its company, so the other row
            # names nothing, or belongs to the other company.
            only = {"company": mine_refs["company"]}
            mine_with = {**only, kind: w["refs"][kind]}
            other_with = {"company": alt["company"]} if kind == "company" else only
            value = w["refs"][kind]
        elif kind == "company" and res in THROUGH_PRODUCT:
            # "`company_id` through the row's product (`products.company_id`)"
            other_with = {**mine_refs, "product": alt["product"]}
        mine = await _post(api, w, res, mine_with, **sub)
        if kind == "currency":
            sub = {"currency": "GBP"}
        other = await _post(api, w, res, other_with, **sub)
        got = await _ids(api, h, res, {**q, param: str(value)})
        assert mine in got, f"{res}?{param}: the matching row is missing"
        assert other not in got, f"{res}?{param}: a non-matching row survived"

    # "A parameter not in a dimension's row is not declared, and so ignored."
    stray = UNDECLARED[res]
    noise = "2026-12-01" if stray == "period_start" else str(uuid.uuid4())
    assert await _ids(api, h, res, {**q, stray: noise}) == await _ids(api, h, res, q)


async def _post(api, w, res: str, refs: dict[str, Any], **over: Any) -> str:
    r = await api.post(
        PATHS[res], headers=w["h"]["analyst"], json=create_body(res, refs, **over)
    )
    assert r.status_code == 201, f"POST {PATHS[res]}: {r.status_code} {r.text}"
    return r.json()["id"]


async def test_a_date_that_begins_no_period_is_a_422_not_a_500(
    api, md_world, problem_json
) -> None:
    r = await api.get(
        "/prices",
        headers=md_world["h"]["analyst"],
        params={"granularity": "month", "period_start": "2026-12-02"},
    )
    problem_json(r, 422, "analysis_period_invalid")


async def test_prices_period_window_applies_in_editing_mode(api, md_world) -> None:
    # http-api.md: `prices` accepts `period_start`, `granularity` -> effective_from
    # containment; "The period/region predicates ... still apply in editing mode".
    w, h = md_world, md_world["h"]["analyst"]
    pid = (await create(api, w, "prices", effective_from="2026-12-05"))["id"]
    q = {"review_state": "any", "granularity": "month"}
    assert pid in await _ids(api, h, "prices", {**q, "period_start": "2026-12-01"})
    assert pid not in await _ids(api, h, "prices", {**q, "period_start": "2026-11-01"})


# ---------------------------------------------------------------------------
# The size of a body: a text as long as its field allows is not "too large"
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("ascii_only", [False, True], ids=["utf-8", "escaped"])
async def test_the_longest_allowed_text_is_accepted(api, md_world, ascii_only) -> None:
    text = "عطر " * 5_000
    assert len(text) == 20_000
    body = {**create_body("companies", md_world["refs"]), "notes": text}
    r = await api.post(
        PATHS["companies"],
        headers={**md_world["h"]["analyst"], "Content-Type": "application/json"},
        content=json.dumps(body, ensure_ascii=ascii_only).encode(),
    )
    assert r.status_code == 201, r.text
    assert r.json()["notes"] == text


async def test_a_text_over_its_limit_and_a_huge_body_are_refused(
    api, md_world, problem_json
) -> None:
    body = create_body("companies", md_world["refs"])
    h = md_world["h"]["analyst"]
    long = await api.post(
        PATHS["companies"], headers=h, json={**body, "notes": "x" * 20_001}
    )
    assert problem_json(long, 422, "validation_failed")["errors"] == [
        {"field": "notes", "code": "invalid"}
    ]
    huge = await api.post(
        PATHS["companies"], headers=h, json={**body, "notes": "x" * 600_000}
    )
    problem_json(huge, 413, "payload_too_large")
