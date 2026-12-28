# ruff: noqa: F811 -- the shared fixtures are imported by name
"""`POST /invitations/accept` (spec 002 T050; contracts/http-api.md, R5, R6, R9;
FR-024 to FR-031).

What the database decides is in `supabase/tests/571_accept_invitation.sql`.
Here: every row of the HTTP table, one refusal for every reason, the one
service-role call and its record, and the limit per visitor.

GoTrue is replaced by an httpx transport (`accounts`) that writes the account
into the local database, as the real one would. Nothing leaves this machine.
"""

from __future__ import annotations

import asyncio
import logging

import pytest
from _accept_fixtures import (  # noqa: F401
    SERVICE_KEY,
    accept,
    accounts,
    entries,
    failures,
    invited,
    role,
    visitor,
)
from _invitation_fixtures import (  # noqa: F401
    api,
    create_user,
    headers,
    invite,
    outbox,
    world,
)

from api.security import invite_throttle

LIMIT = 20
SETUP_SENT = {"outcome": "password_setup_sent", "tenant_id": None, "role": None}
SIGN_IN = {"outcome": "sign_in_required", "tenant_id": None, "role": None}


# ---------------------------------------------------------------------------
# Signed in
# ---------------------------------------------------------------------------


async def test_the_invited_person_joins(accept, world, invited, accounts) -> None:
    person = await invited("known", "used", "Known Person", role="analyst")
    r = await accept(person["token"], person)
    assert r.status_code == 200, r.text
    assert r.json() == {
        "outcome": "accepted",
        "tenant_id": str(world["a"]),
        "role": "analyst",
    }
    assert await role(world, person) == "analyst"
    assert await entries(world["op"], person["email"]) == ["invitation.accepted"]
    assert accounts.created == accounts.recovered == []


async def test_a_person_without_a_name_is_asked_for_one(
    accept, world, invited, problem_json
) -> None:
    person = await invited("nameless", "used")
    for body in ({}, {"full_name": None}, {"full_name": "   "}):
        problem_json(
            await accept(person["token"], person, **body), 422, "name_required"
        )
    problem_json(
        await accept(person["token"], person, full_name="x" * 201),
        422,
        "validation_failed",
    )
    assert await role(world, person) is None
    assert await failures(world, accept.visitor) == 0, "asking is not a failure"

    r = await accept(person["token"], person, full_name="  منى عادل ")
    assert r.status_code == 200, r.text
    saved = "select full_name from public.profiles where user_id = $1"
    assert await world["op"].fetchval(saved, person["id"]) == "منى عادل"


async def test_a_saved_name_is_never_changed(accept, world, invited) -> None:
    person = await invited("known", "used", "Known Person")
    r = await accept(person["token"], person, full_name="Somebody Else")
    assert r.status_code == 200, r.text
    saved = "select full_name from public.profiles where user_id = $1"
    assert await world["op"].fetchval(saved, person["id"]) == "Known Person"


async def test_a_field_supervisor_joins_with_the_regions_that_still_exist(
    accept, api, world, headers, invited
) -> None:
    kept, closed = world["region_a"], await world["region"](world["a"], "Closed")
    person = await invited(
        "field",
        "used",
        "Field Person",
        role="field_supervisor",
        pending_assignments=[
            {"scope_type": "region", "region_id": str(r), "can_submit": True}
            for r in (kept, closed)
        ],
    )
    await world["op"].execute("delete from public.regions where id = $1", closed)
    assert (await accept(person["token"], person)).status_code == 200

    assigned = await world["op"].fetch(
        "select region_id from public.user_assignments where user_id = $1", person["id"]
    )
    assert [r["region_id"] for r in assigned] == [kept]
    listed = (await api.get("/invitations", headers=headers())).json()["items"]
    (row,) = [i for i in listed if i["id"] == str(person["invitation"])]
    assert (row["status"], row["skipped_regions"]) == ("accepted", 1)


