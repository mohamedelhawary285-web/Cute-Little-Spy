"""Integration test for GET /analysis/comparison (spec 010 T027).

Asserts figure shape and the three observable states against the committed
seed: figures (competitor rows) when approved data exists, and that
pending-state / archived-company records never contribute (they are invisible
to the approved-only aggregate / v_approved_* reads).

Response shape follows contracts/http-api.md §3-§4 and api.schemas.analysis.ComparisonResponse.
"""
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
        tenants = {r["slug"]: r["id"] for r in await conn.fetch("select id, slug from public.tenants")}
        users = {r["email"]: r["id"] for r in await conn.fetch("select id, email from auth.users")}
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
            "comp_names": [r["name"] for r in comps],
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
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as ac:
        yield ac


def _auth(token: str, tenant_id: Any | None = None) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    if tenant_id is not None:
        headers["X-Tenant-Id"] = str(tenant_id)
    return headers


def _comparison_params(competitors: list[str], **extra: Any) -> list[tuple[str, str]]:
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
        reg = await conn.fetchval("select to_regclass('public.research_project_companies')")
        return reg is not None
    finally:
        await conn.close()


async def test_comparison_returns_figure_with_competitor_rows(api, seeded, token_factory):
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/comparison",
        params=_comparison_params(seeded["competitors"]),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    assert r.status_code == 200, r.text
    body = r.json()

    # envelope (ComparisonResponse / contract §3)
    for key in ("state", "computed_at", "stale_since", "filters", "figures", "record_counts", "unconvertible_prices", "compute_error"):
        assert key in body
    assert body["state"] in ("fresh", "stale", "computing")
    assert body["filters"]["granularity"] == "month"
    assert body["filters"]["period_start"] == MONTH_START
    # canonical competitor_ids echoed
    assert set(body["filters"]["competitor_ids"]) == set(seeded["competitors"])

    # figures present for a served snapshot
    figures = body["figures"]
    assert figures is not None
    for key in ("companies", "features", "prices", "market_share", "presence"):
        assert key in figures

    names = {c["name"] for c in figures["companies"]}
    assert "Acme Retail Co" in names
    for n in seeded["comp_names"]:
        assert n in names
    # archived company must not leak into the comparison set
    assert "Acme Archived Co" not in names
    assert "Archived Co" not in names

    # every company in comparison set appears in price/presence maps (keyed by company_id)
    company_ids = {c["company_id"] for c in figures["companies"]}
    assert company_ids.issubset(set(figures["prices"].keys()))
    assert company_ids.issubset(set(figures["presence"].keys()))


async def test_pending_and_archived_records_do_not_contribute(api, seeded, token_factory):
    """Pending-state rows and the approved row on an archived company must not move figures."""
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/comparison",
        params=_comparison_params(seeded["competitors"]),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    assert r.status_code == 200, r.text
    figures = r.json()["figures"]
    assert figures is not None

    company_names = {c["name"] for c in figures["companies"]}
    assert "Acme Archived Co" not in company_names

    # feature matrix must not include pending feature names
    feature_names = {f["feature_id"] for f in figures["features"]}
    for forbidden in ("DraftFeat", "SubmittedFeat", "ReviewFeat", "CorrectionFeat", "ResubFeat", "RejectedFeat"):
        assert forbidden not in feature_names

    # prices are per-company keyed by company_id; no archived-company id present
    archived_ids = {c["company_id"] for c in figures["companies"] if c["archived"] is True}
    assert not archived_ids  # archived co not in set at all
    # unconvertible count is explicit (FR-006) — never silently dropped
    assert isinstance(r.json()["unconvertible_prices"], int)


