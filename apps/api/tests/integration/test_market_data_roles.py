"""Market-data write access by role (spec 004 T027; FR-008, SC-008).

tasks.md T027: "pytest `apps/api/tests/test_market_data_roles.py`: Viewer and
Field Supervisor are refused create/edit/delete on every dimension;
Owner/Admin/Analyst succeed within the tenant (FR-008; SC-008)."

Amended by ADR 0020: the Field Supervisor here holds no region, so they are
still refused everything and read no record that has a place. What a region
gives them is `test_supervisor_scope.py`'s.

http-api.md:8: "**Minimum role** uses the FR-008 set: **write =
Owner/Admin/Analyst**, **read = any member** (Viewer and Field Supervisor
included)." The refusal is `require_role`'s: `problem(request, "forbidden")`
(apps/api/src/api/deps/require_role.py), 403.

Written first, against the contract; paths from `_market_data_fixtures.py`.
"""

from __future__ import annotations

import uuid

import pytest
from _market_data_fixtures import (
    ANALYSIS_ONLY,
    PATHS,
    PLACED,
    READ_ONLY,
    RESOURCES,
    ROLES,
    TABLES,
    WRITERS,
    client,
    create,
    create_body,
    delete_headers,
    patch_body,
    world,
)


@pytest.fixture
async def api(jwks):
    async with client(jwks) as ac:
        yield ac


@pytest.fixture
async def md_world(token_factory):
    async with world(token_factory) as w:
        yield w


async def _approve(w: dict, res: str, row_id: str) -> None:
    """Move a row to `approved` as the table owner (the transition path's
    context), so every role -- a Viewer reads approved rows only (0032) -- and
    the approved-view reads of prices/locations can see it."""
    await w["op"].execute(
        f"update public.{TABLES[res]} set review_state = 'approved' where id = $1",
        uuid.UUID(row_id),
    )


@pytest.mark.parametrize("role", READ_ONLY)
@pytest.mark.parametrize("res", RESOURCES)
async def test_read_only_roles_are_refused_every_write(
    api, md_world, problem_json, res, role
) -> None:
    w, h = md_world, md_world["h"][role]
    existing = await create(api, w, res)
    url = f"{PATHS[res]}/{existing['id']}"
    before = await w["count"](res)

    r = await api.post(PATHS[res], headers=h, json=create_body(res, w["refs"]))
    placed = role == "field_supervisor" and res in PLACED
    problem_json(r, 403, "out_of_scope" if placed else "forbidden")
    # An editor's draft is not theirs to see, so it is not there to change.
    problem_json(
        await api.patch(url, headers=h, json=patch_body(res)),
        *((404, "not_found") if placed else (403, "forbidden")),
    )
    problem_json(
        await api.delete(url, headers=delete_headers(res, h)), 403, "forbidden"
    )

    assert await w["count"](res) == before, "a refused create stored a row"
    actions = [a["action"] for a in await w["audit_rows"](existing["id"])]
    assert actions == ["market_data.created"], f"a refused write was audited: {actions}"
    row = await w["op"].fetchrow(
        f"select * from public.{TABLES[res]} where id = $1", uuid.UUID(existing["id"])
    )
    assert row is not None and row["updated_at"] == row["created_at"], "row was edited"


@pytest.mark.parametrize("role", WRITERS)
@pytest.mark.parametrize("res", RESOURCES)
async def test_writer_roles_create_edit_and_delete(api, md_world, res, role) -> None:
    w, h = md_world, md_world["h"][role]
    r = await api.post(PATHS[res], headers=h, json=create_body(res, w["refs"]))
    assert r.status_code == 201, f"{role} POST {PATHS[res]}: {r.text}"
    url = f"{PATHS[res]}/{r.json()['id']}"
    r = await api.patch(url, headers=h, json=patch_body(res))
    assert r.status_code == 200, f"{role} PATCH {url}: {r.text}"
    r = await api.delete(url, headers=delete_headers(res, h))
    assert r.status_code == 204, f"{role} DELETE {url}: {r.text}"


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("res", RESOURCES)
async def test_every_role_may_read(api, md_world, problem_json, res, role) -> None:
    w, h = md_world, md_world["h"][role]
    row = await create(api, w, res)
    if res in ANALYSIS_ONLY and role == "field_supervisor":  # D66, D78
        for url in (PATHS[res], f"{PATHS[res]}/{row['id']}"):
            problem_json(await api.get(url, headers=h), 403, "role_not_permitted")
        return
    if res != "fx-rates":  # data-model.md §2: fx_rates is exempt from the review
        await _approve(w, res, row["id"])  # gate and keeps P0009 (draft only)
    # The picture here is of a product, which is catalogue; the others have a
    # region or a subject the supervisor does not hold.
    if role == "field_supervisor" and res in PLACED and res != "store-images":
        r = await api.get(PATHS[res], headers=h)
        assert (r.status_code, r.json()["items"]) == (200, []), r.text
        problem_json(
            await api.get(f"{PATHS[res]}/{row['id']}", headers=h), 404, "not_found"
        )
        return

    r = await api.get(PATHS[res], headers=h, params={"limit": 200})
    assert r.status_code == 200, f"{role} GET {PATHS[res]}: {r.text}"
    assert row["id"] in {i["id"] for i in r.json()["items"]}
    r = await api.get(f"{PATHS[res]}/{row['id']}", headers=h)
    assert r.status_code == 200, f"{role} GET {PATHS[res]}/{{id}}: {r.text}"
    assert r.json()["id"] == row["id"]