async def test_who_rejoins_gets_only_the_new_regions(
    accept, api, world, headers, invited
) -> None:
    """US4 scenario 7: removed, invited again, and no earlier assignment returns."""
    old, new = world["region_a"], await world["region"](world["a"], "New")

    def supervisor(region) -> dict:
        planned = {"scope_type": "region", "region_id": str(region), "can_submit": True}
        return {"role": "field_supervisor", "pending_assignments": [planned]}

    current = (
        "select region_id from public.user_assignments"
        " where user_id = $1 and revoked_at is null"
    )
    person = await invited("back", "used", "Back Again", **supervisor(old))
    assert (await accept(person["token"], person)).status_code == 200
    rows = await world["op"].fetch(current, person["id"])
    assert [r["region_id"] for r in rows] == [old]

    removed = await api.delete(f"/members/{person['id']}", headers=headers())
    assert removed.status_code == 204, removed.text

    again = await invited("back", **supervisor(new))
    r = await accept(again["token"], person)
    assert (r.status_code, r.json().get("role")) == (200, "field_supervisor"), r.text
    rows = await world["op"].fetch(current, person["id"])
    assert [r["region_id"] for r in rows] == [new]


async def test_two_attempts_at_once_make_one_member(
    accept, world, invited, problem_json
) -> None:
    person = await invited("twice", "used", "Twice Person")
    answers = await asyncio.gather(*(accept(person["token"], person) for _ in range(2)))
    won, lost = sorted(answers, key=lambda r: r.status_code)
    assert won.json()["outcome"] == "accepted", won.text
    problem_json(lost, 400, "invitation_invalid")
    rows = await world["op"].fetchval(
        "select count(*) from public.memberships where user_id = $1", person["id"]
    )
    assert rows == 1
    assert await entries(world["op"], person["email"]) == ["invitation.accepted"]


# ---------------------------------------------------------------------------
# Every link that cannot be used
# ---------------------------------------------------------------------------


async def test_every_refusal_is_the_same(
    accept, api, world, headers, invited, accounts, problem_json
) -> None:
    """Whatever the reason, signed in or not: one body, and no address (FR-028)."""
    op, table = world["op"], "update public.invitations set"
    person = {
        "id": await create_user(op, f"any-{world['tag']}@invited.example", "Any One"),
        "email": f"any-{world['tag']}@invited.example",
    }
    tokens = {"unknown": "no-such-token", "long": "x" * 512, "odd": "é/\x00 'or 1=1"}

    replaced = await invited("any")
    again = await api.post(
        f"/invitations/{replaced['invitation']}/resend", headers=headers()
    )
    assert again.status_code == 201, again.text
    tokens["replaced"] = replaced["token"]
    await api.delete(f"/invitations/{again.json()['id']}", headers=headers())
    tokens["revoked"] = (await invited("any"))["token"]
    (last,) = await op.fetch(
        f"{table} revoked_at = now() where tenant_id = $1 and revoked_at is null"
        " returning id",
        world["a"],
    )
    expired = await invited("any")
    tokens["expired"] = expired["token"]
    await op.execute(
        f"{table} created_at = now() - interval '8 days',"
        " expires_at = now() - interval '1 day' where id = $1",
        expired["invitation"],
    )
    used = await invited("any")
    tokens["used"] = used["token"]
    await op.execute(f"{table} accepted_at = now() where id = $1", used["invitation"])

    answers = {}
    for label, token in tokens.items():
        for who in (None, person):
            r = await accept(token, who)
            leaks = [person["email"], str(world["a"]), str(last["id"]), token]
            problem_json(r, 400, "invitation_invalid", must_not_contain=leaks)
            answers[label, bool(who)] = r.json()
    # Signed in with another address, on a link that works.
    good = await invited("somebody")
    r = await accept(good["token"], person)
    problem_json(r, 400, "invitation_invalid", must_not_contain=[good["email"]])
    answers["not mine", True] = r.json()
    # A suspended tenant.
    await op.execute(
        "update public.tenants set status = 'suspended' where id = $1", world["a"]
    )
    for who in (None, person):
        r = await accept(good["token"], who)
        answers["suspended", bool(who)] = problem_json(r, 400, "invitation_invalid")

    for body in answers.values():
        del body["instance"]  # the id of one request
    first = answers["unknown", False]
    different = {why: body for why, body in answers.items() if body != first}
    assert not different, different
    assert accounts.created == accounts.recovered == []


