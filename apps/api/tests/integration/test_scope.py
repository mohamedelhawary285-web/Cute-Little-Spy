"""Field Supervisor scope, end to end (spec 001 T068; FR-034, FR-035, FR-036, SC-007).

A supervisor assigned partway down an EIGHT-level tree reaches 100% of the
regions beneath the assignment and 0% outside it; a supervisor with no
assignment reaches nothing; a withdrawn assignment stops working on the very
next request.

**Which surface proves the 100%/0% claim.** No production route exposes
region-scoped data to a Field Supervisor today: `GET /regions` is not theirs
(contract §3 row "Regions" has no Field Supervisor cell), and the market-data
`GET /locations` deliberately reads across the whole tenant
(`api/routers/market_data.py`, `_READ_ROLES` note -- RLS on `locations`
consults no assignment). So the claim is proved on the API's scope gate
itself: `api.deps.require_scope.require_scope`, mounted on a probe route added
to a real `create_app()` instance for this test only. The probe runs the whole
production pipeline -- token verification, the per-request RLS transaction,
`active_tenant`, which resolves the supervisor's reach from
`app.assigned_region_ids` (the database's tree expansion) on every request --
and asks it about EVERY region of both tenants, so "100% beneath, 0% outside"
is an exhaustive comparison, not a sample. `GET /assignments` (own rows only)
is checked alongside as the stable surface a supervisor reads their scope from.
"""

from __future__ import annotations

import os
import uuid
from typing import Annotated, Any

import asyncpg
import pytest
from fastapi import Depends

from api.deps.active_tenant import TenantContext
from api.deps.require_scope import require_scope

PROBE = "/_test/scope-probe"


