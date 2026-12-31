# ruff: noqa: F811 -- the shared fixtures are imported by name
"""Audit coverage across every spec 001 write path (T076; FR-039, FR-042).

FR-039: every change to a membership, a role, a region, an assignment, a
tenant setting or a tenant's status writes EXACTLY ONE audit row, in the same
transaction as the change. Each test below takes a mark of the tenant's trail
(row count and highest id) through an operator connection, makes one change,
and asserts the trail grew by exactly the rows the change owes -- with the
expected `action`, `entity_type`, `entity_id` and actor -- and that every
action seen is a member of the closed registry (`is_audit_action`).

A refused change writes NOTHING: the request's one transaction rolls the audit
row back together with the change it would have recorded.

Changes with no API route in this wave are driven through the SQL path the
product uses, as the operator; each such test names its path in its docstring.

FR-042: `GET /audit-log?format=csv`, parsed with `csv`, equals the JSON pages
for the same filters, field by field.

The data is committed (the app opens its own `api_user` connections), under a
uuid-suffixed tenant and users. Teardown drains the security-event writer,
deletes the tenants (the audit cascade is the one delete the append-only
trigger admits), and deletes only the users no `security_events` row pins.

Memberships and invitations are in `test_audit_coverage_members.py`.
"""

from __future__ import annotations

import csv
import io
import json
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from py_core.domain.audit_actions import is_audit_action

from _audit_coverage_fixtures import (  # noqa: F401
    COLUMNS,
    _assign,
    _exactly_one,
    _h,
    _mark,
    _nothing,
    api,
    world,
)


# ---------------------------------------------------------------------------
# Tenant settings and tenant status
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["owner", "admin"])
async def test_patch_tenant_writes_one_row(api, world, token_factory, role) -> None:
    person = world["people"][role]
    mark = await _mark(world["op"], world["t"])
    r = await api.patch(
        "/tenant",
        headers=_h(token_factory, person, world["t"]),
        json={"name": f"renamed-{world['tag']}"},
    )
    assert r.status_code == 200, r.text
    row = await _exactly_one(
        world, mark, "tenant.settings_changed", "tenant", world["t"], person["id"]
    )
    assert json.loads(row["metadata"]) == {
        "before": {"name": f"ac-{world['tag']}"},
        "after": {"name": f"renamed-{world['tag']}"},
    }


@pytest.mark.parametrize(
    ("role", "body", "status"),
    [
        ("analyst", {"name": "x"}, 403),
        ("viewer", {"name": "x"}, 403),
        ("field_supervisor", {"name": "x"}, 403),
        ("owner", {"status": "suspended"}, 422),
        ("owner", {"slug": "taken"}, 422),
        ("owner", {"timezone": "Not/AZone"}, 422),
        ("owner", {"name": None}, 422),
    ],
)
async def test_refused_patch_tenant_writes_nothing(
    api, world, token_factory, role, body, status
) -> None:
    mark = await _mark(world["op"], world["t"])
    r = await api.patch(
        "/tenant",
        headers=_h(token_factory, world["people"][role], world["t"]),
        json=body,
    )
    assert r.status_code == status, r.text
    await _nothing(world, mark)


async def test_patch_tenant_that_changes_nothing_writes_nothing(
    api, world, token_factory
) -> None:
    mark = await _mark(world["op"], world["t"])
    r = await api.patch(
        "/tenant",
        headers=_h(token_factory, world["people"]["owner"], world["t"]),
        json={"name": f"ac-{world['tag']}"},
    )
    assert r.status_code == 200, r.text
    await _nothing(world, mark)


async def test_tenant_status_change_writes_one_row(api, world, token_factory) -> None:
    """Operator path (no API route: status is read-only on PATCH /tenant, FR-050,
    and `/platform/*` is not in this wave): in ONE operator transaction,
    `update public.tenants set status = 'suspended'` and
    `audit.write(t, 'tenant.suspended', 'tenant', t, ..., 'system')`. The
    update fires every trigger on `tenants`; none may add a second row.

    Then a suspended tenant refuses PATCH /tenant (423) and writes nothing."""
    op, t = world["op"], world["t"]
    mark = await _mark(op, t)
    async with op.transaction():
        await op.execute(
            "update public.tenants set status = 'suspended' where id = $1", t
        )
        await op.execute(
            "select audit.write($1, 'tenant.suspended', 'tenant', $1, $2::jsonb,"
            " 'system'::app.actor_type, null)",
            t,
            json.dumps({"from": "active", "to": "suspended"}),
        )
    await _exactly_one(world, mark, "tenant.suspended", "tenant", t, None, "system")
    assert await op.fetchval(
        "select status::text from public.tenants where id = $1", t
    ) == ("suspended")

    mark = await _mark(op, t)
    r = await api.patch(
        "/tenant",
        headers=_h(token_factory, world["people"]["owner"], t),
        json={"name": "while-suspended"},
    )
    assert r.status_code == 423, r.text
    await _nothing(world, mark)


