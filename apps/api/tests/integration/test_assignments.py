"""Assignments over HTTP (spec 001 contract §2.6, T070; FR-033, FR-035, FR-036,
FR-038, FR-039; region names: spec 002 T017, R15).

Role gating for all five roles -- including the Analyst's read of every row
(contract §3: Analyst `R`) and the Field Supervisor's read of their own rows
only -- the store-level target refused before the database with the phase
named, a non-supervisor refused, revocation as a column write rather than a
delete, a cross-tenant id answered exactly as an unknown one, and exactly one
audit row per grant and per revocation.

Data is committed (the app opens its own connection), built under unique names
and removed afterwards; a person a refusal was recorded against is kept.
"""

from __future__ import annotations

import base64
import json
import os
import uuid
from typing import Any

import asyncpg
import pytest

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)
ROLES = ("owner", "admin", "analyst", "viewer", "field_supervisor")
EXTRA = ("supervisor_2", "owner_b", "supervisor_b")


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


async def _new_tenant(op: asyncpg.Connection, name: str) -> uuid.UUID:
    return await op.fetchval(
        """
        insert into public.tenants (name, slug, country, base_currency, default_locale, status)
        values ($1, $1, 'SA', 'SAR', 'en', 'active') returning id
        """,
        name,
    )


@pytest.fixture
async def world(token_factory):
    """Tenant A with one person per role plus a second supervisor; tenant B with
    an owner and a supervisor of its own."""
    tag = uuid.uuid4().hex[:12]
    op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    tenant_a = await _new_tenant(op, f"as-a-{tag}")
    tenant_b = await _new_tenant(op, f"as-b-{tag}")
    users: dict[str, uuid.UUID] = {}
    headers: dict[str, dict[str, str]] = {}
    for role in (*ROLES, *EXTRA):
        email = f"{role.replace('_', '-')}-{tag}@assignments.example"
        uid = await _create_user(op, email)
        users[role] = uid
        tenant = tenant_b if role.endswith("_b") else tenant_a
        await op.execute(
            "insert into public.memberships (tenant_id, user_id, role, created_by)"
            " values ($1, $2, $3::app.member_role, $2)",
            tenant,
            uid,
            {
                "owner_b": "owner",
                "supervisor_2": "field_supervisor",
                "supervisor_b": "field_supervisor",
            }.get(role, role),
        )
        token = token_factory(user_id=uid, email=email)
        headers[role] = {"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant)}

    async def region(tenant: uuid.UUID, name: str, parent: uuid.UUID | None = None):
        return await op.fetchval(
            "insert into public.regions (tenant_id, name_en, name_ar, parent_region_id, country)"
            " values ($1, $2, $3, $4, 'SA') returning id",
            tenant,
            name,
            f"ar-{name}",
            parent,
        )

    async def audit_count(action: str, entity_id: Any = None) -> int:
        return await op.fetchval(
            "select count(*) from public.audit_log where tenant_id = $1 and action = $2"
            " and ($3::uuid is null or entity_id = $3)",
            tenant_a,
            action,
            entity_id,
        )

    try:
        yield {
            "op": op,
            "a": tenant_a,
            "b": tenant_b,
            "users": users,
            "h": headers,
            "region": region,
            "audit_count": audit_count,
            "tag": tag,
        }
    finally:
        from api.security import security_events

        await security_events.drain()
        for tenant in (tenant_a, tenant_b):
            await op.execute("delete from public.tenants where id = $1", tenant)
        for uid in users.values():
            pinned = await op.fetchval(
                "select exists (select 1 from public.security_events where actor_id = $1)",
                uid,
            )
            if not pinned:
                await op.execute("delete from auth.users where id = $1", uid)
        await op.close()


async def _grant(
    world, user: str, region: uuid.UUID, revoked: bool = False
) -> uuid.UUID:
    return await world["op"].fetchval(
        "insert into public.user_assignments (tenant_id, user_id, scope_type, region_id, revoked_at)"
        " values ($1, $2, 'region', $3, case when $4 then now() end) returning id",
        world["a"],
        world["users"][user],
        region,
        revoked,
    )


def _ids(response) -> set[str]:
    assert response.status_code == 200, response.text
    return {i["id"] for i in response.json()["items"]}


# ---------------------------------------------------------------------------
# Read: Owner/Admin/Analyst every row; a Field Supervisor their own; Viewer none
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ROLES)
async def test_read_follows_the_matrix(api, world, problem_json, role) -> None:
    region = await world["region"](world["a"], f"r-{world['tag']}")
    mine = await _grant(world, "field_supervisor", region)
    theirs = await _grant(world, "supervisor_2", region)
    r = await api.get("/assignments", headers=world["h"][role])
    if role in ("owner", "admin", "analyst"):
        assert _ids(r) == {str(mine), str(theirs)}
    elif role == "field_supervisor":
        assert _ids(r) == {str(mine)}
        # Naming another supervisor narrows nothing open: an empty page.
        other = await api.get(
            "/assignments",
            headers=world["h"][role],
            params={"user_id": str(world["users"]["supervisor_2"])},
        )
        assert _ids(other) == set()
    else:
        problem_json(r, 403, "forbidden")


