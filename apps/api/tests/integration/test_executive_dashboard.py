"""Integration test for GET /analysis/dashboard/executive (spec 010 T042)."""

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
            """
            select id, name from public.companies
             where tenant_id = $1 and kind = 'competitor'
               and name in ('Competitor A','Competitor B','Competitor C','Competitor D')
             order by name
            """,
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
    headers = {"Authorization": f"Bearer {token}"}
    if tenant_id is not None:
        headers["X-Tenant-Id"] = str(tenant_id)
    return headers


def _dashboard_params(competitors: list[str], **extra: Any) -> list[tuple[str, str]]:
    params: list[tuple[str, str]] = [("competitor_ids", c) for c in competitors]
    params += [("granularity", "month"), ("period_start", MONTH_START)]
    for k, v in extra.items():
        if v is not None:
            params.append((k, str(v)))
    return params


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


async def test_executive_returns_nine_kpis(api, seeded, token_factory):
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/dashboard/executive",
        params={"granularity": "month", "period_start": MONTH_START},
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    # envelope
    for key in (
        "state",
        "computed_at",
        "stale_since",
        "filters",
        "record_counts",
        "unconvertible_prices",
    ):
        assert key in body
    assert body["filters"]["granularity"] == "month"

    # The nine of FR-016, nested under `figures` (contract §5). These names are
    # the CONTRACT's, taken from `contracts/http-api.md` §5 -- not from
    # `ExecutiveResponse`'s fields, which is how this test passed for as long as
    # the implementation disagreed with FR-016 and so locked the divergence in
    # rather than detecting it (C17). `test_executive_contract.py` (T041) is the
    # authority on the set; this test checks the route end to end.
    figures = body["figures"]
    expected = {
        "competitors_tracked",
        "approved_records_added",
        "own_price_index",
        "features_leading",
        "features_lagging",
        "own_share_largest_segment",
        "own_vs_competitor_locations",
        "data_freshness",
        "review_queue",
    }
    assert expected == set(figures), (
        f"missing {sorted(expected - set(figures))}, "
        f"unexpected {sorted(set(figures) - expected)}"
    )
    # `unconvertible_prices` is an ENVELOPE field (§3), never a tile.
    assert "unconvertible_prices" not in figures
    assert "unconvertible_prices" in body

    # KPI items carry their period and a link (§5 rule 1, FR-015)
    assert figures["competitors_tracked"]["period"] is not None
    assert "link" in figures["competitors_tracked"]


async def test_data_freshness_and_review_queue_shape(api, seeded, token_factory):
    token = token_factory(user_id=seeded["users"]["owner@acme.example"])
    r = await api.get(
        "/analysis/dashboard/executive",
        params={"granularity": "month", "period_start": MONTH_START},
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    # T047: freshness derived from computed_at + recomputing flag
    freshness = body["figures"]["data_freshness"]
    assert "recomputing" in freshness
    assert "oldest_computed_at" in freshness
    # T046: review_queue is a route link with count always null for non-viewer
    rq = body["figures"]["review_queue"]
    assert rq["count"] is None
    assert isinstance(rq["href"], str) and rq["href"]


async def test_dashboard_project_filter_absent_membership_table_is_noop(
    api, seeded, token_factory
):
    """T074/D25 on the dashboard: when the spec-009 membership table is absent,
    a project_id narrows nothing (no-op), never errors, and the filter is still
    echoed. The dashboard must behave exactly like the comparison here."""
    if await _project_membership_table_exists():
        pytest.skip(
            "research_project_companies exists (spec 009 landed) — absent-table no-op not applicable"
        )
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    project_id = "00000000-0000-0000-0000-000000000099"
    r = await api.get(
        "/analysis/dashboard/executive",
        params=_dashboard_params(seeded["competitors"][:1], project_id=project_id),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["filters"]["project_id"] == project_id
    assert body["state"] in ("fresh", "stale", "computing")


async def test_dashboard_project_filter_narrows_to_project_members(
    api, seeded, token_factory
):
    """T074/FR-033/D25 on the dashboard: the KPI set is computed over the
    NARROWED competitor set — the same population the comparison narrows to for
    the same filter set (FR-017). A project holding only Competitor A must drop
    Competitor B from the dashboard's filter set; narrowing never errors on
    this route (competitor_ids are optional), and the echoed filters show the
    narrowed set."""
    if not await _project_membership_table_exists():
        pytest.skip("research_project_companies absent (spec 009 not landed yet)")

    import asyncpg

    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    acme = seeded["tenants"]["acme"]
    member_project = uuid.uuid4()
    member_company = seeded["competitors"][0]
    proj_col: str | None = None
    # Only true once THIS test's membership row is actually in the table; the
    # cleanup below must never touch a membership it did not insert.
    inserted = False
    try:
        cols = await conn.fetch(
            """
            select column_name from information_schema.columns
             where table_schema='public' and table_name='research_project_companies'
            """
        )
        colnames = {r["column_name"] for r in cols}
        proj_col = (
            "project_id"
            if "project_id" in colnames
            else ("research_project_id" if "research_project_id" in colnames else None)
        )
        if (
            proj_col is None
            or "company_id" not in colnames
            or "tenant_id" not in colnames
        ):
            pytest.skip("research_project_companies shape not recognized for seeding")

        try:
            await conn.execute(
                f"insert into public.research_project_companies (tenant_id, {proj_col}, company_id) values ($1,$2,$3)",
                acme,
                member_project,
                member_company,
            )
            inserted = True
        except Exception:
            pytest.skip(
                "could not seed a project membership row (project FK/shape) — narrowing case not exercisable"
            )

        token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
        r = await api.get(
            "/analysis/dashboard/executive",
            params=_dashboard_params(
                seeded["competitors"], project_id=str(member_project)
            ),
            headers=_auth(token, seeded["tenants"]["acme"]),
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["filters"]["project_id"] == str(member_project)
        # narrowing kept only the member company; it never widened
        returned = set(body["filters"]["competitor_ids"])
        assert returned == {member_company}
        assert returned.issubset(set(seeded["competitors"]))
    finally:
        # Delete ONLY the row this test inserted, matched on the exact
        # (tenant_id, project_id, company_id) tuple. A skip (insert failed or
        # the table shape was unrecognized) leaves `inserted` False, so no
        # deletion happens and pre-existing memberships are preserved.
        if inserted and proj_col is not None:
            try:
                await conn.execute(
                    f"delete from public.research_project_companies where tenant_id=$1 and {proj_col}=$2 and company_id=$3",
                    acme,
                    member_project,
                    member_company,
                )
            except Exception:
                pass
        await conn.close()
