"""Shared fixtures for the audit coverage tests (spec 001 T076)."""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime
from typing import Any

import asyncpg
import pytest

from py_core.domain.audit_actions import is_audit_action

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)
ROLES = ("owner", "admin", "analyst", "field_supervisor", "viewer")
COLUMNS = [
    "id",
    "created_at",
    "actor_id",
    "actor_type",
    "action",
    "entity_type",
    "entity_id",
    "metadata",
    "actor_name",
    "actor_erased",
]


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
async def world():
    """One tenant with one member per role, plus a region and its child."""
    from api.security import security_events

    tag = uuid.uuid4().hex[:12]
    op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    users: list[uuid.UUID] = []
    tenant = await op.fetchval(
        """
        insert into public.tenants (name, slug, country, base_currency, default_locale, status)
        values ($1, $1, 'SA', 'SAR', 'en', 'active') returning id
        """,
        f"ac-{tag}",
    )

    async def new_user(label: str) -> dict[str, Any]:
        email = f"{label}-{tag}@audit-coverage.example"
        uid = await _create_user(op, email)
        users.append(uid)
        return {"id": uid, "email": email}

    async def region(name: str, parent: uuid.UUID | None = None) -> uuid.UUID:
        return await op.fetchval(
            "insert into public.regions (tenant_id, name_en, name_ar, parent_region_id,"
            " country) values ($1, $2, $2, $3, 'SA') returning id",
            tenant,
            f"{name}-{tag}",
            parent,
        )

    people: dict[str, dict[str, Any]] = {}
    for role in ROLES:
        people[role] = await new_user(role.replace("_", ""))
        await op.execute(
            "insert into public.memberships (tenant_id, user_id, role, created_by)"
            " values ($1, $2, $3::app.member_role, $2)",
            tenant,
            people[role]["id"],
            role,
        )
    root = await region("root")
    child = await region("child", root)
    try:
        yield {
            "op": op,
            "t": tenant,
            "tag": tag,
            "people": people,
            "root": root,
            "child": child,
            "new_user": new_user,
        }
    finally:
        await security_events.drain()
        await op.execute("delete from public.tenants where id = $1", tenant)
        await op.execute(
            """
            delete from auth.users u where u.id = any($1::uuid[])
               and not exists (select 1 from public.security_events s where s.actor_id = u.id)
            """,
            users,
        )
        await op.close()


def _h(token_factory, person: dict[str, Any], tenant: Any) -> dict[str, str]:
    token = token_factory(user_id=person["id"], email=person["email"])
    return {"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant)}


async def _mark(op: asyncpg.Connection, tenant: uuid.UUID) -> tuple[int, int]:
    count, top = await op.fetchrow(
        "select count(*), coalesce(max(id), 0) from public.audit_log where tenant_id = $1",
        tenant,
    )
    return count, top


async def _new_rows(
    op: asyncpg.Connection, tenant: uuid.UUID, mark: tuple[int, int]
) -> list[asyncpg.Record]:
    """The rows written since `mark`; the count delta must agree with them."""
    rows = await op.fetch(
        "select id, actor_id, actor_type::text as actor_type, action, entity_type,"
        " entity_id, metadata::text as metadata from public.audit_log"
        " where tenant_id = $1 and id > $2 order by id",
        tenant,
        mark[1],
    )
    count, _ = await _mark(op, tenant)
    assert count - mark[0] == len(rows), "rows appeared below the mark"
    for row in rows:
        assert is_audit_action(row["action"]), f"{row['action']!r} not in registry"
    return rows


async def _exactly_one(
    world,
    mark: tuple[int, int],
    action: str,
    entity_type: str,
    entity_id: Any,
    actor: uuid.UUID | None,
    actor_type: str = "user",
) -> asyncpg.Record:
    rows = await _new_rows(world["op"], world["t"], mark)
    assert [r["action"] for r in rows] == [action], rows
    (row,) = rows
    assert row["entity_type"] == entity_type
    assert row["entity_id"] == entity_id
    assert row["actor_id"] == actor
    assert row["actor_type"] == actor_type
    return row


async def _nothing(world, mark: tuple[int, int]) -> None:
    assert await _new_rows(world["op"], world["t"], mark) == []


async def _membership_id(world, person: str) -> uuid.UUID:
    return await world["op"].fetchval(
        "select id from public.memberships where tenant_id = $1 and user_id = $2",
        world["t"],
        world["people"][person]["id"],
    )


async def _assign(world, region: uuid.UUID, *, revoked: bool = False) -> uuid.UUID:
    return await world["op"].fetchval(
        "insert into public.user_assignments (tenant_id, user_id, scope_type, region_id,"
        " revoked_at) values ($1, $2, 'region', $3, $4) returning id",
        world["t"],
        world["people"]["field_supervisor"]["id"],
        region,
        datetime.now(UTC) if revoked else None,
    )
