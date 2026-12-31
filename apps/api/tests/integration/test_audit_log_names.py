# ruff: noqa: F811 -- the shared fixtures are imported by name
"""Who did it, in the audit log (spec 002 T092; FR-044, spec 001 FR-043).

The name comes from the person's profile when the log is read, and is never
stored with the entry. `actor_name` is null for an erased person, who is marked
with `actor_erased`, and for an entry that no person made.
"""

from __future__ import annotations

import csv
import io
import json
import uuid

import asyncpg
import pytest
from _audit_fixtures import (  # noqa: F401
    COLUMNS,
    _as,
    _create_user,
    _csv,
    _get_all,
    _write,
    api,
    world,
)


async def _rename(op: asyncpg.Connection, person: uuid.UUID, name: str) -> None:
    await op.execute(
        "update public.profiles set full_name = $2 where user_id = $1", person, name
    )


async def test_the_name_is_the_one_at_reading_time(api, world, token_factory) -> None:
    op, (person, _) = world["op"], world["admin_a"]
    for name in ("Reem Al-Shehri", "ريم الشهري"):
        await _rename(op, person, name)
        items = (await _get_all(api, _as(world, token_factory)))["items"]
        named = {i["actor_name"] for i in items if i["actor_id"] == str(person)}
        assert named == {name}
    # Read from the profile, never stored with the entry.
    stored = await op.fetch(
        "select metadata::text as m from public.audit_log where tenant_id = $1",
        world["a"],
    )
    assert not any("ريم" in row["m"] or "Reem" in row["m"] for row in stored)


async def test_a_former_member_is_still_named(api, world, token_factory) -> None:
    op, (person, _) = world["op"], world["admin_a"]
    await _rename(op, person, "Gone Since")
    await op.execute(
        "delete from public.memberships where tenant_id = $1 and user_id = $2",
        world["a"],
        person,
    )
    items = (await _get_all(api, _as(world, token_factory)))["items"]
    mine = [i for i in items if i["actor_id"] == str(person)]
    assert mine
    assert {(i["actor_name"], i["actor_erased"]) for i in mine} == {
        ("Gone Since", False)
    }


async def test_two_erased_people_stay_apart(api, world, token_factory) -> None:
    op = world["op"]
    erased = []
    for label in ("first", "second"):
        email = f"{label}-{uuid.uuid4().hex[:12]}@audit-log.example"
        person = await _create_user(op, email)
        await _write(op, world["a"], "region.deleted", "region", None, {}, actor=person)
        await op.execute(
            "update public.profiles set full_name = $2, erased_at = now()"
            " where user_id = $1",
            person,
            f"Placeholder {label}",
        )
        erased.append(person)
        world["users"].append(person)
    headers = _as(world, token_factory)
    items = (await _get_all(api, headers, action="region.deleted"))["items"]
    assert {i["actor_id"] for i in items} == {str(p) for p in erased}
    assert [(i["actor_name"], i["actor_erased"]) for i in items] == [(None, True)] * 2
    text = (await _csv(api, headers, action="region.deleted")).content.decode()
    assert "Placeholder" not in text
    rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"), newline="")))
    assert [row[-2:] for row in rows[1:]] == [["", "true"]] * 2
    assert len({row[COLUMNS.index("actor_id")] for row in rows[1:]}) == 2


async def test_an_entry_without_a_person_has_no_name(api, world, token_factory) -> None:
    items = (await _get_all(api, _as(world, token_factory)))["items"]
    (item,) = [i for i in items if i["actor_type"] == "system"]
    assert (item["actor_id"], item["actor_name"], item["actor_erased"]) == (
        None,
        None,
        False,
    )


async def test_no_name_of_another_tenant(api, world, token_factory) -> None:
    op = world["op"]
    await _rename(op, world["owner_b"][0], "Only In B")
    # Named in A's entry, but never the one who acted there.
    await _write(
        op,
        world["a"],
        "membership.removed",
        "membership",
        world["owner_b"][0],
        {"user_id": str(world["owner_b"][0])},
        actor=world["owner_a"][0],
    )
    headers = _as(world, token_factory)
    assert "Only In B" not in json.dumps(await _get_all(api, headers))
    assert "Only In B" not in (await _csv(api, headers)).content.decode()


async def test_every_page_carries_the_names(api, world, token_factory) -> None:
    headers, cursor, seen = _as(world, token_factory), None, []
    for _ in range(50):
        params = {"limit": 3, **({"cursor": cursor} if cursor else {})}
        body = (await api.get("/audit-log", headers=headers, params=params)).json()
        seen += body["items"]
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert cursor is None
    assert seen == (await _get_all(api, headers))["items"]


@pytest.mark.parametrize("name", ('=HYPERLINK("http://x")', "+1", "-1", "@SUM(A1)"))
async def test_a_name_cannot_become_a_formula(api, world, token_factory, name) -> None:
    await _rename(world["op"], world["admin_a"][0], name)
    headers = _as(world, token_factory)
    text = (await _csv(api, headers, action="region.updated")).content.decode(
        "utf-8-sig"
    )
    (_, row) = csv.reader(io.StringIO(text, newline=""))
    assert row[-2] == "'" + name
    (item,) = (await _get_all(api, headers, action="region.updated"))["items"]
    assert item["actor_name"] == name
