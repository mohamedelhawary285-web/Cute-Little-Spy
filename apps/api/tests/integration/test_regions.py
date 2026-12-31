"""Regions over HTTP (spec 001 contract §2.5, T069; FR-031, FR-032, FR-039).

Role gating for all five roles, both names required, each hierarchy refusal
with its `reason`, `region_in_use`, a cross-tenant id answered exactly as an
unknown one, and exactly one audit row per change (none per refusal).

The app opens its own connection, so the data is COMMITTED: each test builds
its own two tenants and seven people under unique names and removes them
afterwards. A person a refusal was recorded against stays (`security_events`
is append-only and RESTRICTs its actor) -- they hold only a throwaway address.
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
    """Tenant A with one person per role, and tenant B with an owner."""
    tag = uuid.uuid4().hex[:12]
    op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    tenant_a = await _new_tenant(op, f"rg-a-{tag}")
    tenant_b = await _new_tenant(op, f"rg-b-{tag}")
    users: dict[str, uuid.UUID] = {}
    headers: dict[str, dict[str, str]] = {}
    for role in (*ROLES, "owner_b"):
        email = f"{role.replace('_', '-')}-{tag}@regions.example"
        uid = await _create_user(op, email)
        users[role] = uid
        tenant = tenant_b if role == "owner_b" else tenant_a
        await op.execute(
            "insert into public.memberships (tenant_id, user_id, role, created_by)"
            " values ($1, $2, $3::app.member_role, $2)",
            tenant,
            uid,
            "owner" if role == "owner_b" else role,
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


def _body(name: str, **extra: Any) -> dict[str, Any]:
    return {"name_en": name, "name_ar": f"ar-{name}", "country": "SA", **extra}


# ---------------------------------------------------------------------------
# Role gating (contract §3: R for Owner/Admin/Analyst, C U D for Owner/Admin)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ROLES)
async def test_read_is_owner_admin_analyst_only(api, world, problem_json, role) -> None:
    await world["region"](world["a"], f"root-{world['tag']}")
    r = await api.get("/regions", headers=world["h"][role])
    if role in ("owner", "admin", "analyst"):
        assert r.status_code == 200, r.text
        assert [i["name_en"] for i in r.json()["items"]] == [f"root-{world['tag']}"]
    else:
        problem_json(r, 403, "forbidden")


@pytest.mark.parametrize("role", ROLES)
async def test_writes_are_owner_admin_only(api, world, problem_json, role) -> None:
    existing = await world["region"](world["a"], f"keep-{world['tag']}")
    h = world["h"][role]
    created = await api.post("/regions", headers=h, json=_body(f"new-{role}"))
    renamed = await api.patch(
        f"/regions/{existing}", headers=h, json={"name_en": f"renamed-{role}"}
    )
    if role in ("owner", "admin"):
        assert created.status_code == 201, created.text
        assert renamed.status_code == 200, renamed.text
        deleted = await api.delete(f"/regions/{created.json()['id']}", headers=h)
        assert deleted.status_code == 204, deleted.text
    else:
        problem_json(created, 403, "forbidden")
        problem_json(renamed, 403, "forbidden")
        problem_json(
            await api.delete(f"/regions/{existing}", headers=h), 403, "forbidden"
        )
        assert await world["audit_count"]("region.created") == 0
        assert (
            await world["op"].fetchval(
                "select name_en from public.regions where id = $1", existing
            )
            == f"keep-{world['tag']}"
        )


# ---------------------------------------------------------------------------
# Shape: both names required (FR-031), unknown fields refused
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "body",
    [
        {"name_en": "only-en", "country": "SA"},
        {"name_ar": "only-ar", "country": "SA"},
        {"name_en": "blank-ar", "name_ar": "   ", "country": "SA"},
        {"name_en": "x" * 161, "name_ar": "long", "country": "SA"},
        {"name_en": "no\x00text", "name_ar": "n", "country": "SA"},
        {"name_en": "bad-country", "name_ar": "b", "country": "sa"},
        {"name_en": "extra", "name_ar": "e", "country": "SA", "geom": None},
    ],
)
async def test_both_names_are_required_and_the_shape_is_closed(
    api, world, body
) -> None:
    r = await api.post("/regions", headers=world["h"]["owner"], json=body)
    assert r.status_code == 422, r.text
    assert await world["audit_count"]("region.created") == 0


async def test_a_rename_cannot_null_a_name(api, world, problem_json) -> None:
    rid = await world["region"](world["a"], f"n-{world['tag']}")
    r = await api.patch(
        f"/regions/{rid}", headers=world["h"]["owner"], json={"name_ar": None}
    )
    problem_json(r, 422, "validation_failed")
    r = await api.patch(f"/regions/{rid}", headers=world["h"]["owner"], json={})
    problem_json(r, 422, "validation_failed")


# ---------------------------------------------------------------------------
# Hierarchy refusals, each with its reason (FR-032)
# ---------------------------------------------------------------------------


async def test_a_cycle_is_refused_with_reason_cycle(api, world, problem_json) -> None:
    top = await world["region"](world["a"], f"top-{world['tag']}")
    mid = await world["region"](world["a"], f"mid-{world['tag']}", top)
    low = await world["region"](world["a"], f"low-{world['tag']}", mid)
    h = world["h"]["admin"]
    for parent in (low, top):  # a loop through descendants, and itself
        r = await api.patch(
            f"/regions/{top}", headers=h, json={"parent_region_id": str(parent)}
        )
        body = problem_json(r, 422, "region_hierarchy_invalid")
        assert body["reason"] == "cycle"
    assert await world["audit_count"]("region.updated") == 0


async def test_a_ninth_level_is_refused_with_reason_depth_exceeded(
    api, world, problem_json
) -> None:
    parent = None
    for level in range(1, 9):
        parent = await world["region"](world["a"], f"L{level}-{world['tag']}", parent)
    h = world["h"]["owner"]
    r = await api.post(
        "/regions", headers=h, json=_body("L9", parent_region_id=str(parent))
    )
    assert (
        problem_json(r, 422, "region_hierarchy_invalid")["reason"] == "depth_exceeded"
    )

    # Re-parenting a two-level subtree under level seven reaches nine as well.
    sub = await world["region"](world["a"], f"sub-{world['tag']}")
    await world["region"](world["a"], f"sub-child-{world['tag']}", sub)
    l7 = await world["op"].fetchval(
        "select id from public.regions where name_en = $1", f"L7-{world['tag']}"
    )
    r = await api.patch(
        f"/regions/{sub}", headers=h, json={"parent_region_id": str(l7)}
    )
    assert (
        problem_json(r, 422, "region_hierarchy_invalid")["reason"] == "depth_exceeded"
    )
    assert await world["audit_count"]("region.created") == 0
    assert await world["audit_count"]("region.updated") == 0


async def test_a_parent_in_another_tenant_is_refused_like_an_unknown_one(
    api, world, problem_json
) -> None:
    foreign = await world["region"](world["b"], f"foreign-{world['tag']}")
    mine = await world["region"](world["a"], f"mine-{world['tag']}")
    h = world["h"]["owner"]
    bodies = []
    for parent in (foreign, uuid.uuid4()):
        created = await api.post(
            "/regions",
            headers=h,
            json=_body(f"c-{parent}", parent_region_id=str(parent)),
        )
        moved = await api.patch(
            f"/regions/{mine}", headers=h, json={"parent_region_id": str(parent)}
        )
        for r in (created, moved):
            body = problem_json(
                r, 422, "region_hierarchy_invalid", must_not_contain=[str(world["b"])]
            )
            assert body["reason"] == "cross_tenant_parent"
            bodies.append({k: v for k, v in body.items() if k != "instance"})
    assert all(b == bodies[0] for b in bodies)
    assert await world["audit_count"]("region.created") == 0


# ---------------------------------------------------------------------------
# region_in_use: children, assignments (live or revoked), market data
# ---------------------------------------------------------------------------


async def test_a_region_in_use_cannot_be_deleted(api, world, problem_json) -> None:
    op, a, h = world["op"], world["a"], world["h"]["admin"]
    sup = world["users"]["field_supervisor"]

    with_child = await world["region"](a, f"parent-{world['tag']}")
    await world["region"](a, f"child-{world['tag']}", with_child)

    live = await world["region"](a, f"live-{world['tag']}")
    await op.execute(
        "insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)"
        " values ($1, $2, 'region', $3)",
        a,
        sup,
        live,
    )
    revoked = await world["region"](a, f"revoked-{world['tag']}")
    await op.execute(
        "insert into public.user_assignments (tenant_id, user_id, scope_type, region_id, revoked_at)"
        " values ($1, $2, 'region', $3, now())",
        a,
        sup,
        revoked,
    )
    with_location = await world["region"](a, f"loc-{world['tag']}")
    await op.execute(
        "insert into public.locations (tenant_id, region_id, name, country, method)"
        " values ($1, $2, 'store', 'SA', 'manual')",
        a,
        with_location,
    )

    for rid in (with_child, live, revoked, with_location):
        r = await api.delete(f"/regions/{rid}", headers=h)
        problem_json(r, 409, "region_in_use")
        assert (
            await op.fetchval("select count(*) from public.regions where id = $1", rid)
            == 1
        )
    assert (
        await op.fetchval(
            "select count(*) from public.locations where region_id = $1", with_location
        )
        == 1
    )
    assert await world["audit_count"]("region.deleted") == 0


# ---------------------------------------------------------------------------
# One refusal path for an identifier (FR-003a): cross-tenant == unknown
# ---------------------------------------------------------------------------


async def test_a_cross_tenant_id_is_answered_exactly_as_an_unknown_one(
    api, world, problem_json
) -> None:
    foreign = await world["region"](world["b"], f"theirs-{world['tag']}")
    h = world["h"]["owner"]
    seen = []
    for rid in (foreign, uuid.uuid4()):
        for r in (
            await api.patch(f"/regions/{rid}", headers=h, json={"name_en": "x"}),
            await api.delete(f"/regions/{rid}", headers=h),
        ):
            body = problem_json(
                r, 404, "not_found", must_not_contain=[str(world["b"]), "theirs"]
            )
            seen.append({k: v for k, v in body.items() if k != "instance"})
    assert all(b == seen[0] for b in seen)
    assert (
        await world["op"].fetchval(
            "select name_en from public.regions where id = $1", foreign
        )
        == f"theirs-{world['tag']}"
    )
    # The other tenant's tree is not in this tenant's list either.
    listed = await api.get("/regions", headers=h)
    assert str(foreign) not in {i["id"] for i in listed.json()["items"]}


# ---------------------------------------------------------------------------
# Exactly one audit row per change, in the same transaction (FR-039)
# ---------------------------------------------------------------------------


async def test_every_change_writes_exactly_one_audit_row(api, world) -> None:
    h, count = world["h"]["owner"], world["audit_count"]
    root = (
        await api.post("/regions", headers=h, json=_body(f"r-{world['tag']}"))
    ).json()
    other = (
        await api.post("/regions", headers=h, json=_body(f"o-{world['tag']}"))
    ).json()
    assert root["name_ar"] == f"ar-r-{world['tag']}"
    assert root["created_at"].endswith("Z")
    assert await count("region.created", root["id"]) == 1

    r = await api.patch(
        f"/regions/{root['id']}", headers=h, json={"name_ar": "renamed"}
    )
    assert r.status_code == 200 and r.json()["name_ar"] == "renamed"
    assert await count("region.updated", root["id"]) == 1

    r = await api.patch(
        f"/regions/{root['id']}", headers=h, json={"parent_region_id": other["id"]}
    )
    assert r.status_code == 200 and r.json()["parent_region_id"] == other["id"]
    assert await count("region.updated", root["id"]) == 2

    r = await api.patch(
        f"/regions/{root['id']}", headers=h, json={"parent_region_id": None}
    )
    assert r.status_code == 200 and r.json()["parent_region_id"] is None
    assert await count("region.updated", root["id"]) == 3

    assert (await api.delete(f"/regions/{root['id']}", headers=h)).status_code == 204
    assert await count("region.deleted", root["id"]) == 1
    actor = await world["op"].fetchval(
        "select actor_id from public.audit_log where tenant_id = $1 and action = 'region.deleted'",
        world["a"],
    )
    assert actor == world["users"]["owner"]


async def test_a_duplicate_english_name_is_a_conflict(api, world, problem_json) -> None:
    h = world["h"]["owner"]
    assert (await api.post("/regions", headers=h, json=_body("dup"))).status_code == 201
    problem_json(
        await api.post("/regions", headers=h, json=_body("dup")), 409, "conflict"
    )
    assert await world["audit_count"]("region.created") == 1


# ---------------------------------------------------------------------------
# Listing: one level with parent_region_id, and keyset pages
# ---------------------------------------------------------------------------


async def test_listing_pages_one_level_and_by_cursor(api, world, problem_json) -> None:
    a, tag = world["a"], world["tag"]
    root = await world["region"](a, f"root-{tag}")
    kids = [await world["region"](a, f"kid{i}-{tag}", root) for i in range(3)]
    await world["region"](a, f"grandkid-{tag}", kids[0])
    h = world["h"]["analyst"]

    r = await api.get("/regions", headers=h, params={"parent_region_id": str(root)})
    assert [i["id"] for i in r.json()["items"]] == [str(k) for k in kids]

    seen, cursor = [], None
    while True:
        params = {"limit": 2, **({"cursor": cursor} if cursor else {})}
        body = (await api.get("/regions", headers=h, params=params)).json()
        seen += [i["id"] for i in body["items"]]
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert len(seen) == len(set(seen)) == 5

    problem_json(
        await api.get("/regions", headers=h, params={"cursor": "not-a-cursor"}),
        422,
        "validation_failed",
    )


@pytest.mark.parametrize(
    "made_up",
    [
        ["a\x00b", "00000000-0000-4000-8000-000000000001"],
        ["\ud800", "00000000-0000-4000-8000-000000000001"],
        [5, "00000000-0000-4000-8000-000000000001"],
        ["a", "not-an-id"],
        ["a", 5],
    ],
)
async def test_a_made_up_cursor_is_refused_not_an_error(
    api, world, problem_json, made_up
) -> None:
    """It decodes, but its parts are not a sort key and an id of this list."""
    cursor = base64.urlsafe_b64encode(json.dumps(made_up).encode()).decode()
    r = await api.get(
        "/regions", headers=world["h"]["analyst"], params={"cursor": cursor.rstrip("=")}
    )
    body = problem_json(r, 422, "validation_failed")
    assert body["errors"] == [{"field": "cursor", "code": "invalid_cursor"}]
