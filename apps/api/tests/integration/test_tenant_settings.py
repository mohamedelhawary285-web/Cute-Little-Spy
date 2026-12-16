"""`PATCH /tenant` (spec 001 T047, contract §2.3, FR-039, FR-050).

* Owner and Admin may write; Analyst, Viewer and Field Supervisor get
  `forbidden` 403 and the tenant is unchanged.
* `status` and `slug`, and the auto-approval settings, are refused with
  `validation_failed` 422 naming the field -- never silently ignored.
* Every change writes exactly one `tenant.settings_changed` row carrying only
  the changed fields; a PATCH that changes nothing writes nothing.

The app opens its own connection, so the data is committed: each test builds
its own tenant and people under unique names and removes them afterwards.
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
ROLES = ("owner", "admin", "analyst", "viewer", "field_supervisor")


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
    """A fresh tenant with one member per role, removed afterwards."""
    tag = uuid.uuid4().hex[:12]
    op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    tenant = await op.fetchval(
        """
        insert into public.tenants (name, slug, country, base_currency, default_locale, status)
        values ($1, $1, 'SA', 'SAR', 'en', 'active') returning id
        """,
        f"ts-{tag}",
    )
    users: dict[str, uuid.UUID] = {}
    headers: dict[str, dict[str, str]] = {}
    for role in ROLES:
        email = f"{role.replace('_', '-')}-{tag}@settings.example"
        uid = await _create_user(op, email)
        users[role] = uid
        await op.execute(
            "insert into public.memberships (tenant_id, user_id, role, created_by)"
            " values ($1, $2, $3::app.member_role, $2)",
            tenant,
            uid,
            role,
        )
        token = token_factory(user_id=uid, email=email)
        headers[role] = {"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant)}
    try:
        yield {"op": op, "tenant": tenant, "tag": tag, "users": users, "h": headers}
    finally:
        from api.security import security_events

        await security_events.drain()
        # The cascade removes memberships, fx rates and the tenant's audit rows.
        await op.execute("delete from public.tenants where id = $1", tenant)
        # A refused caller is pinned by `security_events` (append-only,
        # RESTRICT on the actor), so only the unreferenced accounts can go.
        await op.execute(
            """
            delete from auth.users u where u.id = any($1::uuid[])
               and not exists (select 1 from public.security_events s
                                where s.actor_id = u.id)
            """,
            list(users.values()),
        )
        await op.close()


async def _audit_rows(world: dict[str, Any]) -> list[dict[str, Any]]:
    rows = await world["op"].fetch(
        """
        select action, entity_type, entity_id, actor_id, metadata
          from public.audit_log
         where tenant_id = $1 and action = 'tenant.settings_changed'
         order by id
        """,
        world["tenant"],
    )
    return [
        {**dict(r), "metadata": json.loads(r["metadata"])}
        if isinstance(r["metadata"], str)
        else dict(r)
        for r in rows
    ]


async def _tenant_row(world: dict[str, Any]) -> dict[str, Any]:
    row = await world["op"].fetchrow(
        "select name, slug, status::text as status, country, auto_approve_enabled"
        " from public.tenants where id = $1",
        world["tenant"],
    )
    return dict(row)


# ---------------------------------------------------------------------------
# A change writes exactly one audit row, carrying only what changed
# ---------------------------------------------------------------------------


async def test_owner_rename_writes_one_audit_row(api, world) -> None:
    new_name = f"Renamed {world['tag']}"
    r = await api.patch("/tenant", headers=world["h"]["owner"], json={"name": new_name})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["name"] == new_name
    assert body["role"] == "owner"

    # Same shape as GET.
    g = await api.get("/tenant", headers=world["h"]["owner"])
    assert g.status_code == 200, g.text
    assert g.json() == body

    rows = await _audit_rows(world)
    assert len(rows) == 1
    assert rows[0]["entity_type"] == "tenant"
    assert rows[0]["entity_id"] == world["tenant"]
    assert rows[0]["actor_id"] == world["users"]["owner"]
    assert rows[0]["metadata"] == {
        "before": {"name": f"ts-{world['tag']}"},
        "after": {"name": new_name},
    }


async def test_admin_multi_field_change_is_one_row_of_changed_fields(
    api, world
) -> None:
    patch = {
        "country": "AE",
        "default_locale": "ar",
        "timezone": "Asia/Dubai",
        "approved_edit_policy": "allow_with_audit",
        "ai_external_allowed": False,
        # Unchanged -- present in the body, absent from the audit row.
        "base_currency": "SAR",
    }
    r = await api.patch("/tenant", headers=world["h"]["admin"], json=patch)
    assert r.status_code == 200, r.text
    body = r.json()
    for key, value in patch.items():
        assert body[key] == value, key

    rows = await _audit_rows(world)
    assert len(rows) == 1
    assert rows[0]["actor_id"] == world["users"]["admin"]
    assert rows[0]["metadata"] == {
        "before": {
            "country": "SA",
            "default_locale": "en",
            "timezone": "Asia/Riyadh",
            "approved_edit_policy": "reopen_review",
            "ai_external_allowed": True,
        },
        "after": {
            "country": "AE",
            "default_locale": "ar",
            "timezone": "Asia/Dubai",
            "approved_edit_policy": "allow_with_audit",
            "ai_external_allowed": False,
        },
    }


async def test_base_currency_change_is_audited(api, world) -> None:
    r = await api.patch(
        "/tenant", headers=world["h"]["owner"], json={"base_currency": "AED"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["base_currency"] == "AED"
    rows = await _audit_rows(world)
    assert [row["metadata"] for row in rows] == [
        {"before": {"base_currency": "SAR"}, "after": {"base_currency": "AED"}}
    ]


async def test_a_no_op_patch_writes_nothing(api, world) -> None:
    same = {"name": f"ts-{world['tag']}", "country": "SA", "ai_external_allowed": True}
    r = await api.patch("/tenant", headers=world["h"]["owner"], json=same)
    assert r.status_code == 200, r.text
    assert r.json()["name"] == same["name"]

    empty = await api.patch("/tenant", headers=world["h"]["admin"], json={})
    assert empty.status_code == 200, empty.text

    assert await _audit_rows(world) == []


async def test_two_changes_write_two_rows(api, world) -> None:
    for name in ("First", "Second"):
        r = await api.patch("/tenant", headers=world["h"]["owner"], json={"name": name})
        assert r.status_code == 200, r.text
    rows = await _audit_rows(world)
    assert [row["metadata"]["after"] for row in rows] == [
        {"name": "First"},
        {"name": "Second"},
    ]


# ---------------------------------------------------------------------------
# Role gating
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ["analyst", "viewer", "field_supervisor"])
async def test_non_admin_roles_are_refused(api, world, role, problem_json) -> None:
    before = await _tenant_row(world)
    r = await api.patch("/tenant", headers=world["h"][role], json={"name": "Hijacked"})
    problem_json(r, 403, "forbidden")
    assert await _tenant_row(world) == before
    assert await _audit_rows(world) == []


async def test_a_suspended_tenant_cannot_be_patched(api, world, problem_json) -> None:
    await world["op"].execute(
        "update public.tenants set status = 'suspended' where id = $1", world["tenant"]
    )
    r = await api.patch("/tenant", headers=world["h"]["owner"], json={"name": "X"})
    problem_json(r, 423, "tenant_suspended")
    assert await _audit_rows(world) == []


# ---------------------------------------------------------------------------
# Read-only and unknown fields are refused, never ignored
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "suspended"),
        ("slug", "another-slug"),
    ],
)
async def test_read_only_fields_are_refused(
    api, world, field, value, problem_json
) -> None:
    """`status` and `slug` stay read-only BY DESIGN (FR-050).

    The three auto-approval settings LEFT this set in spec 005 (T024): they
    are accepted on the body now and written through
    `app.set_auto_approval` -- Owner-only, audited as their own action.
    `test_auto_approval_settings.py` holds their new contract, including
    the Admin refusal and the validation rules.
    """
    before = await _tenant_row(world)
    # Alongside a legitimate change: the whole request is refused, so the
    # legitimate part must not land either.
    r = await api.patch(
        "/tenant", headers=world["h"]["owner"], json={field: value, "name": "Partial"}
    )
    body = problem_json(r, 422, "validation_failed")
    assert body["errors"] == [{"field": field, "code": "read_only"}]
    assert await _tenant_row(world) == before
    assert await _audit_rows(world) == []


@pytest.mark.parametrize(
    "patch,field,code",
    [
        ({"colour": "red"}, "colour", "unknown_field"),
        ({"name": None}, "name", "invalid"),
        ({"name": "   "}, "name", "invalid"),
        ({"name": "x" * 201}, "name", "invalid"),
        ({"country": "sa"}, "country", "invalid"),
        ({"base_currency": "SARS"}, "base_currency", "invalid"),
        ({"default_locale": "fr"}, "default_locale", "invalid"),
        ({"approved_edit_policy": "anything"}, "approved_edit_policy", "invalid"),
        ({"ai_external_allowed": "yes"}, "ai_external_allowed", "invalid"),
        ({"timezone": "Mars/Olympus_Mons"}, "timezone", "invalid"),
    ],
)
async def test_invalid_values_are_validation_failed(
    api, world, patch, field, code, problem_json
) -> None:
    r = await api.patch("/tenant", headers=world["h"]["owner"], json=patch)
    body = problem_json(r, 422, "validation_failed")
    assert body["errors"] == [{"field": field, "code": code}]
    assert await _audit_rows(world) == []


async def test_a_body_that_is_not_an_object_is_validation_failed(
    api, world, problem_json
) -> None:
    for content in (b"not json", b"[1, 2]", b""):
        r = await api.patch(
            "/tenant",
            headers={**world["h"]["owner"], "Content-Type": "application/json"},
            content=content,
        )
        problem_json(r, 422, "validation_failed")


async def test_a_base_currency_with_a_conflicting_rate_is_refused(
    api, world, problem_json
) -> None:
    """The deferred fx-consistency trigger is fired inside the request, so a
    conflicting rate is a field error rather than a failure at commit."""
    await world["op"].execute(
        """
        insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method)
        values ($1, 'AED', 1.02, current_date, 'manual')
        """,
        world["tenant"],
    )
    r = await api.patch(
        "/tenant", headers=world["h"]["owner"], json={"base_currency": "AED"}
    )
    body = problem_json(r, 422, "validation_failed")
    assert body["errors"] == [{"field": "base_currency", "code": "invalid"}]
    assert (
        await world["op"].fetchval(
            "select base_currency from public.tenants where id = $1", world["tenant"]
        )
        == "SAR"
    )
    assert await _audit_rows(world) == []


async def test_viewer_reads_the_same_shape_patch_returns(api, world) -> None:
    patched = await api.patch("/tenant", headers=world["h"]["owner"], json={})
    read = await api.get("/tenant", headers=world["h"]["viewer"])
    assert read.status_code == 200, read.text
    assert set(read.json()) == set(patched.json())
    assert read.json()["role"] == "viewer"