def _names(response) -> list[tuple[str, str, str]]:
    assert response.status_code == 200, response.text
    return sorted(
        (i["id"], i["region_name_en"], i["region_name_ar"])
        for i in response.json()["items"]
    )


@pytest.mark.parametrize("role", ROLES)
async def test_region_names_follow_the_rows_a_role_may_read(
    api, world, problem_json, role
) -> None:
    """Spec 002 R15: "My area" shows names, and `GET /regions` stays closed to
    a Field Supervisor, so the names must come with their own rows and no others."""
    tag = world["tag"]
    own = await world["region"](world["a"], f"mine-{tag}")
    other = await world["region"](world["a"], f"theirs-{tag}")
    foreign = await world["region"](world["b"], f"foreign-{tag}")
    mine = await _grant(world, "field_supervisor", own)
    theirs = await _grant(world, "supervisor_2", other)
    await world["op"].execute(
        "insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)"
        " values ($1, $2, 'region', $3)",
        world["b"],
        world["users"]["supervisor_b"],
        foreign,
    )

    r = await api.get("/assignments", headers=world["h"][role])
    assert f"foreign-{tag}" not in r.text, "another tenant's region name appeared"
    my_row = (str(mine), f"mine-{tag}", f"ar-mine-{tag}")
    their_row = (str(theirs), f"theirs-{tag}", f"ar-theirs-{tag}")
    if role in ("owner", "admin", "analyst"):
        assert _names(r) == sorted([my_row, their_row])
    elif role == "field_supervisor":
        assert _names(r) == [my_row]
        assert f"theirs-{tag}" not in r.text
        # Asking by name for someone else's rows shows no name either.
        asked = await api.get(
            "/assignments",
            headers=world["h"][role],
            params={"user_id": str(world["users"]["supervisor_2"])},
        )
        assert _names(asked) == []
        problem_json(
            await api.get("/regions", headers=world["h"][role]), 403, "forbidden"
        )
    else:
        problem_json(r, 403, "forbidden", must_not_contain=[tag])


async def test_a_supervisor_of_another_tenant_sees_only_that_tenants_names(
    api, world
) -> None:
    tag = world["tag"]
    await _grant(
        world, "field_supervisor", await world["region"](world["a"], f"a-only-{tag}")
    )
    foreign = await world["region"](world["b"], f"b-only-{tag}")
    row = await world["op"].fetchval(
        "insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)"
        " values ($1, $2, 'region', $3) returning id",
        world["b"],
        world["users"]["supervisor_b"],
        foreign,
    )
    r = await api.get("/assignments", headers=world["h"]["supervisor_b"])
    assert _names(r) == [(str(row), f"b-only-{tag}", f"ar-b-only-{tag}")]


async def test_filters_user_id_and_include_revoked(api, world) -> None:
    region = await world["region"](world["a"], f"r-{world['tag']}")
    live = await _grant(world, "field_supervisor", region)
    gone = await _grant(world, "supervisor_2", region, revoked=True)
    h = world["h"]["admin"]
    assert _ids(await api.get("/assignments", headers=h)) == {str(live)}
    everything = await api.get(
        "/assignments", headers=h, params={"include_revoked": "true"}
    )
    assert _ids(everything) == {str(live), str(gone)}
    revoked_row = next(i for i in everything.json()["items"] if i["id"] == str(gone))
    assert revoked_row["revoked_at"].endswith("Z")
    only = await api.get(
        "/assignments",
        headers=h,
        params={
            "user_id": str(world["users"]["supervisor_2"]),
            "include_revoked": "true",
        },
    )
    assert _ids(only) == {str(gone)}


