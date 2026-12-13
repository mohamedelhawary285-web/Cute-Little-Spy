"""Project filter is not an access boundary (spec 010 T072, D25)."""

from __future__ import annotations
import os
import uuid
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


async def test_project_filter_does_not_grant_cross_tenant_access(
    api, seeded, token_factory, problem_json
):
    """project_id never widens access and cannot be used to reach another tenant's data (D25)."""
    token = token_factory(user_id=seeded["users"]["analyst@globex.example"])
    # Globex actor tries to read Acme competitor ids with an arbitrary project_id
    r = await api.get(
        "/analysis/comparison",
        params={
            "competitor_ids": [seeded["competitors"][0]],
            "granularity": "month",
            "period_start": MONTH_START,
            "project_id": str(uuid.uuid4()),
        },
        headers=_auth(token, seeded["tenants"]["globex"]),
    )
    problem_json(r, 404, "not_found")
