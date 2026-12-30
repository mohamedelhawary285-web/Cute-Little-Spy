"""`GET /audit-log` end to end (spec 001 T075, and T076's CSV round trip).

Role gating runs against the committed seed (`acme`, one person per role).
Everything that needs KNOWN audit rows builds its own world: two fresh
tenants with an Owner and an Admin each, and rows written through
`audit.write` by the postgres operator, one statement per row so each row
gets its own `created_at`. The data is committed -- the app opens its own
`api_user` connection and cannot see a rolled-back test transaction -- and
removed afterwards by deleting the tenants (the audit cascade is the one
delete the append-only trigger admits). The world's users are never refused
by these tests, so no `security_events` row pins them and they are deleted
too.

The expected rows are always read back from the database with an operator
connection and the same predicate, rather than hard-coded: creating a
membership may audit itself, and the tests must not depend on whether it does.
"""

from __future__ import annotations

import csv
import io
import json
import os
import uuid
from datetime import timedelta
from typing import Any

import asyncpg
import pytest

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)

COLUMNS = [
    "id",
    "created_at",
    "actor_id",
    "actor_type",
    "action",
    "entity_type",
    "entity_id",
    "metadata",
    # Spec 002 FR-044: at the end, so no older reader of the file is shifted.
    "actor_name",
    "actor_erased",
]


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
async def api(jwks):
    from httpx import ASGITransport, AsyncClient

    from api.deps.current_user import set_jwks
    from api.main import create_app

    set_jwks(jwks)
    async with AsyncClient(
        transport=ASGITransport(app=create_app()), base_url="http://testserver"
    ) as ac:
        yield ac


@pytest.fixture
async def seeded() -> dict[str, Any]:
    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        tenants = {
            r["slug"]: r["id"]
            for r in await conn.fetch("select id, slug from public.tenants")
        }
        users = {
            r["email"]: r["id"]
            for r in await conn.fetch("select id, email from auth.users")
        }
        return {"tenants": tenants, "users": users}
    finally:
        await conn.close()


async def _create_user(op: asyncpg.Connection, email: str) -> uuid.UUID:
    uid = uuid.uuid4()
    await op.execute(
        """
        insert into auth.users (id, instance_id, aud, role, email, encrypted_password,
                                email_confirmed_at, created_at, updated_at,
                                raw_app_meta_data, raw_user_meta_data)
        values ($1, '00000000-0000-0000-0000-000000000000', 'authenticated',
                'authenticated', $2,
                '$2a$10$0000000000000000000000000000000000000000000000000000',
                now(), now(), now(), '{}', '{}')
        """,
        uid,
        email,
    )
    return uid


async def _write(
    op: asyncpg.Connection,
    tenant: uuid.UUID,
    action: str,
    entity_type: str,
    entity_id: uuid.UUID | None,
    metadata: dict[str, Any],
    *,
    actor: uuid.UUID | None,
    actor_type: str = "user",
) -> int:
    return await op.fetchval(
        "select audit.write($1, $2, $3, $4, $5::jsonb, $6::app.actor_type, $7)",
        tenant,
        action,
        entity_type,
        entity_id,
        json.dumps(metadata),
        actor_type,
        actor,
    )