# ---------------------------------------------------------------------------
# Writes: Owner and Admin only
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ROLES)
async def test_grant_and_revoke_are_owner_admin_only(
    api, world, problem_json, role
) -> None:
    region = await world["region"](world["a"], f"r-{world['tag']}")
    existing = await _grant(world, "supervisor_2", region)
    h = world["h"][role]
    body = {
        "user_id": str(world["users"]["field_supervisor"]),
        "scope_type": "region",
        "region_id": str(region),
    }
    granted = await api.post("/assignments", headers=h, json=body)
    revoked = await api.delete(f"/assignments/{existing}", headers=h)
    if role in ("owner", "admin"):
        assert granted.status_code == 201, granted.text
        assert granted.json()["assigned_by"] == str(world["users"][role])
        assert revoked.status_code == 204, revoked.text
    else:
        problem_json(granted, 403, "forbidden")
        problem_json(revoked, 403, "forbidden")
        assert await world["audit_count"]("assignment.granted") == 0
        assert await world["audit_count"]("assignment.revoked") == 0
        assert await world["op"].fetchval(
            "select revoked_at is null from public.user_assignments where id = $1",
            existing,
        )


# ---------------------------------------------------------------------------
# Refusals: store-level target (FR-038), non-supervisor (FR-033), bad shape
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "extra",
    [
        {"location_id": "00000000-0000-0000-0000-000000000001"},
        {},  # the phase is named whatever else the body carries
        {"region_id": "00000000-0000-0000-0000-000000000002", "can_submit": False},
    ],
)
async def test_a_store_level_target_is_not_yet_supported(
    api, world, problem_json, extra
) -> None:
    body = {
        "user_id": str(world["users"]["field_supervisor"]),
        "scope_type": "location",
        **extra,
    }
    r = await api.post("/assignments", headers=world["h"]["owner"], json=body)
    assert problem_json(r, 422, "assignment_target_not_yet_supported")["reason"] == "P2"
    assert await world["audit_count"]("assignment.granted") == 0


@pytest.mark.parametrize("target", ["analyst", "viewer", "admin", "owner_b"])
async def test_a_non_supervisor_cannot_hold_an_assignment(
    api, world, problem_json, target
) -> None:
    region = await world["region"](world["a"], f"r-{world['tag']}")
    body = {
        "user_id": str(world["users"][target]),
        "scope_type": "region",
        "region_id": str(region),
    }
    r = await api.post("/assignments", headers=world["h"]["admin"], json=body)
    problem_json(r, 422, "assignment_role_invalid", must_not_contain=[target])
    assert (
        await world["op"].fetchval(
            "select count(*) from public.user_assignments where tenant_id = $1",
            world["a"],
        )
        == 0
    )
    assert await world["audit_count"]("assignment.granted") == 0


@pytest.mark.parametrize(
    "body",
    [
        {"scope_type": "region"},  # no region named
        {"scope_type": "region", "region_id": None},
        {"scope_type": "district", "region_id": "00000000-0000-0000-0000-000000000003"},
        {"scope_type": "region", "region_id": "x", "colour": "blue"},
    ],
)
async def test_a_malformed_grant_is_refused(api, world, body) -> None:
    body = {"user_id": str(world["users"]["field_supervisor"]), **body}
    r = await api.post("/assignments", headers=world["h"]["owner"], json=body)
    assert r.status_code == 422, r.text
    assert await world["audit_count"]("assignment.granted") == 0


async def test_a_duplicate_live_grant_is_a_conflict(api, world, problem_json) -> None:
    region = await world["region"](world["a"], f"r-{world['tag']}")
    body = {
        "user_id": str(world["users"]["field_supervisor"]),
        "scope_type": "region",
        "region_id": str(region),
    }
    h = world["h"]["owner"]
    assert (await api.post("/assignments", headers=h, json=body)).status_code == 201
    problem_json(await api.post("/assignments", headers=h, json=body), 409, "conflict")
    assert await world["audit_count"]("assignment.granted") == 1


