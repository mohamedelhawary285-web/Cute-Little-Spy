# ruff: noqa: F811 -- the shared fixtures are imported by name
"""How an invitation is sent, listed, sent again and revoked (spec 002 T038;
contracts/http-api.md "Invitations", data-model.md "Status", FR-014 to FR-022).

Who may do it, and what must never leak, is in `test_invitations.py`.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta

import pytest
from _invitation_fixtures import (  # noqa: F401
    api,
    headers,
    invite,
    outbox,
    world,
)

# ---------------------------------------------------------------------------
# Role and tenant checks (Claude Code's part)
# ---------------------------------------------------------------------------


async def test_the_administrators_of_a_tenant_share_its_invitations(
    api, world, headers, invite
) -> None:
    """Whoever sent it, another Owner or Admin of the tenant may act on it."""
    made = (await invite("shared", "owner", role="analyst")).json()
    second = await world["member"](world["a"], "admin", "second")
    again = await api.post(f"/invitations/{made['id']}/resend", headers=headers(second))
    assert again.status_code == 201, again.text
    assert again.json()["invited_by"] == str(second["id"])
    assert again.json()["invited_by_name"] == second["name"]
    gone = await api.delete(
        f"/invitations/{again.json()['id']}", headers=headers("admin")
    )
    assert gone.status_code == 204, gone.text


async def test_the_hourly_limit_belongs_to_one_tenant(
    api, world, headers, invite, outbox, problem_json
) -> None:
    """50 emails of tenant `a`, from any of its administrators, stop its next
    one and nobody else's (FR-022)."""
    for n in range(50):
        await world["stored"](world["a"], f"sent{n}")
    for who in ("owner", "admin"):
        refused = await invite("over", who)
        problem_json(refused, 429, "rate_limited")
        assert 1 <= int(refused.headers["Retry-After"]) <= 3600
    assert await outbox.settled() == []

    other = await api.post(
        "/invitations",
        headers=headers(world["outsider"], world["b"]),
        json={"email": f"over-{world['tag']}@invited.example", "role": "viewer"},
    )
    assert other.status_code == 201, other.text


# ---------------------------------------------------------------------------
# Helpers of the behaviour tests
# ---------------------------------------------------------------------------

#: The five statuses, as columns written directly. `superseded` also needs the
#: row that took its place (`_in_status`).
STATUSES = {
    "pending": {},
    "accepted": {"accepted_at": "now()"},
    "revoked": {"revoked_at": "now()"},
    "superseded": {"revoked_at": "now()"},
    "expired": {
        "created_at": "now() - interval '8 days'",
        "expires_at": "now() - interval '1 day'",
    },
}
FIELDS = {
    "id",
    "email",
    "role",
    "pending_assignments",
    "status",
    "invited_by",
    "expires_at",
    "accepted_at",
    "revoked_at",
    "superseded_by",
    "created_at",
    "locale",
    "email_status",
    "invited_by_name",
    "skipped_regions",
    "email_erased",
}


async def _in_status(world, status: str) -> uuid.UUID:
    columns = dict(STATUSES[status])
    if status == "superseded":
        newer = await world["stored"](world["a"], "newer")
        columns["superseded_by"] = f"'{newer}'::uuid"
    return await world["stored"](world["a"], "target", **columns)


async def _rows(world) -> list[str]:
    """Every column of every invitation of tenant `a`."""
    found = await world["op"].fetch(
        "select i::text as line from public.invitations i where tenant_id = $1"
        " order by id",
        world["a"],
    )
    return [r["line"] for r in found]


@pytest.fixture
def listed(api, headers):
    """The invitations as the page reads them, by id."""

    async def _listed(**params) -> dict[str, dict]:
        r = await api.get("/invitations", headers=headers(), params=params)
        assert r.status_code == 200, r.text
        return {item["id"]: item for item in r.json()["items"]}

    return _listed


def _region(region_id, **more) -> dict:
    return {"scope_type": "region", "region_id": str(region_id), **more}