@pytest.fixture
async def world():
    """Two tenants, an Owner and an Admin in A, an Owner in B, and known rows."""
    tag = uuid.uuid4().hex[:12]
    op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    users: list[uuid.UUID] = []
    tenants: list[uuid.UUID] = []

    async def tenant(prefix: str) -> uuid.UUID:
        tid = await op.fetchval(
            """
            insert into public.tenants (name, slug, country, base_currency,
                                        default_locale, status)
            values ($1, $1, 'SA', 'SAR', 'en', 'active') returning id
            """,
            f"{prefix}-{tag}",
        )
        tenants.append(tid)
        return tid

    async def member(tid: uuid.UUID, prefix: str, role: str) -> tuple[uuid.UUID, str]:
        email = f"{prefix}-{tag}@audit-log.example"
        uid = await _create_user(op, email)
        users.append(uid)
        await op.execute(
            "insert into public.memberships (tenant_id, user_id, role, created_by)"
            " values ($1, $2, $3::app.member_role, $2)",
            tid,
            uid,
            role,
        )
        return uid, email

    try:
        a = await tenant("al-a")
        b = await tenant("al-b")
        owner_a, owner_a_email = await member(a, "owner-a", "owner")
        admin_a, admin_a_email = await member(a, "admin-a", "admin")
        owner_b, owner_b_email = await member(b, "owner-b", "owner")

        region_1, region_2, member_1 = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        b_entity = uuid.uuid4()
        # One statement each, so each row carries its own created_at.
        await _write(
            op,
            a,
            "region.created",
            "region",
            region_1,
            {"name": "North"},
            actor=owner_a,
        )
        await _write(
            op,
            a,
            "region.updated",
            "region",
            region_1,
            {"name": 'North, "Upper"\nline 2'},
            actor=admin_a,
        )
        await _write(
            op, a, "region.created", "region", region_2, {"name": "جنوب"}, actor=owner_a
        )
        await _write(
            op,
            a,
            "membership.role_changed",
            "membership",
            member_1,
            {"from": "viewer", "to": "analyst"},
            actor=owner_a,
        )
        await _write(
            op,
            a,
            "tenant.settings_changed",
            '=HYPERLINK("http://x")',
            None,
            {},
            actor=None,
            actor_type="system",
        )
        await _write(
            op, a, "tenant.settings_changed", "+cmd", None, {"k": "-1"}, actor=admin_a
        )
        await _write(op, a, "tenant.settings_changed", "-2+3", None, {}, actor=admin_a)
        await _write(
            op, a, "tenant.settings_changed", "@SUM(A1)", None, {}, actor=admin_a
        )
        # Tenant B: a row whose entity id a tenant-A caller will name.
        await _write(
            op,
            b,
            "region.created",
            "region",
            b_entity,
            {"secret": "globex-only"},
            actor=owner_b,
        )

        yield {
            "op": op,
            "a": a,
            "b": b,
            "owner_a": (owner_a, owner_a_email),
            "admin_a": (admin_a, admin_a_email),
            "owner_b": (owner_b, owner_b_email),
            "region_1": region_1,
            "region_2": region_2,
            "member_1": member_1,
            "b_entity": b_entity,
            # Accounts a test adds here are removed after the log that names them.
            "users": users,
        }
    finally:
        for tid in tenants:
            await op.execute("delete from public.tenants where id = $1", tid)
        await op.execute("delete from auth.users where id = any($1::uuid[])", users)
        await op.close()


def _auth(token: str, tenant_id: Any) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant_id)}


def _as(
    world, token_factory, who: str = "owner_a", tenant: str = "a"
) -> dict[str, str]:
    uid, email = world[who]
    return _auth(token_factory(user_id=uid, email=email), world[tenant])


async def _truth(
    op: asyncpg.Connection, tenant: uuid.UUID, where: str = "true", *args
) -> list[int]:
    """Ids of the tenant's rows matching `where`, newest first, as the operator sees them."""
    rows = await op.fetch(
        f"""
        select id from public.audit_log
         where tenant_id = $1 and ({where})
         order by created_at desc, id desc
        """,
        tenant,
        *args,
    )
    return [r["id"] for r in rows]


