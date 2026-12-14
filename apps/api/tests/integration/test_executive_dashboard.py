"""Integration test for GET /analysis/dashboard/executive (spec 010 T042).

US10's acceptance scenarios 1-5, walked one by one. Where a scenario's wording
is about what the screen shows, the assertion here is the API's whole
contribution to it -- a tile can only show a period, a `null` or a link the
body actually carries.

Two strict expected failures pin a defect scenario 5 exposed in the freshness
KPI (FR-016 item 9); see their reasons. They turn red the moment it is fixed.
"""

from __future__ import annotations

import json
import os
import uuid
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)
MONTH_START = "2026-12-01"

#: FR-016's nine, copied from `contracts/http-api.md` §5, and the eight a
#: Viewer's dashboard is complete at (FR-016a).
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
MARKET_KPIS = CONTRACT_KPIS - {"review_queue"}

#: Owner, Admin and Analyst may open the review queue; a Viewer may not.
READING_ROLES = ("owner@acme.example", "admin@acme.example", "analyst@acme.example")

#: The six keys of the canonical filter set (`data-model.md` §6). It is what a
#: tile's link must carry for the view it opens to answer the same question.
FILTER_KEYS = {
    "competitor_ids",
    "granularity",
    "period_start",
    "region_id",
    "product_category_id",
    "project_id",
}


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


# ---------------------------------------------------------------------------
# US10 acceptance scenarios 1-5 (spec.md), each by name.
# ---------------------------------------------------------------------------


def _params(
    competitors: list[str], period_start: str = MONTH_START
) -> list[tuple[str, str]]:
    return [("competitor_ids", c) for c in competitors] + [
        ("granularity", "month"),
        ("period_start", period_start),
    ]


async def _get(
    api, seeded, token_factory, email: str, params: list[tuple[str, str]] | None = None
) -> Any:
    return await api.get(
        "/analysis/dashboard/executive",
        params=_params([]) if params is None else params,
        headers=_auth(
            token_factory(user_id=seeded["users"][email]), seeded["tenants"]["acme"]
        ),
    )


@pytest.mark.parametrize(
    ("email", "expected"),
    [(role, CONTRACT_KPIS) for role in READING_ROLES]
    + [("viewer@acme.example", MARKET_KPIS)],
)
async def test_us10_scenario_1_each_role_sees_its_kpi_set_each_with_its_period(
    api, seeded, token_factory, email, expected
):
    """Both halves of scenario 1. A Viewer sees the **eight** market KPIs, each
    with its period and its `as of` time, and no review-queue affordance. An
    Analyst -- and equally an Owner or an Admin -- sees all nine, and the ninth
    carries no count."""
    r = await _get(api, seeded, token_factory, email)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["computed_at"] is not None, "every KPI is shown with this `as of` time"
    figures = body["figures"]
    assert (
        set(figures) == expected
    ), f"got {sorted(figures)}; expected {sorted(expected)}"
    for kpi in sorted(MARKET_KPIS - {"data_freshness"}):
        period = figures[kpi]["period"]
        assert (
            period["period_start"] == MONTH_START and period["granularity"] == "month"
        ), f"{kpi} must state the period it was computed for; got {period!r}"
    # The ninth market KPI is a time itself.
    assert figures["data_freshness"]["oldest_computed_at"] is not None
    if "review_queue" in expected:
        ninth = figures["review_queue"]
        assert (
            ninth["count"] is None and "value" not in ninth
        ), f"the ninth item is a way through and carries no count; got {ninth!r}"


async def test_us10_scenario_2_every_market_kpi_opens_a_view_carrying_the_filter_set(
    api, seeded, token_factory
):
    """...When the user activates a KPI, Then the comparison or approved-record
    list it was computed from opens with the dashboard's filter set applied.

    The link may carry the filter set itself or carry no query at all for the
    screen to append (which is how this API and screen work today). What it
    must never do is arrive with a query of its own that lacks the filter set:
    the screen passes such a link through untouched and the filter set is
    silently dropped."""
    competitors = seeded["competitors"]
    r = await _get(
        api, seeded, token_factory, "analyst@acme.example", _params(competitors)
    )
    assert r.status_code == 200, r.text
    body = r.json()
    filters = body["filters"]
    assert set(filters) == FILTER_KEYS, sorted(filters)
    assert sorted(filters["competitor_ids"]) == sorted(competitors)

    for kpi in sorted(MARKET_KPIS - {"data_freshness"}):
        link = body["figures"][kpi]["link"]
        assert isinstance(link, str) and link.startswith(
            "/"
        ), f"{kpi} has no link to open"
        query = parse_qs(urlsplit(link).query)
        if query:
            carried = {
                name: values for name, values in query.items() if name in FILTER_KEYS
            }
            assert sorted(carried.get("competitor_ids", [])) == sorted(competitors), (
                f"{kpi}'s link carries a query string, so it must carry the filter "
                f"set in it; got {link!r}"
            )
            assert query["granularity"] == ["month"]
            assert query["period_start"] == [MONTH_START]


