"""Cross-tenant isolation for analysis routes (spec 010 T056)."""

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
        acme_comp = await conn.fetchval(
            "select id from public.companies where tenant_id=$1 and name='Competitor A'",
            tenants["acme"],
        )
        globex_own = await conn.fetchval(
            "select id from public.companies where tenant_id=$1 and kind='own'",
            tenants["globex"],
        )
        acme_region = await conn.fetchval(
            "select id from public.regions where tenant_id=$1 limit 1", tenants["acme"]
        )
        return {
            "tenants": tenants,
            "users": users,
            "acme_comp": str(acme_comp),
            "globex_own": str(globex_own),
            "acme_region": str(acme_region) if acme_region else None,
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


async def _project_membership_table_exists() -> bool:
    import asyncpg

    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        reg = await conn.fetchval(
            "select to_regclass('public.research_project_companies')"
        )
        return reg is not None
    finally:
        await conn.close()


ACME_NAMES = (
    "Acme Retail Co",
    "Competitor A",
    "Competitor B",
    "Competitor C",
    "Competitor D",
    "Acme Archived Co",
)


async def test_acme_competitor_id_rejected_for_globex_actor(
    api, seeded, token_factory, problem_json
):
    """A Globex analyst presenting an Acme competitor id gets 404 (no existence leak)."""
    token = token_factory(user_id=seeded["users"]["analyst@globex.example"])
    r = await api.get(
        "/analysis/comparison",
        params={
            "competitor_ids": [seeded["acme_comp"]],
            "granularity": "month",
            "period_start": MONTH_START,
        },
        headers=_auth(token, seeded["tenants"]["globex"]),
    )
    body = problem_json(r, 404, "not_found")
    assert seeded["acme_comp"] not in str(body)


async def test_globex_comparison_contains_no_acme_data(api, seeded, token_factory):
    """Globex comparison figure must never include Acme company names (cross-tenant leak guard)."""
    token = token_factory(user_id=seeded["users"]["analyst@globex.example"])
    # Use Globex's own in-tenant company as the comparison target (tenant-membership passes).
    r = await api.get(
        "/analysis/comparison",
        params={
            "competitor_ids": [seeded["globex_own"]],
            "granularity": "month",
            "period_start": MONTH_START,
        },
        headers=_auth(token, seeded["tenants"]["globex"]),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    # Positive: only Globex tenant data is present.
    figures = body["figures"]
    if figures is not None:
        names = {c["name"] for c in figures["companies"]}
        for forbidden in ACME_NAMES:
            assert forbidden not in names
        assert "Globex Retail" in names
        # No company id from Acme may appear in the figure maps.
        assert seeded["acme_comp"] not in figures["prices"]
        assert seeded["acme_comp"] not in figures["market_share"]
        assert seeded["acme_comp"] not in figures["presence"]
    # Also ensure no Acme name leaks anywhere in the serialized body.
    text = str(body)
    for forbidden in ACME_NAMES:
        assert forbidden not in text


async def test_foreign_region_id_returns_not_found(
    api, seeded, token_factory, problem_json
):
    """A region_id belonging to another tenant is 404 not_found (no existence leak)."""
    if not seeded["acme_region"]:
        pytest.skip("no Acme region in seed")
    token = token_factory(user_id=seeded["users"]["analyst@globex.example"])
    r = await api.get(
        "/analysis/dashboard/executive",
        params={
            "granularity": "month",
            "period_start": MONTH_START,
            "region_id": seeded["acme_region"],
        },
        headers=_auth(token, seeded["tenants"]["globex"]),
    )
    problem_json(r, 404, "not_found")
    assert seeded["acme_region"] not in r.text


async def test_foreign_project_id_returns_not_found_when_membership_table_exists(
    api, seeded, token_factory, problem_json
):
    """A project_id belonging to another tenant is 404 not_found once spec 009 lands.

    Skipped while the membership table is absent: contract §6 maps a project id
    "not in this tenant" to not_found exactly as it does region_id, but there
    is nothing to validate against before spec 009 lands the table, so the
    check deliberately no-ops (a tenancy-existence question, never a membership
    one — D25).
    """
    if not await _project_membership_table_exists():
        pytest.skip("research_project_companies absent (spec 009 not landed yet)")
    # When the table exists, a foreign/unknown project_id must not leak existence.
    # Use a random id (unknown to Globex) — contract requires not_found for out-of-tenant ids.
    token = token_factory(user_id=seeded["users"]["analyst@globex.example"])
    foreign_project = str(uuid.uuid4())
    r = await api.get(
        "/analysis/dashboard/executive",
        params={
            "granularity": "month",
            "period_start": MONTH_START,
            "project_id": foreign_project,
        },
        headers=_auth(token, seeded["tenants"]["globex"]),
    )
    problem_json(r, 404, "not_found")