async def _get_all(api, headers, **params) -> dict[str, Any]:
    r = await api.get("/audit-log", headers=headers, params={"limit": 200, **params})
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------------------
# Role gating (contract §3: Audit log -- Owner R, Admin R, nobody else)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("email", ["owner@acme.example", "admin@acme.example"])
async def test_owner_and_admin_read_the_audit_log(
    api, seeded, token_factory, email
) -> None:
    uid = seeded["users"][email]
    r = await api.get(
        "/audit-log",
        headers=_auth(
            token_factory(user_id=uid, email=email), seeded["tenants"]["acme"]
        ),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {"items", "next_cursor"}


@pytest.mark.parametrize(
    "email",
    ["analyst@acme.example", "viewer@acme.example", "supervisor@acme.example"],
)
async def test_analyst_viewer_and_field_supervisor_are_forbidden(
    api, seeded, token_factory, problem_json, email
) -> None:
    uid = seeded["users"][email]
    headers = _auth(token_factory(user_id=uid, email=email), seeded["tenants"]["acme"])
    problem_json(await api.get("/audit-log", headers=headers), 403, "forbidden")
    # The CSV export is the same operation and the same gate.
    problem_json(
        await api.get("/audit-log", headers=headers, params={"format": "csv"}),
        403,
        "forbidden",
    )


async def test_no_token_is_unauthenticated(api, seeded, problem_json) -> None:
    r = await api.get(
        "/audit-log", headers={"X-Tenant-Id": str(seeded["tenants"]["acme"])}
    )
    problem_json(r, 401, "unauthenticated")


async def test_another_tenants_log_is_not_reachable_by_header(
    api, seeded, token_factory, problem_json
) -> None:
    uid = seeded["users"]["owner@acme.example"]
    globex = seeded["tenants"]["globex"]
    r = await api.get(
        "/audit-log",
        headers=_auth(token_factory(user_id=uid, email="owner@acme.example"), globex),
    )
    problem_json(r, 403, "tenant_not_member", must_not_contain=[str(globex), "Globex"])


# ---------------------------------------------------------------------------
# Own tenant only, and the shape of an item
# ---------------------------------------------------------------------------


async def test_only_the_acting_tenants_rows_and_newest_first(
    api, world, token_factory
) -> None:
    body = await _get_all(api, _as(world, token_factory))
    ids = [item["id"] for item in body["items"]]
    assert ids == await _truth(world["op"], world["a"])
    assert body["next_cursor"] is None
    b_ids = set(await _truth(world["op"], world["b"]))
    assert not b_ids & set(ids)
    assert "globex-only" not in json.dumps(body)


async def test_a_filter_naming_another_tenants_entity_finds_nothing(
    api, world, token_factory
) -> None:
    for who in ("owner_a", "admin_a"):
        body = await _get_all(
            api, _as(world, token_factory, who), entity_id=str(world["b_entity"])
        )
        assert body["items"] == []


async def test_item_shape(api, world, token_factory) -> None:
    body = await _get_all(
        api, _as(world, token_factory), entity_id=str(world["member_1"])
    )
    (item,) = body["items"]
    assert list(item) == COLUMNS
    assert item["action"] == "membership.role_changed"
    assert item["entity_type"] == "membership"
    assert item["entity_id"] == str(world["member_1"])
    assert item["actor_id"] == str(world["owner_a"][0])
    assert item["actor_type"] == "user"
    assert item["metadata"] == {"from": "viewer", "to": "analyst"}
    assert item["created_at"].endswith("Z")
    assert item["actor_name"] == world["owner_a"][1].split("@")[0]
    assert item["actor_erased"] is False


# ---------------------------------------------------------------------------
# Filters
# ---------------------------------------------------------------------------


async def test_filter_by_action(api, world, token_factory) -> None:
    body = await _get_all(api, _as(world, token_factory), action="region.created")
    assert [i["id"] for i in body["items"]] == await _truth(
        world["op"], world["a"], "action = $2", "region.created"
    )
    assert len(body["items"]) == 2


async def test_filter_by_entity_type(api, world, token_factory) -> None:
    body = await _get_all(api, _as(world, token_factory), entity_type="region")
    assert [i["id"] for i in body["items"]] == await _truth(
        world["op"], world["a"], "entity_type = $2", "region"
    )
    assert len(body["items"]) == 3


async def test_filter_by_entity_id(api, world, token_factory) -> None:
    body = await _get_all(
        api, _as(world, token_factory), entity_id=str(world["region_1"])
    )
    assert [i["action"] for i in body["items"]] == ["region.updated", "region.created"]


async def test_filters_combine(api, world, token_factory) -> None:
    body = await _get_all(
        api,
        _as(world, token_factory),
        action="region.created",
        entity_type="region",
        entity_id=str(world["region_2"]),
    )
    assert len(body["items"]) == 1
    assert body["items"][0]["metadata"] == {"name": "جنوب"}


async def test_filter_by_time_window(api, world, token_factory) -> None:
    op, a = world["op"], world["a"]
    stamps = [
        r["created_at"]
        for r in await op.fetch(
            "select created_at from public.audit_log where tenant_id = $1"
            " order by created_at, id",
            a,
        )
    ]
    start, end = stamps[2], stamps[-2]
    assert start < end, "rows written in separate statements must differ in time"
    body = await _get_all(
        api,
        _as(world, token_factory),
        **{"from": start.isoformat(), "to": end.isoformat()},
    )
    expected = await _truth(op, a, "created_at >= $2 and created_at < $3", start, end)
    assert [i["id"] for i in body["items"]] == expected
    assert expected  # the window is not empty

    # `from` alone and `to` alone.
    only_from = await _get_all(
        api, _as(world, token_factory), **{"from": end.isoformat()}
    )
    assert [i["id"] for i in only_from["items"]] == await _truth(
        op, a, "created_at >= $2", end
    )
    only_to = await _get_all(api, _as(world, token_factory), to=start.isoformat())
    assert [i["id"] for i in only_to["items"]] == await _truth(
        op, a, "created_at < $2", start
    )

    # A `Z` suffix is accepted, and a window in the future is simply empty.
    future = (stamps[-1] + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert (await _get_all(api, _as(world, token_factory), **{"from": future}))[
        "items"
    ] == []


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"action": "Region.Created"}, "action"),
        ({"action": "region"}, "action"),
        ({"action": "region.created;drop"}, "action"),
        ({"entity_id": "not-a-uuid"}, "entity_id"),
        ({"from": "yesterday"}, "from"),
        ({"from": "2026-12-01T00:00:00"}, "from"),  # naive: no offset
        ({"to": "2026-13-01T00:00:00Z"}, "to"),
        ({"from": "2026-12-02T00:00:00Z", "to": "2026-12-01T00:00:00Z"}, "from"),
        ({"limit": "0"}, "limit"),
        ({"limit": "201"}, "limit"),
        ({"limit": "ten"}, "limit"),
        ({"cursor": "not-a-cursor"}, "cursor"),
        ({"format": "xml"}, "format"),
    ],
)
async def test_bad_query_is_validation_failed(
    api, world, token_factory, problem_json, params, field
) -> None:
    r = await api.get("/audit-log", headers=_as(world, token_factory), params=params)
    body = problem_json(r, 422, "validation_failed")
    assert field in {e["field"] for e in body["errors"]}


