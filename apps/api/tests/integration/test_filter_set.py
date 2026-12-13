"""Filter set / filter_hash contract (spec 010 T070)."""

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
        regions = await conn.fetch(
            "select id, parent_region_id from public.regions where tenant_id=$1 order by id",
            tenants["acme"],
        )
        # pick an actual root (parent_region_id IS NULL) — not just the first row by id.
        root = next((r for r in regions if r["parent_region_id"] is None), None)
        return {
            "tenants": tenants,
            "users": users,
            "competitors": [str(r["id"]) for r in comps],
            "region_id": str(root["id"])
            if root
            else (str(regions[0]["id"]) if regions else None),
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


async def test_competitor_order_is_canonical(api, seeded, token_factory):
    """Different competitor_id order must resolve to the same snapshot/filter identity."""
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    hdr = _auth(token, seeded["tenants"]["acme"])
    comps = seeded["competitors"]
    r1 = await api.get(
        "/analysis/comparison",
        params=[("competitor_ids", c) for c in comps]
        + [("granularity", "month"), ("period_start", MONTH_START)],
        headers=hdr,
    )
    r2 = await api.get(
        "/analysis/comparison",
        params=[("competitor_ids", c) for c in reversed(comps)]
        + [("granularity", "month"), ("period_start", MONTH_START)],
        headers=hdr,
    )
    assert r1.status_code == 200, r1.text
    assert r2.status_code == 200, r2.text
    b1, b2 = r1.json(), r2.json()
    # canonicalized competitor_ids echoed in the real response field (`filters`)
    assert (
        b1["filters"]["competitor_ids"]
        == b2["filters"]["competitor_ids"]
        == sorted(comps)
    )
    # The seed guarantees no snapshot, so a clean cold start runs the inline
    # compute under FR-030's 5-second bound, and a slow machine or cold
    # cluster can legitimately answer `computing` with `computed_at: null`
    # (SC-013, contract §3's third state — the same state test_kpi_consistency
    # tolerates). It is supported, but not one this proof can use: two
    # computing bodies would make the computed_at equality below vacuously
    # true — the exact pass the state guard exists to stop. Skip rather than
    # widen. Both requests share one digest, so they read the same snapshot
    # row and answer the same state; either is enough to decide.
    if "computing" in (b1["state"], b2["state"]):
        pytest.skip(
            "first request answered computing (5s inline bound fired) — snapshot reuse not provable this run"
        )
    # same canonical snapshot reused — guard against the vacuous (both null/computing) case
    assert b1["state"] in ("fresh", "stale")
    assert b2["state"] in ("fresh", "stale")
    assert b1["computed_at"] is not None
    assert b1["computed_at"] == b2["computed_at"]


async def test_region_filter_is_applied(api, seeded, token_factory):
    """Region filter (T073) is accepted and echoed in filters."""
    if not seeded["region_id"]:
        pytest.skip("no region in seed")
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    hdr = _auth(token, seeded["tenants"]["acme"])
    r = await api.get(
        "/analysis/comparison",
        params={
            "competitor_ids": seeded["competitors"],
            "granularity": "month",
            "period_start": MONTH_START,
            "region_id": seeded["region_id"],
        },
        headers=hdr,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["filters"]["region_id"] == seeded["region_id"]