@pytest.fixture
async def api(jwks):
    """The real app plus one probe route gated by `require_scope`."""
    from httpx import ASGITransport, AsyncClient

    from api.deps.current_user import set_jwks
    from api.main import create_app

    set_jwks(jwks)
    app = create_app()

    async def probe(
        tenant: Annotated[TenantContext, Depends(require_scope)],
    ) -> dict[str, Any]:
        return {"role": tenant.role}

    app.add_api_route(PROBE, probe, methods=["GET"])
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as ac:
        yield ac


ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)
ROLES = ("owner", "admin", "analyst", "viewer", "field_supervisor")
EXTRA = ("supervisor_2", "owner_b")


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
    """Tenant A with one person per role plus a second, unassigned supervisor;
    tenant B with an owner."""
    tag = uuid.uuid4().hex[:12]
    op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    tenant_a = await _new_tenant(op, f"sc-a-{tag}")
    tenant_b = await _new_tenant(op, f"sc-b-{tag}")
    users: dict[str, uuid.UUID] = {}
    headers: dict[str, dict[str, str]] = {}
    for role in (*ROLES, *EXTRA):
        email = f"{role.replace('_', '-')}-{tag}@scope.example"
        uid = await _create_user(op, email)
        users[role] = uid
        tenant = tenant_b if role == "owner_b" else tenant_a
        await op.execute(
            "insert into public.memberships (tenant_id, user_id, role, created_by)"
            " values ($1, $2, $3::app.member_role, $2)",
            tenant,
            uid,
            {"owner_b": "owner", "supervisor_2": "field_supervisor"}.get(role, role),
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


@pytest.fixture
async def tree(world) -> dict[str, Any]:
    """An eight-level chain L1..L8, a sibling branch off L3, a second root, and
    a region in tenant B. The assignment point is L4: partway down."""
    a, tag, region = world["a"], world["tag"], world["region"]
    chain: list[uuid.UUID] = []
    parent = None
    for level in range(1, 9):
        parent = await region(a, f"L{level}-{tag}", parent)
        chain.append(parent)
    sibling = await region(a, f"S4-{tag}", chain[2])  # beside L4, under L3
    sibling_child = await region(a, f"S5-{tag}", sibling)
    other_root = await region(a, f"R2-{tag}")
    other_child = await region(a, f"R2c-{tag}", other_root)
    foreign = await region(world["b"], f"B1-{tag}")
    beneath = set(chain[3:])  # L4..L8: the assigned region and its descendants
    everything = set(chain) | {sibling, sibling_child, other_root, other_child, foreign}
    assert len(chain) == 8 and len(beneath) == 5
    return {"chain": chain, "beneath": beneath, "all": everything, "foreign": foreign}


async def _reach(api, headers: dict[str, str], regions: set[uuid.UUID], problem_json):
    """The subset of `regions` the caller's scope gate admits; every refusal
    must be the catalogue's `out_of_scope`, never anything else."""
    reached = set()
    for rid in regions:
        r = await api.get(PROBE, headers=headers, params={"region_id": str(rid)})
        if r.status_code == 200:
            reached.add(rid)
        else:
            problem_json(r, 403, "out_of_scope")
    return reached


async def test_a_supervisor_reaches_all_beneath_and_nothing_outside(
    api, world, tree, problem_json
) -> None:
    sup = world["users"]["field_supervisor"]
    granted = await api.post(
        "/assignments",
        headers=world["h"]["admin"],
        json={
            "user_id": str(sup),
            "scope_type": "region",
            "region_id": str(tree["chain"][3]),
        },
    )
    assert granted.status_code == 201, granted.text

    h = world["h"]["field_supervisor"]
    reached = await _reach(api, h, tree["all"], problem_json)
    assert reached == tree["beneath"], "100% beneath L4 and 0% outside it"
    assert (
        len(tree["all"] - reached) == len(tree["all"]) - 5
    )  # L1-L3, siblings, R2, tenant B

    # The supervisor reads their own scope -- that one row and no other.
    own = await api.get("/assignments", headers=h)
    assert own.status_code == 200, own.text
    assert [i["region_id"] for i in own.json()["items"]] == [str(tree["chain"][3])]

    # A route that names no region cannot place them inside scope at all.
    problem_json(await api.get(PROBE, headers=h), 403, "out_of_scope")


async def test_a_supervisor_with_no_assignment_reaches_nothing(
    api, world, tree, problem_json
) -> None:
    # The other supervisor HAS scope, so an empty reach here is not an empty table.
    await world["op"].execute(
        "insert into public.user_assignments (tenant_id, user_id, scope_type, region_id)"
        " values ($1, $2, 'region', $3)",
        world["a"],
        world["users"]["field_supervisor"],
        tree["chain"][0],
    )
    h = world["h"]["supervisor_2"]
    assert await _reach(api, h, tree["all"], problem_json) == set()
    own = await api.get("/assignments", headers=h)
    assert own.status_code == 200 and own.json()["items"] == []


async def test_a_withdrawn_assignment_stops_working_on_the_next_request(
    api, world, tree, problem_json
) -> None:
    sup = world["users"]["field_supervisor"]
    admin = world["h"]["admin"]
    granted = await api.post(
        "/assignments",
        headers=admin,
        json={
            "user_id": str(sup),
            "scope_type": "region",
            "region_id": str(tree["chain"][3]),
        },
    )
    assert granted.status_code == 201, granted.text
    h = world["h"]["field_supervisor"]
    deepest = tree["chain"][7]
    ok = await api.get(PROBE, headers=h, params={"region_id": str(deepest)})
    assert ok.status_code == 200, ok.text

    revoked = await api.delete(f"/assignments/{granted.json()['id']}", headers=admin)
    assert revoked.status_code == 204, revoked.text

    # The same token, the very next request: no cache stands between them.
    after = await api.get(PROBE, headers=h, params={"region_id": str(deepest)})
    problem_json(after, 403, "out_of_scope")
    assert await _reach(api, h, tree["all"], problem_json) == set()
    assert (await api.get("/assignments", headers=h)).json()["items"] == []
    history = await api.get(
        "/assignments", headers=h, params={"include_revoked": "true"}
    )
    assert [i["revoked_at"] is not None for i in history.json()["items"]] == [True]


@pytest.mark.parametrize("role", ["owner", "admin", "analyst"])
async def test_owner_admin_analyst_are_not_scope_limited(
    api, world, tree, problem_json, role
) -> None:
    """The exemption, stated: an empty assignment list is "not applicable" for
    these roles -- they reach every region of their own tenant."""
    mine = tree["all"] - {tree["foreign"]}
    assert await _reach(api, world["h"][role], mine, problem_json) == mine
