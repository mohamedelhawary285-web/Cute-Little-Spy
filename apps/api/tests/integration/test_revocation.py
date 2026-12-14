"""Revocation takes effect on the NEXT request (spec 001 T050; FR-008, FR-009,
FR-012, SC-003).

A role change, a membership removal and a tenant suspension each change the
very next response -- with no sign-out, no new token and no TTL to wait out.
Each test holds ONE token and ONE app instance from start to finish and makes
the change through a separate administrative connection, so the only thing
that differs between the two requests is the database. That is also the proof
that the acting-tenant dependency reads the database on every request: any
cache of membership or role, of any lifetime, would answer the second request
from the first one's facts and fail these tests.

The data is committed (the app opens its own connection), so each test builds
its own tenant and people under unique names and removes them afterwards.
"""

from __future__ import annotations

import os
import uuid

import asyncpg
import pytest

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


@pytest.fixture
async def world(token_factory):
    """A tenant with an Owner (so the subject is never the last owner) and the
    subject, an Admin, holding one token for the whole test."""
    tag = uuid.uuid4().hex[:12]
    op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    tenant = await op.fetchval(
        """
        insert into public.tenants (name, slug, country, base_currency, default_locale, status)
        values ($1, $1, 'SA', 'SAR', 'en', 'active') returning id
        """,
        f"rv-{tag}",
    )
    owner = await _create_user(op, f"owner-{tag}@revocation.example")
    subject_email = f"subject-{tag}@revocation.example"
    subject = await _create_user(op, subject_email)
    for uid, role in ((owner, "owner"), (subject, "admin")):
        await op.execute(
            "insert into public.memberships (tenant_id, user_id, role, created_by)"
            " values ($1, $2, $3::app.member_role, $2)",
            tenant,
            uid,
            role,
        )
    token = token_factory(user_id=subject, email=subject_email)
    try:
        yield {
            "op": op,
            "tenant": tenant,
            "subject": subject,
            "email": subject_email,
            "auth": {"Authorization": f"Bearer {token}"},
            "h": {"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant)},
        }
    finally:
        from api.security import security_events

        await security_events.drain()
        await op.execute("delete from public.tenants where id = $1", tenant)
        await op.execute(
            """
            delete from auth.users u where u.id = any($1::uuid[])
               and not exists (select 1 from public.security_events s
                                where s.actor_id = u.id)
            """,
            [owner, subject],
        )
        await op.close()


async def _set_role(world, role: str) -> None:
    await world["op"].execute(
        "update public.memberships set role = $3::app.member_role"
        " where tenant_id = $1 and user_id = $2",
        world["tenant"],
        world["subject"],
        role,
    )


async def test_a_role_change_applies_to_the_next_request(
    api, world, problem_json
) -> None:
    before = await api.patch("/tenant", headers=world["h"], json={})
    assert before.status_code == 200, before.text
    assert before.json()["role"] == "admin"

    await _set_role(world, "viewer")

    # Same token, same app, no sign-out: the write is refused at once ...
    problem_json(
        await api.patch("/tenant", headers=world["h"], json={"name": "Blocked"}),
        403,
        "forbidden",
    )
    # ... and the read reports the new role.
    read = await api.get("/tenant", headers=world["h"])
    assert read.status_code == 200, read.text
    assert read.json()["role"] == "viewer"

    # A demotion to a role outside the read gate is equally immediate.
    await _set_role(world, "field_supervisor")
    problem_json(await api.get("/tenant", headers=world["h"]), 403, "forbidden")


async def test_membership_removal_applies_to_the_next_request(
    api, world, problem_json
) -> None:
    assert (await api.get("/tenant", headers=world["h"])).status_code == 200

    await world["op"].execute(
        "delete from public.memberships where tenant_id = $1 and user_id = $2",
        world["tenant"],
        world["subject"],
    )

    problem_json(
        await api.get("/tenant", headers=world["h"]),
        403,
        "tenant_not_member",
        must_not_contain=[str(world["tenant"]), world["email"]],
    )
    # /me no longer lists it either.
    me = await api.get("/me", headers=world["auth"])
    assert me.status_code == 200, me.text
    assert me.json()["memberships"] == []


async def test_tenant_suspension_applies_to_the_next_request(
    api, world, problem_json
) -> None:
    assert (await api.get("/tenant", headers=world["h"])).status_code == 200

    await world["op"].execute(
        "update public.tenants set status = 'suspended' where id = $1", world["tenant"]
    )

    problem_json(await api.get("/tenant", headers=world["h"]), 423, "tenant_suspended")
    problem_json(
        await api.patch("/tenant", headers=world["h"], json={"name": "X"}),
        423,
        "tenant_suspended",
    )
    # Still listed on /me, with its status, so the client can say why (FR-011).
    me = await api.get("/me", headers=world["auth"])
    assert me.status_code == 200, me.text
    assert [(m["tenant_id"], m["tenant_status"]) for m in me.json()["memberships"]] == [
        (str(world["tenant"]), "suspended")
    ]

    # Reinstatement is just as immediate.
    await world["op"].execute(
        "update public.tenants set status = 'active' where id = $1", world["tenant"]
    )
    assert (await api.get("/tenant", headers=world["h"])).status_code == 200


async def test_the_acting_tenant_is_read_from_the_database_every_request(
    api, world, problem_json
) -> None:
    """Flip the membership back and forth under one token and one app: every
    response must track the database at that instant. A cache of any lifetime
    would return a stale answer for at least one step of this sequence."""
    steps = [
        ("viewer", 200, "viewer"),
        ("admin", 200, "admin"),
        ("analyst", 200, "analyst"),
        ("field_supervisor", 403, None),
        ("owner", 200, "owner"),
        (None, 403, None),  # removed
        ("viewer", 200, "viewer"),  # re-added
    ]
    for role, status, expected_role in steps:
        if role is None:
            await world["op"].execute(
                "delete from public.memberships where tenant_id = $1 and user_id = $2",
                world["tenant"],
                world["subject"],
            )
        else:
            await world["op"].execute(
                """
                insert into public.memberships (tenant_id, user_id, role, created_by)
                values ($1, $2, $3::app.member_role, $2)
                on conflict (tenant_id, user_id) do update set role = excluded.role
                """,
                world["tenant"],
                world["subject"],
                role,
            )
        r = await api.get("/tenant", headers=world["h"])
        assert r.status_code == status, (role, r.text)
        if expected_role is not None:
            assert r.json()["role"] == expected_role
        elif role is None:
            problem_json(r, 403, "tenant_not_member")
        else:
            problem_json(r, 403, "forbidden")
