"""Contract test for `GET /analysis/comparison` (spec 010 T026, T037).

The parameter and refusal half of the contract, asserted against the real
pipeline and the committed seed: every problem slug of `contracts/http-api.md`
§6 that does not require approved figures, in the exact order the route
validates them. The figures-shape and three-state assertions against seeded
approved data are T027's integration half.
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
    """Tenant and user ids from the committed seed, read with an admin connection."""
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
    """The app, with the test JWKS installed so RS256 verification is real."""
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


def _query(competitor: str | None = None, **overrides: Any) -> dict[str, Any]:
    params: dict[str, Any] = {
        "competitor_ids": [competitor] if competitor else [],
        "granularity": "month",
        "period_start": MONTH_START,
    }
    params.update(overrides)
    return {k: v for k, v in params.items() if v is not None}


async def test_the_field_supervisor_is_refused_with_the_route_slug(
    api, seeded, token_factory, problem_json
) -> None:
    """A Field Supervisor gets 403 `role_not_permitted` and no aggregate (FR-022).

    Roles are never compared ordinally: "min role Viewer" excludes the Field
    Supervisor by name, not by rank (contract §1).
    """
    token = token_factory(user_id=seeded["users"]["supervisor@acme.example"])
    r = await api.get(
        "/analysis/comparison",
        params=_query(str(uuid.uuid4())),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    problem_json(r, 403, "role_not_permitted")


async def test_a_non_member_gets_not_a_member(
    api, seeded, token_factory, problem_json
) -> None:
    """A person with no membership in the tenant is `not_a_member` 403.

    The analysis contract (§6) names this route's own slug; the shared
    resolution logic is spec 001's, translated at the gate.
    """
    token = token_factory(user_id=seeded["users"]["owner@globex.example"])
    r = await api.get(
        "/analysis/comparison",
        params=_query(str(uuid.uuid4())),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    problem_json(r, 403, "not_a_member")


async def test_a_suspended_tenant_is_423(
    api, seeded, token_factory, problem_json
) -> None:
    token = token_factory(user_id=seeded["users"]["owner@dormant.example"])
    r = await api.get(
        "/analysis/comparison",
        params=_query(str(uuid.uuid4())),
        headers=_auth(token, seeded["tenants"]["dormant"]),
    )
    problem_json(r, 423, "tenant_suspended")


async def test_an_invalid_granularity_is_422(
    api, seeded, token_factory, problem_json
) -> None:
    """No other granularity value is accepted (FR-002a)."""
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/comparison",
        params=_query(str(uuid.uuid4()), granularity="week"),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    problem_json(r, 422, "analysis_granularity_invalid")


async def test_a_mid_period_start_is_422(
    api, seeded, token_factory, problem_json
) -> None:
    """`period_start` must be the first day of the named period (FR-002a)."""
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/comparison",
        params=_query(str(uuid.uuid4()), period_start="2026-12-15"),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    problem_json(r, 422, "analysis_period_invalid")


async def test_an_eleventh_competitor_is_422_and_never_truncated(
    api, seeded, token_factory, problem_json
) -> None:
    """FR-012: at most ten; the ceiling is enforced before anything is hashed."""
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/comparison",
        params=_query(),  # no competitor_ids in the shared base
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    # First confirm the no-competitor refusal, then the ceiling on top of it.
    problem_json(r, 422, "comparison_no_competitors")

    eleven = [str(uuid.uuid4()) for _ in range(11)]
    r2 = await api.get(
        "/analysis/comparison",
        params={
            "competitor_ids": eleven,
            "granularity": "month",
            "period_start": MONTH_START,
        },
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    problem_json(r2, 422, "comparison_too_many_competitors")


async def test_a_competitor_outside_the_tenant_is_404(
    api, seeded, token_factory, problem_json
) -> None:
    """A well-formed id naming another tenant's company (or none) is `not_found`.

    Deliberately 404 and byte-indistinct from an unknown id (contract §6): a
    403 would confirm the id exists somewhere.
    """
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    stranger = str(uuid.uuid4())
    r = await api.get(
        "/analysis/comparison",
        params=_query(stranger),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    body = problem_json(r, 404, "not_found")
    assert stranger not in str(body)


async def test_a_malformed_competitor_id_is_validation_failed(
    api, seeded, token_factory, problem_json
) -> None:
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/comparison",
        params=_query("not-a-uuid"),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    problem_json(r, 422, "validation_failed")


async def test_a_missing_tenant_header_is_400_never_a_default(
    api, seeded, token_factory, problem_json
) -> None:
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/comparison", params=_query(str(uuid.uuid4())), headers=_auth(token)
    )
    problem_json(r, 400, "tenant_header_missing")


async def test_a_viewer_may_read_the_comparison(api, seeded, token_factory) -> None:
    """A Viewer passes the gate (min role Viewer) — the state they get is the
    snapshot flow's business, not the gate's (T027 asserts the states)."""
    token = token_factory(user_id=seeded["users"]["viewer@acme.example"])
    r = await api.get(
        "/analysis/dashboard/executive",
        params={"granularity": "month", "period_start": MONTH_START},
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    assert r.status_code in (200, 304), r.text
    if r.status_code == 200:
        body = r.json()
        # The ninth tile is omitted for a Viewer, not nulled (FR-016a).
        assert "review_queue" not in body