async def test_us10_scenario_3_no_approved_price_is_null_and_a_genuine_zero_stays_zero(
    api, seeded, token_factory
):
    """...Given a tenant with no approved price in the period, the price KPIs
    state that none exists and do not display `0` (FR-013). The API's half of
    that is `value: null` -- present, and not `0`. A genuine zero must still
    be served as `0`, never as that same `null`."""
    competitors = seeded["competitors"]
    hdr = _auth(
        token_factory(user_id=seeded["users"]["analyst@acme.example"]),
        seeded["tenants"]["acme"],
    )

    # The empty period is established from the comparison, not assumed about
    # the seed: if 2025-01 ever holds an approved price this fails here, at
    # its precondition, rather than at the conclusion.
    quiet = await api.get(
        "/analysis/comparison", params=_params(competitors, "2025-01-01"), headers=hdr
    )
    assert quiet.status_code == 200, quiet.text
    assert (
        quiet.json()["record_counts"]["prices"] == 0
    ), "2025-01 must hold no approved price for this scenario to be exercisable"
    empty = await _get(
        api,
        seeded,
        token_factory,
        "analyst@acme.example",
        _params(competitors, "2025-01-01"),
    )
    assert empty.status_code == 200, empty.text
    price = empty.json()["figures"]["own_price_index"]
    assert (
        "value" in price
    ), "the key must be present: FR-013's null is not an absent field"
    assert (
        price["value"] is None
    ), f"no approved price must read null, not {price['value']!r}"

    # Positive control: the same KPI is a number in a period that has one.
    rich = await api.get(
        "/analysis/comparison", params=_params(competitors), headers=hdr
    )
    own = next(c for c in rich.json()["figures"]["companies"] if c["is_own"])
    priced = await _get(
        api, seeded, token_factory, "analyst@acme.example", _params(competitors)
    )
    assert (
        priced.json()["figures"]["own_price_index"]["value"]
        == (rich.json()["figures"]["prices"][own["company_id"]]["index"])
    )

    # A genuine zero: a competitor with no approved location makes item 7's
    # competitor half exactly zero, and it is served as the number 0.
    bare = [
        company_id
        for company_id, presence in rich.json()["figures"]["presence"].items()
        if company_id != own["company_id"] and presence["locations"] == 0
    ]
    assert bare, "the seed must track a competitor with no approved location"
    zero = await _get(
        api, seeded, token_factory, "analyst@acme.example", _params(bare[:1])
    )
    assert zero.status_code == 200, zero.text
    assert zero.json()["figures"]["own_vs_competitor_locations"]["competitors"] == 0


async def test_us10_scenario_4_a_field_supervisor_is_refused_and_no_aggregate_is_disclosed(
    api, seeded, token_factory, problem_json
):
    """...When the dashboard route is requested, Then access is refused with
    the tenant's standard problem response and no aggregate is disclosed."""
    r = await _get(api, seeded, token_factory, "supervisor@acme.example")
    body = problem_json(
        r,
        403,
        "role_not_permitted",
        must_not_contain=[
            str(seeded["tenants"]["acme"]),
            *seeded["competitors"],
            *sorted(CONTRACT_KPIS),
        ],
    )
    assert (
        set(body) == {"type", "title", "status", "detail", "instance"}
    ), f"the refusal must carry the problem document and nothing else; got {sorted(body)}"


@pytest.fixture
async def fresh_dashboard(api, seeded, token_factory):
    """A dashboard on a filter set no other test asks for, published FRESH.

    A cold request leaves its snapshot stale and queued for the worker
    (T017f) and no worker runs under pytest, so freshness is produced the way
    the worker produces it: one direct `app.analysis_compute` over the row the
    cold request registered. The row and its queued message are deleted
    afterwards, so nothing is left behind for another test to find.
    """
    import asyncpg

    acme = seeded["tenants"]["acme"]
    params = _params(seeded["competitors"][2:3])

    async def get() -> dict[str, Any]:
        r = await _get(api, seeded, token_factory, "analyst@acme.example", params)
        assert r.status_code == 200, r.text
        return r.json()

    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    snapshot_id = None
    digest = None
    try:
        await get()
        body = await get()
        digest = await conn.fetchval(
            "select app.analysis_filter_hash($1::jsonb)", json.dumps(body["filters"])
        )
        snapshot_id = await conn.fetchval(
            "select id from public.analysis_snapshots"
            " where tenant_id=$1 and view_kind='executive_dashboard' and filter_hash=$2",
            acme,
            digest,
        )
        assert snapshot_id is not None, "the request must have registered a snapshot"
        await conn.execute(
            "select app.analysis_compute($1, 'executive_dashboard', $2::jsonb)",
            acme,
            json.dumps(body["filters"]),
        )
        fresh = await get()
        assert fresh["state"] == "fresh", (
            f"one direct compute over a registered snapshot must publish it fresh; "
            f"got {fresh['state']!r}"
        )
        yield {"get": get, "body": fresh, "conn": conn, "snapshot_id": snapshot_id}
    finally:
        if snapshot_id is not None:
            await conn.execute(
                "delete from public.analysis_snapshots where id=$1", snapshot_id
            )
        if digest is not None:
            await conn.execute(
                "delete from pgmq.q_analysis"
                " where message->>'tenant_id'=$1 and message->>'filter_hash'=$2",
                str(acme),
                digest,
            )
        await conn.close()