def _seven_days(item: dict) -> bool:
    created, expires = (
        datetime.fromisoformat(item[k]) for k in ("created_at", "expires_at")
    )
    return expires - created == timedelta(days=7)


# ---------------------------------------------------------------------------
# Inviting (FR-014 to FR-017)
# ---------------------------------------------------------------------------


async def test_the_answer_field_by_field(world, invite) -> None:
    grant = _region(world["region_a"], can_submit=True)
    r = await invite("full", role="field_supervisor", pending_assignments=[grant])
    assert r.status_code == 201, r.text
    made = r.json()
    assert set(made) == FIELDS
    assert _seven_days(made)
    sender = world["people"]["owner"]
    varying = ("id", "created_at", "expires_at")
    assert {k: v for k, v in made.items() if k not in varying} == {
        "email": f"full-{world['tag']}@invited.example",
        "role": "field_supervisor",
        "pending_assignments": [{**grant, "location_id": None}],
        "status": "pending",
        "invited_by": str(sender["id"]),
        "invited_by_name": sender["name"],
        "accepted_at": None,
        "revoked_at": None,
        "superseded_by": None,
        "locale": "en",
        "email_status": "sending",
        "skipped_regions": 0,
        "email_erased": False,
    }


@pytest.mark.parametrize("default", ("en", "ar"))
async def test_the_language_starts_from_the_tenants_default(
    api, world, headers, outbox, default
) -> None:
    tenant = await world["tenant"](f"lang-{default}", default)
    owner = await world["member"](tenant, "owner", "speaker")
    other = {"en": "ar", "ar": "en"}[default]
    for label, sent, expected in (
        ("silent", {}, default),
        ("chosen", {"locale": other}, other),
    ):
        r = await api.post(
            "/invitations",
            headers=headers(owner, tenant),
            json={
                "email": f"{label}-{world['tag']}@invited.example",
                "role": "viewer",
                **sent,
            },
        )
        assert r.status_code == 201, r.text
        assert r.json()["locale"] == expected
        message = (await outbox.settled())[-1]
        assert f"/{expected}/invite/accept#token=" in message["html"]


async def test_the_address_is_trimmed_and_lower_case(world, invite, outbox) -> None:
    r = await invite(email=f"  Omar.{world['tag'].upper()}@Invited.EXAMPLE ")
    assert r.status_code == 201, r.text
    address = f"omar.{world['tag']}@invited.example"
    assert r.json()["email"] == address
    (message,) = await outbox.settled()
    assert message["to"] == [address]


async def test_an_invited_address_is_not_invited_twice(
    world, invite, outbox, problem_json
) -> None:
    assert (await invite("twice")).status_code == 201
    await outbox.settled()
    before = await _rows(world)
    address = f"twice-{world['tag']}@invited.example"
    for again in (address, address.upper(), f" {address} "):
        r = await invite(email=again, role="analyst")
        problem_json(r, 409, "invitation_exists", must_not_contain=["twice-"])
    assert await _rows(world) == before
    assert len(await outbox.settled()) == 1


async def test_two_invitations_of_one_address_at_once(world, invite, outbox) -> None:
    answers = await asyncio.gather(invite("race", "owner"), invite("race", "admin"))
    assert sorted(r.status_code for r in answers) == [201, 409], [
        r.text for r in answers
    ]
    (refused,) = [r for r in answers if r.status_code == 409]
    assert refused.json()["type"] == "/problems/invitation_exists"
    assert len(await _rows(world)) == 1
    assert len(await outbox.settled()) == 1


async def test_an_expired_invitation_does_not_block_a_new_one(
    world, invite, outbox, listed, problem_json
) -> None:
    old = await world["stored"](world["a"], "late", **STATUSES["expired"])
    r = await invite("late")
    assert r.status_code == 201, r.text
    assert len(await outbox.settled()) == 1
    items = await listed()
    assert items[str(old)]["status"] == "expired"
    assert items[r.json()["id"]]["status"] == "pending"
    problem_json(await invite("late"), 409, "invitation_exists")


