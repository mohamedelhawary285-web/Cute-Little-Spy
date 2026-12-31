"""Shared fixtures for the member tests (spec 001 T064; spec 002 T067, T072).

The app opens its own `api_user` connections, so the data has to be committed:
every test builds its own tenants and users under unique names and removes the
tenants afterwards. Users the post-response security-event writer has recorded
(a refusal pins the account: ON DELETE RESTRICT) are left in place.
"""

from __future__ import annotations

import os
import uuid
from typing import Any

import asyncpg
import pytest

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)
ROLES = ("owner", "admin", "analyst", "field_supervisor", "viewer")


async def _create_user(op: asyncpg.Connection, email: str, name: str) -> uuid.UUID:
    uid = uuid.uuid4()
    await op.execute(
        """
        insert into auth.users (id, instance_id, aud, role, email, encrypted_password,
                                email_confirmed_at, created_at, updated_at,
                                raw_app_meta_data, raw_user_meta_data)
        values ($1, '00000000-0000-0000-0000-000000000000', 'authenticated',
                'authenticated', $2,
                '$2a$10$0000000000000000000000000000000000000000000000000000',
                now(), now(), now(), '{}', jsonb_build_object('full_name', $3::text))
        """,
        uid,
        email,
        name,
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
    """Tenant `a` with one member per role, and tenant `b` with its own owner."""
    from api.security import security_events

    tag = uuid.uuid4().hex[:12]
    op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    users: list[uuid.UUID] = []
    tenants: list[uuid.UUID] = []

    async def tenant(label: str) -> uuid.UUID:
        tid = await op.fetchval(
            """
            insert into public.tenants (name, slug, country, base_currency, default_locale, status)
            values ($1, $1, 'SA', 'SAR', 'en', 'active') returning id
            """,
            f"mb-{label}-{tag}",
        )
        tenants.append(tid)
        return tid

    async def member(tid: uuid.UUID, role: str, label: str) -> dict[str, Any]:
        email = f"{label}-{tag}@members.example"
        uid = await _create_user(op, email, f"{label.title()} {tag}")
        users.append(uid)
        await op.execute(
            "insert into public.memberships (tenant_id, user_id, role, created_by)"
            " values ($1, $2, $3::app.member_role, $2)",
            tid,
            uid,
            role,
        )
        return {"id": uid, "email": email}

    a = await tenant("a")
    b = await tenant("b")
    people = {role: await member(a, role, role.replace("_", "")) for role in ROLES}
    outsider = await member(b, "owner", "outsider")
    try:
        yield {
            "op": op,
            "a": a,
            "b": b,
            "people": people,
            "outsider": outsider,
            "member": member,
            "tag": tag,
        }
    finally:
        await security_events.drain()
        for tid in tenants:
            await op.execute("delete from public.tenants where id = $1", tid)
        await op.execute(
            """
            delete from auth.users u where u.id = any($1::uuid[])
               and not exists (select 1 from public.security_events s where s.actor_id = u.id)
               and not exists (select 1 from public.audit_log l where l.actor_id = u.id)
            """,
            users,
        )
        await op.close()


def _h(token_factory, person: dict[str, Any], tenant_id: Any) -> dict[str, str]:
    token = token_factory(user_id=person["id"], email=person["email"])
    return {"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant_id)}


async def _audit_rows(op: asyncpg.Connection, tenant_id: Any, action: str) -> list[Any]:
    return await op.fetch(
        "select entity_type, entity_id, metadata::text as metadata from public.audit_log"
        " where tenant_id = $1 and action = $2",
        tenant_id,
        action,
    )


def _no_foreign_email(response, world) -> None:
    """Another tenant's address (and id) never appears in a members body."""
    assert world["outsider"]["email"] not in response.text
    assert str(world["outsider"]["id"]) not in response.text


def _assert_emails(items: list[dict[str, Any]], expected: dict[str, Any]) -> None:
    """Every item carries `email`: the member's own address, or None.

    `expected` maps `str(user_id)` -> address (or None for an account with
    none). Field presence is asserted, not just value: an absent `email`
    key is a different wire state from `email: null` (spec 002).
    """
    for item in items:
        assert "email" in item, f"email absent (not null) in {item!r}"
        assert item["email"] == expected[item["user_id"]], item


def _expected_emails(world, *extra: dict[str, Any]) -> dict[str, Any]:
    people = [*world["people"].values(), *extra]
    return {str(p["id"]): p["email"] for p in people}


async def _region(op: asyncpg.Connection, tenant_id: Any, label: str) -> uuid.UUID:
    return await op.fetchval(
        "insert into public.regions (tenant_id, name_en, name_ar, country)"
        " values ($1, $2, $2, 'SA') returning id",
        tenant_id,
        label,
    )


async def _grant(
    op: asyncpg.Connection,
    tenant_id: Any,
    user_id: Any,
    region_id: Any,
    *,
    revoked: bool = False,
) -> uuid.UUID:
    return await op.fetchval(
        "insert into public.user_assignments"
        " (tenant_id, user_id, scope_type, region_id, revoked_at)"
        " values ($1, $2, 'region', $3, case when $4 then now() end) returning id",
        tenant_id,
        user_id,
        region_id,
        revoked,
    )


def _assert_assignment_count_present(items: list[dict[str, Any]]) -> None:
    """`assignment_count` rides every item: present, an int, never negative."""
    for item in items:
        assert "assignment_count" in item, f"assignment_count absent in {item!r}"
        assert isinstance(item["assignment_count"], int), item
        assert item["assignment_count"] >= 0, item


def _schema_refused(response) -> None:
    """A request-schema refusal: `validation_failed` problem+json with errors."""
    assert response.status_code == 422, response.text
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["type"] == "/problems/validation_failed" and body["errors"]


def _comparable(body: dict[str, Any]) -> dict[str, Any]:
    """A problem body minus `instance`, which is the per-request id."""
    return {k: v for k, v in body.items() if k != "instance"}
