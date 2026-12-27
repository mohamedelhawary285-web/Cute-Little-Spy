"""What is still declared only, and the published shapes of the invitations
(spec 001 T059, §2.8; spec 002 contracts/http-api.md "Invitations").

`POST /invitations/accept` answers `501` with an RFC 9457 `about:blank` problem
until its part of spec `002` is built. The other four operations are built:
their behaviour is in `test_invitations.py`, `test_invitations_workflow.py` and
`test_invitations_list.py`; here is only what the OpenAPI document says about
them. The token never appears in a response schema.

Runs against the committed seed (`owner@acme.example` in `acme`); nothing is
written, because a 501 changes nothing.
"""

from __future__ import annotations

import os
from typing import Any

import asyncpg
import pytest

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)

BUILT = [
    ("get", "/invitations"),
    ("post", "/invitations"),
    ("post", "/invitations/{id}/resend"),
    ("delete", "/invitations/{id}"),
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


def test_only_accept_is_published_with_a_501(document) -> None:
    accept = document["paths"]["/invitations/accept"]["post"]
    assert accept["x-contract-status"] == "stable"
    assert "501" in accept["responses"]
    for method, path in BUILT:
        operation = document["paths"][path][method]
        assert operation["x-contract-status"] == "stable"
        assert "501" not in operation["responses"], path


@pytest.mark.parametrize(
    ("method", "path", "status", "slugs"),
    [
        ("post", "/invitations", "403", {"forbidden"}),
        ("post", "/invitations", "409", {"invitation_exists", "already_member"}),
        (
            "post",
            "/invitations",
            "422",
            {"assignment_target_not_yet_supported", "planned_regions_invalid"},
        ),
        ("post", "/invitations", "429", {"rate_limited"}),
        ("post", "/invitations/{id}/resend", "403", {"forbidden"}),
        ("post", "/invitations/{id}/resend", "404", {"not_found"}),
        (
            "post",
            "/invitations/{id}/resend",
            "409",
            {"conflict", "invitation_exists", "already_member"},
        ),
        ("post", "/invitations/{id}/resend", "429", {"rate_limited"}),
        ("delete", "/invitations/{id}", "403", {"forbidden"}),
        ("delete", "/invitations/{id}", "404", {"not_found"}),
        ("delete", "/invitations/{id}", "409", {"conflict"}),
    ],
)
def test_the_refusals_are_published(document, method, path, status, slugs) -> None:
    answer = document["paths"][path][method]["responses"][status]
    schema = answer["content"]["application/problem+json"]["schema"]
    if status == "422":
        schema = schema["oneOf"][1]  # beside the validation problem
    published = schema["allOf"][1]["properties"]["type"]["enum"]
    assert set(published) == {f"/problems/{slug}" for slug in slugs}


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


def test_create_request_carries_role_regions_and_language(document) -> None:
    schema = _resolve(
        document,
        document["paths"]["/invitations"]["post"]["requestBody"]["content"][
            "application/json"
        ]["schema"],
    )
    assert set(schema["properties"]) == {
        "email",
        "role",
        "pending_assignments",
        "locale",
    }
    assert set(schema["required"]) == {"email", "role"}
    languages = [b.get("enum") for b in schema["properties"]["locale"]["anyOf"]]
    assert ["en", "ar"] in languages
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
        "locale",
        "email_status",
        "invited_by_name",
        "skipped_regions",
        "email_erased",
    } <= set(invitation)
    assert set(invitation["email_status"]["enum"]) == {"sending", "sent", "failed"}