async def test_us10_scenario_5_a_stale_dashboard_keeps_its_figures_and_says_it_is_recomputing(
    fresh_dashboard,
):
    """...Given a tenant whose last computation is older than its data, the
    freshness KPI says so and the recomputing marker is visible.

    "Older than its data" is a stale snapshot. It is marked with the two
    column writes an approval performs (`stale_at`, `stale_gen`) on this
    snapshot alone: every dependency a dashboard registers is shared with
    other dashboards, so the real invalidation function would mark those stale
    too."""
    fresh = fresh_dashboard["body"]
    await fresh_dashboard["conn"].execute(
        "update public.analysis_snapshots set stale_at = now(), stale_gen = stale_gen + 1"
        " where id=$1",
        fresh_dashboard["snapshot_id"],
    )
    stale = await fresh_dashboard["get"]()

    assert stale["state"] == "stale", "the state is explicit, never inferred (FR-026)"
    assert stale["stale_since"] is not None
    assert (
        stale["computed_at"] == fresh["computed_at"]
    ), "a stale figure keeps the time it was COMPUTED, not the time it went stale"

    # `recomputing` is the one live field: it must flip from false to true on
    # this transition, so it is excluded here and asserted on its own below.
    # Since T047 it is derived from the served state, so whole-object equality
    # would fail on exactly the change this scenario requires.
    def _retained(figures: dict[str, Any]) -> dict[str, Any]:
        kept = dict(figures)
        kept["data_freshness"] = {
            k: v for k, v in figures["data_freshness"].items() if k != "recomputing"
        }
        return kept

    assert _retained(stale["figures"]) == _retained(
        fresh["figures"]
    ), "a stale figure keeps every one of its last computed values (FR-026)"
    assert (
        stale["figures"]["data_freshness"]["recomputing"] is True
    ), "the freshness KPI must say a recomputation is under way"


async def test_a_dead_lettered_dashboard_reports_the_failure_not_a_recomputation(
    fresh_dashboard,
):
    """T047: a stale snapshot whose recomputation was dead-lettered carries a
    `compute_error`; ui-contract §3 replaces the recomputing indicator with the
    failure notice, so the freshness KPI must not claim one is under way."""
    fresh = fresh_dashboard["body"]
    await fresh_dashboard["conn"].execute(
        "update public.analysis_snapshots"
        "   set stale_at = now(), stale_gen = stale_gen + 1,"
        "       compute_failed_at = now(), compute_error = 'boom'"
        " where id=$1",
        fresh_dashboard["snapshot_id"],
    )
    stale = await fresh_dashboard["get"]()

    assert stale["state"] == "stale"
    freshness = stale["figures"]["data_freshness"]
    assert (
        freshness["recomputing"] is False
    ), "a dead-lettered recomputation is not under way; the screen shows the failure"
    assert freshness["oldest_computed_at"] == fresh["computed_at"]


async def test_a_fresh_dashboard_does_not_report_a_recomputation_in_progress(
    fresh_dashboard,
):
    """The other half of scenario 5. Without it `recomputing is True` on a
    stale dashboard is satisfied by a flag that is always true."""
    freshness = fresh_dashboard["body"]["figures"]["data_freshness"]
    assert freshness["recomputing"] is False, (
        "a fresh dashboard says no consumed record has changed (FR-026); its "
        "freshness KPI must not claim a recomputation is under way"
    )


async def test_the_freshness_kpi_dates_the_figure_on_this_screen(fresh_dashboard):
    """Every figure on a dashboard comes from its one snapshot, so the oldest
    figure on the screen is that snapshot's own `computed_at`."""
    body = fresh_dashboard["body"]
    assert (
        body["figures"]["data_freshness"]["oldest_computed_at"] == body["computed_at"]
    ), "the freshness KPI reports the age of a figure that is not on this screen"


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