# ---------------------------------------------------------------------------
# Regions
# ---------------------------------------------------------------------------


async def test_region_create_update_delete_each_write_one_row(
    api, world, token_factory
) -> None:
    admin = world["people"]["admin"]
    h = _h(token_factory, admin, world["t"])

    mark = await _mark(world["op"], world["t"])
    r = await api.post(
        "/regions",
        headers=h,
        json={
            "name_en": f"new-{world['tag']}",
            "name_ar": "جديد",
            "parent_region_id": str(world["root"]),
            "country": "SA",
        },
    )
    assert r.status_code == 201, r.text
    rid = uuid.UUID(r.json()["id"])
    await _exactly_one(world, mark, "region.created", "region", rid, admin["id"])

    for patch in ({"name_en": f"renamed-{world['tag']}"}, {"parent_region_id": None}):
        mark = await _mark(world["op"], world["t"])
        r = await api.patch(f"/regions/{rid}", headers=h, json=patch)
        assert r.status_code == 200, r.text
        await _exactly_one(world, mark, "region.updated", "region", rid, admin["id"])

    mark = await _mark(world["op"], world["t"])
    r = await api.delete(f"/regions/{rid}", headers=h)
    assert r.status_code == 204, r.text
    await _exactly_one(world, mark, "region.deleted", "region", rid, admin["id"])


async def test_refused_region_change_writes_nothing(api, world, token_factory) -> None:
    owner = _h(token_factory, world["people"]["owner"], world["t"])
    root, child = world["root"], world["child"]
    attempts = [
        (owner, "delete", f"/regions/{root}", None, 409),  # has a child
        (owner, "patch", f"/regions/{root}", {"parent_region_id": str(child)}, 422),
        (
            owner,
            "patch",
            f"/regions/{root}",
            {"parent_region_id": str(uuid.uuid4())},
            422,
        ),
        (owner, "patch", f"/regions/{uuid.uuid4()}", {"name_en": "x"}, 404),
        (owner, "post", "/regions", {"name_en": "only-english", "country": "SA"}, 422),
    ]
    for role in ("analyst", "viewer", "field_supervisor"):
        h = _h(token_factory, world["people"][role], world["t"])
        attempts += [
            (
                h,
                "post",
                "/regions",
                {"name_en": "a", "name_ar": "b", "country": "SA"},
                403,
            ),
            (h, "patch", f"/regions/{child}", {"name_en": "x"}, 403),
            (h, "delete", f"/regions/{child}", None, 403),
        ]
    for h, method, path, body, status in attempts:
        mark = await _mark(world["op"], world["t"])
        kwargs = {"json": body} if body is not None else {}
        r = await api.request(method.upper(), path, headers=h, **kwargs)
        assert r.status_code == status, (method, path, r.text)
        await _nothing(world, mark)


# ---------------------------------------------------------------------------
# Assignments
# ---------------------------------------------------------------------------


async def test_assignment_grant_and_revoke_each_write_one_row(
    api, world, token_factory
) -> None:
    owner = world["people"]["owner"]
    h = _h(token_factory, owner, world["t"])
    mark = await _mark(world["op"], world["t"])
    r = await api.post(
        "/assignments",
        headers=h,
        json={
            "user_id": str(world["people"]["field_supervisor"]["id"]),
            "scope_type": "region",
            "region_id": str(world["child"]),
        },
    )
    assert r.status_code == 201, r.text
    aid = uuid.UUID(r.json()["id"])
    await _exactly_one(
        world, mark, "assignment.granted", "user_assignment", aid, owner["id"]
    )

    mark = await _mark(world["op"], world["t"])
    assert (await api.delete(f"/assignments/{aid}", headers=h)).status_code == 204
    await _exactly_one(
        world, mark, "assignment.revoked", "user_assignment", aid, owner["id"]
    )

    # Revoking again changes nothing, so it writes nothing.
    mark = await _mark(world["op"], world["t"])
    assert (await api.delete(f"/assignments/{aid}", headers=h)).status_code == 204
    await _nothing(world, mark)


