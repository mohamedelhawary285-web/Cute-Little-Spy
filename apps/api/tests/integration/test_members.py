# ruff: noqa: F811 -- the shared fixtures are imported by name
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

The changes themselves are in `test_member_changes.py`.
"""

from __future__ import annotations

from typing import Any

import pytest

from _member_fixtures import (  # noqa: F401
    ROLES,
    _assert_assignment_count_present,
    _assert_emails,
    _audit_rows,
    _comparable,
    _expected_emails,
    _grant,
    _h,
    _no_foreign_email,
    _region,
    _schema_refused,
    api,
    world,
)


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
    extras = [await world["member"](world["a"], "viewer", f"page{i}") for i in range(3)]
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
