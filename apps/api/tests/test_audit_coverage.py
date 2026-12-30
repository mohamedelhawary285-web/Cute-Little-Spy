"""Audit coverage across every spec 001 write path (T076; FR-039, FR-042).

FR-039: every change to a membership, a role, a region, an assignment, a
tenant setting or a tenant's status writes EXACTLY ONE audit row, in the same
transaction as the change. Each test below takes a mark of the tenant's trail
(row count and highest id) through an operator connection, makes one change,
and asserts the trail grew by exactly the rows the change owes -- with the
expected `action`, `entity_type`, `entity_id` and actor -- and that every
action seen is a member of the closed registry (`is_audit_action`).

A refused change writes NOTHING: the request's one transaction rolls the audit
row back together with the change it would have recorded.

Changes with no API route in this wave are driven through the SQL path the
product uses, as the operator; each such test names its path in its docstring.

FR-042: `GET /audit-log?format=csv`, parsed with `csv`, equals the JSON pages
for the same filters, field by field.

The data is committed (the app opens its own `api_user` connections), under a
uuid-suffixed tenant and users. Teardown drains the security-event writer,
deletes the tenants (the audit cascade is the one delete the append-only
trigger admits), and deletes only the users no `security_events` row pins.
"""

from __future__ import annotations

import csv
import io
import json
import os
import secrets
import uuid
from datetime import UTC, datetime, timedelta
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


# ---------------------------------------------------------------------------
# Tenant settings and tenant status
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["owner", "admin"])
async def test_patch_tenant_writes_one_row(api, world, token_factory, role) -> None:
    person = world["people"][role]
    mark = await _mark(world["op"], world["t"])
    r = await api.patch(
        "/tenant",
        headers=_h(token_factory, person, world["t"]),
        json={"name": f"renamed-{world['tag']}"},
    )
    assert r.status_code == 200, r.text
    row = await _exactly_one(
        world, mark, "tenant.settings_changed", "tenant", world["t"], person["id"]
    )
    assert json.loads(row["metadata"]) == {
        "before": {"name": f"ac-{world['tag']}"},
        "after": {"name": f"renamed-{world['tag']}"},
    }


@pytest.mark.parametrize(
    ("role", "body", "status"),
    [
        ("analyst", {"name": "x"}, 403),
        ("viewer", {"name": "x"}, 403),
        ("field_supervisor", {"name": "x"}, 403),
        ("owner", {"status": "suspended"}, 422),
        ("owner", {"slug": "taken"}, 422),
        ("owner", {"timezone": "Not/AZone"}, 422),
        ("owner", {"name": None}, 422),
    ],
)
async def test_refused_patch_tenant_writes_nothing(
    api, world, token_factory, role, body, status
) -> None:
    mark = await _mark(world["op"], world["t"])
    r = await api.patch(
        "/tenant",
        headers=_h(token_factory, world["people"][role], world["t"]),
        json=body,
    )
    assert r.status_code == status, r.text
    await _nothing(world, mark)


async def test_patch_tenant_that_changes_nothing_writes_nothing(
    api, world, token_factory
) -> None:
    mark = await _mark(world["op"], world["t"])
    r = await api.patch(
        "/tenant",
        headers=_h(token_factory, world["people"]["owner"], world["t"]),
        json={"name": f"ac-{world['tag']}"},
    )
    assert r.status_code == 200, r.text
    await _nothing(world, mark)


async def test_tenant_status_change_writes_one_row(api, world, token_factory) -> None:
    """Operator path (no API route: status is read-only on PATCH /tenant, FR-050,
    and `/platform/*` is not in this wave): in ONE operator transaction,
    `update public.tenants set status = 'suspended'` and
    `audit.write(t, 'tenant.suspended', 'tenant', t, ..., 'system')`. The
    update fires every trigger on `tenants`; none may add a second row.

    Then a suspended tenant refuses PATCH /tenant (423) and writes nothing."""
    op, t = world["op"], world["t"]
    mark = await _mark(op, t)
    async with op.transaction():
        await op.execute(
            "update public.tenants set status = 'suspended' where id = $1", t
        )
        await op.execute(
            "select audit.write($1, 'tenant.suspended', 'tenant', $1, $2::jsonb,"
            " 'system'::app.actor_type, null)",
            t,
            json.dumps({"from": "active", "to": "suspended"}),
        )
    await _exactly_one(world, mark, "tenant.suspended", "tenant", t, None, "system")
    assert await op.fetchval(
        "select status::text from public.tenants where id = $1", t
    ) == ("suspended")

    mark = await _mark(op, t)
    r = await api.patch(
        "/tenant",
        headers=_h(token_factory, world["people"]["owner"], t),
        json={"name": "while-suspended"},
    )
    assert r.status_code == 423, r.text
    await _nothing(world, mark)