async def test_a_platform_operator_gets_the_same_refusal(
    accept, world, invited, problem_json
) -> None:
    person = await invited("operator", "used", "Operator Person")
    await world["op"].execute(
        "insert into public.platform_admins (user_id) values ($1)", person["id"]
    )
    problem_json(await accept(person["token"], person), 400, "invitation_invalid")
    assert await role(world, person) is None


async def test_a_broken_session_is_not_a_signed_out_visitor(
    api, invited, accounts, problem_json
) -> None:
    """Otherwise an expired session would send password emails."""
    person = await invited()
    r = await api.post(
        "/invitations/accept",
        headers={"Authorization": "Bearer not-a-token"},
        json={"token": person["token"]},
    )
    problem_json(r, 401, "unauthenticated")
    assert accounts.created == accounts.recovered == []


# ---------------------------------------------------------------------------
# Signed out: the first call (R5)
# ---------------------------------------------------------------------------


async def test_a_new_person_gets_an_account_and_a_password_email(
    accept, world, invited, accounts
) -> None:
    person = await invited("new")
    r = await accept(person["token"], full_name="Too Early")
    assert (r.status_code, r.json()) == (200, SETUP_SENT), r.text

    (made,) = accounts.created
    assert made == {
        "email": person["email"],
        "email_confirm": True,
        "app_metadata": {"created_by": "invitation"},
    }, "an address and nothing else, least of all a password"
    assert accounts.recovered == [person["email"]]
    # Recorded and committed before the account was created, and again after.
    assert accounts.audited_before == [["invitation.account_requested"]]
    assert await entries(world["op"], person["email"]) == [
        "invitation.account_requested",
        "invitation.account_created",
    ]
    # Nobody has joined, and the same link works once they are signed in.
    person["id"] = await world["op"].fetchval(
        "select id from auth.users where email = $1", person["email"]
    )
    assert await role(world, person) is None
    r = await accept(person["token"], person, full_name="New Person")
    assert r.json()["outcome"] == "accepted", r.text


async def test_an_unread_password_email_is_sent_again(
    accept, invited, accounts
) -> None:
    person = await invited("unread", "unused")
    # "wait": GoTrue sent one within the last minute, so there is one to open.
    for accounts.recover in (200, "wait"):
        r = await accept(person["token"])
        assert (r.status_code, r.json()) == (200, SETUP_SENT), r.text
    assert accounts.recovered == [person["email"]] * 2
    assert accounts.created == []


async def test_a_person_with_an_account_signs_in_first(
    accept, world, invited, accounts
) -> None:
    person = await invited("known", "used", "Known Person")
    r = await accept(person["token"])
    assert (r.status_code, r.json()) == (200, SIGN_IN), r.text
    assert accounts.created == accounts.recovered == []
    assert await entries(world["op"], person["email"]) == []
    assert await role(world, person) is None


async def test_two_first_calls_create_one_account(
    accept, world, invited, accounts
) -> None:
    person = await invited("new")
    accounts.together = asyncio.Barrier(2)
    answers = await asyncio.gather(*(accept(person["token"]) for _ in range(2)))
    assert [(r.status_code, r.json()) for r in answers] == [(200, SETUP_SENT)] * 2
    count = "select count(*) from auth.users where email = $1"
    assert await world["op"].fetchval(count, person["email"]) == 1
    log = await entries(world["op"], person["email"])
    assert log.count("invitation.account_created") == 1, log