# ---------------------------------------------------------------------------
# Revocation is a column, and one audit row per change (FR-036, FR-039)
# ---------------------------------------------------------------------------


async def test_grant_then_revoke_writes_one_audit_row_each(api, world) -> None:
    region = await world["region"](world["a"], f"r-{world['tag']}")
    h = world["h"]["admin"]
    granted = await api.post(
        "/assignments",
        headers=h,
        json={
            "user_id": str(world["users"]["field_supervisor"]),
            "scope_type": "region",
            "region_id": str(region),
            "can_submit": False,
        },
    )
    assert granted.status_code == 201, granted.text
    row = granted.json()
    assert row["can_submit"] is False and row["revoked_at"] is None
    assert row["created_at"].endswith("Z")
    assert await world["audit_count"]("assignment.granted", row["id"]) == 1

    assert (await api.delete(f"/assignments/{row['id']}", headers=h)).status_code == 204
    stored = await world["op"].fetchrow(
        "select revoked_at from public.user_assignments where id = $1",
        uuid.UUID(row["id"]),
    )
    assert stored is not None and stored["revoked_at"] is not None  # kept, not deleted
    assert await world["audit_count"]("assignment.revoked", row["id"]) == 1

    # Revoking again changes nothing, so it records nothing.
    assert (await api.delete(f"/assignments/{row['id']}", headers=h)).status_code == 204
    assert await world["audit_count"]("assignment.revoked", row["id"]) == 1


async def test_a_cross_tenant_id_is_answered_exactly_as_an_unknown_one(
    api, world, problem_json
) -> None:
    region_b = await world["region"](world["b"], f"rb-{world['tag']}")
    sup_b = world["users"]["supervisor_b"]
    op = world["op"]
    foreign = await op.fetchval(
        "insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)"
        " values ($1, $2, 'region', $3) returning id",
        world["b"],
        sup_b,
        region_b,
    )
    seen = []
    for aid in (foreign, uuid.uuid4()):
        r = await api.delete(f"/assignments/{aid}", headers=world["h"]["owner"])
        body = problem_json(r, 404, "not_found", must_not_contain=[str(world["b"])])
        seen.append({k: v for k, v in body.items() if k != "instance"})
    assert seen[0] == seen[1]
    assert await op.fetchval(
        "select revoked_at is null from public.user_assignments where id = $1", foreign
    )
    listed = await api.get(
        "/assignments", headers=world["h"]["owner"], params={"include_revoked": "true"}
    )
    assert str(foreign) not in _ids(listed)


@pytest.mark.parametrize(
    "made_up",
    [
        ["not-a-date", "00000000-0000-4000-8000-000000000001"],
        ["2026-12-01\x00", "00000000-0000-4000-8000-000000000001"],
        ["0001-01-01T00:00:00+14:00", "00000000-0000-4000-8000-000000000001"],
        [5, "00000000-0000-4000-8000-000000000001"],
        ["2026-12-01T00:00:00+00:00", 5],
    ],
)
async def test_a_made_up_cursor_is_refused_not_an_error(
    api, world, problem_json, made_up
) -> None:
    """It decodes, but its parts are not a sort key and an id of this list."""
    cursor = base64.urlsafe_b64encode(json.dumps(made_up).encode()).decode()
    r = await api.get(
        "/assignments",
        headers=world["h"]["admin"],
        params={"cursor": cursor.rstrip("=")},
    )
    body = problem_json(r, 422, "validation_failed")
    assert body["errors"] == [{"field": "cursor", "code": "invalid_cursor"}]


async def test_the_list_pages_by_its_own_cursor(api, world) -> None:
    region = await world["region"](world["a"], f"r-{world['tag']}")
    granted = {
        str(await _grant(world, who, region))
        for who in ("field_supervisor", "supervisor_2")
    }
    h = world["h"]["admin"]
    first = (await api.get("/assignments", headers=h, params={"limit": 1})).json()
    after = {"limit": 1, "cursor": first["next_cursor"]}
    second = (await api.get("/assignments", headers=h, params=after)).json()
    assert {i["id"] for i in first["items"] + second["items"]} == granted
    assert second["next_cursor"] is None