# ---------------------------------------------------------------------------
# Memberships and roles
# ---------------------------------------------------------------------------


async def test_membership_creation_writes_one_row(world) -> None:
    """The SQL path of `POST /invitations/accept`: the
    operator files an invitation, then the invitee calls
    `app.accept_invitation(token_hash)` as `authenticated` with their own
    claims -- the one function that creates a membership. It writes
    `invitation.accepted` and nothing else."""
    op, t = world["op"], world["t"]
    invitee = await world["new_user"]("invitee")
    token_hash = secrets.token_bytes(32)
    invitation = await op.fetchval(
        "insert into public.invitations (tenant_id, email, role, token_hash, invited_by,"
        " expires_at) values ($1, $2, 'analyst', $3, $4, now() + interval '1 day')"
        " returning id",
        t,
        invitee["email"],
        token_hash,
        world["people"]["owner"]["id"],
    )
    mark = await _mark(op, t)
    async with op.transaction():
        await op.execute(
            "select set_config('request.jwt.claims', $1, true)",
            json.dumps({"sub": str(invitee["id"]), "role": "authenticated"}),
        )
        await op.execute("set local role authenticated")
        assert (
            await op.fetchval(
                "select app.accept_invitation($1, 'New Member')", token_hash
            )
            == t
        )
    await _exactly_one(
        world, mark, "invitation.accepted", "invitation", invitation, invitee["id"]
    )
    assert (
        await op.fetchval(
            "select role::text from public.memberships where tenant_id = $1 and user_id = $2",
            t,
            invitee["id"],
        )
        == "analyst"
    )


@pytest.mark.parametrize("actor", ["owner", "admin"])
async def test_invitation_create_resend_revoke_each_write_one_row(
    api, world, token_factory, monkeypatch, actor
) -> None:
    """One row per change, on the invitation it made or ended: sending again
    names the NEW invitation, and the old one in `replaces`."""
    from api import mail

    monkeypatch.delenv("RESEND_API_KEY", raising=False)  # nothing leaves here
    person = world["people"][actor]
    h = _h(token_factory, person, world["t"])
    op, t = world["op"], world["t"]

    async def one(mark, action: str, entity: str) -> dict[str, Any]:
        await mail.drain()  # saving the email's outcome owes no row
        row = await _exactly_one(
            world, mark, action, "invitation", uuid.UUID(entity), person["id"]
        )
        return json.loads(row["metadata"])

    mark = await _mark(op, t)
    r = await api.post(
        "/invitations",
        headers=h,
        json={
            "email": f"invited-{world['tag']}@audit-coverage.example",
            "role": "field_supervisor",
            "pending_assignments": [
                {"scope_type": "region", "region_id": str(world["root"])}
            ],
        },
    )
    assert r.status_code == 201, r.text
    first = r.json()["id"]
    about = {"role": "field_supervisor", "regions": 1}
    assert await one(mark, "invitation.created", first) == about

    mark = await _mark(op, t)
    r = await api.post(f"/invitations/{first}/resend", headers=h)
    assert r.status_code == 201, r.text
    second = r.json()["id"]
    assert await one(mark, "invitation.resent", second) == {**about, "replaces": first}

    mark = await _mark(op, t)
    r = await api.delete(f"/invitations/{second}", headers=h)
    assert r.status_code == 204, r.text
    assert await one(mark, "invitation.revoked", second) == {"role": "field_supervisor"}


async def test_refused_invitation_change_writes_nothing(
    api, world, token_factory
) -> None:
    people = world["people"]
    invited = {"email": f"no-{world['tag']}@audit-coverage.example", "role": "viewer"}
    mark = await _mark(world["op"], world["t"])
    for who, method, path, body, status in (
        ("viewer", "POST", "/invitations", invited, 403),
        ("admin", "POST", "/invitations", {**invited, "role": "owner"}, 403),
        (
            "owner",
            "POST",
            "/invitations",
            {**invited, "email": people["viewer"]["email"]},
            409,
        ),
        ("owner", "POST", f"/invitations/{uuid.uuid4()}/resend", None, 404),
        ("owner", "DELETE", f"/invitations/{uuid.uuid4()}", None, 404),
    ):
        r = await api.request(
            method,
            path,
            headers=_h(token_factory, people[who], world["t"]),
            json=body,
        )
        assert r.status_code == status, r.text
    await _nothing(world, mark)