@pytest.mark.parametrize("answer", ["down", 500, 401])
async def test_the_attempt_is_recorded_even_when_creation_fails(
    accept, world, invited, accounts, problem_json, answer
) -> None:
    person = await invited("new")
    accounts.create = answer
    problem_json(
        await accept(person["token"]),
        500,
        "internal_error",
        must_not_contain=[person["email"], SERVICE_KEY],
    )
    assert await entries(world["op"], person["email"]) == [
        "invitation.account_requested"
    ]
    assert accounts.recovered == []
    assert await failures(world, accept.visitor) == 0, "not the visitor's failure"

    accounts.create = 200
    assert (await accept(person["token"])).json() == SETUP_SENT


@pytest.mark.parametrize("answer", ["down", 500, 429])
async def test_an_email_that_was_not_sent_is_not_called_sent(
    accept, invited, accounts, problem_json, answer
) -> None:
    person = await invited("new")
    accounts.recover = answer
    problem_json(await accept(person["token"]), 500, "internal_error")
    # The account exists by now; trying again only sends the email.
    accounts.recover = 200
    assert (await accept(person["token"])).json() == SETUP_SENT
    assert len(accounts.created) == 1


async def test_nothing_secret_is_logged(
    accept, world, invited, accounts, caplog
) -> None:
    person = await invited("new")
    with caplog.at_level(logging.DEBUG):
        await accept(person["token"], full_name="Private Name")
        accounts.create = "down"
        await accept((await invited("other"))["token"])
        await accept(person["token"] + "x")
    logged = "\n".join(f"{r.getMessage()} {vars(r)}" for r in caplog.records)
    assert logged, "nothing was captured, so this proved nothing"
    for secret in (person["token"], person["email"], SERVICE_KEY, "Private Name"):
        assert secret not in logged
    stored = await world["op"].fetchval(
        "select string_agg(l::text, ' ') from public.audit_log l"
        " where tenant_id = $1 and action like 'invitation.acc%'",
        world["a"],
    )
    assert stored and "@" not in stored and person["token"] not in stored


# ---------------------------------------------------------------------------
# The limit (R9, FR-030)
# ---------------------------------------------------------------------------


async def test_twenty_failures_an_hour_and_a_success_uses_none(
    accept, world, invited, problem_json
) -> None:
    new, known = await invited("new"), await invited("known", "used", "Known Person")
    for n in range(LIMIT - 1):
        problem_json(await accept(f"wrong-{n}"), 400, "invitation_invalid")
    assert await failures(world, accept.visitor) == LIMIT - 1
    # Every answer that is not a refusal gives its attempt back.
    assert (await accept(new["token"])).json() == SETUP_SENT
    assert (await accept(known["token"])).json() == SIGN_IN
    assert (await accept(known["token"], known)).json()["outcome"] == "accepted"
    assert await failures(world, accept.visitor) == LIMIT - 1

    problem_json(await accept("wrong-again"), 400, "invitation_invalid")
    for token in ("wrong", new["token"]):
        refused = await accept(token)
        problem_json(refused, 429, "rate_limited")
        assert 1 <= int(refused.headers["Retry-After"]) <= 3600
    # Another visitor is not affected.
    assert (await accept(new["token"], visitor=visitor())).json() == SETUP_SENT


async def test_joining_succeeds_even_when_the_attempt_cannot_be_given_back(
    accept, world, invited, monkeypatch, caplog
) -> None:
    """The person has joined by then; an error would send them to a dead link."""
    real = invite_throttle.own_transaction

    async def no_refund(sql: str, *args):
        if "refund" in sql:
            raise ConnectionError("the database went away")
        return await real(sql, *args)

    monkeypatch.setattr(invite_throttle, "own_transaction", no_refund)
    person = await invited("known", "used", "Known Person")
    r = await accept(person["token"], person)
    assert r.status_code == 200, r.text
    assert r.json()["outcome"] == "accepted"
    assert await role(world, person) == "viewer"
    assert "could not be given back" in caplog.text


async def test_a_burst_gets_no_more_than_twenty(accept) -> None:
    answers = await asyncio.gather(
        *(accept(f"wrong-{n}") for n in range(LIMIT + 5)),
    )
    codes = [r.status_code for r in answers]
    assert (codes.count(400), codes.count(429)) == (LIMIT, 5), codes
