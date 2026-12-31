"""Shared fixtures for the invitation tests (spec 002 T037, T038).

The app commits on its own `api_user` connections, so each test builds its own
two tenants and removes them afterwards, as `test_members.py` does.

`outbox` stands in for the email service (R8): `api.mail` reads its settings
from the environment at the moment it sends, and takes its HTTP transport from
the module attribute `api.mail.transport`. Nothing leaves this machine.
"""

from __future__ import annotations

import json
import os
import re
import uuid
from collections.abc import Callable
from typing import Any

import asyncpg
import httpx
import pytest

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)
ROLES = ("owner", "admin", "analyst", "field_supervisor", "viewer")
WEB_BASE_URL = "https://web.example"
MAIL_KEY = "re_test_key_that_must_not_leak"

#: The secret as it stands in the link: `…/invite/accept#token=<secret>` (R4).
LINK = re.compile(r"/(en|ar)/invite/accept#token=([A-Za-z0-9_-]+)")


async def create_user(op: asyncpg.Connection, email: str, name: str) -> uuid.UUID:
    uid = uuid.uuid4()
    await op.execute(
        """
        insert into auth.users (id, instance_id, aud, role, email, encrypted_password,
                                email_confirmed_at, created_at, updated_at,
                                raw_app_meta_data, raw_user_meta_data)
        values ($1, '00000000-0000-0000-0000-000000000000', 'authenticated',
                'authenticated', $2,
                '$2a$10$0000000000000000000000000000000000000000000000000000',
                now(), now(), now(), '{}', jsonb_build_object('full_name', $3::text))
        """,
        uid,
        email,
        name,
    )
    return uid


@pytest.fixture
async def api(jwks):
    from api.deps.current_user import set_jwks
    from api.main import create_app

    set_jwks(jwks)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app()), base_url="http://testserver"
    ) as ac:
        yield ac


class Outbox:
    """What the email service was asked to send, and how it answers."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.answer: Callable[[httpx.Request], httpx.Response] = (
            lambda request: httpx.Response(200, json={"id": "mail-1"})
        )

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.answer(request)

    @property
    def messages(self) -> list[dict[str, Any]]:
        return [json.loads(r.content) for r in self.requests]

    async def settled(self) -> list[dict[str, Any]]:
        """Wait for the background sends, then the messages."""
        from api import mail

        await mail.drain()
        return self.messages

    async def newest_token(self) -> str:
        found = LINK.search((await self.settled())[-1]["html"])
        assert found, "the email carries no invitation link"
        return found.group(2)


@pytest.fixture
async def outbox(monkeypatch):
    from api import mail

    box = Outbox()
    monkeypatch.setattr(mail, "transport", httpx.MockTransport(box._handle))
    monkeypatch.setenv("RESEND_API_KEY", MAIL_KEY)
    monkeypatch.setenv("MAIL_FROM", "LCCS <no-reply@web.example>")
    monkeypatch.setenv("WEB_BASE_URL", WEB_BASE_URL)
    monkeypatch.setenv("MAIL_API_URL", "http://mail.test/emails")
    yield box
    await mail.drain()


@pytest.fixture
async def world(outbox, secret_watch):
    """Tenant `a` with one member per role and a region; tenant `b` with an
    Owner, a region and an invitation of its own."""
    from api import mail
    from api.security import security_events

    tag = uuid.uuid4().hex[:12]
    op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    users: list[uuid.UUID] = []
    tenants: list[uuid.UUID] = []

    async def tenant(label: str, locale: str = "en") -> uuid.UUID:
        tid = await op.fetchval(
            """
            insert into public.tenants (name, slug, country, base_currency, default_locale, status)
            values ($1, $1, 'SA', 'SAR', $2, 'active') returning id
            """,
            f"iv-{label}-{tag}",
            locale,
        )
        tenants.append(tid)
        return tid

    async def member(tid: uuid.UUID, role: str, label: str) -> dict[str, Any]:
        email = f"{label}-{tag}@members.example"
        uid = await create_user(op, email, f"{label.title()} {tag}")
        users.append(uid)
        await op.execute(
            "insert into public.memberships (tenant_id, user_id, role, created_by)"
            " values ($1, $2, $3::app.member_role, $2)",
            tid,
            uid,
            role,
        )
        return {"id": uid, "email": email, "name": f"{label.title()} {tag}"}

    async def region(tid: uuid.UUID, name: str) -> uuid.UUID:
        return await op.fetchval(
            "insert into public.regions (tenant_id, name_en, name_ar, country)"
            " values ($1, $2, $2, 'SA') returning id",
            tid,
            f"{name} {tag}",
        )

    async def stored(tid: uuid.UUID, label: str, **columns: Any) -> uuid.UUID:
        """An invitation written directly, for a state the API cannot make at
        once (expired, an hour old). `columns` are SQL expressions."""
        values = {
            "role": "'viewer'",
            "created_at": "now()",
            "expires_at": "now() + interval '1 day'",
            **columns,
        }
        return await op.fetchval(
            f"insert into public.invitations (tenant_id, email, token_hash, {', '.join(values)})"
            f" values ($1, $2, sha256($3::text::bytea), {', '.join(values.values())})"
            " returning id",
            tid,
            f"{label}-{tag}@invited.example",
            uuid.uuid4().hex,
        )

    try:
        a, b = await tenant("a"), await tenant("b")
        people = {role: await member(a, role, role.replace("_", "")) for role in ROLES}
        outsider = await member(b, "owner", "outsider")
        yield {
            "op": op,
            "a": a,
            "b": b,
            "people": people,
            "outsider": outsider,
            "region_a": await region(a, "North"),
            "region_b": await region(b, "South"),
            "invited_b": await stored(b, "theirs"),
            "tenant": tenant,
            "member": member,
            "region": region,
            "stored": stored,
            "tag": tag,
        }
    finally:
        await mail.drain()
        await security_events.drain()
        leaked = await secret_watch.stored(op)
        for tid in tenants:
            await op.execute("delete from public.tenants where id = $1", tid)
        await op.execute(
            """
            delete from auth.users u where u.id = any($1::uuid[])
               and not exists (select 1 from public.security_events s where s.actor_id = u.id)
               and not exists (select 1 from public.audit_log l where l.actor_id = u.id)
            """,
            users,
        )
        await op.close()
        assert not leaked, f"the secret of an invitation link is in {leaked}"


@pytest.fixture
def headers(world, token_factory):
    """`headers("admin")`: that member of tenant `a`; or any person and tenant."""

    def _headers(who: Any = "owner", tenant_id: Any = None) -> dict[str, str]:
        person = world["people"][who] if isinstance(who, str) else who
        token = token_factory(user_id=person["id"], email=person["email"])
        return {
            "Authorization": f"Bearer {token}",
            "X-Tenant-Id": str(tenant_id or world["a"]),
        }

    return _headers


@pytest.fixture
def invite(api, world, headers):
    """Send an invitation from tenant `a` and return the raw response."""

    async def _invite(label: str = "new", who: Any = "owner", **body: Any) -> Any:
        return await api.post(
            "/invitations",
            headers=headers(who),
            json={
                "email": f"{label}-{world['tag']}@invited.example",
                "role": "viewer",
                **body,
            },
        )

    return _invite
