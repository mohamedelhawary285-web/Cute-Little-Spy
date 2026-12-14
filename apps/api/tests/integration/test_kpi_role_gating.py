"""Role gating and the no-count rule for the executive KPIs (spec 010 T044).

Three claims, all of them FR-016a:

1. A Viewer's body **omits** `review_queue`; an Analyst's includes it.
2. `review_queue.count` is `null` in **every** role's body.
3. No field anywhere on **either screen** carries a count derived from
   non-approved records.

Claim 3 cannot be checked by looking for a key, because the field that
violates it does not exist yet. It is checked by population instead: seed a
record in every non-approved state, recompute both aggregates, and require
every field to be unchanged. The same transaction then approves ONE of the
seeded records and requires the count to move, which proves the seed was
there to be read -- an equality against records the aggregates could not see
would pass just as easily.
"""

from __future__ import annotations

import json
import os
from datetime import date
from typing import Any

import pytest

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)
MONTH_START = "2026-12-01"
#: A day inside that period, for the `date`-typed effective dates.
IN_PERIOD = date(2026, 12, 5)

#: The nine of `contracts/http-api.md` §5, copied from the contract.
CONTRACT_KPIS = {
    "competitors_tracked",
    "approved_records_added",
    "own_price_index",
    "features_leading",
    "features_lagging",
    "own_share_largest_segment",
    "own_vs_competitor_locations",
    "review_queue",
    "data_freshness",
}

#: The roles that may open the review queue (`roles-and-permissions.md` §2
#: rule 3). A Viewer is not among them.
REVIEWING_ROLES = ("owner@acme.example", "admin@acme.example", "analyst@acme.example")

#: Every state a record can hold without being approved (FR-018).
NON_APPROVED_STATES = (
    "draft",
    "submitted",
    "under_review",
    "correction_requested",
    "resubmitted",
    "rejected",
)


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


async def _dashboard(
    api, seeded, token_factory, email: str, competitors: list[str] | None = None
) -> dict[str, Any]:
    params = [("granularity", "month"), ("period_start", MONTH_START)]
    params += [("competitor_ids", c) for c in (competitors or [])]
    r = await api.get(
        "/analysis/dashboard/executive",
        params=params,
        headers=_auth(
            token_factory(user_id=seeded["users"][email]), seeded["tenants"]["acme"]
        ),
    )
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------------------
# 1 and 2. The review queue is a route for the roles that may open it, and it
# carries no count for anyone.
# ---------------------------------------------------------------------------


async def test_a_viewer_receives_exactly_the_eight_market_kpis(
    api, seeded, token_factory
):
    """FR-016a / contract §5 rule 5: omitted entirely for a Viewer -- an absent
    key, not `null`, so the screen has nothing to render as a ninth tile."""
    body = await _dashboard(api, seeded, token_factory, "viewer@acme.example")
    figures = body.get("figures") or {}
    assert (
        "review_queue" not in figures
    ), "a Viewer's body must OMIT review_queue entirely, not null it"
    assert set(figures) == CONTRACT_KPIS - {
        "review_queue"
    }, f"a Viewer's dashboard is complete at eight; got {sorted(figures)}"


@pytest.mark.parametrize("email", REVIEWING_ROLES)
async def test_every_reviewing_role_receives_a_route_that_carries_no_count(
    api, seeded, token_factory, email
):
    """Contract §5 rules 4-5: nine items for Owner, Admin and Analyst, and the
    ninth is `href` plus a `count` that is `null`. Populating it would be a
    count of non-approved records (FR-016a)."""
    figures = (await _dashboard(api, seeded, token_factory, email))["figures"]
    assert (
        set(figures) == CONTRACT_KPIS
    ), f"missing {sorted(CONTRACT_KPIS - set(figures))}"
    review = figures["review_queue"]
    assert (
        review["count"] is None
    ), f"count MUST be null (FR-016a), got {review['count']!r}"
    assert set(review) == {
        "count",
        "href",
    }, f"item 8 is a route and nothing else; got {sorted(review)}"
    assert isinstance(review["href"], str) and review["href"].startswith("/")