@pytest.mark.parametrize("actor", ["owner", "admin"])
async def test_role_change_writes_one_row(api, world, token_factory, actor) -> None:
    mark = await _mark(world["op"], world["t"])
    viewer = world["people"]["viewer"]["id"]
    r = await api.patch(
        f"/members/{viewer}",
        headers=_h(token_factory, world["people"][actor], world["t"]),
        json={"role": "analyst"},
    )
    assert r.status_code == 200, r.text
    row = await _exactly_one(
        world,
        mark,
        "membership.role_changed",
        "membership",
        await _membership_id(world, "viewer"),
        world["people"][actor]["id"],
    )
    assert json.loads(row["metadata"]) == {
        "user_id": str(viewer),
        "from_role": "viewer",
        "to_role": "analyst",
    }


async def test_leaving_field_supervisor_audits_role_and_each_withdrawal(
    api, world, token_factory
) -> None:
    """PATCH /members re-roles the supervisor; the withdrawal itself is the DB
    trigger `app.tg_withdraw_assignments_on_role_change` (0049), fired by that
    same UPDATE in the request's transaction. One `membership.role_changed`
    for the role, one `assignment.revoked` per LIVE assignment withdrawn (two
    here), none for the one already revoked."""
    live = {await _assign(world, world["root"]), await _assign(world, world["child"])}
    await _assign(world, world["root"], revoked=True)
    owner = world["people"]["owner"]["id"]
    mark = await _mark(world["op"], world["t"])
    r = await api.patch(
        f"/members/{world['people']['field_supervisor']['id']}",
        headers=_h(token_factory, world["people"]["owner"], world["t"]),
        json={"role": "viewer"},
    )
    assert r.status_code == 200, r.text
    rows = await _new_rows(world["op"], world["t"], mark)
    assert sorted(r["action"] for r in rows) == [
        "assignment.revoked",
        "assignment.revoked",
        "membership.role_changed",
    ]
    assert all(r["actor_id"] == owner and r["actor_type"] == "user" for r in rows)
    role_row = next(r for r in rows if r["action"] == "membership.role_changed")
    assert role_row["entity_id"] == await _membership_id(world, "field_supervisor")
    withdrawn = [r for r in rows if r["action"] == "assignment.revoked"]
    assert {r["entity_id"] for r in withdrawn} == live
    # The trigger and the routes both name the table, so one filter finds all.
    assert {r["entity_type"] for r in withdrawn} == {"user_assignment"}


@pytest.mark.parametrize("actor", ["owner", "admin"])
async def test_remove_member_writes_one_row(api, world, token_factory, actor) -> None:
    membership = await _membership_id(world, "analyst")
    mark = await _mark(world["op"], world["t"])
    r = await api.delete(
        f"/members/{world['people']['analyst']['id']}",
        headers=_h(token_factory, world["people"][actor], world["t"]),
    )
    assert r.status_code == 204, r.text
    await _exactly_one(
        world,
        mark,
        "membership.removed",
        "membership",
        membership,
        world["people"][actor]["id"],
    )


async def test_transfer_ownership_writes_one_row(api, world, token_factory) -> None:
    """Promote-then-demote is two role updates but ONE change: one row."""
    owner, admin = world["people"]["owner"]["id"], world["people"]["admin"]["id"]
    mark = await _mark(world["op"], world["t"])
    r = await api.post(
        "/members/transfer-ownership",
        headers=_h(token_factory, world["people"]["owner"], world["t"]),
        json={"to_user_id": str(admin)},
    )
    assert r.status_code == 204, r.text
    row = await _exactly_one(
        world,
        mark,
        "membership.ownership_transferred",
        "membership",
        await _membership_id(world, "admin"),
        owner,
    )
    assert json.loads(row["metadata"]) == {
        "from_user_id": str(owner),
        "to_user_id": str(admin),
    }