async def test_a_member_is_not_invited(world, invite, outbox, problem_json) -> None:
    member = world["people"]["viewer"]["email"]
    for address in (member, member.upper()):
        r = await invite(email=address)
        problem_json(r, 409, "already_member", must_not_contain=[member])
    assert await _rows(world) == [] and await outbox.settled() == []
    # Belonging to another tenant is nothing this one is told, or stopped by.
    assert (await invite(email=world["outsider"]["email"])).status_code == 201


# ---------------------------------------------------------------------------
# Refused bodies: nothing is saved and nothing is sent
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role", ("owner", "admin", "analyst", "viewer"))
async def test_only_a_field_supervisor_has_planned_regions(
    world, invite, outbox, problem_json, role
) -> None:
    r = await invite(role=role, pending_assignments=[_region(world["region_a"])])
    problem_json(r, 422, "planned_regions_invalid")
    assert await _rows(world) == [] and await outbox.settled() == []


async def test_a_single_store_cannot_be_planned_yet(
    world, invite, outbox, problem_json
) -> None:
    store = {"scope_type": "location", "location_id": str(uuid.uuid4())}
    for grants in ([store], [_region(world["region_a"]), store]):
        r = await invite(role="field_supervisor", pending_assignments=grants)
        problem_json(r, 422, "assignment_target_not_yet_supported")
    assert await _rows(world) == [] and await outbox.settled() == []


@pytest.mark.parametrize(
    "body",
    [
        {"email": "a" * 305 + "@invited.example"},
        {"email": "omar@invited"},
        {"email": "omar@invited.example, huda@invited.example"},
        {"email": None},
        {"role": "boss"},
        {"role": None},
        {"locale": "fr"},
        {
            "role": "field_supervisor",
            "pending_assignments": [_region(uuid.UUID(int=n)) for n in range(101)],
        },
        {"tenant_id": str(uuid.uuid4())},
        {"expires_at": "2099-01-01T00:00:00Z"},
        {"token": "chosen-by-the-client"},
    ],
    ids=lambda body: "-".join(body),
)
async def test_a_body_outside_the_contract_is_refused(
    world, invite, outbox, problem_json, body
) -> None:
    problem_json(await invite(**body), 422, "validation_failed")
    assert await _rows(world) == [] and await outbox.settled() == []


async def test_the_longest_address_is_accepted(world, invite) -> None:
    domain = f"@{world['tag']}.example"
    address = "a" * (320 - len(domain)) + domain
    r = await invite(email=address)
    assert r.status_code == 201, r.text
    assert r.json()["email"] == address


# ---------------------------------------------------------------------------
# Sending again and revoking, from each status (data-model.md "Status")
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("status", STATUSES)
@pytest.mark.parametrize("action", ("resend", "revoke"))
async def test_what_each_status_allows(
    api, world, headers, outbox, listed, problem_json, action, status
) -> None:
    target = str(await _in_status(world, status))
    before = await _rows(world)
    if action == "resend":
        r = await api.post(f"/invitations/{target}/resend", headers=headers())
    else:
        r = await api.delete(f"/invitations/{target}", headers=headers())

    allowed = {"resend": ("pending", "expired"), "revoke": ("pending",)}
    if status not in allowed[action]:
        problem_json(r, 409, "conflict")
        assert await _rows(world) == before
        assert await outbox.settled() == []
        return
    after = await listed()
    if action == "revoke":
        assert (r.status_code, r.content) == (204, b"")
        assert after[target]["status"] == "revoked"
        assert after[target]["revoked_at"] is not None
        assert await outbox.settled() == []
        return
    assert r.status_code == 201, r.text
    assert after[target]["status"] == "superseded"
    assert after[target]["superseded_by"] == r.json()["id"]
    assert after[r.json()["id"]]["status"] == "pending"
    assert len(await outbox.settled()) == 1


