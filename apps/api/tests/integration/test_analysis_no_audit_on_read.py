"""GET analysis routes write no audit row (spec 010 T058)."""

from __future__ import annotations

import os
from typing import Any

import pytest

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)
MONTH_START = "2026-12-01"


@pytest.fixture
async def seeded() -> dict[str, Any]:
    import asyncpg

    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        tenants = {
            r["slug"]: r["id"]
            for r in await conn.fetch("select id, slug from public.tenants")
        }
        users = {
            r["email"]: r["id"]
            for r in await conn.fetch("select id, email from auth.users")
        }
        comps = await conn.fetch(
            "select id from public.companies where tenant_id=$1 and kind='competitor' and name in ('Competitor A','Competitor B') order by name",
            tenants["acme"],
        )
        return {
            "tenants": tenants,
            "users": users,
            "competitors": [str(r["id"]) for r in comps],
        }
    finally:
        await conn.close()


@pytest.fixture
async def api(jwks):
    from httpx import ASGITransport, AsyncClient

    from api.deps.current_user import set_jwks
    from api.main import create_app

    set_jwks(jwks)
    app = create_app()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as ac:
        yield ac


def _auth(token: str, tenant_id: Any | None = None) -> dict[str, str]:
    h = {"Authorization": f"Bearer {token}"}
    if tenant_id is not None:
        h["X-Tenant-Id"] = str(tenant_id)
    return h


async def _audit_count(*, tenant_id, actor_id) -> int:
    """Count audit rows attributable to this test's tenant+actor only.

    Scoped so unrelated concurrent writers (other tests/xdist/bg jobs) cannot
    flip the assertion. A read must not append an audit row for this actor.
    """
    import asyncpg

    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        return int(
            await conn.fetchval(
                """
                select count(*)
                  from public.audit_log
                 where tenant_id = $1
                   and actor_id = $2
                """,
                tenant_id,
                actor_id,
            )
        )
    finally:
        await conn.close()


async def test_analysis_reads_write_no_audit_row(api, seeded, token_factory):
    """GET /analysis/comparison and GET /analysis/dashboard/executive write no audit row."""
    tenant_id = seeded["tenants"]["acme"]
    actor_id = seeded["users"]["analyst@acme.example"]
    token = token_factory(user_id=actor_id)
    headers = _auth(token, tenant_id)

    before = await _audit_count(tenant_id=tenant_id, actor_id=actor_id)

    r_comp = await api.get(
        "/analysis/comparison",
        params=[("competitor_ids", c) for c in seeded["competitors"]]
        + [("granularity", "month"), ("period_start", MONTH_START)],
        headers=headers,
    )
    assert r_comp.status_code == 200, r_comp.text

    r_dash = await api.get(
        "/analysis/dashboard/executive",
        params={"granularity": "month", "period_start": MONTH_START},
        headers=headers,
    )
    assert r_dash.status_code == 200, r_dash.text

    after = await _audit_count(tenant_id=tenant_id, actor_id=actor_id)
    assert after == before
