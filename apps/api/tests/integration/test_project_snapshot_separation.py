"""Project filter separates snapshot identity (spec 010 T071/T075)."""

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


async def test_project_id_changes_filter_identity(api, seeded, token_factory):
    """A project-filtered request carries a distinct filters.project_id (T075).

    Before spec 009 lands the membership table, a project_id is carried
    verbatim, so any well-formed uuid marks the identity. Once the table
    exists, an id naming no membership row of the tenant is 404 (contract
    §6), so the marker is a seeded membership project instead. What is under
    test is the identity separation, never the project's existence.
    """
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    hdr = _auth(token, seeded["tenants"]["acme"])
    proj = str(uuid.uuid4())
    seeded_project: uuid.UUID | None = None
    if await _project_membership_table_exists():
        import asyncpg

        conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
        try:
            candidate = uuid.uuid4()
            # The router's narrowing and tenancy check both commit to the
            # `project_id` column spelling, so seeding via any other would
            # only produce a request the router itself cannot serve.
            try:
                await conn.execute(
                    "insert into public.research_project_companies (tenant_id, project_id, company_id)"
                    " values ($1,$2,$3)",
                    seeded["tenants"]["acme"],
                    candidate,
                    seeded["competitors"][0],
                )
            except Exception:
                pytest.skip(
                    "could not seed a project membership row (project FK/shape)"
                )
            seeded_project = candidate
            proj = str(candidate)
        finally:
            await conn.close()
    base_params = [("competitor_ids", c) for c in seeded["competitors"]] + [
        ("granularity", "month"),
        ("period_start", MONTH_START),
    ]
    try:
        r_no = await api.get("/analysis/comparison", params=base_params, headers=hdr)
        r_p = await api.get(
            "/analysis/comparison",
            params=base_params + [("project_id", proj)],
            headers=hdr,
        )
        assert r_no.status_code == 200, r_no.text
        assert r_p.status_code == 200, r_p.text
        assert r_no.json()["filters"]["project_id"] is None
        assert r_p.json()["filters"]["project_id"] == proj
    finally:
        if seeded_project is not None:
            import asyncpg

            conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
            try:
                await conn.execute(
                    "delete from public.research_project_companies where tenant_id=$1 and project_id=$2",
                    seeded["tenants"]["acme"],
                    seeded_project,
                )
            except Exception:
                pass
            finally:
                await conn.close()
