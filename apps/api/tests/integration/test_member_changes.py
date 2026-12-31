# ruff: noqa: F811 -- the shared fixtures are imported by name
"""Changing and removing members (spec 001 contracts/http-api.md §2.4; T065).

One audit row per change, no change from an old page, an Owner out of an
Admin's reach, and no sign of another tenant's member. Who may read and write
is in `test_members.py`.
"""

from __future__ import annotations

import asyncio
import json
import uuid

import pytest

from _member_fixtures import (  # noqa: F401
    _audit_rows,
    _comparable,
    _h,
    _no_foreign_email,
    _schema_refused,
    api,
    world,
)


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
