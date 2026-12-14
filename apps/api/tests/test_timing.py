"""A cross-tenant identifier is indistinguishable from an unknown one (spec
001 T042; FR-003, FR-003a).

`PATCH /members/{user_id}` with a person who belongs to ANOTHER tenant, and
with an identifier that names nobody, must answer the same bytes -- body and
headers, given the same request id -- and take the same time: medians within
10% over 200 paired samples. Nothing on the response path branches on "exists
elsewhere" (`RecordNotFound`); whether it was a probe is decided after the
response (`audit.record_id_probe`), so that work is outside the measured time
by construction, and this test is what keeps it that way.

Pairs are interleaved in a random order so drift in the machine's load falls
on both series alike.
"""

from __future__ import annotations

import os
import random
import statistics
import time
import uuid

import asyncpg
import pytest

from api.security import security_events

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)
SAMPLES = 200


@pytest.fixture
async def setup(jwks):
    from httpx import ASGITransport, AsyncClient

    from api.deps.current_user import set_jwks
    from api.main import create_app

    set_jwks(jwks)
    tag = uuid.uuid4().hex[:10]
    op = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    a, b = [
        await op.fetchval(
            "insert into public.tenants (name, slug, country, base_currency,"
            " default_locale, status) values ($1, $1, 'SA', 'SAR', 'en', 'active')"
            " returning id",
            f"tm-{n}-{tag}",
        )
        for n in ("a", "b")
    ]
    admin, other = uuid.uuid4(), uuid.uuid4()
    for uid, tenant in ((admin, a), (other, b)):
        await op.execute(
            "insert into auth.users (id, instance_id, aud, role, email, encrypted_password,"
            " email_confirmed_at, created_at, updated_at, raw_app_meta_data,"
            " raw_user_meta_data) values ($1, '00000000-0000-0000-0000-000000000000',"
            " 'authenticated', 'authenticated', $2, '', now(), now(), now(), '{}', '{}')",
            uid,
            f"tm-{uid.hex[:8]}@timing.example",
        )
        await op.execute(
            "insert into public.memberships (tenant_id, user_id, role, created_by)"
            " values ($1, $2, 'admin', $2)",
            tenant,
            uid,
        )
    async with AsyncClient(
        transport=ASGITransport(app=create_app()), base_url="http://testserver"
    ) as ac:
        yield {"api": ac, "a": a, "admin": admin, "other": other}
    await security_events.drain()
    await op.execute("delete from public.tenants where id = any($1::uuid[])", [a, b])
    for uid in (admin, other):
        if not await op.fetchval(
            "select exists (select 1 from public.security_events where actor_id = $1)",
            uid,
        ):
            await op.execute("delete from auth.users where id = $1", uid)
    await op.close()


async def test_cross_tenant_and_unknown_are_identical_in_bytes_and_time(
    setup, token_factory
) -> None:
    api = setup["api"]
    token = token_factory(user_id=setup["admin"])

    async def probe(target: uuid.UUID, request_id: str):
        started = time.perf_counter()
        r = await api.patch(
            f"/members/{target}",
            json={"role": "analyst"},
            headers={
                "Authorization": f"Bearer {token}",
                "X-Tenant-Id": str(setup["a"]),
                "X-Request-Id": request_id,
            },
        )
        return r, time.perf_counter() - started

    # Byte-identical, given the same request id (the only varying field).
    cross, _ = await probe(setup["other"], "timing-same-id")
    unknown, _ = await probe(uuid.uuid4(), "timing-same-id")
    assert cross.status_code == unknown.status_code == 404
    assert cross.content == unknown.content
    assert dict(cross.headers) == dict(unknown.headers)

    # Warm both paths, then 200 interleaved pairs.
    for _ in range(10):
        await probe(setup["other"], "warm")
        await probe(uuid.uuid4(), "warm")
    t_cross, t_unknown = [], []
    for i in range(SAMPLES):
        order = [("c", setup["other"]), ("u", uuid.uuid4())]
        random.shuffle(order)
        for kind, target in order:
            _, elapsed = await probe(target, f"timing-{i}-{kind}")
            (t_cross if kind == "c" else t_unknown).append(elapsed)
        if i % 50 == 49:
            await security_events.drain()

    m_cross, m_unknown = statistics.median(t_cross), statistics.median(t_unknown)
    gap = abs(m_cross - m_unknown) / min(m_cross, m_unknown)
    assert gap < 0.10, (
        f"medians differ by {gap:.1%}: cross-tenant {m_cross * 1000:.2f} ms, "
        f"unknown {m_unknown * 1000:.2f} ms"
    )