# ---------------------------------------------------------------------------
# Pagination
# ---------------------------------------------------------------------------


async def test_pagination_walks_every_row_once(api, world, token_factory) -> None:
    truth = await _truth(world["op"], world["a"])
    assert len(truth) >= 8
    seen: list[int] = []
    cursor: str | None = ""
    while cursor is not None:
        params: dict[str, Any] = {"limit": 3}
        if cursor:
            params["cursor"] = cursor
        r = await api.get(
            "/audit-log", headers=_as(world, token_factory), params=params
        )
        assert r.status_code == 200, r.text
        page = r.json()
        assert len(page["items"]) <= 3
        seen += [i["id"] for i in page["items"]]
        cursor = page["next_cursor"]
    assert seen == truth


async def test_a_cursor_past_the_last_row_is_an_empty_last_page(
    api, world, token_factory
) -> None:
    from api.pagination import encode_cursor

    past = encode_cursor("2000-01-01T00:00:00+00:00", 0)
    r = await api.get(
        "/audit-log", headers=_as(world, token_factory), params={"cursor": past}
    )
    assert r.status_code == 200
    assert r.json() == {"items": [], "next_cursor": None}


# ---------------------------------------------------------------------------
# CSV export
# ---------------------------------------------------------------------------


async def _csv(api, headers, **params):
    r = await api.get("/audit-log", headers=headers, params={"format": "csv", **params})
    assert r.status_code == 200, r.text
    return r


