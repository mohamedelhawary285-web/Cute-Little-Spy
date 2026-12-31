"""Refusals land in `security_events` (spec 001 T041; FR-046, FR-046a, FR-047,
FR-048, FR-049, SC-014).

Each of FR-046a's refusal points is driven through the real app, and the
recorded row is checked for who (actor), what (kind, route template, method),
which tenant (target) and when. Then the three properties around it:

- none of it reaches the targeted tenant's `audit_log` (FR-048);
- a probe at a tenant id that does not exist is still recorded (FR-047);
- the response does not depend on the write: the same refusal answers the same
  bytes when the write fails, and the failure is logged, not raised (FR-049).

`out_of_scope` is not driven here: no route of this surface is scope-gated yet
(`market_data.py` documents why), so its recording is proven at the dependency
in `tests/unit` and in pgTAP 160 for the writer.
"""

from __future__ import annotations

import logging
import os
import uuid

import asyncpg
import pytest

from api.security import security_events

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)


@pytest.fixture
async def api(jwks):
    from httpx import ASGITransport, AsyncClient

    from api.deps.current_user import set_jwks
    from api.main import create_app

    set_jwks(jwks)
    async with AsyncClient(
        transport=ASGITransport(app=create_app(), client=("203.0.113.41", 4000)),
        base_url="http://testserver",
    ) as ac:
        yield ac


@pytest.fixture
async def world():
    """Tenants A and B; Eve is Admin in A, Vic is Viewer in A, Bob is in B."""
    tag = uuid.uuid4().hex[:10]
    op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    tenants = {}
    for name in ("a", "b"):
        tenants[name] = await op.fetchval(
            "insert into public.tenants (name, slug, country, base_currency,"
            " default_locale, status) values ($1, $1, 'SA', 'SAR', 'en', 'active')"
            " returning id",
            f"se-{name}-{tag}",
        )
    people = {}
    for who, tenant, role in (
        ("eve", "a", "admin"),
        ("vic", "a", "viewer"),
        ("bob", "b", "viewer"),
    ):
        uid = uuid.uuid4()
        await op.execute(
            "insert into auth.users (id, instance_id, aud, role, email, encrypted_password,"
            " email_confirmed_at, created_at, updated_at, raw_app_meta_data,"
            " raw_user_meta_data) values ($1, '00000000-0000-0000-0000-000000000000',"
            " 'authenticated', 'authenticated', $2, '', now(), now(), now(), '{}', '{}')",
            uid,
            f"{who}-{tag}@se.example",
        )
        await op.execute(
            "insert into public.memberships (tenant_id, user_id, role, created_by)"
            " values ($1, $2, $3::app.member_role, $2)",
            tenants[tenant],
            uid,
            role,
        )
        people[who] = uid
    try:
        yield {"op": op, "t": tenants, "p": people}
    finally:
        await security_events.drain()
        for tenant in tenants.values():
            await op.execute("delete from public.tenants where id = $1", tenant)
        for uid in people.values():
            pinned = await op.fetchval(
                "select exists (select 1 from public.security_events where actor_id = $1)",
                uid,
            )
            if not pinned:
                await op.execute("delete from auth.users where id = $1", uid)
        await op.close()


def _h(token_factory, uid, tenant, request_id=None) -> dict[str, str]:
    h = {
        "Authorization": f"Bearer {token_factory(user_id=uid)}",
        "X-Tenant-Id": str(tenant),
    }
    if request_id:
        h["X-Request-Id"] = request_id
    return h


async def _events(op, request_id: str) -> list[asyncpg.Record]:
    await security_events.drain()
    return await op.fetch(
        "select actor_id, target_tenant_id, kind, route, method, entity_type, entity_id,"
        " host(ip) as ip, created_at from public.security_events where request_id = $1",
        request_id,
    )


async def test_not_a_member_names_the_tenant_asked_for(
    api, world, token_factory
) -> None:
    rid = f"se-{uuid.uuid4()}"
    r = await api.get(
        "/tenant", headers=_h(token_factory, world["p"]["eve"], world["t"]["b"], rid)
    )
    assert r.status_code == 403
    [ev] = await _events(world["op"], rid)
    assert ev["actor_id"] == world["p"]["eve"]
    assert ev["target_tenant_id"] == world["t"]["b"]
    assert (ev["kind"], ev["route"], ev["method"]) == ("not_a_member", "/tenant", "GET")
    assert ev["ip"] == "203.0.113.41" and ev["created_at"] is not None


