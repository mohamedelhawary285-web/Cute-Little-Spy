# ruff: noqa: F811 -- the shared fixtures are imported by name
"""The list of invitations, the hourly email limit and the state of each email
(spec 002 T038; contracts/http-api.md "Invitations", research.md R8, FR-020 to
FR-022). Inviting, sending again and revoking: `test_invitations_workflow.py`.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from _invitation_fixtures import (  # noqa: F401
    api,
    create_user,
    headers,
    invite,
    outbox,
    world,
)

EXPIRED = {
    "created_at": "now() - interval '8 days'",
    "expires_at": "now() - interval '1 day'",
}


@pytest.fixture
def read(api, headers):
    """One page of the list, as an Owner reads it."""

    async def _read(**params) -> dict:
        r = await api.get("/invitations", headers=headers(), params=params)
        assert r.status_code == 200, r.text
        return r.json()

    return _read


@pytest.fixture
def pages(read):
    """The ids of every page, page by page."""

    async def _pages(**params) -> list[list[str]]:
        found, cursor = [], None
        while len(found) < 20:
            page = await read(**params, **({"cursor": cursor} if cursor else {}))
            found.append([item["id"] for item in page["items"]])
            cursor = page["next_cursor"]
            if cursor is None:
                return found
        raise AssertionError("the list never ends")

    return _pages


def _sent(moment: datetime) -> dict[str, str]:
    """The columns of an invitation sent at `moment`."""
    created = f"'{moment.isoformat()}'::timestamptz"
    return {"created_at": created, "expires_at": f"{created} + interval '7 days'"}


# ---------------------------------------------------------------------------
# Order, pages and the status filter
# ---------------------------------------------------------------------------


async def test_newest_first_in_pages_without_gaps_or_repeats(
    world, read, pages
) -> None:
    start = datetime.now(UTC) - timedelta(hours=5)
    # Written out of order, so that the order of writing proves nothing.
    ids = {}
    for n in (3, 0, 4, 1, 2):
        ids[n] = str(
            await world["stored"](
                world["a"], f"p{n}", **_sent(start + timedelta(minutes=n))
            )
        )
    newest_first = [ids[n] for n in (4, 3, 2, 1, 0)]
    assert await pages(limit=2) == [
        newest_first[:2],
        newest_first[2:4],
        newest_first[4:],
    ]
    # An exact fit has no empty page after it.
    assert await pages(limit=5) == [newest_first]

    # One that arrives while somebody pages moves nothing on the next page.
    first = await read(limit=2)
    await world["stored"](world["a"], "arrived")
    second = await read(limit=2, cursor=first["next_cursor"])
    assert [i["id"] for i in second["items"]] == newest_first[2:4]


async def test_rows_of_one_moment_are_each_listed_once(world, pages) -> None:
    moment = _sent(datetime.now(UTC) - timedelta(hours=5))
    ids = {str(await world["stored"](world["a"], f"m{n}", **moment)) for n in range(7)}
    found = await pages(limit=2)
    assert [len(page) for page in found] == [2, 2, 2, 1]
    assert {i for page in found for i in page} == ids


async def test_each_status_filter_with_its_own_pages(world, pages, read) -> None:
    """Three of each status, mixed in time, so that a page cut before the
    filter would come out short."""
    start = datetime.now(UTC) - timedelta(days=2)
    ended = datetime.now(UTC) - timedelta(days=8)
    expected: dict[str, list[str]] = {}
    for n in range(3):
        at = _sent(start + timedelta(minutes=n))
        new = await world["stored"](world["a"], f"pending{n}", **at)
        rows = {
            "pending": new,
            "accepted": {**at, "accepted_at": "now()"},
            "revoked": {**at, "revoked_at": "now()"},
            "superseded": {
                **at,
                "revoked_at": "now()",
                "superseded_by": f"'{new}'::uuid",
            },
            # Past its date; no job has stamped it yet, except the last.
            "expired": {
                **_sent(ended + timedelta(minutes=n)),
                **({"expired_at": "now()"} if n == 2 else {}),
            },
        }
        for status, row in rows.items():
            if isinstance(row, dict):
                row = await world["stored"](world["a"], f"{status}{n}", **row)
            expected.setdefault(status, []).insert(0, str(row))

    for status, ids in expected.items():
        assert await pages(status=status, limit=2) == [ids[:2], ids[2:]], status
        items = (await read(status=status))["items"]
        assert {i["status"] for i in items} == {status}
    everything = [i for page in await pages(limit=4) for i in page]
    assert sorted(everything) == sorted(i for ids in expected.values() for i in ids)


async def test_an_ended_invitation_keeps_its_own_status(world, read) -> None:
    """The first match wins: a date in the past does not turn an accepted or
    revoked invitation into an expired one."""
    for status in ("accepted", "revoked"):
        await world["stored"](
            world["a"],
            status,
            **EXPIRED,
            **{f"{status}_at": "now() - interval '2 days'"},
        )
    items = (await read())["items"]
    assert sorted(i["status"] for i in items) == ["accepted", "revoked"]
    assert (await read(status="expired"))["items"] == []


@pytest.mark.parametrize(
    "params",
    [{"status": "replaced"}, {"limit": 0}, {"limit": 201}, {"cursor": "not-one"}],
    ids=lambda p: "-".join(p),
)
async def test_a_question_outside_the_contract_is_refused(
    api, headers, problem_json, params
) -> None:
    r = await api.get("/invitations", headers=headers(), params=params)
    problem_json(r, 422, "validation_failed")


async def test_what_the_list_says_about_each_one(world, read) -> None:
    sender = world["people"]["admin"]
    # An account that is gone afterwards: it never wrote an audit entry.
    left = await create_user(world["op"], f"left-{world['tag']}@x.example", "Left")
    a = world["a"]
    known = await world["stored"](
        a,
        "known",
        invited_by=f"'{sender['id']}'::uuid",
        role="'field_supervisor'",
        accepted_at="now()",
        skipped_regions="2",
    )
    gone = await world["stored"](a, "gone", invited_by=f"'{left}'::uuid")
    await world["op"].execute("delete from auth.users where id = $1", left)
    erased = await world["stored"](
        a,
        "erased",
        created_at="now() - interval '100 days'",
        expires_at="now() - interval '93 days'",
        expired_at="now() - interval '93 days'",
        email_erased_at="now()",
    )
    items = {i["id"]: i for i in (await read())["items"]}

    def said(row, *fields):
        return tuple(items[str(row)][f] for f in fields)

    about = ("invited_by", "invited_by_name", "skipped_regions", "email_erased")
    assert said(known, *about) == (str(sender["id"]), sender["name"], 2, False)
    assert said(gone, *about) == (None, None, 0, False)
    assert said(erased, "status", "email_erased") == ("expired", True)


# ---------------------------------------------------------------------------
# 50 emails an hour (FR-022)
# ---------------------------------------------------------------------------


async def _already_sent(world, count: int, age: str = "10 minutes") -> list:
    return [
        await world["stored"](
            world["a"],
            f"sent-{age.split()[0]}-{n}",
            created_at=f"now() - interval '{age}'",
        )
        for n in range(count)
    ]


async def test_the_limit_counts_sending_again_and_ends_after_an_hour(
    api, world, headers, invite, outbox, read, problem_json
) -> None:
    (oldest,) = await _already_sent(world, 1, "30 minutes")
    recent = await _already_sent(world, 48)
    # The 50th email is one that is sent again, and it counts.
    again = await api.post(f"/invitations/{recent[0]}/resend", headers=headers())
    assert again.status_code == 201, again.text

    for refused in (
        await invite("over"),
        await api.post(f"/invitations/{recent[1]}/resend", headers=headers()),
    ):
        problem_json(refused, 429, "rate_limited")
        # Until the oldest of the 50 is an hour old.
        assert 1700 <= int(refused.headers["Retry-After"]) <= 1801
    assert len(await outbox.settled()) == 1
    pending = (await read(status="pending", limit=200))["items"]
    assert str(recent[1]) in {i["id"] for i in pending}, "the refused one is untouched"

    # Revoking sends nothing, so the limit does not stop it.
    gone = await api.delete(f"/invitations/{recent[2]}", headers=headers())
    assert gone.status_code == 204, gone.text
    problem_json(await invite("over"), 429, "rate_limited")

    await world["op"].execute(
        "update public.invitations set created_at = now() - interval '61 minutes'"
        " where id = $1",
        oldest,
    )
    assert (await invite("over")).status_code == 201
    problem_json(await invite("more"), 429, "rate_limited")
    assert len(await outbox.settled()) == 2


async def test_two_at_once_do_not_pass_the_limit_together(
    world, invite, outbox
) -> None:
    await _already_sent(world, 49)
    answers = await asyncio.gather(invite("one", "owner"), invite("two", "admin"))
    assert sorted(r.status_code for r in answers) == [201, 429], [
        r.text for r in answers
    ]
    assert len(await outbox.settled()) == 1


# ---------------------------------------------------------------------------
# The state of the email (FR-021, R8)
# ---------------------------------------------------------------------------


async def _email_status(read, invitation_id) -> tuple[str, str]:
    items = {i["id"]: i for i in (await read())["items"]}
    found = items[str(invitation_id)]
    return found["status"], found["email_status"]


async def test_an_accepted_email_is_sent(world, invite, outbox, read) -> None:
    made = (await invite("fine")).json()
    assert made["email_status"] == "sending"
    (message,) = await outbox.settled()
    assert message["to"] == [made["email"]]
    assert await _email_status(read, made["id"]) == ("pending", "sent")


def _timeout(request):
    raise httpx.ReadTimeout("too slow", request=request)


@pytest.mark.parametrize("fault", ("status 500", "timeout", "no key"))
async def test_a_failed_email_can_be_sent_again(
    api, headers, invite, outbox, read, monkeypatch, fault
) -> None:
    if fault == "status 500":
        outbox.answer = lambda request: httpx.Response(500)
    elif fault == "timeout":
        outbox.answer = _timeout
    else:
        monkeypatch.delenv("RESEND_API_KEY")
    r = await invite("unlucky")
    assert r.status_code == 201, "the invitation itself is made"
    tried = await outbox.settled()
    assert len(tried) == (0 if fault == "no key" else 1)
    made = r.json()["id"]
    assert await _email_status(read, made) == ("pending", "failed")

    monkeypatch.setenv("RESEND_API_KEY", "re_test_restored")
    outbox.answer = lambda request: httpx.Response(200, json={"id": "mail-2"})
    again = await api.post(f"/invitations/{made}/resend", headers=headers())
    assert again.status_code == 201, again.text
    assert len(await outbox.settled()) == len(tried) + 1
    assert await _email_status(read, again.json()["id"]) == ("pending", "sent")


async def test_an_interrupted_email_is_reported_as_failed(world, read) -> None:
    """The process stopped between saving and sending: nobody writes `failed`."""

    async def left_sending(label: str, age: str):
        when = f"now() - interval '{age}'"
        return await world["stored"](
            world["a"],
            label,
            created_at=when,
            email_status="'sending'",
            email_status_at=when,
        )

    stopped = await left_sending("stopped", "125 seconds")
    under_way = await left_sending("underway", "60 seconds")
    assert await _email_status(read, stopped) == ("pending", "failed")
    assert await _email_status(read, under_way) == ("pending", "sending")


async def test_nothing_is_sent_when_the_save_fails_at_the_end(
    world, invite, outbox
) -> None:
    """The route has chosen its 201 and the commit then fails. The trigger
    fires for this test's own address only, and is removed afterwards."""
    op, name = world["op"], f"zz_doomed_{world['tag']}"
    address = f"doomed-{world['tag']}@invited.example"
    try:
        await op.execute(
            f"""
            create function public.{name}() returns trigger language plpgsql as
              $f$ begin raise exception 'doomed' using errcode = '23514'; end $f$;
            create constraint trigger {name} after insert on public.invitations
              deferrable initially deferred for each row
              when (new.email = '{address}') execute function public.{name}();
            """
        )
        r = await invite(email=address)
    finally:
        await op.execute(f"drop trigger if exists {name} on public.invitations")
        await op.execute(f"drop function if exists public.{name}()")
    assert r.status_code >= 400, r.text
    assert await outbox.settled() == []
    assert not await op.fetchval(
        "select count(*) from public.invitations where tenant_id = $1", world["a"]
    )
