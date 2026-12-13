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
        # Read independently of the response, so the currency assertion in the
        # price-index test compares against something the endpoint did not
        # supply. Comparing a response field with itself always passes.
        base_currency = await conn.fetchval(
            "select base_currency from public.tenants where id = $1", tenants["acme"]
        )
        return {
            "tenants": tenants,
            "users": users,
            "competitors": [str(r["id"]) for r in comps],
            "comp_names": [r["name"] for r in comps],
            "base_currency": base_currency,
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
        reg = await conn.fetchval(
            "select to_regclass('public.research_project_companies')"
        )
        return reg is not None
    finally:
        await conn.close()


async def test_comparison_returns_figure_with_competitor_rows(
    api, seeded, token_factory
):
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/comparison",
        params=_comparison_params(seeded["competitors"]),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    assert r.status_code == 200, r.text
    body = r.json()

    # envelope (ComparisonResponse / contract §3)
    for key in (
        "state",
        "computed_at",
        "stale_since",
        "filters",
        "figures",
        "record_counts",
        "unconvertible_prices",
        "compute_error",
    ):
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


async def test_pending_and_archived_records_do_not_contribute(
    api, seeded, token_factory
):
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
    for forbidden in (
        "DraftFeat",
        "SubmittedFeat",
        "ReviewFeat",
        "CorrectionFeat",
        "ResubFeat",
        "RejectedFeat",
    ):
        assert forbidden not in feature_names

    # prices are per-company keyed by company_id; no archived-company id present
    archived_ids = {
        c["company_id"] for c in figures["companies"] if c["archived"] is True
    }
    assert not archived_ids  # archived co not in set at all
    # unconvertible count is explicit (FR-006) — never silently dropped
    assert isinstance(r.json()["unconvertible_prices"], int)


async def test_project_filter_absent_membership_table_is_noop(
    api, seeded, token_factory
):
    """T074/D25: when the spec-009 membership table is absent, a project_id narrows nothing
    (no-op), never errors, and the filter is still echoed (identity preserved)."""
    if await _project_membership_table_exists():
        pytest.skip(
            "research_project_companies exists (spec 009 landed) — absent-table no-op not applicable"
        )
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
        if (
            proj_col is None
            or "company_id" not in colnames
            or "tenant_id" not in colnames
        ):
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
            pytest.skip(
                "could not seed a project membership row (project FK/shape) — exclusion case not exercisable"
            )

        r = await api.get(
            "/analysis/comparison",
            # every requested competitor is outside the project's members
            params=_comparison_params(
                seeded["competitors"][1:], project_id=str(member_project)
            ),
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

        # Insert a membership row (project row itself may be required by FK depending on spec 009;
        # if FK blocks us, skip rather than guess the project table shape).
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
                "could not seed a project membership row (project FK/shape) — partial-intersection case not exercisable"
            )

        token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
        r = await api.get(
            "/analysis/comparison",
            params=_comparison_params(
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


async def test_own_position_is_derived_from_the_cells_it_reports(
    api, seeded, token_factory
):
    """T031a / FR-004: `own_position` is leads / lags / level, our company against
    the rest of the comparison set.

    This recomputes the expected value from the `cells` the same response
    returned, rather than only checking the enum membership. A figure that
    reported `level` for everything would satisfy an `in (...)` assertion and
    fail this one.
    """
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/comparison",
        params=_comparison_params(seeded["competitors"]),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    assert r.status_code == 200, r.text
    figures = r.json()["figures"]
    assert figures is not None, "a served snapshot must carry figures"

    own_ids = {c["company_id"] for c in figures["companies"] if c["is_own"]}
    assert own_ids, "the comparison set must identify our own company"

    features = figures["features"]
    assert (
        features
    ), "the seed carries approved features; an empty list would hide this figure"

    for feat in features:
        cells = feat["cells"]
        # FR-003: no company absent from any feature's cells.
        assert set(cells) == {
            c["company_id"] for c in figures["companies"] if not c["archived"]
        }, f"feature {feat['feature_id']} omits a company from its cells"
        own_holds = any(v == "holds" for k, v in cells.items() if k in own_ids)
        other_holds = any(v == "holds" for k, v in cells.items() if k not in own_ids)
        if own_holds and not other_holds:
            expected = "leads"
        elif not own_holds and other_holds:
            expected = "lags"
        else:
            expected = "level"
        assert feat["own_position"] == expected, (
            f"feature {feat['feature_id']}: own_position is {feat['own_position']!r} but its own "
            f"cells say {expected!r} (own_holds={own_holds}, other_holds={other_holds})"
        )


async def test_a_company_with_no_approved_share_has_no_share_pct_key(
    api, seeded, token_factory
):
    """T031b / FR-008: the market-share figure's negative half.

    A company with no approved share for the period answers `approved: false`
    with **no `share_pct` key at all** -- never 0, never an inferred value. A
    zero would read as a real measurement of no market presence.

    Driven by asking for a period the seed has no approved shares in, which
    needs no writes: the seeded shares are all period 2026-12.

    This was `xfail(strict=True)` when first written on 2026-12-12: the SQL was
    right but the HTTP body carried `share_pct: null`, because FastAPI
    serialises a declared `response_model` through pydantic-core and never calls
    a Python `model_dump` override -- so the override that was meant to strip
    the key was dead code on this path. Fixed by replacing it with a
    `model_serializer`, the hook pydantic-core does invoke. The marker is gone
    because the behaviour is correct, not because the assertion was relaxed.
    """
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    params: list[tuple[str, str]] = [
        ("competitor_ids", c) for c in seeded["competitors"]
    ]
    params += [("granularity", "month"), ("period_start", "2026-11-01")]
    r = await api.get(
        "/analysis/comparison",
        params=params,
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    assert r.status_code == 200, r.text
    figures = r.json()["figures"]
    assert figures is not None

    share = figures["market_share"]
    assert share, "every company in the set must appear, present or not"
    for company_id, entry in share.items():
        assert (
            entry["approved"] is False
        ), f"{company_id} reports approved={entry['approved']!r} for a period with no approved share"
        assert "share_pct" not in entry, (
            f"{company_id} carries share_pct={entry.get('share_pct')!r} with approved=false -- FR-008 "
            "forbids a zero or an inferred value here"
        )


async def test_the_price_index_is_a_scale_whose_set_average_is_100(
    api, seeded, token_factory
):
    """T032 / FR-006, FR-007, D5: the index puts the comparison set's average at 100.

    Asserted two ways: each company's index against the formula recomputed from
    the averages in the same response, and the set's own mean against 100. The
    second is what makes it a *scale* -- a figure that divided by the wrong
    denominator could still be internally consistent.

    Per-record-date conversion (FR-013 / research R5) is NOT re-asserted here:
    it is proved at the data layer in `supabase/tests/440_approved_views.sql:104-116`,
    and the committed API seed holds no mid-period rate change to drive it.
    """
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/comparison",
        params=_comparison_params(seeded["competitors"]),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    assert r.status_code == 200, r.text
    figures = r.json()["figures"]
    assert figures is not None

    prices = figures["prices"]
    priced = {cid: e for cid, e in prices.items() if e.get("avg") is not None}
    assert (
        len(priced) >= 2
    ), "the index is only meaningful across a set; the seed must price at least two"

    avgs = [float(e["avg"]) for e in priced.values()]
    set_avg = sum(avgs) / len(avgs)
    assert set_avg > 0

    for cid, entry in priced.items():
        assert entry["index"] is not None, f"{cid} has an average but no index"
        expected = round(100 * float(entry["avg"]) / set_avg, 1)
        assert (
            abs(float(entry["index"]) - expected) <= 0.05
        ), f"{cid}: index {entry['index']} != {expected} recomputed from the response's own averages"
        assert entry["currency"] == seeded["base_currency"], (
            f"{cid} reports {entry['currency']!r}; the index and the min/avg/max are only "
            f"comparable in the tenant's base currency {seeded['base_currency']!r} (FR-006)"
        )

    mean_index = sum(float(e["index"]) for e in priced.values()) / len(priced)
    assert abs(mean_index - 100.0) <= 0.1, (
        f"the comparison set's mean index is {mean_index}, not 100 -- the index is not on the scale "
        "FR-007 defines"
    )


async def test_us9_scenario_1_only_selected_competitors_appear(
    api, seeded, token_factory
):
    """US9 scenario 1: our company + exactly the 3 chosen competitors; 4th never appears."""
    chosen = seeded["competitors"][:3]  # A,B,C
    omitted = seeded["competitors"][3]  # D
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/comparison",
        params=_comparison_params(chosen),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    assert r.status_code == 200, r.text
    figures = r.json()["figures"]
    assert figures is not None
    companies = figures["companies"]
    ids = {c["company_id"] for c in companies}
    names = {c["name"] for c in companies}
    assert "Acme Retail Co" in names
    assert set(chosen).issubset(ids)
    assert omitted not in ids
    assert "Competitor D" not in names
    # Four columns total: own + 3 chosen (archived excluded by design).
    assert len([c for c in companies if not c["archived"]]) == 4


async def test_us9_scenario_2_not_known_is_distinct_from_does_not_hold(
    api, seeded, token_factory
):
    """US9 scenario 2: no record at all => not_known, distinct from explicit does_not_hold."""
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/comparison",
        params=_comparison_params(seeded["competitors"]),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    assert r.status_code == 200, r.text
    figures = r.json()["figures"]
    assert figures is not None
    companies = {c["name"]: c["company_id"] for c in figures["companies"]}
    delivery = next(f for f in figures["features"] if f["feature_id"] == "Delivery")
    cells = delivery["cells"]
    # Own holds Delivery; B explicitly does not hold; C has no record at all.
    assert cells[companies["Acme Retail Co"]] == "holds"
    assert cells[companies["Competitor B"]] == "does_not_hold"
    assert cells[companies["Competitor C"]] == "not_known"
    assert cells[companies["Competitor C"]] != cells[companies["Competitor B"]]


async def test_us9_scenario_3_prices_are_base_currency_converted_at_record_effective_date(
    api, seeded, token_factory
):
    """US9 scenario 3: SAR+USD prices shown in tenant base currency (SAR), converted via fx rate.

    Per-record effective-date conversion is proven at the SQL layer
    (supabase/tests/440_approved_views.sql); this asserts the API returns base-currency
    figures consistent with that conversion (seed: USD rate 3.75, 2026-01-01).
    """
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/comparison",
        params=_comparison_params(seeded["competitors"]),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    assert r.status_code == 200, r.text
    figures = r.json()["figures"]
    assert figures is not None
    companies = {c["name"]: c["company_id"] for c in figures["companies"]}
    prices = figures["prices"]

    # B has 80 USD (=300 SAR at 3.75) and 300 SAR => min/avg/max 300 SAR.
    b = prices[companies["Competitor B"]]
    assert b["currency"] == seeded["base_currency"] == "SAR"
    assert float(b["avg"]) == 300.0
    assert float(b["min"]) == 300.0
    assert float(b["max"]) == 300.0

    # A has 120 SAR and 32 USD (=120 SAR at 3.75) => avg 120 SAR.
    a = prices[companies["Competitor A"]]
    assert a["currency"] == "SAR"
    assert float(a["avg"]) == 120.0

    # Every priced company reports the tenant base currency.
    for cid, entry in prices.items():
        if entry.get("avg") is not None:
            assert (
                entry["currency"] == seeded["base_currency"]
            ), f"{cid} is not in base currency {seeded['base_currency']!r}"


async def test_us9_scenario_4_price_index_above_average_is_over_100(
    api, seeded, token_factory
):
    """US9 scenario 4: competitor above set average has index > 100; own on same scale."""
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/comparison",
        params=_comparison_params(seeded["competitors"]),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    assert r.status_code == 200, r.text
    figures = r.json()["figures"]
    assert figures is not None
    companies = {c["name"]: c["company_id"] for c in figures["companies"]}
    prices = figures["prices"]
    own = prices[companies["Acme Retail Co"]]
    b = prices[companies["Competitor B"]]  # avg 300 SAR, above set average
    assert float(b["avg"]) > float(own["avg"])
    assert float(b["index"]) > 100
    # Our company's index is shown on the same scale.
    assert own["index"] is not None
    assert float(own["index"]) > 0
    assert b["currency"] == own["currency"] == seeded["base_currency"]


async def test_us9_scenario_5_presence_counts_filtered_region_and_descendants(
    api, seeded, token_factory
):
    """US9 scenario 5: presence counts approved locations in region + descendants only."""
    import asyncpg

    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        rows = await conn.fetch(
            "select id, parent_region_id from public.regions where tenant_id=$1",
            seeded["tenants"]["acme"],
        )
    finally:
        await conn.close()

    root = next(str(r["id"]) for r in rows if r["parent_region_id"] is None)
    child = next(str(r["id"]) for r in rows if str(r["parent_region_id"]) == root)

    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    hdr = _auth(token, seeded["tenants"]["acme"])

    # Root filter includes root + descendants.
    r = await api.get(
        "/analysis/comparison",
        params=_comparison_params(seeded["competitors"], region_id=root),
        headers=hdr,
    )
    assert r.status_code == 200, r.text
    figures = r.json()["figures"]
    assert figures is not None
    companies = {c["name"]: c["company_id"] for c in figures["companies"]}
    presence = figures["presence"]
    # Root: own has Riyadh(root)+Dammam(child)=2; A Riyadh=1; B Riyadh=1; C Dammam(child)=1; D none=0.
    assert presence[companies["Acme Retail Co"]]["locations"] == 2
    assert presence[companies["Competitor A"]]["locations"] == 1
    assert presence[companies["Competitor B"]]["locations"] == 1
    assert presence[companies["Competitor C"]]["locations"] == 1
    assert presence[companies["Competitor D"]]["locations"] == 0
    assert presence[companies["Acme Retail Co"]]["includes_descendants"] is True

    # Child filter: only child region locations; no location outside it is counted.
    r2 = await api.get(
        "/analysis/comparison",
        params=_comparison_params(seeded["competitors"], region_id=child),
        headers=hdr,
    )
    assert r2.status_code == 200, r2.text
    figures2 = r2.json()["figures"]
    assert figures2 is not None, (
        "a served snapshot must carry figures; state="
        f"{r2.json()['state']!r} (contract §3: `computing` carries figures: null)"
    )
    presence2 = figures2["presence"]
    assert presence2[companies["Acme Retail Co"]]["locations"] == 1  # Dammam only
    assert presence2[companies["Competitor C"]]["locations"] == 1  # Dammam
    assert (
        presence2[companies["Competitor A"]]["locations"] == 0
    )  # Riyadh is outside child
    assert presence2[companies["Competitor B"]]["locations"] == 0
    assert presence2[companies["Competitor D"]]["locations"] == 0


async def test_us9_scenario_6_figures_carry_provenance_and_record_counts(
    api, seeded, token_factory
):
    """US9 scenario 6: figure states dimension/period/region used and approved-record counts behind it."""
    import asyncpg

    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        root = await conn.fetchval(
            "select id from public.regions where tenant_id=$1 and parent_region_id is null",
            seeded["tenants"]["acme"],
        )
    finally:
        await conn.close()

    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/comparison",
        params=_comparison_params(seeded["competitors"], region_id=str(root)),
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    assert r.status_code == 200, r.text
    body = r.json()
    # Filter/provenance echoed (dimension/period/region).
    filters = body["filters"]
    assert filters["granularity"] == "month"
    assert filters["period_start"] == MONTH_START
    assert filters["region_id"] == str(root)
    assert set(filters["competitor_ids"]) == set(seeded["competitors"])

    # Approved-record counts behind the figures.
    counts = body["record_counts"]
    assert isinstance(counts, dict)
    for key in ("companies", "features", "prices", "market_share", "presence"):
        assert key in counts
        assert isinstance(counts[key], int)
        assert counts[key] >= 0
    # Prices also expose per-company record counts / unconvertible counts.
    assert isinstance(body["unconvertible_prices"], int)
    figures = body["figures"]
    assert figures is not None, (
        "a served snapshot must carry figures; state="
        f"{body['state']!r} (contract §3: `computing` carries figures: null)"
    )
    for entry in figures["prices"].values():
        assert "records" in entry
        assert "unconvertible" in entry


async def test_us9_scenario_7_no_competitor_selected_returns_named_problem(
    api, seeded, token_factory, problem_json
):
    """US9 scenario 7 (API mapping): no competitor selected is refused with the named problem.

    The screen renders this as the "select at least one competitor" empty state (UI contract);
    the API contract names the refusal as comparison_no_competitors (422) so the client can
    distinguish it from other errors.
    """
    token = token_factory(user_id=seeded["users"]["analyst@acme.example"])
    r = await api.get(
        "/analysis/comparison",
        params={"granularity": "month", "period_start": MONTH_START},
        headers=_auth(token, seeded["tenants"]["acme"]),
    )
    problem_json(r, 422, "comparison_no_competitors")
