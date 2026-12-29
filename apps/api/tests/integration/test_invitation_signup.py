# ruff: noqa: F811 -- the shared fixtures are imported by name
"""`POST /invitations/accept` for a person with no account (D80; spec 002 R5,
FR-024 to FR-026): one call makes the account with the password they chose,
signs them in and joins. The rest of the route is in `test_invitation_accept.py`.

GoTrue is replaced by an httpx transport (`accounts`). Nothing leaves this
machine.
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
)
from _invitation_fixtures import (  # noqa: F401
    api,
    create_user,
    headers,
    invite,
    outbox,
    world,
)

NOTHING_YET = {"tenant_id": None, "role": None, "session": None}
ACCOUNT_REQUIRED = {"outcome": "account_required", **NOTHING_YET}
SIGN_IN = {"outcome": "sign_in_required", **NOTHING_YET}
PASSWORD = "fresh-beans-2027"
NEW = {"password": PASSWORD, "full_name": "New Person"}


async def test_looking_changes_nothing(accept, world, invited, accounts) -> None:
    """The page asks what the visitor needs before anybody accepts (FR-024)."""
    new, known = await invited("new"), await invited("known", "used", "Known Person")
    r = await accept(new["token"], full_name="Too Early")
    assert (r.status_code, r.json()) == (200, ACCOUNT_REQUIRED), r.text
    r = await accept(known["token"])
    assert (r.status_code, r.json()) == (200, SIGN_IN), r.text
    assert accounts.created == accounts.signed_in == []
    for person in (new, known):
        assert await entries(world["op"], person["email"]) == []
    assert await role(world, known) is None


async def test_a_new_person_joins_in_one_step(accept, world, invited, accounts) -> None:
    person = await invited("new", role="analyst")
    typed = f"  {person['email'].upper()} "
    r = await accept(
        person["token"], email=typed, password=PASSWORD, full_name="  منى عادل "
    )
    assert r.status_code == 200, r.text
    person["id"] = await world["op"].fetchval(
        "select id from auth.users where email = $1", person["email"]
    )
    assert r.json() == {
        "outcome": "accepted",
        "tenant_id": str(world["a"]),
        "role": "analyst",
        "session": {
            "access_token": "session-access",
            "refresh_token": "session-refresh",
            "expires_in": 3600,
            "token_type": "bearer",
            "user": {"id": str(person["id"])},
        },
    }
    assert accounts.created == [
        {
            "email": person["email"],
            "password": PASSWORD,
            "email_confirm": True,
            "app_metadata": {"created_by": "invitation"},
        }
    ]
    # With the person's own password and the publishable key, as any sign-in.
    assert accounts.signed_in == [{"email": person["email"], "password": PASSWORD}]
    assert await role(world, person) == "analyst"
    saved = "select full_name from public.profiles where user_id = $1"
    assert await world["op"].fetchval(saved, person["id"]) == "منى عادل"
    # Recorded and committed before the account was created, and again after.
    assert accounts.audited_before == [["invitation.account_requested"]]
    assert await entries(world["op"], person["email"]) == [
        "invitation.account_requested",
        "invitation.account_created",
        "invitation.accepted",
    ]


async def test_nothing_is_created_without_a_name_or_a_good_password(
    accept, world, invited, accounts, problem_json
) -> None:
    person = await invited("new")
    for name in ({}, {"full_name": None}, {"full_name": "  "}):
        refused = await accept(
            person["token"], email=person["email"], password=PASSWORD, **name
        )
        problem_json(refused, 422, "name_required")
    # GoTrue's own limits differ between environments; ours hold in each (FR-017).
    for password in ("short-1", "", "x1" * 37, "é" * 36 + "1"):
        refused = await accept(person["token"], password=password, full_name="New")
        shown = [password] if password else []
        problem_json(refused, 422, "validation_failed", must_not_contain=shown)
    assert accounts.created == []
    assert await entries(world["op"], person["email"]) == []

    accounts.create = "weak"
    problem_json(
        await accept(person["token"], email=person["email"], **NEW),
        422,
        "password_refused",
    )
    assert accounts.signed_in == []
    assert await failures(world, accept.visitor) == 0, "not a dead link"
    accounts.create = 200
    assert (await accept(person["token"], email=person["email"], **NEW)).json()[
        "outcome"
    ] == "accepted"


async def test_the_address_must_be_the_invited_one(
    accept, world, invited, accounts, problem_json
) -> None:
    """A link that was passed on is not enough, and no answer names the address."""
    person = await invited("new")
    wrong = ({}, {"email": None}, {"email": ""}, {"email": "x@invited.example"})
    for typed in wrong:
        problem_json(
            await accept(person["token"], **typed, **NEW),
            422,
            "invitation_email_mismatch",
            must_not_contain=[person["email"]],
        )
    assert accounts.created == []
    assert await entries(world["op"], person["email"]) == []
    assert await failures(world, accept.visitor) == len(wrong), "guesses are limited"


@pytest.mark.parametrize("account", ["used", "unused"])
async def test_an_invitation_never_touches_an_account_that_exists(
    accept, world, invited, accounts, account
) -> None:
    """Whoever holds the link must not get into, or change, somebody's account."""
    person = await invited("known", account, "Known Person")
    r = await accept(person["token"], email=person["email"], **NEW)
    assert (r.status_code, r.json()) == (200, SIGN_IN), r.text
    assert accounts.created == accounts.signed_in == []
    assert await entries(world["op"], person["email"]) == []
    assert await role(world, person) is None


