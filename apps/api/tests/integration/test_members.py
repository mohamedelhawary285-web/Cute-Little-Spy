"""The members surface (spec 001 contracts/http-api.md §2.4 and §3; T064, T065).

- Role gating per the matrix, for all five roles: read is Owner, Admin and
  Analyst; every write is Owner or Admin.
- Cursor pagination (http-api §1): `limit` (1..200, default 50) and `cursor`.
- An admin can neither re-role nor remove an owner, nor make one (`forbidden`).
- A `user_id` of another tenant's member is `not_found` with a body identical
  to an unknown `user_id` (FR-003a).
- Exactly one audit row per change, in the change's transaction (FR-039).
- Spec 002 amends 001's "no email in any body" for the three reading roles:
  `GET /members` (and the `PATCH` answer) carry `email`, always present,
  null only when the account has none, never another tenant's address.
  Request bodies and the 204 answers still carry no address.
- Decision C1 (T067): `Member.assignment_count` is always present and never
  null: a Field Supervisor's current (not revoked) assignments, 0 for every
  other role.

The app opens its own `api_user` connections, so the data has to be committed:
every test builds its own tenants and users under unique names and removes the
tenants afterwards. Users the post-response security-event writer has recorded
(a refusal pins the account: ON DELETE RESTRICT) are left in place.
"""

from __future__ import annotations

import asyncio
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
        _assert_emails(r.json()["items"], _expected_emails(world))
        _no_foreign_email(r, world)
    else:
        problem_json(
            r,
            403,
            "forbidden",
            must_not_contain=[
                *[p["email"] for p in world["people"].values()],
                world["outsider"]["email"],
            ],
        )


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
    extras = [
        await world["member"](world["a"], "viewer", f"extra{i}") for i in range(3)
    ]
    headers = _h(token_factory, world["people"]["analyst"], world["a"])

    full = await api.get("/members", headers=headers)
    assert full.status_code == 200, full.text
    body = full.json()
    assert set(body) == {"items", "next_cursor"} and body["next_cursor"] is None
    assert len(body["items"]) == 8
    for item in body["items"]:
        assert set(item) == {
            "user_id",
            "role",
            "full_name",
            "created_at",
            "email",
            "assignment_count",
        }
    _assert_emails(body["items"], _expected_emails(world, *extras))
    _no_foreign_email(full, world)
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
# Email on the members read (spec 002; T069 API half, T071)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ("owner", "admin", "analyst"))
async def test_member_emails_present_correct_and_paginated(
    api, world, token_factory, role
) -> None:
    extras = [
        await world["member"](world["a"], "viewer", f"page{i}") for i in range(3)
    ]
    expected = _expected_emails(world, *extras)
    headers = _h(token_factory, world["people"][role], world["a"])

    pages: list[list[dict[str, Any]]] = []
    cursor: str | None = ""
    while cursor is not None:
        query = f"limit=3&cursor={cursor}" if cursor else "limit=3"
        page = await api.get(f"/members?{query}", headers=headers)
        assert page.status_code == 200, page.text
        assert set(page.json()) == {"items", "next_cursor"}
        pages.append(page.json()["items"])
        _assert_emails(pages[-1], expected)
        _no_foreign_email(page, world)
        cursor = page.json()["next_cursor"]
    assert len(pages) == 3
    # Page 2 is not a lesser read: addresses ride the cursor unchanged.
    assert pages[1], "expected a second page"
    _assert_emails(pages[1], expected)


async def test_member_email_is_null_only_when_the_account_has_none(
    api, world, token_factory
) -> None:
    no_email = await world["member"](world["a"], "viewer", "noemail")
    await world["op"].execute(
        "update auth.users set email = null where id = $1", no_email["id"]
    )
    r = await api.get(
        "/members",
        headers=_h(token_factory, world["people"]["owner"], world["a"]),
    )
    assert r.status_code == 200, r.text
    by_id = {item["user_id"]: item for item in r.json()["items"]}
    item = by_id[str(no_email["id"])]
    assert "email" in item and item["email"] is None, item
    for person in world["people"].values():
        assert by_id[str(person["id"])]["email"] == person["email"]
    _no_foreign_email(r, world)


