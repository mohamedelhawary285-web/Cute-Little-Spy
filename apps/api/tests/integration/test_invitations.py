# ruff: noqa: F811 -- the shared fixtures are imported by name
"""Who may manage invitations, and what must never leak (spec 002 T037;
contracts/http-api.md "Invitations", FR-014, FR-018, FR-023, FR-047).

The behaviour of the workflow itself is in `test_invitations_workflow.py`.
"""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import uuid

import pytest
from _invitation_fixtures import (  # noqa: F401
    LINK,
    MAIL_KEY,
    ROLES,
    api,
    headers,
    invite,
    outbox,
    world,
)

MANAGERS = ("owner", "admin")


async def _state(world, tenant: str = "a") -> list[tuple]:
    """Everything a refused call could have changed."""
    rows = await world["op"].fetch(
        "select id, revoked_at, superseded_by, email_status, updated_at"
        " from public.invitations where tenant_id = $1 order by id",
        world[tenant],
    )
    return [tuple(r) for r in rows]


async def _audit(world, tenant: str = "a") -> list[dict]:
    rows = await world["op"].fetch(
        "select action, actor_id, actor_type::text, entity_type, entity_id,"
        " metadata::text as metadata from public.audit_log"
        " where tenant_id = $1 and action like 'invitation.%' order by id",
        world[tenant],
    )
    return [{**dict(r), "metadata": json.loads(r["metadata"])} for r in rows]


# ---------------------------------------------------------------------------
# Each role on each route
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("route", ("list", "create", "resend", "revoke"))
async def test_each_role_on_each_route(
    api, world, headers, invite, outbox, problem_json, route, role
) -> None:
    target = await world["stored"](world["a"], "target")
    before = await _state(world)
    h = headers(role)
    if route == "list":
        r = await api.get("/invitations", headers=h)
    elif route == "create":
        r = await invite(who=role)
    elif route == "resend":
        r = await api.post(f"/invitations/{target}/resend", headers=h)
    else:
        r = await api.delete(f"/invitations/{target}", headers=h)

    if role in MANAGERS:
        expected = {"list": 200, "create": 201, "resend": 201, "revoke": 204}
        assert r.status_code == expected[route], r.text
        return
    problem_json(r, 403, "forbidden", must_not_contain=[world["tag"], str(target)])
    assert await _state(world) == before
    assert await _audit(world) == []
    assert await outbox.settled() == []


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/invitations"),
        ("POST", "/invitations"),
        ("POST", f"/invitations/{uuid.uuid4()}/resend"),
        ("DELETE", f"/invitations/{uuid.uuid4()}"),
    ],
)
async def test_signed_out_or_without_a_tenant(
    api, headers, problem_json, method, path
) -> None:
    body = (
        {"email": "x@invited.example", "role": "viewer"} if method == "POST" else None
    )
    signed_in = headers()
    r = await api.request(
        method, path, json=body, headers={"X-Tenant-Id": signed_in["X-Tenant-Id"]}
    )
    problem_json(r, 401, "unauthenticated")
    r = await api.request(
        method, path, json=body, headers={"Authorization": signed_in["Authorization"]}
    )
    problem_json(r, 400, "tenant_header_missing")


async def test_another_tenants_owner_is_not_a_manager_here(
    api, world, headers, outbox, problem_json
) -> None:
    member = world["people"]["viewer"]["email"]
    for email in (member, f"nobody-{world['tag']}@invited.example"):
        r = await api.post(
            "/invitations",
            headers=headers(world["outsider"], world["a"]),
            json={"email": email, "role": "viewer"},
        )
        problem_json(r, 403, "tenant_not_member", must_not_contain=[email])
    assert await outbox.settled() == []


# ---------------------------------------------------------------------------
# Only an Owner deals with Owner invitations (FR-014)
# ---------------------------------------------------------------------------