async def test_two_new_calls_create_one_account(
    accept, world, invited, accounts
) -> None:
    person = await invited("new")
    accounts.together = asyncio.Barrier(2)
    answers = await asyncio.gather(
        *(accept(person["token"], email=person["email"], **NEW) for _ in range(2))
    )
    assert [r.status_code for r in answers] == [200, 200], [r.text for r in answers]
    outcomes = sorted(r.json()["outcome"] for r in answers)
    assert outcomes == ["accepted", "sign_in_required"]
    count = "select count(*) from auth.users where email = $1"
    assert await world["op"].fetchval(count, person["email"]) == 1
    log = await entries(world["op"], person["email"])
    assert log.count("invitation.account_created") == 1, log
    assert log.count("invitation.accepted") == 1, log


@pytest.mark.parametrize("answer", ["down", 500, 401])
async def test_the_attempt_is_recorded_even_when_creation_fails(
    accept, world, invited, accounts, problem_json, answer
) -> None:
    person = await invited("new")
    accounts.create = answer
    problem_json(
        await accept(person["token"], email=person["email"], **NEW),
        500,
        "internal_error",
        must_not_contain=[person["email"], SERVICE_KEY, PASSWORD],
    )
    assert await entries(world["op"], person["email"]) == [
        "invitation.account_requested"
    ]
    assert accounts.signed_in == []
    assert await failures(world, accept.visitor) == 0, "not the visitor's failure"

    accounts.create = 200
    assert (await accept(person["token"], email=person["email"], **NEW)).json()[
        "outcome"
    ] == "accepted"


@pytest.mark.parametrize("answer", ["down", 500, 429])
async def test_who_got_an_account_but_no_session_signs_in_with_it(
    accept, world, invited, accounts, problem_json, answer
) -> None:
    person = await invited("new")
    accounts.sign_in = answer
    problem_json(
        await accept(person["token"], email=person["email"], **NEW),
        500,
        "internal_error",
    )
    # The account has the password they chose, so the usual way in works.
    assert (await accept(person["token"])).json() == SIGN_IN
    assert len(accounts.created) == 1
    person["id"] = await world["op"].fetchval(
        "select id from auth.users where email = $1", person["email"]
    )
    r = await accept(person["token"], person, full_name="New Person")
    assert r.json()["outcome"] == "accepted", r.text


async def test_the_first_sign_in_is_in_the_security_log(
    accept, world, invited, accounts
) -> None:
    from api.security import security_events

    person = await invited("new")
    r = await accept(person["token"], email=person["email"], **NEW)
    await security_events.drain()
    started = await world["op"].fetchval(
        "select count(*) from public.platform_audit_log"
        " where action = 'session.started' and actor_id = $1::uuid",
        r.json()["session"]["user"]["id"],
    )
    assert started == 1


async def test_nothing_secret_is_logged(
    accept, world, invited, accounts, caplog
) -> None:
    person = await invited("new")
    with caplog.at_level(logging.DEBUG):
        joined = await accept(
            person["token"],
            email=person["email"],
            password=PASSWORD,
            full_name="Private Name",
        )
        assert joined.json()["outcome"] == "accepted", joined.text
        accounts.create = "down"
        other, third = await invited("other"), await invited("third")
        await accept(other["token"], email=other["email"], **NEW)
        accounts.create = "weak"
        await accept(third["token"], email=third["email"], **NEW)
        await accept(person["token"] + "x", **NEW)
    logged = "\n".join(f"{r.getMessage()} {vars(r)}" for r in caplog.records)
    assert logged, "nothing was captured, so this proved nothing"
    secrets = [person["token"], person["email"], SERVICE_KEY, "Private Name"]
    for secret in [*secrets, PASSWORD, "session-access", "session-refresh"]:
        assert secret not in logged
    stored = await world["op"].fetchval(
        "select string_agg(l::text, ' ') from public.audit_log l"
        " where tenant_id = $1 and action like 'invitation.acc%'",
        world["a"],
    )
    assert stored and "@" not in stored and person["token"] not in stored
