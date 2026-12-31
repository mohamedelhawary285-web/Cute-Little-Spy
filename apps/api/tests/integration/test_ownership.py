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
- A transfer emails the new and the previous owner, each in their own language
  (spec 002 T085; FR-049). Nothing else on this page sends an email, and an
  email that fails never undoes the transfer.

Committed, self-cleaning data under unique names, exactly as `test_members.py`
(the app opens its own connections and cannot see a rolled-back transaction).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import uuid
from typing import Any

import asyncpg
import httpx
import pytest
from _invitation_fixtures import MAIL_KEY, outbox  # noqa: F401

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
async def world(outbox):  # noqa: F811 -- no test here may reach a real email service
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
        return {"id": uid, "email": email, "name": f"{label.title()} {tag}"}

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


# ---------------------------------------------------------------------------
# The two emails (spec 002 T085; FR-049)
# ---------------------------------------------------------------------------


async def test_two_owners_who_change_each_other_get_a_conflict(
    api, world, token_factory, problem_json
) -> None:
    """Each request locks one member and waits for the other, so the database
    stops one of them. That is somebody else's change, not a fault of ours."""
    people = world["people"]
    lock = "select 1 from public.memberships where user_id = $1 for update"
    other = await asyncpg.connect(ADMIN_DSN)
    try:
        # Only the API's side looks for the deadlock, so it is the one stopped.
        await other.execute("set deadlock_timeout = '60s'")
        async with other.transaction():
            await other.execute(lock, people["owner"]["id"])
            asked = asyncio.create_task(
                _transfer(api, world, token_factory, people["analyst"]["id"])
            )
            # It has the analyst by the time it waits for the owner.
            pid = other.get_server_pid()
            waits = "select count(*) from pg_stat_activity where $1 = any(pg_blocking_pids(pid))"
            async with asyncio.timeout(20):
                while not await world["op"].fetchval(waits, pid):
                    await asyncio.sleep(0.05)
            await asyncio.wait_for(other.execute(lock, people["analyst"]["id"]), 20)
            r = await asked
    finally:
        await other.close()
    problem_json(r, 409, "conflict")
    role = "select role::text from public.memberships where tenant_id = $1 and user_id = $2"
    assert (
        await world["op"].fetchval(role, world["a"], people["owner"]["id"]) == "owner"
    )


async def _speaks(op: asyncpg.Connection, person: dict[str, Any], locale: str) -> None:
    await op.execute(
        "update public.profiles set locale = $2 where user_id = $1",
        person["id"],
        locale,
    )


async def _transfer(api, world, token_factory, to: Any, who: str = "owner") -> Any:
    return await api.post(
        "/members/transfer-ownership",
        json={"to_user_id": str(to)},
        headers=_h(token_factory, world["people"][who], world["a"]),
    )


@pytest.mark.parametrize(("new", "previous"), (("ar", "en"), ("en", "ar")))
async def test_both_people_get_an_email_in_their_own_language(
    api,
    world,
    token_factory,
    outbox,  # noqa: F811
    new,
    previous,
) -> None:
    op, people = world["op"], world["people"]
    owner, recipient = people["owner"], people["analyst"]
    await _speaks(op, recipient, new)
    await _speaks(op, owner, previous)
    r = await _transfer(api, world, token_factory, recipient["id"])
    assert r.status_code == 204, r.text

    sent = {m["to"][0]: m for m in await outbox.settled()}
    assert len(outbox.messages) == 2
    assert set(sent) == {recipient["email"], owner["email"]}
    team = await op.fetchval(
        "select name from public.tenants where id = $1", world["a"]
    )
    when = {"en": "Riyadh time", "ar": "بتوقيت الرياض"}
    for person, locale in ((recipient, new), (owner, previous)):
        message = sent[person["email"]]
        assert f'lang="{locale}"' in message["html"]
        assert team in message["subject"]
        for part in (message["html"], message["text"]):
            assert team in part and recipient["name"] in part
            assert person is owner or owner["name"] in part
            assert when[locale] in part
            assert "http://" not in part and "https://" not in part, "no link"
    # Each is told their own side of it.
    assert sent[recipient["email"]]["subject"] != sent[owner["email"]]["subject"]