async def test_an_admin_has_no_say_over_owner_invitations(
    api, world, headers, invite, outbox, problem_json
) -> None:
    problem_json(await invite("boss", "admin", role="owner"), 403, "forbidden")
    assert await outbox.settled() == [] and await _audit(world) == []

    made = await invite("boss", "owner", role="owner")
    assert made.status_code == 201, made.text
    await outbox.settled()
    before, trail = await _state(world), await _audit(world)
    path = f"/invitations/{made.json()['id']}"
    problem_json(
        await api.post(f"{path}/resend", headers=headers("admin")), 403, "forbidden"
    )
    problem_json(await api.delete(path, headers=headers("admin")), 403, "forbidden")
    # The link that was sent still works: a refusal changes nothing.
    assert await _state(world) == before
    assert await _audit(world) == trail
    assert len(await outbox.settled()) == 1

    assert (
        await api.post(f"{path}/resend", headers=headers("owner"))
    ).status_code == 201


@pytest.mark.parametrize("role", ("admin", "analyst", "field_supervisor", "viewer"))
async def test_an_admin_invites_every_other_role(invite, role) -> None:
    r = await invite(who="admin", role=role)
    assert r.status_code == 201, r.text
    assert r.json()["role"] == role


# ---------------------------------------------------------------------------
# Another tenant's ids and regions
# ---------------------------------------------------------------------------


async def test_another_tenants_invitation_is_not_found(
    api, world, headers, outbox, problem_json
) -> None:
    before = await _state(world, "b")
    h = {**headers(), "X-Request-Id": "same-id"}
    for method, suffix in (("POST", "/resend"), ("DELETE", "")):
        theirs = await api.request(
            method, f"/invitations/{world['invited_b']}{suffix}", headers=h
        )
        unknown = await api.request(
            method, f"/invitations/{uuid.uuid4()}{suffix}", headers=h
        )
        problem_json(theirs, 404, "not_found", must_not_contain=[str(world["b"])])
        assert theirs.content == unknown.content
    assert await _state(world, "b") == before
    assert await _audit(world, "b") == []
    assert await outbox.settled() == []

    listed = await api.get("/invitations", headers=headers())
    assert listed.json() == {"items": [], "next_cursor": None}


async def test_a_region_outside_the_tenant_is_refused_alike(
    api, world, headers, outbox, problem_json
) -> None:
    async def with_region(*ids):
        return await api.post(
            "/invitations",
            headers={**headers(), "X-Request-Id": "same-id"},
            json={
                "email": f"field-{world['tag']}@invited.example",
                "role": "field_supervisor",
                "pending_assignments": [
                    {"scope_type": "region", "region_id": str(i)} for i in ids
                ],
            },
        )

    theirs = await with_region(world["region_a"], world["region_b"])
    unknown = await with_region(world["region_a"], uuid.uuid4())
    problem_json(
        theirs,
        422,
        "planned_regions_invalid",
        must_not_contain=[str(world["region_b"]), "South"],
    )
    assert theirs.content == unknown.content
    assert await _state(world) == [] and await outbox.settled() == []
    assert (await with_region(world["region_a"])).status_code == 201


# ---------------------------------------------------------------------------
# The link secret is in the email and nowhere else (FR-023, SC-007)
# ---------------------------------------------------------------------------


async def test_the_link_secret_is_only_in_the_email(
    api, world, headers, invite, outbox, caplog
) -> None:
    caplog.set_level(logging.DEBUG)
    answers = [await invite("secret")]
    first = await outbox.newest_token()
    made = answers[0].json()
    answers.append(await invite("secret"))  # refused: invited already
    answers.append(
        await api.post(f"/invitations/{made['id']}/resend", headers=headers())
    )
    second = await outbox.newest_token()
    answers.append(await api.get("/invitations", headers=headers()))
    answers.append(
        await api.delete(f"/invitations/{answers[2].json()['id']}", headers=headers())
    )
    assert [r.status_code for r in answers] == [201, 409, 201, 200, 204]

    # 32 random bytes, and a new secret each time.
    assert first != second
    assert min(len(first), len(second)) >= 43

    rows = await world["op"].fetch(
        "select i::text as line, token_hash from public.invitations i"
        " where tenant_id = $1 order by created_at",
        world["a"],
    )
    digests = [hashlib.sha256(t.encode()).digest() for t in (first, second)]
    assert [bytes(r["token_hash"]) for r in rows] == digests, "only the hash is stored"

    trail = json.dumps(
        [
            dict(r)
            for r in await world["op"].fetch(
                "select l::text as line from public.audit_log l where tenant_id = $1",
                world["a"],
            )
        ]
    )
    places = {
        "a response": " ".join(f"{r.text} {r.headers}" for r in answers),
        "a log": caplog.text + " ".join(str(vars(r)) for r in caplog.records),
        "the audit log": trail,
        "the table": " ".join(r["line"] for r in rows),
    }
    for where, text in places.items():
        for token, digest in zip((first, second), digests):
            assert token not in text, f"the link secret is in {where}"
            if where != "the table":
                assert digest.hex() not in text, f"its hash is in {where}"
                assert base64.b64encode(digest).decode() not in text
        assert MAIL_KEY not in text, f"the email key is in {where}"


