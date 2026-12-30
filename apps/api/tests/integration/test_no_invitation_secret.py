# ruff: noqa: F811 -- the shared fixtures are imported by name
"""The secret of an invitation link is only in its email (spec 002 T101; SC-007).

Every test of the suite is watched (`tests/_secret_watch.py`). This file takes
one invitation through its whole life, reads everything an administrator can
read afterwards, and proves that the watch notices a leak.
"""

from __future__ import annotations

import logging

import httpx
import pytest
from _accept_fixtures import accept, accounts, invited  # noqa: F401
from _invitation_fixtures import api, headers, invite, outbox, world  # noqa: F401
from _secret_watch import SecretWatch, forms

SECRET = "a-secret-of-this-test-only-0123456789"


async def test_the_whole_life_of_an_invitation_is_watched(
    api, world, headers, invited, accept, outbox, secret_watch
) -> None:
    first = await invited("life")
    again = await api.post(
        f"/invitations/{first['invitation']}/resend", headers=headers()
    )
    assert again.status_code == 201, again.text
    second = await outbox.newest_token()

    assert (await accept(first["token"])).status_code == 400  # replaced
    assert (await accept(second, email=17)).status_code == 422  # malformed
    joined = await accept(
        second,
        email=first["email"],
        password="a long enough password 1",
        full_name="New Person",
    )
    assert joined.status_code == 200, joined.text
    assert (await accept(second)).status_code == 400  # used

    reads = [
        "/invitations",
        "/members",
        "/audit-log?limit=200",
        "/audit-log?format=csv",
    ]
    for path in reads:
        assert (await api.get(path, headers=headers())).status_code == 200, path

    # What was watched: both secrets, with answers, logs and audit rows to search.
    assert {first["token"], second} <= secret_watch.secrets
    trail = secret_watch.answered[-1]
    assert "invitation.accepted" in trail and "invitation.resent" in trail
    assert any("/invitations/accept" in line for line in secret_watch.logged)
    assert not secret_watch.leaks()
    assert not await secret_watch.stored(world["op"])


@pytest.mark.parametrize("form", range(3))
async def test_the_watch_notices_a_leak(
    form: int, world, monkeypatch, secret_watch
) -> None:
    """In each place, as the secret itself and as its hash."""
    leaked = forms(SECRET)[form]
    watch = SecretWatch()
    watch.install(monkeypatch)

    async def app(scope, receive, send) -> None:
        await send({"type": "http.response.start", "status": 200, "headers": []})
        # In two parts, as a long answer is sent.
        for part in (leaked[:9], leaked[9:]):
            await send(
                {
                    "type": "http.response.body",
                    "body": part.encode(),
                    "more_body": part == leaked[:9],
                }
            )

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        await client.get("/")
    assert not watch.leaks(), "it does not know the secret yet"

    from api import mail

    mail.invitation_link("en", SECRET)
    assert len(watch.leaks()) == 1 and "an answer" in watch.leaks()[0]
    watch.handle(logging.makeLogRecord({"msg": "sent %s", "args": (leaked,)}))
    assert len(watch.leaks()) == 2
    assert leaked not in str(watch.leaks())

    row = world["op"].transaction()
    await row.start()
    try:
        assert not await watch.stored(world["op"])
        await world["op"].execute(
            "insert into public.audit_log (tenant_id, actor_type, action, entity_type,"
            " metadata) values ($1, 'system', 'invitation.created', 'invitation',"
            " jsonb_build_object('note', $2::text))",
            world["a"],
            leaked,
        )
        assert await watch.stored(world["op"]) == ["public.audit_log"]
    finally:
        await row.rollback()
        # The watch around this test saw the same answer, and would fail it.
        assert len(secret_watch.leaks()) == 1
        secret_watch.secrets.clear()
