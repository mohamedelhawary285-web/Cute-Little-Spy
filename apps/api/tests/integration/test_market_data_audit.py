"""Every market-data change is audited exactly once (spec 004 T028; FR-007, SC-007).

tasks.md T028: "pytest `apps/api/tests/test_market_data_audit.py`: create,
edit and delete each produce exactly one `audit_log` row in the same
transaction; no change commits without its row (FR-007; SC-007)."

sql-interface.md §6: "The database trigger on each market-data table is the
**sole audit writer** ... Each create/edit/delete records exactly one audit row
in the same transaction as the change ... Actions are registry members
(`market_data.created|updated|deleted`)." The trigger passes `tg_table_name`
as `entity_type` and the row id as `entity_id`.

"Same transaction" is observed, not inferred: `audit_log.created_at` and the
row's `created_at`/`updated_at` all default to `now()`, which is the
transaction's start time -- equal only when both were written by one
transaction. An API path that ALSO called `audit.write` shows up as a second
row; one that committed the change and the audit separately shows up as
differing timestamps.

Written first, against the contract; paths from `_market_data_fixtures.py`.
"""

from __future__ import annotations

import uuid

import pytest
from _market_data_fixtures import (
    PATHS,
    RESOURCES,
    TABLES,
    client,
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


async def _tenant_audit(w: dict) -> int:
    return await w["op"].fetchval(
        "select count(*) from public.audit_log where tenant_id = $1"
        " and action like 'market_data.%'",
        w["a"],
    )


@pytest.mark.parametrize("res", RESOURCES)
async def test_each_change_writes_exactly_one_audit_row(api, md_world, res) -> None:
    w, h = md_world, md_world["h"]["analyst"]
    analyst = w["users"]["analyst"]
    r = await api.post(PATHS[res], headers=h, json=create_body(res, w["refs"]))
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    url = f"{PATHS[res]}/{rid}"

    async def row_times():
        return await w["op"].fetchrow(
            f"select created_at, updated_at from public.{TABLES[res]} where id = $1",
            uuid.UUID(rid),
        )

    rows = await w["audit_rows"](rid)
    assert [a["action"] for a in rows] == ["market_data.created"]
    created = rows[0]
    assert created["entity_type"] == TABLES[res]
    assert str(created["entity_id"]) == rid
    assert created["actor_id"] == analyst
    assert (
        created["created_at"] == (await row_times())["created_at"]
    ), "the audit row and the insert were not written by one transaction"

    r = await api.patch(url, headers=h, json=patch_body(res))
    assert r.status_code == 200, r.text
    rows = await w["audit_rows"](rid)
    assert [a["action"] for a in rows] == ["market_data.created", "market_data.updated"]
    assert rows[1]["entity_type"] == TABLES[res] and rows[1]["actor_id"] == analyst
    assert rows[1]["created_at"] == (await row_times())["updated_at"]

    r = await api.delete(url, headers=delete_headers(res, h))
    assert r.status_code == 204, r.text
    rows = await w["audit_rows"](rid)
    assert [a["action"] for a in rows] == [
        "market_data.created",
        "market_data.updated",
        "market_data.deleted",
    ]
    assert rows[2]["entity_type"] == TABLES[res] and rows[2]["actor_id"] == analyst


@pytest.mark.parametrize("res", RESOURCES)
async def test_a_refused_write_leaves_no_row_and_no_audit(
    api, md_world, problem_json, res
) -> None:
    w, h = md_world, md_world["h"]["analyst"]
    r = await api.post(PATHS[res], headers=h, json=create_body(res, w["refs"]))
    assert r.status_code == 201, r.text
    existing = r.json()
    url = f"{PATHS[res]}/{existing['id']}"
    rows_before, audit_before = await w["count"](res), await _tenant_audit(w)

    # A 422 from the database guard (P0010), from the review_state rule, and a
    # 403 from the role gate: none may leave a row or an audit entry behind.
    bad = create_body(
        res, w["refs"], method="mapped", source_upload_id=str(uuid.uuid4())
    )
    problem_json(
        await api.post(PATHS[res], headers=h, json=bad),
        422,
        "provenance_method_not_yet_supported",
    )
    problem_json(
        await api.post(
            PATHS[res],
            headers=h,
            json=create_body(res, w["refs"], review_state="draft"),
        ),
        422,
        "review_state_not_writable",
    )
    problem_json(
        await api.patch(url, headers=h, json={**patch_body(res), "method": "mapped"}),
        422,
        "provenance_method_not_yet_supported",
    )
    viewer = w["h"]["viewer"]
    problem_json(
        await api.delete(url, headers=delete_headers(res, viewer)), 403, "forbidden"
    )

    assert await w["count"](res) == rows_before
    assert await _tenant_audit(w) == audit_before, "a refused write was audited"
    row = await w["op"].fetchrow(
        f"select method, updated_at, created_at from public.{TABLES[res]} where id = $1",
        uuid.UUID(existing["id"]),
    )
    assert row["method"] == "manual" and row["updated_at"] == row["created_at"]