async def test_refused_assignment_change_writes_nothing(
    api, world, token_factory
) -> None:
    owner = _h(token_factory, world["people"]["owner"], world["t"])
    supervisor = str(world["people"]["field_supervisor"]["id"])
    live = await _assign(world, world["root"])
    attempts = [
        (
            owner,
            "post",
            {
                "user_id": supervisor,
                "scope_type": "location",
                "location_id": str(uuid.uuid4()),
            },
            422,
        ),
        (
            owner,
            "post",
            {
                "user_id": str(world["people"]["viewer"]["id"]),
                "scope_type": "region",
                "region_id": str(world["root"]),
            },
            422,
        ),
        (owner, "delete", uuid.uuid4(), 404),
    ]
    for role in ("analyst", "viewer", "field_supervisor"):
        h = _h(token_factory, world["people"][role], world["t"])
        attempts += [
            (
                h,
                "post",
                {
                    "user_id": supervisor,
                    "scope_type": "region",
                    "region_id": str(world["root"]),
                },
                403,
            ),
            (h, "delete", live, 403),
        ]
    for h, method, arg, status in attempts:
        mark = await _mark(world["op"], world["t"])
        if method == "post":
            r = await api.post("/assignments", headers=h, json=arg)
        else:
            r = await api.delete(f"/assignments/{arg}", headers=h)
        assert r.status_code == status, (method, arg, r.text)
        await _nothing(world, mark)


# ---------------------------------------------------------------------------
# CSV export round trip (FR-042)
# ---------------------------------------------------------------------------


async def _json_pages(api, headers, filters: dict[str, str]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    cursor: str | None = None
    while True:
        params: dict[str, Any] = {**filters, "limit": 2}
        if cursor:
            params["cursor"] = cursor
        r = await api.get("/audit-log", headers=headers, params=params)
        assert r.status_code == 200, r.text
        page = r.json()
        items += page["items"]
        cursor = page["next_cursor"]
        if cursor is None:
            return items


def _expected_cell(column: str, value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if column == "metadata":
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    else:
        text = str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


async def test_csv_export_round_trips_to_the_json_pages(
    api, world, token_factory
) -> None:
    """Real API-driven rows, including three written in one transaction (same
    `created_at`), so the JSON keyset pages must break ties by id."""
    owner = _h(token_factory, world["people"]["owner"], world["t"])
    await _assign(world, world["root"])
    await _assign(world, world["child"])
    changes = [
        api.patch(
            "/tenant", headers=owner, json={"name": f"csv, \"q\"-{world['tag']}"}
        ),
        api.patch(
            f"/members/{world['people']['field_supervisor']['id']}",
            headers=owner,
            json={"role": "viewer"},
        ),
        api.post(
            "/regions",
            headers=owner,
            json={"name_en": "=SUM(A1)", "name_ar": "شمال\nجنوب", "country": "SA"},
        ),
        api.delete(f"/members/{world['people']['analyst']['id']}", headers=owner),
    ]
    for change in changes:
        r = await change
        assert r.status_code < 300, r.text

    start = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    assert (await _mark(world["op"], world["t"]))[0] >= 6
    for filters in (
        {},
        {"action": "assignment.revoked"},
        {"entity_type": "membership"},
        {"entity_id": str(world["t"])},
        {"from": start},
    ):
        # Counted each time: every download adds an entry of its own.
        total = (await _mark(world["op"], world["t"]))[0]
        items = await _json_pages(api, owner, filters)
        r = await api.get(
            "/audit-log", headers=owner, params={**filters, "format": "csv"}
        )
        assert r.status_code == 200, r.text
        raw = r.content
        assert raw.startswith(b"\xef\xbb\xbf")
        rows = list(csv.reader(io.StringIO(raw[3:].decode("utf-8"), newline="")))
        assert rows[0] == COLUMNS
        assert len(rows) - 1 == len(items), filters
        if not filters or "from" in filters:
            assert len(items) == total
        assert items, filters
        for item, row in zip(items, rows[1:], strict=True):
            assert is_audit_action(item["action"])
            for column, cell in zip(COLUMNS, row, strict=True):
                assert cell == _expected_cell(column, item[column]), (column, cell)
            assert json.loads(row[COLUMNS.index("metadata")]) == item["metadata"]