async def test_the_previous_owner_is_told_who_can_undo_it(
    api,
    world,
    token_factory,
    outbox,  # noqa: F811
) -> None:
    """Only the new Owner, unless the team has another Owner."""
    op, people = world["op"], world["people"]
    only = "Only they can make you the Owner again."
    assert (
        await _transfer(api, world, token_factory, people["analyst"]["id"])
    ).status_code == 204
    texts = {m["to"][0]: m["text"] for m in await outbox.settled()}
    assert only in texts[people["owner"]["email"]]

    outbox.requests.clear()
    await op.execute(
        "update public.memberships set role = 'owner' where tenant_id = $1 and user_id = $2",
        world["a"],
        people["owner"]["id"],
    )
    # Now `analyst` is an Owner too, and stays one.
    assert (
        await _transfer(api, world, token_factory, people["admin"]["id"])
    ).status_code == 204
    texts = {m["to"][0]: m["text"] for m in await outbox.settled()}
    assert set(texts) == {people["owner"]["email"], people["admin"]["email"]}
    assert only not in texts[people["owner"]["email"]]


async def test_a_person_without_a_profile_is_named_by_their_address(
    api,
    world,
    token_factory,
    outbox,  # noqa: F811
) -> None:
    recipient = world["people"]["analyst"]
    await world["op"].execute(
        "delete from public.profiles where user_id = $1",
        recipient["id"],
    )
    assert (
        await _transfer(api, world, token_factory, recipient["id"])
    ).status_code == 204
    texts = {m["to"][0]: m["text"] for m in await outbox.settled()}
    assert recipient["email"] in texts[world["people"]["owner"]["email"]]


async def test_a_refused_transfer_sends_nothing(
    api,
    world,
    token_factory,
    outbox,  # noqa: F811
) -> None:
    people = world["people"]
    for to, who, status in (
        (people["analyst"]["id"], "admin", 403),
        (world["outsider"]["id"], "owner", 404),
        (uuid.uuid4(), "owner", 404),
        (people["owner"]["id"], "owner", 422),
    ):
        r = await _transfer(api, world, token_factory, to, who)
        assert r.status_code == status, r.text
    assert await outbox.settled() == []


async def test_a_role_change_and_a_removal_send_nothing(
    api,
    world,
    token_factory,
    outbox,  # noqa: F811
) -> None:
    people = world["people"]
    headers = _h(token_factory, people["owner"], world["a"])
    # Even to Owner: that adds one, it does not hand anything over.
    for role in ("viewer", "owner"):
        r = await api.patch(
            f"/members/{people['analyst']['id']}", json={"role": role}, headers=headers
        )
        assert r.status_code == 200, r.text
    r = await api.delete(f"/members/{people['admin']['id']}", headers=headers)
    assert r.status_code == 204, r.text
    assert await outbox.settled() == []


@pytest.mark.parametrize("failure", ("refused", "unreachable"))
async def test_a_failed_email_leaves_the_transfer_in_place(
    api,
    world,
    token_factory,
    outbox,  # noqa: F811
    caplog,
    failure,
) -> None:
    op, people = world["op"], world["people"]

    def answer(request: httpx.Request) -> httpx.Response:
        if failure == "unreachable":
            raise httpx.ConnectError("no route", request=request)
        return httpx.Response(500, json={"message": people["owner"]["email"]})

    outbox.answer = answer
    with caplog.at_level(logging.WARNING, logger="api.mail"):
        r = await _transfer(api, world, token_factory, people["analyst"]["id"])
        assert r.status_code == 204, r.text
        # One failure does not keep the other email from being tried.
        assert len(await outbox.settled()) == 2
    roles = await _roles(op, world["a"])
    assert roles[people["analyst"]["id"]] == "owner"
    assert roles[people["owner"]["id"]] == "admin"
    # Recorded for the operator: which team, and nobody's address or name.
    lines = [r.getMessage() for r in caplog.records if r.name == "api.mail"]
    assert len(lines) == 2
    assert all(str(world["a"]) in line for line in lines)
    for secret in (
        MAIL_KEY,
        *(p[k] for p in people.values() for k in ("email", "name")),
    ):
        assert secret not in caplog.text