# ---------------------------------------------------------------------------
# 3a. By population, at the aggregate: neither aggregate moves when records
# in every non-approved state appear. Runs in a transaction that is rolled
# back, so the seeded records never reach any other test.
# ---------------------------------------------------------------------------


async def _aggregates(
    conn, tenant_id: Any, filters: dict[str, Any]
) -> tuple[dict, dict]:
    args = (tenant_id, json.dumps(filters))
    executive = await conn.fetchval(
        "select app.analysis_executive($1, $2::jsonb)", *args
    )
    comparison = await conn.fetchval(
        "select app.analysis_comparison($1, $2::jsonb)", *args
    )
    return json.loads(executive), json.loads(comparison)


async def _seed_non_approved(conn, tenant_id: Any) -> list[Any]:
    """One price, feature, share and location in every non-approved state,
    attached to our own approved company so any aggregate reading a base table
    would find them. Returns the inserted price ids."""
    own = await conn.fetchval(
        "select id from public.companies where tenant_id=$1 and kind='own'", tenant_id
    )
    product = await conn.fetchval(
        "select p.id from public.v_approved_products p where p.tenant_id=$1 and p.company_id=$2 limit 1",
        tenant_id,
        own,
    )
    region = await conn.fetchval(
        "select id from public.regions where tenant_id=$1 limit 1", tenant_id
    )
    price_ids: list[Any] = []
    for state in NON_APPROVED_STATES:
        price_id = await conn.fetchval(
            "insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)"
            " values ($1,$2,$3,'SAR',$4,'manual') returning id",
            tenant_id,
            product,
            7000 + len(price_ids),
            IN_PERIOD,
        )
        feature_id = await conn.fetchval(
            "insert into public.features (tenant_id, product_id, name, method, holds)"
            " values ($1,$2,$3,'manual',true) returning id",
            tenant_id,
            product,
            f"T044 non-approved {state}",
        )
        share_id = await conn.fetchval(
            "insert into public.market_share (tenant_id, value, period, subject_company_id, method)"
            " values ($1,$2,'2026-12',$3,'manual') returning id",
            tenant_id,
            0.8765,
            own,
        )
        location_id = await conn.fetchval(
            "insert into public.locations (tenant_id, region_id, name, country, method, company_id)"
            " values ($1,$2,$3,'SA','manual',$4) returning id",
            tenant_id,
            region,
            f"T044 non-approved {state}",
            own,
        )
        for table, row_id in (
            ("prices", price_id),
            ("features", feature_id),
            ("market_share", share_id),
            ("locations", location_id),
        ):
            await conn.execute(
                f"update public.{table} set review_state=$1 where id=$2", state, row_id
            )
        price_ids.append(price_id)
    return price_ids


async def test_no_field_of_either_aggregate_moves_when_non_approved_records_appear(
    seeded,
):
    import asyncpg

    acme = seeded["tenants"]["acme"]
    filters = {
        "competitor_ids": seeded["competitors"],
        "granularity": "month",
        "period_start": MONTH_START,
        "region_id": None,
        "product_category_id": None,
        "project_id": None,
    }
    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    tx = conn.transaction()
    await tx.start()
    try:
        before = await _aggregates(conn, acme, filters)
        price_ids = await _seed_non_approved(conn, acme)
        states = {
            r["review_state"]
            for r in await conn.fetch(
                "select distinct review_state from public.prices where id = any($1::uuid[])",
                price_ids,
            )
        }
        assert (
            states == set(NON_APPROVED_STATES)
        ), f"the seed must put a price in every non-approved state; got {sorted(states)}"

        after = await _aggregates(conn, acme, filters)
        # `data_freshness` is a pair of timestamps about the tenant's
        # snapshots, not a reading of any record; everything else must be
        # byte-identical, key for key.
        for i, name in enumerate(("executive", "comparison")):
            lhs, rhs = dict(before[i]), dict(after[i])
            lhs.pop("data_freshness", None)
            rhs.pop("data_freshness", None)
            assert (
                lhs == rhs
            ), f"the {name} aggregate changed when non-approved records appeared"

        # Positive control: the seeded rows are visible to the aggregates the
        # moment one is approved, so the equality above is the aggregates
        # refusing non-approved records and not the seed being unreachable.
        await conn.execute(
            "update public.prices set review_state='approved' where id=$1", price_ids[0]
        )
        control = await _aggregates(conn, acme, filters)
        assert (
            control[1]["record_counts"]["prices"]
            == before[1]["record_counts"]["prices"] + 1
        ), "approving one seeded price must raise the approved price count by one"
        assert (
            control[0]["approved_records_added"]["value"]
            == before[0]["approved_records_added"]["value"] + 1
        )
    finally:
        await tx.rollback()
        await conn.close()