async def test_reading_email_refused_roles_get_the_unchanged_403(
    api, world, token_factory, problem_json
) -> None:
    """Field Supervisor and Viewer: same 403 `forbidden` body as before 002,
    and no address of anyone's in it (the gate refuses before any join)."""
    bodies = []
    for role in ("field_supervisor", "viewer"):
        r = await api.get(
            "/members", headers=_h(token_factory, world["people"][role], world["a"])
        )
        bodies.append(
            problem_json(
                r,
                403,
                "forbidden",
                must_not_contain=[
                    *[p["email"] for p in world["people"].values()],
                    world["outsider"]["email"],
                    str(world["outsider"]["id"]),
                ],
            )
        )
    assert _comparable(bodies[0]) == _comparable(bodies[1])


# ---------------------------------------------------------------------------
# assignment_count (T067 decision C1, amending T071)
# ---------------------------------------------------------------------------


async def test_assignment_count_counts_current_rows_for_supervisors_only(
    api, world, token_factory
) -> None:
    """FS with 2 current + 1 revoked assignments reads 2 and everyone else 0;
    the field is present on the PATCH answer and on page 2 of the cursor walk,
    like `email`. Leaving the role ends the assignments, and coming back to it
    does not bring them back."""
    op, a = world["op"], world["a"]
    supervisor = world["people"]["field_supervisor"]
    analyst = world["people"]["analyst"]
    regions = [await _region(op, a, f"c1-{world['tag']}-{i}") for i in range(3)]
    await _grant(op, a, supervisor["id"], regions[0])
    await _grant(op, a, supervisor["id"], regions[1])
    await _grant(op, a, supervisor["id"], regions[2], revoked=True)

    headers = _h(token_factory, world["people"]["owner"], a)
    r = await api.get("/members", headers=headers)
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    _assert_assignment_count_present(items)
    by_id = {item["user_id"]: item for item in items}
    assert by_id[str(supervisor["id"])]["assignment_count"] == 2
    assert by_id[str(analyst["id"])]["assignment_count"] == 0
    for role, person in world["people"].items():
        if role != "field_supervisor":
            assert by_id[str(person["id"])]["assignment_count"] == 0, role

    # The PATCH answer is a Member read too: same-role PATCH on the supervisor
    # (no audit row, no guard change) carries the count, and re-roling the
    # Analyst carries their 0.
    patched = await api.patch(
        f"/members/{supervisor['id']}",
        json={"role": "field_supervisor"},
        headers=headers,
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["assignment_count"] == 2
    patched = await api.patch(
        f"/members/{analyst['id']}", json={"role": "viewer"}, headers=headers
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["assignment_count"] == 0

    # Page 2 is not a lesser read: walk with limit=3 and require the field
    # on every item of every page, the supervisor's 2 included.
    await world["member"](a, "viewer", "c1page")
    pages: list[list[dict[str, Any]]] = []
    cursor: str | None = ""
    while cursor is not None:
        query = f"limit=3&cursor={cursor}" if cursor else "limit=3"
        page = await api.get(f"/members?{query}", headers=headers)
        assert page.status_code == 200, page.text
        pages.append(page.json()["items"])
        _assert_assignment_count_present(pages[-1])
        cursor = page.json()["next_cursor"]
    assert len(pages) == 2
    walked = {item["user_id"]: item for page in pages for item in page}
    assert walked[str(supervisor["id"])]["assignment_count"] == 2

    for role in ("analyst", "field_supervisor"):
        patched = await api.patch(
            f"/members/{supervisor['id']}", json={"role": role}, headers=headers
        )
        assert patched.status_code == 200, patched.text
        assert patched.json()["assignment_count"] == 0, role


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
    assert set(r.json()) == {
        "user_id",
        "role",
        "full_name",
        "created_at",
        "email",
        "assignment_count",
    }
    # A non-supervisor's count is 0 by definition (C1), never null/absent.
    assert r.json()["assignment_count"] == 0
    # The PATCH answer is a Member read (002 http-api.md): the target's own
    # address, never the other tenant's.
    assert r.json()["email"] == world["people"]["analyst"]["email"]
    _no_foreign_email(r, world)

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


async def test_who_gives_up_their_reading_role_still_gets_their_address(
    api, world, token_factory
) -> None:
    admin = world["people"]["admin"]
    r = await api.patch(
        f"/members/{admin['id']}",
        json={"role": "viewer"},
        headers=_h(token_factory, admin, world["a"]),
    )
    assert r.status_code == 200, r.text
    assert (r.json()["role"], r.json()["email"]) == ("viewer", admin["email"])


async def test_a_change_from_an_old_page_is_a_conflict(
    api, world, token_factory, problem_json
) -> None:
    """Two administrators, one member (spec 002, edge cases): the second must
    see the current state first, so nothing of theirs is applied or audited."""
    op, a = world["op"], world["a"]
    url = f"/members/{world['people']['viewer']['id']}"
    owner = _h(token_factory, world["people"]["owner"], a)
    admin = _h(token_factory, world["people"]["admin"], a)

    seen = {"expected_role": "viewer"}
    r = await api.patch(url, json={"role": "analyst", **seen}, headers=owner)
    assert r.status_code == 200, r.text
    r = await api.patch(url, json={"role": "admin", **seen}, headers=admin)
    problem_json(r, 409, "conflict")
    problem_json(await api.delete(url, params=seen, headers=admin), 409, "conflict")
    role = "select role::text from public.memberships where tenant_id = $1 and user_id = $2"
    member = world["people"]["viewer"]["id"]
    assert await op.fetchval(role, a, member) == "analyst"
    assert len(await _audit_rows(op, a, "membership.role_changed")) == 1
    assert await _audit_rows(op, a, "membership.removed") == []

    r = await api.delete(url, params={"expected_role": "analyst"}, headers=admin)
    assert r.status_code == 204, r.text


@pytest.mark.parametrize("second", ("patch", "delete"))
async def test_of_two_changes_at_once_only_one_applies(
    api, world, token_factory, second
) -> None:
    op, a, member = world["op"], world["a"], world["people"]["viewer"]["id"]
    owner = _h(token_factory, world["people"]["owner"], a)
    admin = _h(token_factory, world["people"]["admin"], a)
    url, seen = f"/members/{member}", {"expected_role": "viewer"}

    # Both wait for the same row, so both have asked before either may change it.
    async with op.transaction():
        await op.execute(
            "select 1 from public.memberships"
            " where tenant_id = $1 and user_id = $2 for update",
            a,
            member,
        )
        asked = [
            asyncio.create_task(
                api.patch(url, json={"role": "analyst", **seen}, headers=owner)
            ),
            asyncio.create_task(
                api.patch(url, json={"role": "admin", **seen}, headers=admin)
                if second == "patch"
                else api.delete(url, params=seen, headers=admin)
            ),
        ]
        await asyncio.sleep(1)
        assert not any(t.done() for t in asked)
    codes = sorted(r.status_code for r in await asyncio.gather(*asked))

    # Who comes after a removal finds nobody: 404 instead of 409.
    assert codes in ([200, 409], [204, 404]), codes
    written = await _audit_rows(op, a, "membership.role_changed")
    written += await _audit_rows(op, a, "membership.removed")
    assert len(written) == 1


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
    # Reads only: an address is never accepted in a write body either.
    r = await api.patch(
        f"/members/{world['people']['viewer']['id']}",
        json={"role": "analyst", "email": world["people"]["viewer"]["email"]},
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
