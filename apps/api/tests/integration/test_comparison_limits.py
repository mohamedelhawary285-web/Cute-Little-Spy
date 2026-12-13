"""The ten-competitor ceiling on GET /analysis/comparison (spec 010 T028).

FR-012: at most ten competitors, enforced **before** anything is hashed, and
the eleventh is **refused, never truncated**.

Why this file exists even though T026 already asserts the refusal: the suite
previously tested only the cardinalities 0 (`comparison_no_competitors`) and 11
(`comparison_too_many_competitors`). It never asserted that **ten succeed**, so
an off-by-one -- `>=` where the code has `>` at
`apps/api/src/api/routers/analysis.py:121` -- would have refused a legal tenth
competitor and passed the whole suite. The boundary needs both sides.
"""

from __future__ import annotations

import os
import uuid
from typing import Any

import pytest

from py_core.domain.analysis import MAX_COMPETITORS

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
        # Real in-tenant ids: the ceiling is checked before the ids are resolved,
        # so a success case cannot use random uuids -- those would 404.
        comps = await conn.fetch(
            """
            select id from public.companies
             where tenant_id = $1 and kind = 'competitor'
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


def _auth(token: str, tenant_id: Any) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Tenant-Id": str(tenant_id)}


def _params(competitors: list[str]) -> list[tuple[str, str]]:
    return [("competitor_ids", c) for c in competitors] + [
        ("granularity", "month"),
        ("period_start", MONTH_START),
    ]


async def test_exactly_ten_competitors_succeed(api, seeded, token_factory):
    """The ceiling's PERMITTED side -- the half the suite was missing.

    Ten is legal: `len(ids) > MAX_COMPETITORS` refuses eleven and above. This
    fails if the comparison is ever reduced to `>=`.
    """
    assert (
        MAX_COMPETITORS == 10
    ), "this test encodes the FR-012 figure; update both together"
    available = seeded["competitors"]
    assert len(available) >= MAX_COMPETITORS, (
        f"the seed must carry at least {MAX_COMPETITORS} in-tenant competitors to test the "
        f"boundary from the legal side; it has {len(available)}"
    )
    ten = available[:MAX_COMPETITORS]

    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/comparison",
        params=_params(ten),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    assert (
        r.status_code == 200
    ), f"exactly {MAX_COMPETITORS} competitors must be accepted, got {r.status_code}: {r.text}"
    body = r.json()
    # Not truncated on the way in: every id asked for is echoed back.
    assert set(body["filters"]["competitor_ids"]) == set(
        ten
    ), "the canonical filter set dropped or added a competitor at the boundary"
    assert len(body["filters"]["competitor_ids"]) == MAX_COMPETITORS


async def test_an_eleventh_competitor_is_refused_and_never_truncated(
    api, seeded, token_factory, problem_json
):
    """The ceiling's REFUSED side, and that it refuses rather than trimming.

    Duplicated deliberately from the contract test: this file owns the boundary,
    and the two halves are only meaningful together. The refusal must not be a
    silent truncation to ten -- a trimmed answer would be a different question
    answered without saying so.
    """
    eleven = [str(uuid.uuid4()) for _ in range(MAX_COMPETITORS + 1)]
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/comparison",
        params=_params(eleven),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    problem_json(r, 422, "comparison_too_many_competitors")
    # Refused, not answered: no figures came back for a trimmed set.
    assert (
        "figures" not in r.json()
    ), "an over-ceiling request must not return a truncated answer"
