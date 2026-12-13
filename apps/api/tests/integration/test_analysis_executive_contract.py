"""Contract test for GET /analysis/dashboard/executive (spec 010 T041)."""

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
        return {"tenants": tenants, "users": users}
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
    headers = {"Authorization": f"Bearer {token}"}
    if tenant_id is not None:
        headers["X-Tenant-Id"] = str(tenant_id)
    return headers


async def test_executive_rejects_field_supervisor(
    api, seeded, token_factory, problem_json
):
    token = token_factory(user_id=seeded["users"]["supervisor@acme.example"])
    r = await api.get(
        "/analysis/dashboard/executive",
        params={"granularity": "month", "period_start": MONTH_START},
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    problem_json(r, 403, "role_not_permitted")


async def test_executive_rejects_non_member(api, seeded, token_factory, problem_json):
    token = token_factory(user_id=seeded["users"]["owner@globex.example"])
    r = await api.get(
        "/analysis/dashboard/executive",
        params={"granularity": "month", "period_start": MONTH_START},
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    problem_json(r, 403, "not_a_member")


async def test_executive_rejects_bad_granularity(
    api, seeded, token_factory, problem_json
):
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/dashboard/executive",
        params={"granularity": "week", "period_start": MONTH_START},
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    problem_json(r, 422, "analysis_granularity_invalid")


async def test_executive_rejects_mid_period(api, seeded, token_factory, problem_json):
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/dashboard/executive",
        params={"granularity": "month", "period_start": "2026-12-15"},
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    problem_json(r, 422, "analysis_period_invalid")
