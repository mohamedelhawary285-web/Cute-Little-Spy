"""The members surface (spec 001 contracts/http-api.md §2.4 and §3; T064, T065).

- Role gating per the matrix, for all five roles: read is Owner, Admin and
  Analyst; every write is Owner or Admin.
- Cursor pagination (http-api §1): `limit` (1..200, default 50) and `cursor`.
- An admin can neither re-role nor remove an owner, nor make one (`forbidden`).
- A `user_id` of another tenant's member is `not_found` with a body identical
  to an unknown `user_id` (FR-003a).
- Exactly one audit row per change, in the change's transaction (FR-039).
- No email address in any body.

The app opens its own `api_user` connections, so the data has to be committed:
every test builds its own tenants and users under unique names and removes the
tenants afterwards. Users the post-response security-event writer has recorded
(a refusal pins the account: ON DELETE RESTRICT) are left in place.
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


def _no_email(response, world) -> None:
    text = response.text
    assert "@" not in text, f"a body carries an email address: {text}"
    for person in [*world["people"].values(), world["outsider"]]:
        assert person["email"] not in text


def _schema_refused(response) -> None:
    """A request-schema refusal: `validation_failed` problem+json with errors."""
    assert response.status_code == 422, response.text
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["type"] == "/problems/validation_failed" and body["errors"]


# ---------------------------------------------------------------------------
# Role gating, all five roles (contract §3)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ROLES)
async def test_read_gate_per_role(
    api, world, token_factory, problem_json, role
) -> None:
    r = await api.get(
        "/members", headers=_h(token_factory, world["people"][role], world["a"])
    )
    if role in ("owner", "admin", "analyst"):
        assert r.status_code == 200, r.text
        _no_email(r, world)
    else:
        problem_json(r, 403, "forbidden")


@pytest.mark.parametrize("role", ("analyst", "field_supervisor", "viewer"))
async def test_write_gate_refuses_non_admins(
    api, world, token_factory, problem_json, role
) -> None:
    headers = _h(token_factory, world["people"][role], world["a"])
    target = world["people"]["viewer" if role != "viewer" else "analyst"]["id"]
    problem_json(
        await api.patch(
            f"/members/{target}", json={"role": "analyst"}, headers=headers
        ),
        403,
        "forbidden",
    )
    problem_json(
        await api.delete(f"/members/{target}", headers=headers), 403, "forbidden"
    )
    roles = await world["op"].fetch(
        "select user_id, role::text from public.memberships where tenant_id = $1",
        world["a"],
    )
    assert {r["user_id"]: r["role"] for r in roles} == {
        p["id"]: role for role, p in world["people"].items()
    }
    assert await _audit_rows(world["op"], world["a"], "membership.role_changed") == []
    assert await _audit_rows(world["op"], world["a"], "membership.removed") == []


# ---------------------------------------------------------------------------
# Listing and pagination
# ---------------------------------------------------------------------------


async def test_list_shape_and_pagination(api, world, token_factory) -> None:
    for i in range(3):
        await world["member"](world["a"], "viewer", f"extra{i}")
    headers = _h(token_factory, world["people"]["analyst"], world["a"])

    full = await api.get("/members", headers=headers)
    assert full.status_code == 200, full.text
    body = full.json()
    assert set(body) == {"items", "next_cursor"} and body["next_cursor"] is None
    assert len(body["items"]) == 8
    for item in body["items"]:
        assert set(item) == {"user_id", "role", "full_name", "created_at"}
    _no_email(full, world)
    expected = [i["user_id"] for i in body["items"]]

    seen: list[str] = []
    cursor: str | None = ""
    pages = 0
    while cursor is not None:
        query = f"limit=3&cursor={cursor}" if cursor else "limit=3"
        page = await api.get(f"/members?{query}", headers=headers)
        assert page.status_code == 200, page.text
        data = page.json()
        assert len(data["items"]) <= 3
        seen += [i["user_id"] for i in data["items"]]
        cursor = data["next_cursor"]
        pages += 1
    assert pages == 3
    assert seen == expected, "cursor paging skipped or repeated a member"

    # Only the acting tenant's members are listed.
    assert str(world["outsider"]["id"]) not in seen


@pytest.mark.parametrize(
    "query", ("limit=0", "limit=201", "limit=x", "cursor=not-a-cursor")
)
async def test_list_bounds_are_validated(api, world, token_factory, query) -> None:
    r = await api.get(
        f"/members?{query}",
        headers=_h(token_factory, world["people"]["owner"], world["a"]),
    )
    _schema_refused(r)


# ---------------------------------------------------------------------------
# Writes, and their audit rows
# ---------------------------------------------------------------------------


async def test_patch_changes_role_with_exactly_one_audit_row(
    api, world, token_factory
) -> None:
    op, a = world["op"], world["a"]
    target = world["people"]["analyst"]["id"]
    r = await api.patch(
        f"/members/{target}",
        json={"role": "viewer"},
        headers=_h(token_factory, world["people"]["admin"], a),
    )
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "viewer" and r.json()["user_id"] == str(target)
    assert set(r.json()) == {"user_id", "role", "full_name", "created_at"}
    _no_email(r, world)

    assert (
        await op.fetchval(
            "select role::text from public.memberships where tenant_id = $1 and user_id = $2",
            a,
            target,
        )
        == "viewer"
    )
    rows = await _audit_rows(op, a, "membership.role_changed")
    assert len(rows) == 1
    assert rows[0]["entity_type"] == "membership"
    assert json.loads(rows[0]["metadata"]) == {
        "user_id": str(target),
        "from_role": "analyst",
        "to_role": "viewer",
    }


async def test_patch_to_the_same_role_writes_no_audit_row(
    api, world, token_factory
) -> None:
    target = world["people"]["viewer"]["id"]
    r = await api.patch(
        f"/members/{target}",
        json={"role": "viewer"},
        headers=_h(token_factory, world["people"]["owner"], world["a"]),
    )
    assert r.status_code == 200, r.text
    assert await _audit_rows(world["op"], world["a"], "membership.role_changed") == []


async def test_delete_removes_with_exactly_one_audit_row(
    api, world, token_factory
) -> None:
    op, a = world["op"], world["a"]
    target = world["people"]["viewer"]["id"]
    r = await api.delete(
        f"/members/{target}", headers=_h(token_factory, world["people"]["admin"], a)
    )
    assert r.status_code == 204, r.text
    assert r.content == b""
    assert (
        await op.fetchval(
            "select count(*) from public.memberships where tenant_id = $1 and user_id = $2",
            a,
            target,
        )
        == 0
    )
    rows = await _audit_rows(op, a, "membership.removed")
    assert len(rows) == 1
    assert json.loads(rows[0]["metadata"]) == {"user_id": str(target), "role": "viewer"}


async def test_unknown_body_field_is_validation_failed(
    api, world, token_factory
) -> None:
    r = await api.patch(
        f"/members/{world['people']['viewer']['id']}",
        json={"role": "analyst", "tenant_id": str(world["b"])},
        headers=_h(token_factory, world["people"]["owner"], world["a"]),
    )
    _schema_refused(r)
    r = await api.patch(
        f"/members/{world['people']['viewer']['id']}",
        json={"role": "superuser"},
        headers=_h(token_factory, world["people"]["owner"], world["a"]),
    )
    _schema_refused(r)


# ---------------------------------------------------------------------------
# An admin acting on an owner (FR-030), through the database guard
# ---------------------------------------------------------------------------


async def test_admin_cannot_rerole_remove_or_create_an_owner(
    api, world, token_factory, problem_json
) -> None:
    op, a = world["op"], world["a"]
    headers = _h(token_factory, world["people"]["admin"], a)
    owner = world["people"]["owner"]["id"]

    problem_json(
        await api.patch(f"/members/{owner}", json={"role": "viewer"}, headers=headers),
        403,
        "forbidden",
    )
    problem_json(
        await api.delete(f"/members/{owner}", headers=headers), 403, "forbidden"
    )
    problem_json(
        await api.patch(
            f"/members/{world['people']['analyst']['id']}",
            json={"role": "owner"},
            headers=headers,
        ),
        403,
        "forbidden",
    )

    owners = await op.fetch(
        "select user_id from public.memberships where tenant_id = $1 and role = 'owner'",
        a,
    )
    assert [r["user_id"] for r in owners] == [owner]
    # The refusal rolled back the whole request: no audit row survives it.
    assert await _audit_rows(op, a, "membership.role_changed") == []
    assert await _audit_rows(op, a, "membership.removed") == []


# ---------------------------------------------------------------------------
# Another tenant's member is indistinguishable from nobody (FR-003a)
# ---------------------------------------------------------------------------


def _comparable(body: dict[str, Any]) -> dict[str, Any]:
    """A problem body minus `instance`, which is the per-request id."""
    return {k: v for k, v in body.items() if k != "instance"}


async def test_cross_tenant_user_id_is_not_found_like_an_unknown_one(
    api, world, token_factory, problem_json
) -> None:
    headers = _h(token_factory, world["people"]["owner"], world["a"])
    outsider = world["outsider"]["id"]
    unknown = uuid.uuid4()
    secrets = [str(world["b"]), world["outsider"]["email"], f"mb-b-{world['tag']}"]

    for call in (
        lambda uid: api.patch(
            f"/members/{uid}", json={"role": "viewer"}, headers=headers
        ),
        lambda uid: api.delete(f"/members/{uid}", headers=headers),
    ):
        foreign = problem_json(
            await call(outsider), 404, "not_found", must_not_contain=secrets
        )
        nobody = problem_json(
            await call(unknown), 404, "not_found", must_not_contain=secrets
        )
        assert _comparable(foreign) == _comparable(nobody)

    # And the other tenant's member is untouched.
    assert (
        await world["op"].fetchval(
            "select role::text from public.memberships where tenant_id = $1 and user_id = $2",
            world["b"],
            outsider,
        )
        == "owner"
    )
