"""`GET /me` and `PATCH /me` (spec 001 T051, contract §2.3, FR-011, FR-007).

* Both need a token and NO `X-Tenant-Id`.
* Every membership is listed with its tenant's status, suspended included, so
  the client can render the suspension message (FR-011).
* No email address is ever returned.
* `PATCH` writes `full_name`, `locale`, `theme`, `last_tenant_id`; the last
  must name a tenant the caller belongs to.

The data is committed (the app opens its own connection), so each test builds
its own tenants and person under unique names and removes them afterwards.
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
async def person(token_factory):
    """One person: Admin of an active tenant, Viewer of a suspended one, and a
    stranger to a third."""
    tag = uuid.uuid4().hex[:12]
    email = f"me-{tag}@me.example"
    uid = uuid.uuid4()
    op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    tenants: dict[str, uuid.UUID] = {}
    for key, status in (
        ("active", "active"),
        ("dormant", "suspended"),
        ("other", "active"),
    ):
        tenants[key] = await op.fetchval(
            """
            insert into public.tenants (name, slug, country, base_currency, default_locale, status)
            values ($1, $1, 'SA', 'SAR', 'en', $2::app.tenant_status) returning id
            """,
            f"me-{key}-{tag}",
            status,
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
    for key, role in (("active", "admin"), ("dormant", "viewer")):
        await op.execute(
            "insert into public.memberships (tenant_id, user_id, role, created_by)"
            " values ($1, $2, $3::app.member_role, $2)",
            tenants[key],
            uid,
            role,
        )
    token = token_factory(user_id=uid, email=email)
    try:
        yield {
            "op": op,
            "uid": uid,
            "email": email,
            "tag": tag,
            "tenants": tenants,
            "h": {"Authorization": f"Bearer {token}"},
        }
    finally:
        from api.security import security_events

        await security_events.drain()
        await op.execute(
            "delete from public.tenants where id = any($1::uuid[])",
            list(tenants.values()),
        )
        referenced = await op.fetchval(
            "select exists (select 1 from public.security_events where actor_id = $1)",
            uid,
        )
        if not referenced:
            await op.execute("delete from auth.users where id = $1", uid)
        await op.close()


def _strings(node: Any):
    if isinstance(node, dict):
        for key, value in node.items():
            yield str(key)
            yield from _strings(value)
    elif isinstance(node, list):
        for item in node:
            yield from _strings(item)
    elif node is not None:
        yield str(node)


async def test_get_me_needs_no_tenant_header(api, person) -> None:
    r = await api.get("/me", headers=person["h"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["user_id"] == str(person["uid"])
    assert set(body) == {
        "user_id",
        "full_name",
        "locale",
        "theme",
        "last_tenant_id",
        "memberships",
    }
    assert body["locale"] in ("en", "ar")
    assert body["theme"] in ("dark", "light")


async def test_get_me_lists_every_membership_with_status(api, person) -> None:
    r = await api.get("/me", headers=person["h"])
    assert r.status_code == 200, r.text
    by_tenant = {m["tenant_id"]: m for m in r.json()["memberships"]}
    t = person["tenants"]
    assert set(by_tenant) == {str(t["active"]), str(t["dormant"])}
    assert by_tenant[str(t["active"])] == {
        "tenant_id": str(t["active"]),
        "tenant_name": f"me-active-{person['tag']}",
        "tenant_slug": f"me-active-{person['tag']}",
        "tenant_status": "active",
        "role": "admin",
    }
    # The suspended tenant is listed, with its status (FR-011).
    assert by_tenant[str(t["dormant"])]["tenant_status"] == "suspended"
    assert by_tenant[str(t["dormant"])]["role"] == "viewer"


async def test_get_me_never_returns_an_email(api, person) -> None:
    r = await api.get("/me", headers=person["h"])
    assert r.status_code == 200, r.text
    assert not any(person["email"] in s for s in _strings(r.json()))
    assert not any("@" in s for s in _strings(r.json()))


async def test_get_me_ignores_a_tenant_header(api, person) -> None:
    """/me is not a tenant route: even a header naming a tenant the caller is
    not a member of changes nothing."""
    r = await api.get(
        "/me",
        headers={**person["h"], "X-Tenant-Id": str(person["tenants"]["other"])},
    )
    assert r.status_code == 200, r.text
    assert len(r.json()["memberships"]) == 2


async def test_me_without_a_token_is_unauthenticated(api, problem_json) -> None:
    problem_json(await api.get("/me"), 401, "unauthenticated")
    problem_json(
        await api.patch("/me", json={"theme": "light"}), 401, "unauthenticated"
    )


async def test_dual_role_seed_user_shows_both_roles(
    api, token_factory, seeded_dual
) -> None:
    token = token_factory(user_id=seeded_dual["uid"])
    r = await api.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    roles = {m["tenant_slug"]: m["role"] for m in r.json()["memberships"]}
    assert roles.get("acme") == "analyst"
    assert roles.get("globex") == "viewer"


@pytest.fixture
async def seeded_dual() -> dict[str, Any]:
    op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        uid = await op.fetchval(
            "select id from auth.users where email = 'dual@acme.example'"
        )
    finally:
        await op.close()
    if uid is None:
        pytest.skip("seed user dual@acme.example is absent")
    return {"uid": uid}


# ---------------------------------------------------------------------------
# PATCH /me
# ---------------------------------------------------------------------------


async def test_patch_me_writes_the_profile(api, person) -> None:
    patch = {
        "full_name": f"Updated {person['tag']}",
        "locale": "ar",
        "theme": "light",
        "last_tenant_id": str(person["tenants"]["active"]),
    }
    r = await api.patch("/me", headers=person["h"], json=patch)
    assert r.status_code == 200, r.text
    body = r.json()
    for key, value in patch.items():
        assert body[key] == value, key
    assert len(body["memberships"]) == 2

    row = await person["op"].fetchrow(
        "select full_name, locale, theme, last_tenant_id from public.profiles"
        " where user_id = $1",
        person["uid"],
    )
    assert dict(row) == {**patch, "last_tenant_id": person["tenants"]["active"]}

    # GET agrees.
    assert (await api.get("/me", headers=person["h"])).json() == body


async def test_patch_me_strips_and_accepts_a_partial_body(api, person) -> None:
    r = await api.patch("/me", headers=person["h"], json={"full_name": "  Padded  "})
    assert r.status_code == 200, r.text
    assert r.json()["full_name"] == "Padded"
    empty = await api.patch("/me", headers=person["h"], json={})
    assert empty.status_code == 200, empty.text
    assert empty.json()["full_name"] == "Padded"


async def test_last_tenant_may_be_a_suspended_membership_and_cleared(
    api, person
) -> None:
    dormant = str(person["tenants"]["dormant"])
    r = await api.patch("/me", headers=person["h"], json={"last_tenant_id": dormant})
    assert r.status_code == 200, r.text
    assert r.json()["last_tenant_id"] == dormant

    cleared = await api.patch("/me", headers=person["h"], json={"last_tenant_id": None})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["last_tenant_id"] is None


@pytest.mark.parametrize("which", ["other", "nonexistent"])
async def test_last_tenant_must_be_a_membership(
    api, person, which, problem_json
) -> None:
    """A tenant the caller does not belong to and one that does not exist get
    the identical answer, so the field cannot be used to probe (FR-010)."""
    target = person["tenants"]["other"] if which == "other" else uuid.uuid4()
    r = await api.patch(
        "/me", headers=person["h"], json={"last_tenant_id": str(target)}
    )
    body = problem_json(r, 422, "validation_failed", must_not_contain=[str(target)])
    assert body["errors"] == [{"field": "last_tenant_id", "code": "not_a_member"}]
    assert (
        await person["op"].fetchval(
            "select last_tenant_id from public.profiles where user_id = $1",
            person["uid"],
        )
        is None
    )


@pytest.mark.parametrize(
    "patch,field,code",
    [
        ({"full_name": None}, "full_name", "invalid"),
        ({"full_name": ""}, "full_name", "invalid"),
        ({"full_name": "x" * 201}, "full_name", "invalid"),
        ({"locale": "fr"}, "locale", "invalid"),
        ({"locale": None}, "locale", "invalid"),
        ({"theme": "blue"}, "theme", "invalid"),
        ({"last_tenant_id": "not-a-uuid"}, "last_tenant_id", "invalid"),
        ({"email": "someone@example.com"}, "email", "unknown_field"),
        ({"user_id": str(uuid.uuid4())}, "user_id", "read_only"),
        ({"erased_at": "2026-01-01T00:00:00Z"}, "erased_at", "read_only"),
    ],
)
async def test_invalid_patch_is_validation_failed(
    api, person, patch, field, code, problem_json
) -> None:
    before = await person["op"].fetchrow(
        "select * from public.profiles where user_id = $1", person["uid"]
    )
    # Alongside a valid change, which must not land either: the whole request
    # is refused.
    extra = {"locale": "ar"} if field != "locale" else {"theme": "light"}
    r = await api.patch("/me", headers=person["h"], json={**patch, **extra})
    body = problem_json(r, 422, "validation_failed")
    assert body["errors"] == [{"field": field, "code": code}]
    after = await person["op"].fetchrow(
        "select * from public.profiles where user_id = $1", person["uid"]
    )
    assert dict(after) == dict(before)


async def test_an_oversized_body_is_refused_without_being_buffered(
    api, person, problem_json
) -> None:
    """Over the cap, refused as `payload_too_large` -- by its declared length,
    and while streaming when no length is declared (chunked)."""
    big = b'{"full_name": "' + b"x" * (64 * 1024) + b'"}'
    declared = await api.patch(
        "/me", headers={**person["h"], "Content-Type": "application/json"}, content=big
    )
    problem_json(declared, 413, "payload_too_large")

    async def chunks():
        for i in range(0, len(big), 4096):
            yield big[i : i + 4096]

    streamed = await api.patch(
        "/me",
        headers={**person["h"], "Content-Type": "application/json"},
        content=chunks(),
    )
    problem_json(streamed, 413, "payload_too_large")
