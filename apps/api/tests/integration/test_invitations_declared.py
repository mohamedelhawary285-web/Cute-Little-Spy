"""The published shapes of the invitations (spec 001 T059, §2.8; spec 002
contracts/http-api.md "Invitations").

Their behaviour is in `test_invitations.py`, `test_invitations_workflow.py`,
`test_invitations_list.py` and `test_invitation_accept.py`; here is only what
the OpenAPI document says about them. The token never appears in a response
schema.
"""

from __future__ import annotations

from typing import Any

import pytest

BUILT = [
    ("get", "/invitations"),
    ("post", "/invitations"),
    ("post", "/invitations/{id}/resend"),
    ("delete", "/invitations/{id}"),
    ("post", "/invitations/accept"),
]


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


def test_none_is_published_with_a_501(document) -> None:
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
        ("post", "/invitations/accept", "400", {"invitation_invalid"}),
        (
            "post",
            "/invitations/accept",
            "422",
            {"name_required", "password_refused", "invitation_email_mismatch"},
        ),
        ("post", "/invitations/accept", "429", {"rate_limited"}),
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
