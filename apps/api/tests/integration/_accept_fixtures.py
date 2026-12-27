# ruff: noqa: F811 -- the shared fixtures are imported by name
"""Fixtures of `test_invitation_accept.py` (spec 002 T050): GoTrue's stand-in,
a visitor who accepts, and somebody who was invited.
"""

from __future__ import annotations

import asyncio
import importlib.util
import ipaddress
import json
import random
import uuid
from typing import Any

import asyncpg
import httpx
import pytest
from _invitation_fixtures import (  # noqa: F401
    ADMIN_DSN,
    api,
    create_user,
    invite,
    outbox,
    world,
)

from api.routers import auth
from api.security import throttle

SERVICE_KEY = "test-service-key-that-must-not-leak"
PUBLISHABLE_KEY = "test-publishable-key"


def visitor() -> str:
    return str(ipaddress.ip_address("2001:db8::") + random.getrandbits(64))


class Accounts:
    """GoTrue as the API sees it. `create` and `recover` are the next answers:
    a status, `"down"`, or `"wait"`: this address got an email just now."""

    def __init__(self) -> None:
        self.create: int | str = 200
        self.recover: int | str = 200
        self.created: list[dict[str, Any]] = []
        self.recovered: list[str] = []
        self.audited_before: list[list[str]] = []
        self.together: asyncio.Barrier | None = None

    async def handle(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content or b"{}")
        key = request.headers.get("apikey")
        if request.url.path == "/auth/v1/admin/users":
            assert key == SERVICE_KEY
            assert request.headers["authorization"] == f"Bearer {SERVICE_KEY}"
            return await self._create(request, body)
        if request.url.path == "/auth/v1/recover":
            assert key == PUBLISHABLE_KEY, "only the account needs the service role"
            assert SERVICE_KEY not in str(request.headers)
            self.recovered.append(body["email"])
            return self._answer(request, self.recover)
        raise AssertionError(f"unexpected call to {request.url.path}")

    @staticmethod
    def _answer(request: httpx.Request, status: int | str) -> httpx.Response:
        if status == "down":
            raise httpx.ConnectError("refused", request=request)
        if status == "wait":
            text = "For security purposes, you can only request this after 42 seconds."
            code = "over_email_send_rate_limit"
            return httpx.Response(429, json={"error_code": code, "msg": text})
        if status == 429:
            # The limit of the whole service: the same code, but nothing was sent.
            code = "over_email_send_rate_limit"
            text = "email rate limit exceeded"
            return httpx.Response(429, json={"error_code": code, "msg": text})
        return httpx.Response(int(status), json={})

    async def _create(self, request: httpx.Request, body: dict) -> httpx.Response:
        self.created.append(body)
        if self.together:
            # Two first calls meet here, unless the API lets only one through.
            try:
                await asyncio.wait_for(self.together.wait(), 2)
            except (TimeoutError, asyncio.BrokenBarrierError):
                pass
        # A connection of its own: it sees only what the API has committed.
        op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
        try:
            self.audited_before.append(await entries(op, body["email"]))
            if self.create != 200:
                return self._answer(request, self.create)
            try:
                uid = await create_user(op, body["email"], "")
            except asyncpg.UniqueViolationError:
                return httpx.Response(422, json={"error_code": "email_exists"})
            await op.execute(
                "update auth.users set raw_app_meta_data = $2::jsonb where id = $1",
                uid,
                json.dumps(body.get("app_metadata", {})),
            )
            return httpx.Response(200, json={"id": str(uid), "email": body["email"]})
        finally:
            await op.close()


async def entries(op, email: str) -> list[str]:
    """The audit actions about the invitations of one address, in order."""
    rows = await op.fetch(
        "select l.action from public.audit_log l"
        " join public.invitations i on i.id = l.entity_id"
        " where i.email = $1 and l.action <> 'invitation.created' order by l.id",
        email,
    )
    return [r["action"] for r in rows]


@pytest.fixture(autouse=True)
async def accounts(monkeypatch):
    """Set up before `world`, so that it cleans up after it: the audit log of
    the tenant refers to whoever joined."""
    stand_in = Accounts()
    transport = httpx.MockTransport(stand_in.handle)
    monkeypatch.setattr(auth, "transport", transport)
    # The module of T053 calls GoTrue through its own `transport`, as `auth` does.
    if importlib.util.find_spec("api.security.invited_account"):
        from api.security import invited_account

        monkeypatch.setattr(invited_account, "transport", transport)
    monkeypatch.setenv("API_AUTH_URL", "http://gotrue.invalid")
    monkeypatch.setenv("SUPABASE_URL", "http://gotrue.invalid")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", PUBLISHABLE_KEY)
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", SERVICE_KEY)
    yield stand_in
    op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    await op.execute("delete from auth.users where email like '%@invited.example'")
    await op.close()


@pytest.fixture
async def accept(api, world, token_factory):
    """`accept(token, person, visitor=…, full_name=…)`; no person: signed out."""
    from api.main import create_app

    app, mine, used = create_app(), visitor(), set()

    async def _accept(
        token: str, person: dict | None = None, visitor: str | None = None, **body: Any
    ) -> httpx.Response:
        used.add(visitor or mine)
        signed_in = {}
        if person:
            bearer = token_factory(user_id=person["id"], email=person["email"])
            signed_in["Authorization"] = f"Bearer {bearer}"
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, client=(visitor or mine, 50000)),
            base_url="http://testserver",
        ) as client:
            return await client.post(
                "/invitations/accept",
                headers=signed_in,
                json={"token": token, **body},
            )

    _accept.visitor = mine
    yield _accept
    await world["op"].execute(
        "delete from public.auth_throttle where key_hash = any($1::bytea[])",
        [throttle.origin_key(v) for v in used],
    )


@pytest.fixture
def invited(world, invite, outbox):
    """Invite an address; `account` says what it has: None, "unused" or "used"."""

    async def _invited(
        label: str = "new", account: str | None = None, name: str = "", **body: Any
    ) -> dict[str, Any]:
        op, email = world["op"], f"{label}-{world['tag']}@invited.example"
        made = await invite(label, **body)
        assert made.status_code == 201, made.text
        found = {
            "email": email,
            "invitation": uuid.UUID(made.json()["id"]),
            "token": await outbox.newest_token(),
        }
        if account:
            found["id"] = await create_user(op, email, name)
        if account == "used":
            await op.execute(
                "update auth.users set last_sign_in_at = now() where id = $1",
                found["id"],
            )
        return found

    return _invited


async def role(world, person: dict) -> str | None:
    return await world["op"].fetchval(
        "select role::text from public.memberships where tenant_id = $1 and user_id = $2",
        world["a"],
        person["id"],
    )


async def failures(world, visitor: str) -> int:
    return await world["op"].fetchval(
        "select coalesce(sum(failure_count), 0)::int from public.auth_throttle"
        " where scope = 'invite_origin' and key_hash = $1",
        throttle.origin_key(visitor),
    )