@pytest.mark.parametrize(
    ("actor", "method", "target", "body", "status"),
    [
        ("owner", "delete", "owner", None, 409),  # the last owner
        ("owner", "patch", "owner", {"role": "admin"}, 409),  # the last owner
        ("admin", "patch", "owner", {"role": "viewer"}, 403),
        ("admin", "delete", "owner", None, 403),
        ("admin", "patch", "viewer", {"role": "owner"}, 403),
        ("analyst", "patch", "viewer", {"role": "admin"}, 403),
        ("viewer", "delete", "analyst", None, 403),
        ("owner", "patch", None, {"role": "viewer"}, 404),
        ("admin", "transfer", "viewer", None, 403),
        ("owner", "transfer", "owner", None, 422),
        ("owner", "transfer", None, None, 404),
    ],
)
async def test_refused_membership_change_writes_nothing(
    api, world, token_factory, actor, method, target, body, status
) -> None:
    uid = world["people"][target]["id"] if target else uuid.uuid4()
    h = _h(token_factory, world["people"][actor], world["t"])
    mark = await _mark(world["op"], world["t"])
    if method == "transfer":
        r = await api.post(
            "/members/transfer-ownership", headers=h, json={"to_user_id": str(uid)}
        )
    elif method == "patch":
        r = await api.patch(f"/members/{uid}", headers=h, json=body)
    else:
        r = await api.delete(f"/members/{uid}", headers=h)
    assert r.status_code == status, r.text
    await _nothing(world, mark)


# ---------------------------------------------------------------------------
# Regions
# ---------------------------------------------------------------------------


async def test_region_create_update_delete_each_write_one_row(
    api, world, token_factory
) -> None:
    admin = world["people"]["admin"]
    h = _h(token_factory, admin, world["t"])

    mark = await _mark(world["op"], world["t"])
    r = await api.post(
        "/regions",
        headers=h,
        json={
            "name_en": f"new-{world['tag']}",
            "name_ar": "جديد",
            "parent_region_id": str(world["root"]),
            "country": "SA",
        },
    )
    assert r.status_code == 201, r.text
    rid = uuid.UUID(r.json()["id"])
    await _exactly_one(world, mark, "region.created", "region", rid, admin["id"])

    for patch in ({"name_en": f"renamed-{world['tag']}"}, {"parent_region_id": None}):
        mark = await _mark(world["op"], world["t"])
        r = await api.patch(f"/regions/{rid}", headers=h, json=patch)
        assert r.status_code == 200, r.text
        await _exactly_one(world, mark, "region.updated", "region", rid, admin["id"])

    mark = await _mark(world["op"], world["t"])
    r = await api.delete(f"/regions/{rid}", headers=h)
    assert r.status_code == 204, r.text
    await _exactly_one(world, mark, "region.deleted", "region", rid, admin["id"])


async def test_refused_region_change_writes_nothing(api, world, token_factory) -> None:
    owner = _h(token_factory, world["people"]["owner"], world["t"])
    root, child = world["root"], world["child"]
    attempts = [
        (owner, "delete", f"/regions/{root}", None, 409),  # has a child
        (owner, "patch", f"/regions/{root}", {"parent_region_id": str(child)}, 422),
        (
            owner,
            "patch",
            f"/regions/{root}",
            {"parent_region_id": str(uuid.uuid4())},
            422,
        ),
        (owner, "patch", f"/regions/{uuid.uuid4()}", {"name_en": "x"}, 404),
        (owner, "post", "/regions", {"name_en": "only-english", "country": "SA"}, 422),
    ]
    for role in ("analyst", "viewer", "field_supervisor"):
        h = _h(token_factory, world["people"][role], world["t"])
        attempts += [
            (
                h,
                "post",
                "/regions",
                {"name_en": "a", "name_ar": "b", "country": "SA"},
                403,
            ),
            (h, "patch", f"/regions/{child}", {"name_en": "x"}, 403),
            (h, "delete", f"/regions/{child}", None, 403),
        ]
    for h, method, path, body, status in attempts:
        mark = await _mark(world["op"], world["t"])
        kwargs = {"json": body} if body is not None else {}
        r = await api.request(method.upper(), path, headers=h, **kwargs)
        assert r.status_code == status, (method, path, r.text)
        await _nothing(world, mark)


# ---------------------------------------------------------------------------
# Assignments
# ---------------------------------------------------------------------------


async def test_assignment_grant_and_revoke_each_write_one_row(
    api, world, token_factory
) -> None:
    owner = world["people"]["owner"]
    h = _h(token_factory, owner, world["t"])
    mark = await _mark(world["op"], world["t"])
    r = await api.post(
        "/assignments",
        headers=h,
        json={
            "user_id": str(world["people"]["field_supervisor"]["id"]),
            "scope_type": "region",
            "region_id": str(world["child"]),
        },
    )
    assert r.status_code == 201, r.text
    aid = uuid.UUID(r.json()["id"])
    await _exactly_one(
        world, mark, "assignment.granted", "user_assignment", aid, owner["id"]
    )

    mark = await _mark(world["op"], world["t"])
    assert (await api.delete(f"/assignments/{aid}", headers=h)).status_code == 204
    await _exactly_one(
        world, mark, "assignment.revoked", "user_assignment", aid, owner["id"]
    )

    # Revoking again changes nothing, so it writes nothing.
    mark = await _mark(world["op"], world["t"])
    assert (await api.delete(f"/assignments/{aid}", headers=h)).status_code == 204
    await _nothing(world, mark)