async def test_project_filter_absent_membership_table_is_noop(api, seeded, token_factory):
    """T074/D25: when the spec-009 membership table is absent, a project_id narrows nothing
    (no-op), never errors, and the filter is still echoed (identity preserved)."""
    if await _project_membership_table_exists():
        pytest.skip("research_project_companies exists (spec 009 landed) — absent-table no-op not applicable")
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    project_id = "00000000-0000-0000-0000-000000000099"
    r = await api.get(
        "/analysis/comparison",
        params=_comparison_params(seeded["competitors"][:1], project_id=project_id),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    # table absent => narrowing no-op => normal served response (not a 500/tx abort)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["filters"]["project_id"] == project_id
    assert body["state"] in ("fresh", "stale", "computing")


async def test_project_filter_empty_project_returns_no_competitors(
    api, seeded, token_factory, problem_json
):
    """T074/FR-033 + contract §6, comparison route — two distinct cases.

    An unknown project_id (no membership row of this tenant) is 404 not_found:
    §6 gives it the same cross-tenant answer region_id gets. A project that
    EXISTS but excludes every requested competitor narrows to the empty
    intersection -> 422 comparison_no_competitors (never a silent empty
    figure)."""
    if not await _project_membership_table_exists():
        pytest.skip("research_project_companies absent (spec 009 not landed yet)")
    if len(seeded["competitors"]) < 2:
        pytest.skip("need >= 2 competitors for the exclusion case")

    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    # (a) No membership row for this random project_id -> contract §6 not_found.
    r = await api.get(
        "/analysis/comparison",
        params=_comparison_params(seeded["competitors"], project_id=str(uuid.uuid4())),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    problem_json(r, 404, "not_found")

    # (b) A real project holding only a company the request does NOT name: the
    # intersection is empty -> 422, never a silently empty figure.
    import asyncpg

    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    acme = seeded["tenants"]["acme"]
    member_project: uuid.UUID | None = None
    member_company: uuid.UUID | None = None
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
        if proj_col is None or "company_id" not in colnames or "tenant_id" not in colnames:
            pytest.skip("research_project_companies shape not recognized for seeding")

        member_project = uuid.uuid4()
        member_company = uuid.UUID(seeded["competitors"][0])
        try:
            await conn.execute(
                f"insert into public.research_project_companies (tenant_id, {proj_col}, company_id) values ($1,$2,$3)",
                acme,
                member_project,
                member_company,
            )
            inserted = True
        except Exception:
            member_project = None
            pytest.skip("could not seed a project membership row (project FK/shape) — exclusion case not exercisable")

        r = await api.get(
            "/analysis/comparison",
            # every requested competitor is outside the project's members
            params=_comparison_params(seeded["competitors"][1:], project_id=str(member_project)),
            headers=_auth(token, acme),
        )
        problem_json(r, 422, "comparison_no_competitors")
    finally:
        # Delete ONLY the row this test inserted, matched on the exact
        # (tenant_id, project_id, company_id) tuple. A skip (insert failed or
        # the table shape was unrecognized) leaves `inserted` False, so no
        # deletion happens and pre-existing memberships are preserved.
        if inserted and proj_col is not None and member_project is not None:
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


async def test_project_filter_partial_intersection_retains_only_members(
    api, seeded, token_factory
):
    """T074/FR-033/D25: partial intersection retains only member companies and never widens."""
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
        proj_col = "project_id" if "project_id" in colnames else ("research_project_id" if "research_project_id" in colnames else None)
        if proj_col is None or "company_id" not in colnames or "tenant_id" not in colnames:
            pytest.skip("research_project_companies shape not recognized for seeding")

        # Insert a membership row (project row itself may be required by FK depending on spec 009;
        # if FK blocks us, skip rather than guess the project table shape).
        try:
            await conn.execute(
                f'insert into public.research_project_companies (tenant_id, {proj_col}, company_id) values ($1,$2,$3)',
                acme,
                member_project,
                member_company,
            )
            inserted = True
        except Exception:
            pytest.skip("could not seed a project membership row (project FK/shape) — partial-intersection case not exercisable")

        token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
        r = await api.get(
            "/analysis/comparison",
            params=_comparison_params(seeded["competitors"], project_id=str(member_project)),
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