async def test_a_tenant_that_does_not_exist_is_still_recorded(
    api, world, token_factory
) -> None:
    rid, ghost = f"se-{uuid.uuid4()}", uuid.uuid4()
    r = await api.get(
        "/tenant", headers=_h(token_factory, world["p"]["eve"], ghost, rid)
    )
    assert r.status_code == 403
    [ev] = await _events(world["op"], rid)
    assert (ev["kind"], ev["target_tenant_id"]) == ("not_a_member", ghost)


async def test_role_refused_is_recorded(api, world, token_factory) -> None:
    rid = f"se-{uuid.uuid4()}"
    r = await api.patch(
        "/tenant",
        json={"name": "nope"},
        headers=_h(token_factory, world["p"]["vic"], world["t"]["a"], rid),
    )
    assert r.status_code == 403
    [ev] = await _events(world["op"], rid)
    assert (ev["kind"], ev["target_tenant_id"], ev["method"]) == (
        "role_refused",
        world["t"]["a"],
        "PATCH",
    )


async def test_an_identifier_in_another_tenant_is_recorded_as_a_probe(
    api, world, token_factory
) -> None:
    rid = f"se-{uuid.uuid4()}"
    r = await api.patch(
        f"/members/{world['p']['bob']}",
        json={"role": "analyst"},
        headers=_h(token_factory, world["p"]["eve"], world["t"]["a"], rid),
    )
    assert r.status_code == 404
    [ev] = await _events(world["op"], rid)
    assert ev["kind"] == "cross_tenant_write"
    assert ev["target_tenant_id"] == world["t"]["b"]
    assert ev["route"] == "/members/{user_id}", "the route template, not the raw path"
    assert (ev["entity_type"], ev["entity_id"]) == ("memberships", world["p"]["bob"])

    # An unknown identifier answers the same and records nothing.
    rid2 = f"se-{uuid.uuid4()}"
    r2 = await api.patch(
        f"/members/{uuid.uuid4()}",
        json={"role": "analyst"},
        headers=_h(token_factory, world["p"]["eve"], world["t"]["a"], rid2),
    )
    assert r2.status_code == 404
    assert await _events(world["op"], rid2) == []


async def test_nothing_reaches_the_targeted_tenants_audit_log(
    api, world, token_factory
) -> None:
    op, b = world["op"], world["t"]["b"]
    before = await op.fetchval(
        "select count(*) from public.audit_log where tenant_id = $1", b
    )
    await api.get("/tenant", headers=_h(token_factory, world["p"]["eve"], b))
    await api.patch(
        f"/members/{world['p']['bob']}",
        json={"role": "analyst"},
        headers=_h(token_factory, world["p"]["eve"], world["t"]["a"]),
    )
    await security_events.drain()
    after = await op.fetchval(
        "select count(*) from public.audit_log where tenant_id = $1", b
    )
    assert after == before


async def test_the_response_does_not_depend_on_the_write(
    api, world, token_factory, monkeypatch, caplog
) -> None:
    """The same refusal, with the same request id, is the same bytes whether
    the record is written or the write fails -- and a failed write is logged."""
    rid = f"se-{uuid.uuid4()}"
    headers = _h(token_factory, world["p"]["eve"], world["t"]["b"], rid)

    recorded = await api.get("/tenant", headers=headers)
    await security_events.drain()

    original = security_events._write

    async def _broken(notes, ctx):
        # A kind the table's CHECK refuses: the real write path fails.
        await original([security_events._Refusal("not_a_kind", None)], ctx)

    monkeypatch.setattr(security_events, "_write", _broken)
    with caplog.at_level(logging.WARNING, logger="api.security_events"):
        failed = await api.get("/tenant", headers=headers)
        await security_events.drain()

    assert failed.status_code == recorded.status_code == 403
    assert failed.content == recorded.content
    assert dict(failed.headers) == dict(recorded.headers)
    assert any("security event write failed" in m for m in caplog.messages)


@pytest.mark.parametrize(
    "path", ["/analysis/comparison", "/analysis/dashboard/executive"]
)
async def test_a_role_refused_the_analysis_is_recorded(
    api, world, token_factory, path
) -> None:
    """These routes have a gate of their own, which must record as the shared one."""
    await world["op"].execute(
        "update public.memberships set role = 'field_supervisor' where user_id = $1",
        world["p"]["vic"],
    )
    rid = f"se-{uuid.uuid4()}"
    r = await api.get(
        path,
        params={"granularity": "month", "period_start": "2026-12-01"},
        headers=_h(token_factory, world["p"]["vic"], world["t"]["a"], rid),
    )
    assert r.status_code == 403
    assert r.json()["type"] == "/problems/role_not_permitted"
    [ev] = await _events(world["op"], rid)
    assert (ev["kind"], ev["target_tenant_id"], ev["route"]) == (
        "role_refused",
        world["t"]["a"],
        path,
    )