async def test_refused_assignment_change_writes_nothing(
    api, world, token_factory
) -> None:
    owner = _h(token_factory, world["people"]["owner"], world["t"])
    supervisor = str(world["people"]["field_supervisor"]["id"])
    live = await _assign(world, world["root"])
    attempts = [
        (
            owner,
            "post",
            {
                "user_id": supervisor,
                "scope_type": "location",
                "location_id": str(uuid.uuid4()),
            },
            422,
        ),
        (
            owner,
            "post",
            {
                "user_id": str(world["people"]["viewer"]["id"]),
                "scope_type": "region",
                "region_id": str(world["root"]),
            },
            422,
        ),
        (owner, "delete", uuid.uuid4(), 404),
    ]
    for role in ("analyst", "viewer", "field_supervisor"):
        h = _h(token_factory, world["people"][role], world["t"])
        attempts += [
            (
                h,
                "post",
                {
                    "user_id": supervisor,
                    "scope_type": "region",
                    "region_id": str(world["root"]),
                },
                403,
            ),
            (h, "delete", live, 403),
        ]
    for h, method, arg, status in attempts:
        mark = await _mark(world["op"], world["t"])
        if method == "post":
            r = await api.post("/assignments", headers=h, json=arg)
        else:
            r = await api.delete(f"/assignments/{arg}", headers=h)
        assert r.status_code == status, (method, arg, r.text)
        await _nothing(world, mark)


# ---------------------------------------------------------------------------
# CSV export round trip (FR-042)
# ---------------------------------------------------------------------------


async def _json_pages(api, headers, filters: dict[str, str]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    cursor: str | None = None
    while True:
        params: dict[str, Any] = {**filters, "limit": 2}
        if cursor:
            params["cursor"] = cursor
        r = await api.get("/audit-log", headers=headers, params=params)
        assert r.status_code == 200, r.text
        page = r.json()
        items += page["items"]
        cursor = page["next_cursor"]
        if cursor is None:
            return items


def _expected_cell(column: str, value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if column == "metadata":
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    else:
        text = str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


async def test_csv_export_round_trips_to_the_json_pages(
    api, world, token_factory
) -> None:
    """Real API-driven rows, including three written in one transaction (same
    `created_at`), so the JSON keyset pages must break ties by id."""
    owner = _h(token_factory, world["people"]["owner"], world["t"])
    await _assign(world, world["root"])
    await _assign(world, world["child"])
    changes = [
        api.patch(
            "/tenant", headers=owner, json={"name": f"csv, \"q\"-{world['tag']}"}
        ),
        api.patch(
            f"/members/{world['people']['field_supervisor']['id']}",
            headers=owner,
            json={"role": "viewer"},
        ),
        api.post(
            "/regions",
            headers=owner,
            json={"name_en": "=SUM(A1)", "name_ar": "شمال\nجنوب", "country": "SA"},
        ),
        api.delete(f"/members/{world['people']['analyst']['id']}", headers=owner),
    ]
    for change in changes:
        r = await change
        assert r.status_code < 300, r.text

    start = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    assert (await _mark(world["op"], world["t"]))[0] >= 6
    for filters in (
        {},
        {"action": "assignment.revoked"},
        {"entity_type": "membership"},
        {"entity_id": str(world["t"])},
        {"from": start},
    ):
        # Counted each time: every download adds an entry of its own.
        total = (await _mark(world["op"], world["t"]))[0]
        items = await _json_pages(api, owner, filters)
        r = await api.get(
            "/audit-log", headers=owner, params={**filters, "format": "csv"}
        )
        assert r.status_code == 200, r.text
        raw = r.content
        assert raw.startswith(b"\xef\xbb\xbf")
        rows = list(csv.reader(io.StringIO(raw[3:].decode("utf-8"), newline="")))
        assert rows[0] == COLUMNS
        assert len(rows) - 1 == len(items), filters
        if not filters or "from" in filters:
            assert len(items) == total
        assert items, filters
        for item, row in zip(items, rows[1:], strict=True):
            assert is_audit_action(item["action"])
            for column, cell in zip(COLUMNS, row, strict=True):
                assert cell == _expected_cell(column, item[column]), (column, cell)
            assert json.loads(row[COLUMNS.index("metadata")]) == item["metadata"]