async def test_sending_again_keeps_what_was_chosen(
    api, world, headers, invite, outbox
) -> None:
    grants = [_region(world["region_a"], can_submit=True)]
    first = (
        await invite(
            "keep", role="field_supervisor", locale="ar", pending_assignments=grants
        )
    ).json()
    r = await api.post(f"/invitations/{first['id']}/resend", headers=headers("admin"))
    assert r.status_code == 201, r.text
    again = r.json()
    assert set(again) == FIELDS
    for kept in ("email", "role", "locale", "pending_assignments"):
        assert again[kept] == first[kept], kept
    assert again["id"] != first["id"]
    assert (again["status"], again["email_status"]) == ("pending", "sending")
    assert _seven_days(again)
    messages = await outbox.settled()
    assert [m["to"] for m in messages] == [[first["email"]]] * 2
    assert messages[0]["subject"] == messages[1]["subject"]
    assert "/ar/invite/accept#token=" in messages[1]["html"]


async def test_sending_again_twice_at_once_sends_one(
    api, world, headers, invite, outbox, listed
) -> None:
    path = f"/invitations/{(await invite('double')).json()['id']}/resend"
    await outbox.settled()
    answers = await asyncio.gather(
        api.post(path, headers=headers("owner")),
        api.post(path, headers=headers("admin")),
    )
    assert sorted(r.status_code for r in answers) == [201, 409], [
        r.text for r in answers
    ]
    assert len(await outbox.settled()) == 2
    assert len(await listed(status="pending")) == 1


async def test_an_expired_one_is_not_sent_again_beside_a_newer_one(
    api, world, headers, invite, outbox, problem_json
) -> None:
    old = await world["stored"](world["a"], "late", **STATUSES["expired"])
    assert (await invite("late")).status_code == 201
    await outbox.settled()
    before = await _rows(world)
    r = await api.post(f"/invitations/{old}/resend", headers=headers())
    problem_json(r, 409)
    assert await _rows(world) == before
    assert len(await outbox.settled()) == 1


async def test_a_revoked_address_can_be_invited_again(
    api, headers, invite, listed
) -> None:
    first = (await invite("back")).json()["id"]
    assert (
        await api.delete(f"/invitations/{first}", headers=headers())
    ).status_code == 204
    second = await invite("back")
    assert second.status_code == 201, second.text
    items = await listed()
    assert items[first]["status"] == "revoked"
    assert items[first]["superseded_by"] is None


async def test_an_erased_address_is_never_written_to(
    api, world, headers, outbox, problem_json
) -> None:
    """FR-047: the row keeps "expired", but nobody is behind its address."""
    gone = await world["stored"](
        world["a"],
        "gone",
        created_at="now() - interval '100 days'",
        expires_at="now() - interval '93 days'",
        expired_at="now() - interval '93 days'",
        email_erased_at="now()",
    )
    r = await api.post(f"/invitations/{gone}/resend", headers=headers())
    problem_json(r, 409, "conflict")
    assert await outbox.settled() == []


async def test_sending_again_waits_without_holding_the_invitation(
    api, world, headers
) -> None:
    """Creating takes the hourly counter first and then stamps the expired row.
    Sending again in the other order would deadlock with it."""
    op, old = world["op"], await world["stored"](world["a"], "order")
    # Held up by this very connection, not by some other test's lock. Not from
    # pg_stat_activity, which stands still during a transaction.
    waiting = (
        "select count(*) from pg_locks where not granted"
        " and pg_backend_pid() = any(pg_blocking_pids(pid))"
    )
    async with asyncio.timeout(20):
        async with op.transaction():
            await op.execute(
                "select pg_advisory_xact_lock("
                "hashtextextended('app.invitation_send:' || $1::uuid::text, 0))",
                world["a"],
            )
            again = asyncio.create_task(
                api.post(f"/invitations/{old}/resend", headers=headers())
            )
            while not await op.fetchval(waiting):
                assert not again.done(), again.result().text
                await asyncio.sleep(0.02)
            await op.execute(
                "select 1 from public.invitations where id = $1 for update nowait", old
            )
        assert (await again).status_code == 201