async def test_a_failed_email_does_not_put_the_secret_in_a_log(
    invite, outbox, caplog
) -> None:
    import httpx

    caplog.set_level(logging.DEBUG)

    def drop(request):
        raise httpx.ConnectError(f"could not send {request.content!r}")

    for answer in (drop, lambda r: httpx.Response(422, content=r.content)):
        outbox.answer = answer
        assert (await invite(uuid.uuid4().hex)).status_code == 201
        token = await outbox.newest_token()
        text = caplog.text + " ".join(str(vars(r)) for r in caplog.records)
        assert token not in text and MAIL_KEY not in text


# ---------------------------------------------------------------------------
# One audit entry for each change, without the address (FR-047)
# ---------------------------------------------------------------------------


async def test_the_audit_log_names_ids_and_never_the_address(
    api, world, headers, invite, outbox
) -> None:
    grant = {"scope_type": "region", "region_id": str(world["region_a"])}
    made = (
        await invite(
            "quiet", "admin", role="field_supervisor", pending_assignments=[grant]
        )
    ).json()
    again = (
        await api.post(f"/invitations/{made['id']}/resend", headers=headers("owner"))
    ).json()
    await api.delete(f"/invitations/{again['id']}", headers=headers("admin"))
    # Refusals add nothing.
    await api.delete(f"/invitations/{again['id']}", headers=headers("admin"))
    await invite("quiet", "admin", role="owner")
    await outbox.settled()

    trail = await _audit(world)
    admin, owner = (world["people"][r]["id"] for r in ("admin", "owner"))
    assert [
        (e["action"], e["actor_id"], str(e["entity_id"]), e["metadata"]) for e in trail
    ] == [
        (
            "invitation.created",
            admin,
            made["id"],
            {"role": "field_supervisor", "regions": 1},
        ),
        (
            "invitation.resent",
            owner,
            again["id"],
            {"role": "field_supervisor", "regions": 1, "replaces": made["id"]},
        ),
        (
            "invitation.revoked",
            admin,
            again["id"],
            {"role": "field_supervisor"},
        ),
    ]
    assert {(e["actor_type"], e["entity_type"]) for e in trail} == {
        ("user", "invitation")
    }

    everything = await world["op"].fetchval(
        "select coalesce(string_agg(l::text, ' '), '') from public.audit_log l"
        " where tenant_id = $1",
        world["a"],
    )
    assert "@" not in everything and "quiet-" not in everything


async def test_a_refused_address_is_not_repeated(invite, problem_json) -> None:
    r = await invite(email="omar at invited.example")
    problem_json(r, 422, "validation_failed", must_not_contain=["omar"])


# ---------------------------------------------------------------------------
# Only the newest link is ever live
# ---------------------------------------------------------------------------


async def test_sending_again_leaves_one_live_link(
    api, world, headers, invite, outbox
) -> None:
    current = (await invite("chain")).json()["id"]
    tokens = [await outbox.newest_token()]
    for _ in range(3):
        r = await api.post(f"/invitations/{current}/resend", headers=headers())
        assert r.status_code == 201, r.text
        current = r.json()["id"]
        tokens.append(await outbox.newest_token())
    live = await world["op"].fetch(
        "select id, token_hash from public.invitations where tenant_id = $1"
        " and accepted_at is null and revoked_at is null and superseded_by is null",
        world["a"],
    )
    assert [(str(r["id"]), bytes(r["token_hash"])) for r in live] == [
        (current, hashlib.sha256(tokens[-1].encode()).digest())
    ]
    assert len(set(tokens)) == 4
    assert all(LINK.search(m["text"]) for m in await outbox.settled())
