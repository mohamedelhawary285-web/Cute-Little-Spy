"""An erased person's still-valid token is refused on the next request
(spec 001 FR-045a; migration 0052).

Erasure bans the account and deletes its sessions, which stops sign-in and
refresh -- but an access token already issued is verified locally until it
expires, and the person's memberships are kept for the audit trail. The API
must therefore treat the erased caller as a non-member at once, not when the
token runs out. The same token is used before and after the erasure, so the
only thing that changed is the erasure itself.

The data is committed (the app opens its own connection), so the test builds
its own tenant and user under unique names and removes them afterwards.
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


@pytest.fixture
async def member():
    tag = uuid.uuid4().hex[:12]
    email = f"erased-{tag}@erasure.example"
    uid = uuid.uuid4()
    op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    tenant = await op.fetchval(
        """
        insert into public.tenants (name, slug, country, base_currency, default_locale, status)
        values ($1, $1, 'SA', 'SAR', 'en', 'active') returning id
        """,
        f"er-{tag}",
    )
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
    await op.execute(
        "insert into public.memberships (tenant_id, user_id, role, created_by)"
        " values ($1, $2, 'admin', $2)",
        tenant,
        uid,
    )
    try:
        yield {"op": op, "tenant": tenant, "uid": uid, "email": email}
    finally:
        # The tenant cascade removes its memberships and tenant audit rows.
        # The account itself STAYS, and must: the refused request after the
        # erasure is recorded in `security_events` (append-only, RESTRICT on
        # the actor), and an erased account is retained by design (FR-045a).
        # It holds only the placeholder address, so nothing personal is left.
        from api.security import security_events

        await security_events.drain()
        await op.execute("delete from public.tenants where id = $1", tenant)
        referenced = await op.fetchval(
            "select exists (select 1 from public.security_events where actor_id = $1)",
            uid,
        )
        if not referenced:
            await op.execute("delete from auth.users where id = $1", uid)
        await op.close()


async def test_an_erased_persons_unexpired_token_is_refused(
    api, member, token_factory, problem_json
) -> None:
    token = token_factory(user_id=member["uid"], email=member["email"])
    headers = {"Authorization": f"Bearer {token}", "X-Tenant-Id": str(member["tenant"])}

    before = await api.get("/tenant", headers=headers)
    assert before.status_code == 200, before.text
    assert before.json()["role"] == "admin"

    await member["op"].execute("select app.erase_person($1)", member["uid"])

    after = await api.get("/tenant", headers=headers)
    problem_json(after, 403, "tenant_not_member", must_not_contain=[member["email"]])

    # The refusal is recorded (FR-046a), after the response, naming the tenant.
    from api.security import security_events

    await security_events.drain()
    kinds = await member["op"].fetch(
        "select kind from public.security_events where actor_id = $1 and target_tenant_id = $2",
        member["uid"],
        member["tenant"],
    )
    assert [r["kind"] for r in kinds] == ["not_a_member"]
