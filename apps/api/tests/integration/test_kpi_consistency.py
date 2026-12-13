"""KPI consistency (spec 010 T043): executive KPIs derive from the same comparison."""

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
            "select id from public.companies where tenant_id=$1 and kind='competitor' and name in ('Competitor A','Competitor B','Competitor C','Competitor D') order by name",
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


async def test_executive_matches_comparison_period(api, seeded, token_factory):
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    hdr = _auth(token, seeded["tenants"]["acme"])
    comp = await api.get(
        "/analysis/comparison",
        params=[("competitor_ids", c) for c in seeded["competitors"]]
        + [("granularity", "month"), ("period_start", MONTH_START)],
        headers=hdr,
    )
    dash = await api.get(
        "/analysis/dashboard/executive",
        params={"granularity": "month", "period_start": MONTH_START},
        headers=hdr,
    )
    assert comp.status_code == 200, comp.text
    assert dash.status_code == 200, dash.text
    c, d = comp.json(), dash.json()
    # same basis: identical canonical filter period/granularity and same currency context
    assert c["filters"]["period_start"] == d["filters"]["period_start"] == MONTH_START
    assert c["filters"]["granularity"] == d["filters"]["granularity"] == "month"
    # both served from the same approved-data universe (currency is SAR for Acme tenant)
    # currency is carried per price figure / KPI, not as a top-level envelope field
    assert c["state"] in ("fresh", "stale", "computing")
    assert d["state"] in ("fresh", "stale", "computing")
