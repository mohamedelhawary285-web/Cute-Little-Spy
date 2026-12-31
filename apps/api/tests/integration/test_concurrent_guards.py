"""The two guards that must hold under concurrency (spec 001 T017, T071).

pgTAP runs in one session, so it can prove a guard sequentially but never that
two transactions racing past it leave the invariant intact. These tests open
two real sessions against the database, start both writes, and prove the second
one actually WAITED on the first -- it shows up in `pg_stat_activity` blocked
on a lock -- before the first commits. A test that merely ran the two writes
one after the other would pass against a guard with no lock at all.

- **T017 / FR-014**: two concurrent accepts of one invitation create exactly
  one membership; the loser gets the same `P0002` as every other failure.
- **T071 / FR-030 / SC-008**: two owners demoting themselves at once leave
  exactly one owner; the loser gets `P0001` (`last_owner_protected`).

The data has to be COMMITTED for a second session to see it, so each test
builds its own tenant and users under unique names and removes them after.
The sessions act as `authenticated` with JWT claims -- the same identity path
the API takes -- so the guards run untrusted, exactly as for a real caller.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import uuid
from typing import Any

import asyncpg
import pytest

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)
BLOCK_TIMEOUT_S = 10.0
ACCEPT = "select app.accept_invitation($1, 'New Member')"


async def _connect() -> asyncpg.Connection:
    return await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)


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


async def _act_as(conn: asyncpg.Connection, uid: uuid.UUID, email: str) -> None:
    """Inside an open transaction: become `authenticated` with these claims."""
    claims = json.dumps(
        {"sub": str(uid), "email": email, "role": "authenticated", "aal": "aal1"}
    )
    await conn.execute("select set_config('request.jwt.claims', $1, true)", claims)
    await conn.execute("set local role authenticated")


async def _wait_until_blocked(op: asyncpg.Connection, pid: int) -> None:
    """Return once `pid` is waiting on a lock; fail if it never does."""
    deadline = asyncio.get_running_loop().time() + BLOCK_TIMEOUT_S
    while asyncio.get_running_loop().time() < deadline:
        waiting = await op.fetchval(
            "select wait_event_type = 'Lock' from pg_stat_activity where pid = $1", pid
        )
        if waiting:
            return
        await asyncio.sleep(0.05)
    pytest.fail("the second session never blocked: the guard took no lock")


@pytest.fixture
async def world():
    """A fresh tenant, torn down afterwards with everything that hangs off it."""
    tag = uuid.uuid4().hex[:12]
    op = await _connect()
    created_users: list[uuid.UUID] = []
    tenant_id = await op.fetchval(
        """
        insert into public.tenants (name, slug, country, base_currency, default_locale, status)
        values ($1, $1, 'SA', 'SAR', 'en', 'active') returning id
        """,
        f"cc-{tag}",
    )

    async def user(prefix: str) -> tuple[uuid.UUID, str]:
        email = f"{prefix}-{tag}@concurrency.example"
        uid = await _create_user(op, email)
        created_users.append(uid)
        return uid, email

    try:
        yield {"op": op, "tenant": tenant_id, "user": user, "tag": tag}
    finally:
        # The tenant cascade removes memberships, invitations and its audit
        # rows (the append-only trigger exempts exactly that cascade).
        await op.execute("delete from public.tenants where id = $1", tenant_id)
        await op.execute(
            "delete from auth.users where id = any($1::uuid[])", created_users
        )
        await op.close()


async def test_two_concurrent_accepts_create_exactly_one_membership(world) -> None:
    op, tenant = world["op"], world["tenant"]
    owner, _ = await world["user"]("owner")
    invitee, invitee_email = await world["user"]("invitee")
    await op.execute(
        "insert into public.memberships (tenant_id, user_id, role, created_by) values ($1, $2, 'owner', $2)",
        tenant,
        owner,
    )
    token_hash = hashlib.sha256(f"token-{world['tag']}".encode()).digest()
    await op.execute(
        """
        insert into public.invitations (tenant_id, email, role, token_hash, expires_at, invited_by)
        values ($1, $2, 'analyst', $3, now() + interval '1 day', $4)
        """,
        tenant,
        invitee_email,
        token_hash,
        owner,
    )

    a, b = await _connect(), await _connect()
    try:
        ta, tb = a.transaction(), b.transaction()
        await ta.start()
        await tb.start()
        await _act_as(a, invitee, invitee_email)
        await _act_as(b, invitee, invitee_email)

        assert await a.fetchval(ACCEPT, token_hash) == tenant
        b_pid = await b.fetchval("select pg_backend_pid()")
        second = asyncio.create_task(b.fetchval(ACCEPT, token_hash))
        await _wait_until_blocked(op, b_pid)
        await ta.commit()

        with pytest.raises(asyncpg.PostgresError) as lost:
            await second
        assert lost.value.sqlstate == "P0002", lost.value
        await tb.rollback()
    finally:
        await a.close()
        await b.close()

    assert (
        await op.fetchval(
            "select count(*) from public.memberships where tenant_id = $1 and user_id = $2",
            tenant,
            invitee,
        )
        == 1
    )
    assert (
        await op.fetchval(
            "select count(*) from public.audit_log where tenant_id = $1 and action = 'invitation.accepted'",
            tenant,
        )
        == 1
    )


@pytest.mark.parametrize("like_the_address", [False, True])
async def test_two_invitations_at_once_keep_the_first_name(
    world, like_the_address
) -> None:
    """A saved name never changes, also when two teams are joined together."""
    op, tag = world["op"], world["tag"]
    invitee, email = await world["user"]("two-teams")
    first = email.split("@")[0] if like_the_address else "First Name"
    other = await op.fetchval(
        "insert into public.tenants (name, slug, country, base_currency)"
        " values ('Other', $1, 'SA', 'SAR') returning id",
        f"cc-other-{tag}",
    )
    hashes = [hashlib.sha256(f"{n}-{tag}".encode()).digest() for n in range(2)]
    for tenant, token_hash in zip((world["tenant"], other), hashes, strict=True):
        await op.execute(
            "insert into public.invitations (tenant_id, email, role, token_hash,"
            " expires_at) values ($1, $2, 'analyst', $3, now() + interval '1 day')",
            tenant,
            email,
            token_hash,
        )
    accept = "select app.accept_invitation($1, $2)"
    a, b = await _connect(), await _connect()
    try:
        ta, tb = a.transaction(), b.transaction()
        await ta.start()
        await tb.start()
        await _act_as(a, invitee, email)
        await _act_as(b, invitee, email)

        await a.fetchval(accept, hashes[0], first)
        b_pid = await b.fetchval("select pg_backend_pid()")
        second = asyncio.create_task(b.fetchval(accept, hashes[1], "Second Name"))
        await _wait_until_blocked(op, b_pid)
        await ta.commit()
        assert await second == other
        await tb.commit()
        saved = await op.fetchrow(
            "select p.full_name, u.raw_user_meta_data ->> 'full_name' as account"
            " from public.profiles p join auth.users u on u.id = p.user_id"
            " where p.user_id = $1",
            invitee,
        )
        assert tuple(saved) == (first, first)
    finally:
        await a.close()
        await b.close()
        await op.execute("delete from public.tenants where id = $1", other)


async def test_two_concurrent_owner_downgrades_leave_exactly_one_owner(world) -> None:
    op, tenant = world["op"], world["tenant"]
    o1, o1_email = await world["user"]("o1")
    o2, o2_email = await world["user"]("o2")
    for uid in (o1, o2):
        await op.execute(
            "insert into public.memberships (tenant_id, user_id, role, created_by) values ($1, $2, 'owner', $2)",
            tenant,
            uid,
        )

    demote = "update public.memberships set role = 'admin' where tenant_id = $1 and user_id = $2"
    a, b = await _connect(), await _connect()
    try:
        ta, tb = a.transaction(), b.transaction()
        await ta.start()
        await tb.start()
        await _act_as(a, o1, o1_email)
        await _act_as(b, o2, o2_email)

        # Each owner steps down. Seen alone, each is legal: two owners exist.
        assert await a.execute(demote, tenant, o1) == "UPDATE 1"
        b_pid = await b.fetchval("select pg_backend_pid()")
        second = asyncio.create_task(b.execute(demote, tenant, o2))
        await _wait_until_blocked(op, b_pid)
        await ta.commit()

        with pytest.raises(asyncpg.PostgresError) as lost:
            await second
        assert lost.value.sqlstate == "P0001", lost.value
        await tb.rollback()
    finally:
        await a.close()
        await b.close()

    owners: list[Any] = await op.fetch(
        "select user_id from public.memberships where tenant_id = $1 and role = 'owner'",
        tenant,
    )
    assert [r["user_id"] for r in owners] == [o2], "exactly one owner must remain"
