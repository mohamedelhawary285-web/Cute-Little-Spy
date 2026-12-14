"""Ownership through the API (spec 001 T072; FR-028, FR-029, FR-030).

- `last_owner_protected` 409 surfaces on both `PATCH` and `DELETE`.
- `POST /members/transfer-ownership` promotes the recipient BEFORE demoting the
  caller, so the tenant has an owner at every instant. The proof is the
  single-owner case: the last-owner guard (`app.tg_membership_change_guard`)
  refuses any statement that leaves the tenant with no owner, so demoting the
  sole owner first would be refused with `P0001`. A transfer that succeeds
  from exactly one owner therefore cannot have passed through an ownerless
  state -- and afterwards exactly the recipient is owner and the predecessor
  is admin.
- Only an owner can transfer.

Committed, self-cleaning data under unique names, exactly as `test_members.py`
(the app opens its own connections and cannot see a rolled-back transaction).
"""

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
    """Tenant `a`: one owner, an admin, an analyst. Tenant `b`: one owner."""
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
            f"own-{label}-{tag}",
        )
        tenants.append(tid)
        return tid

    async def member(tid: uuid.UUID, role: str, label: str) -> dict[str, Any]:
        email = f"{label}-{tag}@ownership.example"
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
    people = {
        "owner": await member(a, "owner", "owner"),
        "admin": await member(a, "admin", "admin"),
        "analyst": await member(a, "analyst", "analyst"),
    }
    outsider = await member(b, "owner", "outsider")
    try:
        yield {"op": op, "a": a, "b": b, "people": people, "outsider": outsider}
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


async def _roles(op: asyncpg.Connection, tenant_id: Any) -> dict[uuid.UUID, str]:
    rows = await op.fetch(
        "select user_id, role::text from public.memberships where tenant_id = $1",
        tenant_id,
    )
    return {r["user_id"]: r["role"] for r in rows}


async def _audit_count(op: asyncpg.Connection, tenant_id: Any, action: str) -> int:
    return await op.fetchval(
        "select count(*) from public.audit_log where tenant_id = $1 and action = $2",
        tenant_id,
        action,
    )


# ---------------------------------------------------------------------------
# The last owner (FR-028)
# ---------------------------------------------------------------------------


async def test_last_owner_cannot_be_downgraded(
    api, world, token_factory, problem_json
) -> None:
    owner = world["people"]["owner"]
    r = await api.patch(
        f"/members/{owner['id']}",
        json={"role": "admin"},
        headers=_h(token_factory, owner, world["a"]),
    )
    problem_json(r, 409, "last_owner_protected", must_not_contain=[owner["email"]])
    assert (await _roles(world["op"], world["a"]))[owner["id"]] == "owner"
    assert await _audit_count(world["op"], world["a"], "membership.role_changed") == 0


async def test_last_owner_cannot_be_removed(
    api, world, token_factory, problem_json
) -> None:
    owner = world["people"]["owner"]
    r = await api.delete(
        f"/members/{owner['id']}", headers=_h(token_factory, owner, world["a"])
    )
    problem_json(r, 409, "last_owner_protected", must_not_contain=[owner["email"]])
    assert (await _roles(world["op"], world["a"]))[owner["id"]] == "owner"
    # The audit row is written before the delete; the refusal rolled it back.
    assert await _audit_count(world["op"], world["a"], "membership.removed") == 0


# ---------------------------------------------------------------------------
# Transfer: promote, then demote (FR-029)
# ---------------------------------------------------------------------------


async def test_transfer_promotes_before_demoting(api, world, token_factory) -> None:
    op, a = world["op"], world["a"]
    owner, recipient = world["people"]["owner"], world["people"]["analyst"]
    # Precondition that makes this a proof of ordering: exactly one owner.
    assert list((await _roles(op, a)).values()).count("owner") == 1

    r = await api.post(
        "/members/transfer-ownership",
        json={"to_user_id": str(recipient["id"])},
        headers=_h(token_factory, owner, a),
    )
    assert r.status_code == 204, r.text

    roles = await _roles(op, a)
    assert [uid for uid, role in roles.items() if role == "owner"] == [recipient["id"]]
    assert roles[owner["id"]] == "admin"
    assert roles[world["people"]["admin"]["id"]] == "admin"

    rows = await op.fetch(
        "select metadata::text as metadata, entity_type from public.audit_log"
        " where tenant_id = $1 and action = 'membership.ownership_transferred'",
        a,
    )
    assert len(rows) == 1
    assert rows[0]["entity_type"] == "membership"
    assert json.loads(rows[0]["metadata"]) == {
        "from_user_id": str(owner["id"]),
        "to_user_id": str(recipient["id"]),
    }

    # The predecessor is an admin now, so a second transfer is theirs no more.
    again = await api.post(
        "/members/transfer-ownership",
        json={"to_user_id": str(owner["id"])},
        headers=_h(token_factory, owner, a),
    )
    assert again.status_code == 403, again.text


@pytest.mark.parametrize("role", ("admin", "analyst"))
async def test_a_non_owner_cannot_transfer(
    api, world, token_factory, problem_json, role
) -> None:
    op, a = world["op"], world["a"]
    before = await _roles(op, a)
    r = await api.post(
        "/members/transfer-ownership",
        json={"to_user_id": str(world["people"][role]["id"])},
        headers=_h(token_factory, world["people"][role], a),
    )
    problem_json(r, 403, "forbidden")
    assert await _roles(op, a) == before
    assert await _audit_count(op, a, "membership.ownership_transferred") == 0


async def test_transfer_to_a_non_member_is_not_found(
    api, world, token_factory, problem_json
) -> None:
    op, a = world["op"], world["a"]
    before = await _roles(op, a)
    headers = _h(token_factory, world["people"]["owner"], a)
    secrets = [str(world["b"]), world["outsider"]["email"]]
    foreign = problem_json(
        await api.post(
            "/members/transfer-ownership",
            json={"to_user_id": str(world["outsider"]["id"])},
            headers=headers,
        ),
        404,
        "not_found",
        must_not_contain=secrets,
    )
    nobody = problem_json(
        await api.post(
            "/members/transfer-ownership",
            json={"to_user_id": str(uuid.uuid4())},
            headers=headers,
        ),
        404,
        "not_found",
        must_not_contain=secrets,
    )
    foreign.pop("instance")
    nobody.pop("instance")
    assert foreign == nobody
    assert await _roles(op, a) == before
    assert await _roles(op, world["b"]) == {world["outsider"]["id"]: "owner"}


async def test_transfer_to_oneself_is_refused(
    api, world, token_factory, problem_json
) -> None:
    owner = world["people"]["owner"]
    r = await api.post(
        "/members/transfer-ownership",
        json={"to_user_id": str(owner["id"])},
        headers=_h(token_factory, owner, world["a"]),
    )
    problem_json(r, 422, "validation_failed")
    assert (await _roles(world["op"], world["a"]))[owner["id"]] == "owner"
