"""The five invitation operations are declared, not built (spec 001 T059, §2.8).

Each answers `501` with an RFC 9457 `about:blank` problem until spec `002`,
and each is published in the OpenAPI document with its final request shape --
so the frontend and the generated client can be written against it now. The
token never appears in a response schema.

Runs against the committed seed (`owner@acme.example` in `acme`); nothing is
written, because a 501 changes nothing.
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

OPERATIONS = [
    ("get", "/invitations"),
    ("post", "/invitations"),
    ("post", "/invitations/{id}/resend"),
    ("delete", "/invitations/{id}"),
    ("post", "/invitations/accept"),
]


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
async def owner(token_factory) -> dict[str, str]:
    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        uid = await conn.fetchval(
            "select id from auth.users where email = 'owner@acme.example'"
        )
        acme = await conn.fetchval("select id from public.tenants where slug = 'acme'")
    finally:
        await conn.close()
    token = token_factory(user_id=uid, email="owner@acme.example")
    return {"Authorization": f"Bearer {token}", "X-Tenant-Id": str(acme)}


def _assert_501(r) -> None:
    assert r.status_code == 501, r.text
    assert r.headers["content-type"].startswith("application/problem+json")
    body = r.json()
    assert body["type"] == "about:blank"
    assert body["status"] == 501
    assert body["title"] == "Not Implemented"
    assert "instance" in body


async def test_list_is_501(api, owner) -> None:
    _assert_501(await api.get("/invitations", headers=owner))


async def test_create_is_501(api, owner) -> None:
    r = await api.post(
        "/invitations",
        headers=owner,
        json={
            "email": "new.person@acme.example",
            "role": "field_supervisor",
            "pending_assignments": [
                {"scope_type": "region", "region_id": str(uuid.uuid4())}
            ],
        },
    )
    _assert_501(r)


async def test_resend_is_501(api, owner) -> None:
    _assert_501(await api.post(f"/invitations/{uuid.uuid4()}/resend", headers=owner))


async def test_revoke_is_501(api, owner) -> None:
    _assert_501(await api.delete(f"/invitations/{uuid.uuid4()}", headers=owner))


async def test_accept_is_501_signed_out_and_without_a_tenant(api) -> None:
    # D39 call 1 is made with no session and no X-Tenant-Id.
    _assert_501(await api.post("/invitations/accept", json={"token": "t" * 43}))


async def test_accept_is_501_signed_in(api, owner) -> None:
    headers = {"Authorization": owner["Authorization"]}
    _assert_501(
        await api.post("/invitations/accept", headers=headers, json={"token": "t" * 43})
    )


async def test_accept_still_refuses_a_bad_token(api, problem_json) -> None:
    r = await api.post(
        "/invitations/accept",
        headers={"Authorization": "Bearer not-a-jwt"},
        json={"token": "t" * 43},
    )
    problem_json(r, 401, "unauthenticated")


async def test_management_is_owner_and_admin_only(
    api, token_factory, problem_json
) -> None:
    """The role gate runs before the 501: a Viewer learns nothing more."""
    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        uid = await conn.fetchval(
            "select id from auth.users where email = 'viewer@acme.example'"
        )
        acme = await conn.fetchval("select id from public.tenants where slug = 'acme'")
    finally:
        await conn.close()
    headers = {
        "Authorization": f"Bearer {token_factory(user_id=uid, email='viewer@acme.example')}",
        "X-Tenant-Id": str(acme),
    }
    problem_json(await api.get("/invitations", headers=headers), 403, "forbidden")


# ---------------------------------------------------------------------------
# The published shapes
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def document() -> dict[str, Any]:
    from api.main import create_app

    return create_app().openapi()


def _resolve(doc: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    ref = schema.get("$ref")
    if ref:
        return doc["components"]["schemas"][ref.rsplit("/", 1)[-1]]
    return schema


@pytest.mark.parametrize(("method", "path"), OPERATIONS)
def test_operation_is_published_stable_with_a_501(document, method, path) -> None:
    operation = document["paths"][path][method]
    assert operation["x-contract-status"] == "stable"
    assert "501" in operation["responses"]


@pytest.mark.parametrize(
    ("path", "required"),
    [("/invitations", {"email", "role"}), ("/invitations/accept", {"token"})],
)
def test_request_schemas_are_published(document, path, required) -> None:
    operation = document["paths"][path]["post"]
    body = operation["requestBody"]
    assert body["required"] is True
    schema = _resolve(document, body["content"]["application/json"]["schema"])
    assert required <= set(schema["required"])
    assert schema.get("additionalProperties") is False


def test_create_request_carries_role_and_pending_assignments(document) -> None:
    schema = _resolve(
        document,
        document["paths"]["/invitations"]["post"]["requestBody"]["content"][
            "application/json"
        ]["schema"],
    )
    assert set(schema["properties"]) == {"email", "role", "pending_assignments"}
    role = _resolve(document, schema["properties"]["role"])
    assert set(role["enum"]) == {
        "owner",
        "admin",
        "analyst",
        "field_supervisor",
        "viewer",
    }


@pytest.mark.parametrize(
    ("method", "path"),
    [("post", "/invitations/{id}/resend"), ("delete", "/invitations/{id}")],
)
def test_id_operations_take_a_uuid_path_parameter(document, method, path) -> None:
    params = document["paths"][path][method]["parameters"]
    (param,) = [p for p in params if p["in"] == "path"]
    assert param["name"] == "id"
    assert param["schema"]["format"] == "uuid"


def test_no_response_schema_exposes_the_token(document) -> None:
    names = {"Invitation", "InvitationPage", "InvitationAcceptResult"}
    for name in names:
        properties = document["components"]["schemas"][name]["properties"]
        assert not {"token", "token_hash"} & set(properties), name
    invitation = document["components"]["schemas"]["Invitation"]["properties"]
    assert {
        "id",
        "email",
        "role",
        "status",
        "expires_at",
        "accepted_at",
        "revoked_at",
        "superseded_by",
    } <= set(invitation)