async def test_csv_headers_bom_and_header_row(api, world, token_factory) -> None:
    r = await _csv(api, _as(world, token_factory))
    assert r.headers["content-type"] == "text/csv; charset=utf-8"
    disposition = r.headers["content-disposition"]
    assert disposition.startswith("attachment;") and ".csv" in disposition
    raw = r.content
    assert raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert text[1:].split("\r\n", 1)[0] == ",".join(COLUMNS)
    assert text.endswith("\r\n")


async def test_csv_quotes_per_rfc_4180(api, world, token_factory) -> None:
    r = await _csv(api, _as(world, token_factory), action="region.updated")
    text = r.content.decode("utf-8-sig")
    # The metadata cell holds a comma, a double quote and a newline, so it is
    # quoted and its quotes doubled.
    assert '"{""name"":""North, \\""Upper\\""\\nline 2""}"' in text
    rows = list(csv.reader(io.StringIO(text, newline="")))
    assert len(rows) == 2
    assert json.loads(rows[1][7]) == {"name": 'North, "Upper"\nline 2'}


@pytest.mark.parametrize("cell", ['=HYPERLINK("http://x")', "+cmd", "-2+3", "@SUM(A1)"])
async def test_csv_neutralises_formula_cells(api, world, token_factory, cell) -> None:
    r = await _csv(api, _as(world, token_factory), entity_type=cell)
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"), newline="")))
    assert len(rows) == 2
    assert rows[1][COLUMNS.index("entity_type")] == "'" + cell
    # And the JSON representation is untouched: neutralisation is a CSV concern.
    body = await _get_all(api, _as(world, token_factory), entity_type=cell)
    assert body["items"][0]["entity_type"] == cell


async def test_csv_ignores_paging_and_honours_filters(
    api, world, token_factory
) -> None:
    r = await _csv(api, _as(world, token_factory), limit=1, entity_type="region")
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"), newline="")))
    assert len(rows) == 1 + 3


async def test_csv_round_trips_to_the_json_rows(api, world, token_factory) -> None:
    """T076 / FR-042: parsing the export back yields exactly the JSON rows."""
    headers = _as(world, token_factory, "admin_a")
    items = (await _get_all(api, headers))["items"]
    r = await _csv(api, headers)
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"), newline="")))
    assert rows[0] == COLUMNS
    assert len(rows) - 1 == len(items)

    for item, row in zip(items, rows[1:], strict=True):
        record = dict(zip(COLUMNS, row, strict=True))
        for column in COLUMNS:
            value, cell = item[column], record[column]
            if column == "metadata":
                assert json.loads(cell) == value
            elif value is None:
                assert cell == ""
            elif isinstance(value, bool):
                assert cell == str(value).lower()
            else:
                text = str(value)
                if text.startswith(("=", "+", "-", "@", "\t", "\r")):
                    text = "'" + text
                assert cell == text, (column, value, cell)
    # The B row never travels in A's export.
    assert "globex-only" not in r.content.decode("utf-8-sig")


async def test_a_download_is_recorded_and_reading_is_not(
    api, world, token_factory
) -> None:
    """Every export is in the log (constitution VI): who, how much, which filter."""
    headers = _as(world, token_factory, "admin_a")
    before = (await _get_all(api, headers))["items"]
    region = next(i for i in before if i["action"] == "region.updated")["entity_id"]
    r = await _csv(
        api,
        headers,
        action="region.updated",
        entity_type="region",
        entity_id=region,
        to="2100-01-01T00:00:00Z",
    )
    file = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"), newline="")))

    entry, *rest = (await _get_all(api, headers))["items"]
    assert rest == before, "one entry more, and only by the download"
    assert entry["action"] == "audit_log.exported"
    assert entry["entity_type"] == "audit_log" and entry["entity_id"] is None
    assert entry["actor_id"] == str(world["admin_a"][0])
    assert entry["metadata"] == {
        "rows": len(file) - 1,
        "action": "region.updated",
        "entity_type": "region",
        "entity_id": region,
        "to": "2100-01-01T00:00:00Z",
    }