# ---------------------------------------------------------------------------
# 3b. On the wire: each body carries no number the aggregate did not produce,
# so the route cannot add a count of its own.
# ---------------------------------------------------------------------------


def _numbers(node: Any, path: tuple = ()) -> dict[tuple, Any]:
    """Every numeric leaf of a JSON value, by its path. Booleans are not
    numbers here, so a flag such as `recomputing` is not mistaken for a count."""
    if isinstance(node, bool):
        return {}
    if isinstance(node, (int, float)):
        return {path: node}
    if isinstance(node, dict):
        return {
            p: v
            for k, item in node.items()
            for p, v in _numbers(item, path + (k,)).items()
        }
    if isinstance(node, list):
        return {
            p: v
            for i, item in enumerate(node)
            for p, v in _numbers(item, path + (i,)).items()
        }
    return {}


async def test_the_bodies_carry_no_number_the_aggregates_did_not_compute(
    api, seeded, token_factory
):
    import asyncpg

    acme = seeded["tenants"]["acme"]
    competitors = seeded["competitors"]
    params = [("competitor_ids", c) for c in competitors] + [
        ("granularity", "month"),
        ("period_start", MONTH_START),
    ]
    hdr = _auth(token_factory(user_id=seeded["users"]["analyst@acme.example"]), acme)
    dashboard = (
        await api.get("/analysis/dashboard/executive", params=params, headers=hdr)
    ).json()
    comparison = (
        await api.get("/analysis/comparison", params=params, headers=hdr)
    ).json()
    assert dashboard["figures"] is not None and comparison["figures"] is not None

    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        executive, compared = await _aggregates(conn, acme, dashboard["filters"])
    finally:
        await conn.close()

    # Dashboard: every number under `figures` and under `record_counts` is
    # the aggregate's own, at the same path -- the KPI set is the payload's
    # top level, and `period` holds no number.
    served = _numbers(dashboard["figures"])
    served.update(_numbers(dashboard["record_counts"], ("record_counts",)))
    # The envelope's own count is a number the route handles explicitly, so
    # it is checked explicitly too.
    served[("unconvertible_prices",)] = dashboard["unconvertible_prices"]
    computed = _numbers(executive)
    for path, value in served.items():
        assert computed.get(path) == value, (
            f"the dashboard body serves {value!r} at {'.'.join(path)}, which "
            "the aggregate did not compute"
        )

    # Comparison: same rule, plus its one derived figure -- the route lifts
    # `unconvertible_prices` off the per-company price figures.
    served = _numbers(comparison["figures"])
    served.update(_numbers(comparison["record_counts"], ("record_counts",)))
    computed = _numbers(compared)
    for path, value in served.items():
        assert computed.get(path) == value, (
            f"the comparison body serves {value!r} at {'.'.join(path)}, which "
            "the aggregate did not compute"
        )
    per_company = {
        figure["unconvertible"] for figure in comparison["figures"]["prices"].values()
    }
    assert comparison["unconvertible_prices"] in per_company or not per_company
