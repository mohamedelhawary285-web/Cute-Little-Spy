"""Shared fixtures for the audit log tests (spec 001 T075; spec 002 T092)."""

from __future__ import annotations

import json
import os
import uuid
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


async def _csv(api, headers, **params):
    r = await api.get("/audit-log", headers=headers, params={"format": "csv", **params})
    assert r.status_code == 200, r.text
    return r
