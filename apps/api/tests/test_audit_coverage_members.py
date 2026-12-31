# ruff: noqa: F811 -- the shared fixtures are imported by name
"""Audit coverage of memberships and invitations (spec 001 T076; FR-039).

One row per change and none for a refused one; the rules are those of
`test_audit_coverage.py`.
"""

from __future__ import annotations

import json
import secrets
import uuid
from typing import Any

import pytest


from _audit_coverage_fixtures import (  # noqa: F401
    _assign,
    _exactly_one,
    _h,
    _mark,
    _membership_id,
    _new_rows,
    _nothing,
    api,
    world,
)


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
