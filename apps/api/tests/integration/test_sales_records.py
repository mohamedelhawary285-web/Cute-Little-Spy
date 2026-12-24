"""US1 -- sales and revenue through the API (spec 015 T023).

Covers the acceptance scenarios of US1 (spec.md), the role matrix with the
Field Supervisor refusal on the sales lists (V19), the draft entry state, the
self-approval ban, the revenue and sales filters, company-level revenue in the
company filter, and `POST /revenue` without a basis (V3's two figures).

Fixtures are the shared market-data world (`_market_data_fixtures.py`): tenant
A with one person per role and a company/product/location; tenant B exists too,
for the isolation half. Sales estimates are created through the API -- the
shared stock SQL predates the table.
"""

from __future__ import annotations

import sys
import uuid
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import _market_data_fixtures as md  # noqa: E402


@pytest.fixture
async def api(jwks):
    async with md.client(jwks) as ac:
        yield ac


@pytest.fixture
async def md_world(token_factory):
    async with md.world(token_factory) as w:
        yield w


def _sales_body(w: dict, **over) -> dict:
    body = {
        "company_id": str(w["refs"]["company"]),
        "product_id": str(w["refs"]["product"]),
        "period": "2026-01",
        "value": "10.5",
        "currency": "SAR",
        "units": "2",
        "basis": "reported",
        "method": "manual",
    }
    body.update(over)
    return body


async def _transition(api, w, role, res, row_id, to_state, reason=None):
    body = {"to_state": to_state}
    if reason:
        body["reason"] = reason
    return await api.post(
        f"/reviews/{res}/{row_id}/transition",
        headers=w["h"][role],
        json=body,
    )


async def _approve(api, w, res: str, row_id: str) -> None:
    """draft -> submitted (the creator) -> under_review -> approved (an Admin).

    Two different people, because the self-approval ban is real: the creator
    may submit, but only a non-submitter reviewer may decide.
    """
    for role, state in (
        ("analyst", "submitted"),
        ("admin", "under_review"),
        ("admin", "approved"),
    ):
        r = await _transition(api, w, role, res, row_id, state)
        assert r.status_code == 200, f"{res} {state}: {r.status_code} {r.text}"


async def _ids(api, headers, res: str, params: dict | None = None) -> set[str]:
    r = await api.get(f"/{res}", headers=headers, params=params or {"limit": 200})
    assert r.status_code == 200, r.text
    return {i["id"] for i in r.json()["items"]}


# ---------------------------------------------------------------------------
# Role matrix (V19): the sales lists refuse a Field Supervisor, revenue does not
# ---------------------------------------------------------------------------


async def test_role_matrix_for_sales_and_revenue(api, md_world, problem_json) -> None:
    w = md_world
    # Reads: everyone but a Field Supervisor may list and open a sales estimate.
    for role in ("owner", "admin", "analyst", "viewer"):
        r = await api.get("/sales-estimates", headers=w["h"][role])
        assert r.status_code == 200, f"{role}: {r.text}"
    r = await api.get("/sales-estimates", headers=w["h"]["field_supervisor"])
    problem_json(r, 403, "forbidden")
    r = await api.get(
        f"/sales-estimates/{uuid.uuid4()}", headers=w["h"]["field_supervisor"]
    )
    problem_json(r, 403, "forbidden")

    # Revenue keeps the existing access: every member reads it, Field
    # Supervisor included (spec.md's 2026-12-22 clarification).
    for role in md.ROLES:
        r = await api.get("/revenue", headers=w["h"][role])
        assert r.status_code == 200, f"{role}: {r.text}"

    # Writes: Owner, Admin and Analyst only, on both.
    for role in md.WRITERS:
        r = await api.post(
            "/sales-estimates", headers=w["h"][role], json=_sales_body(w)
        )
        assert r.status_code == 201, f"{role}: {r.text}"
    for role in md.READ_ONLY:
        r = await api.post(
            "/sales-estimates", headers=w["h"][role], json=_sales_body(w)
        )
        problem_json(r, 403, "forbidden")
        r = await api.post(
            "/revenue", headers=w["h"][role], json=md.create_body("revenue", w["refs"])
        )
        problem_json(r, 403, "forbidden")


# ---------------------------------------------------------------------------
# Draft on creation, and a Viewer sees approved rows only (US1 scenario 4)
# ---------------------------------------------------------------------------


async def test_a_new_record_is_a_draft_and_a_viewer_sees_only_approved(
    api, md_world
) -> None:
    w = md_world
    r = await api.post(
        "/sales-estimates", headers=w["h"]["analyst"], json=_sales_body(w)
    )
    assert r.status_code == 201, r.text
    row = r.json()
    assert row["review_state"] == "draft"
    assert row["base_amount"] is None  # not approved yet, so no base figure
    assert row["id"] not in await _ids(api, w["h"]["viewer"], "sales-estimates")

    await _approve(api, w, "sales-estimates", row["id"])
    assert row["id"] in await _ids(api, w["h"]["viewer"], "sales-estimates")
    # A Field Supervisor still sees nothing -- the policy refuses the rows
    # even if the route gate were bypassed.

    r = await api.post(
        "/revenue", headers=w["h"]["analyst"], json=md.create_body("revenue", w["refs"])
    )
    assert r.status_code == 201
    rev = r.json()
    assert rev["review_state"] == "draft"
    assert rev["id"] not in await _ids(api, w["h"]["viewer"], "revenue")
    await _approve(api, w, "revenue", rev["id"])
    assert rev["id"] in await _ids(api, w["h"]["viewer"], "revenue")


# ---------------------------------------------------------------------------
# The self-approval ban
# ---------------------------------------------------------------------------


async def test_self_approval_is_refused(api, md_world, problem_json) -> None:
    w = md_world
    r = await api.post(
        "/revenue", headers=w["h"]["analyst"], json=md.create_body("revenue", w["refs"])
    )
    row = r.json()
    for state in ("submitted", "under_review"):
        r = await _transition(api, w, "analyst", "revenue", row["id"], state)
        assert r.status_code == 200, r.text
    r = await _transition(api, w, "analyst", "revenue", row["id"], "approved")
    problem_json(r, 409, "self_approval_forbidden")
    r = await _transition(api, w, "admin", "revenue", row["id"], "approved")
    assert r.status_code == 200, r.text


# ---------------------------------------------------------------------------
# A company filter reaches a company-level row, and basis may be omitted
# ---------------------------------------------------------------------------


async def test_revenue_company_filter_returns_company_and_product_rows(
    api, md_world
) -> None:
    w = md_world
    company = w["refs"]["company"]

    # A product-level row, and a company-level one -- both of the same company.
    r = await api.post(
        "/revenue", headers=w["h"]["analyst"], json=md.create_body("revenue", w["refs"])
    )
    assert r.status_code == 201, r.text
    product_row = r.json()
    # POST /revenue without `basis` still works, and is an estimate (V3).
    assert product_row["basis"] == "estimated"
    assert product_row["company_id"] == str(company)

    r = await api.post(
        "/revenue",
        headers=w["h"]["analyst"],
        json=md.create_body(
            "revenue", w["refs"], product_id=None, company_id=str(company)
        ),
    )
    assert r.status_code == 201, r.text
    company_row = r.json()
    assert company_row["product_id"] is None

    # Another company's revenue, which the filter must not return.
    r = await api.post(
        "/companies",
        headers=w["h"]["analyst"],
        json={"kind": "competitor", "name": f"Other {uuid.uuid4().hex[:6]}"},
    )
    assert r.status_code == 201, r.text
    other = r.json()["id"]
    r = await api.post(
        "/revenue",
        headers=w["h"]["analyst"],
        json=md.create_body("revenue", w["refs"], product_id=None, company_id=other),
    )
    assert r.status_code == 201, r.text
    other_row = r.json()

    ids = await _ids(api, w["h"]["analyst"], "revenue", {"company_id": str(company)})
    assert product_row["id"] in ids, "the product-level row is reached"
    assert company_row["id"] in ids, "and the company-level row, which has no product"
    assert other_row["id"] not in ids


# ---------------------------------------------------------------------------
# Filters
# ---------------------------------------------------------------------------


async def test_revenue_filters(api, md_world, problem_json) -> None:
    w = md_world
    h = w["h"]["analyst"]

    r = await api.post(
        "/revenue",
        headers=h,
        json=md.create_body("revenue", w["refs"], period="2026-01", basis="reported"),
    )
    january = r.json()
    r = await api.post("/revenue", headers=h, json=md.create_body("revenue", w["refs"]))
    default = r.json()
    r = await api.post(
        "/revenue",
        headers=h,
        json=md.create_body(
            "revenue",
            w["refs"],
            product_id=None,
            company_id=str(w["refs"]["company"]),
            currency="USD",
        ),
    )
    company_level = r.json()

    assert await _ids(api, h, "revenue", {"basis": "reported"}) == {january["id"]}
    assert await _ids(api, h, "revenue", {"level": "company"}) == {company_level["id"]}
    ids = await _ids(api, h, "revenue", {"level": "product"})
    assert {january["id"], default["id"]} <= ids and company_level["id"] not in ids
    # The company is on the row, so a company filter reaches company-level rows.
    # convertible: only SAR rows have a rate in the seeded tenant.
    convertible = await _ids(api, h, "revenue", {"convertible": "true"})
    assert company_level["id"] not in convertible
    # Period filter: the January row only, and a quarter label is not a month.
    assert await _ids(
        api, h, "revenue", {"granularity": "month", "period_start": "2026-01-01"}
    ) == {january["id"]}
    # Category filter: company-level rows have no product, so no category.
    cat = await api.get("/product-categories", headers=h)
    category_id = cat.json()["items"][0]["id"]
    in_category = await _ids(api, h, "revenue", {"category_id": category_id})
    assert default["id"] in in_category
    assert company_level["id"] not in in_category


async def test_sales_estimate_filters(api, md_world, problem_json) -> None:
    w = md_world
    h = w["h"]["analyst"]
    # The world's stock tenant already holds one approved estimate
    # (w["refs"]["sales_estimate"]), so each assertion says which of MY rows
    # the filter keeps and which it drops -- never an exact set that the stock
    # row would silently join.
    stock = w["refs"]["sales_estimate"]
    r = await api.post(
        "/sales-estimates",
        headers=h,
        json=_sales_body(w, basis="reported", period="2026-01"),
    )
    reported = r.json()
    r = await api.post(
        "/sales-estimates",
        headers=h,
        json=_sales_body(w, basis="estimated", product_id=None, units="7"),
    )
    estimated = r.json()

    by_company = await _ids(
        api, h, "sales-estimates", {"company_id": str(w["refs"]["company"])}
    )
    assert {reported["id"], estimated["id"], str(stock)} <= by_company
    reported_ids = await _ids(api, h, "sales-estimates", {"basis": "reported"})
    assert reported["id"] in reported_ids
    assert estimated["id"] not in reported_ids
    estimated_ids = await _ids(api, h, "sales-estimates", {"basis": "estimated"})
    assert estimated["id"] in estimated_ids
    assert reported["id"] not in estimated_ids
    by_product = await _ids(
        api, h, "sales-estimates", {"product_id": str(w["refs"]["product"])}
    )
    assert reported["id"] in by_product
    assert estimated["id"] not in by_product
    assert (
        await _ids(
            api, h, "sales-estimates", {"location_id": str(w["refs"]["location"])}
        )
        == set()
    )


def _dated(w, res: str, period: str) -> dict:
    if res == "revenue":
        return md.create_body("revenue", w["refs"], period=period)
    return _sales_body(w, period=period)


@pytest.mark.parametrize("res", ("revenue", "sales-estimates"))
async def test_period_filter_keeps_one_label(api, md_world, res) -> None:
    """The tenant is in Asia/Riyadh, where 1 January starts on 31 December UTC:
    the neighbouring month must not match, nor a label of another size."""
    w, h = md_world, md_world["h"]["analyst"]
    made = {}
    for period in ("2025-12", "2026-01", "2026-02", "2026-Q1", "2026"):
        r = await api.post(f"/{res}", headers=h, json=_dated(w, res, period))
        assert r.status_code == 201, r.text
        made[period] = r.json()["id"]
    for granularity, start, label in (
        ("month", "2026-01-01", "2026-01"),
        ("month", "2025-12-01", "2025-12"),
        ("quarter", "2026-01-01", "2026-Q1"),
        ("year", "2026-01-01", "2026"),
    ):
        params = {"granularity": granularity, "period_start": start}
        assert await _ids(api, h, res, params) == {made[label]}, params


@pytest.mark.parametrize("res", ("revenue", "sales-estimates"))
@pytest.mark.parametrize(
    ("params", "slug", "field"),
    (
        ({"period_start": "2026-01-01"}, "validation_failed", "granularity"),
        ({"granularity": "month"}, "validation_failed", "period_start"),
        (
            {"granularity": "month", "period_start": "January"},
            "validation_failed",
            "period_start",
        ),
        (
            {"granularity": "month", "period_start": "2026-01-17"},
            "analysis_period_invalid",
            None,
        ),
        (
            {"granularity": "quarter", "period_start": "2026-02-01"},
            "analysis_period_invalid",
            None,
        ),
        (
            {"granularity": "year", "period_start": "2026-04-01"},
            "analysis_period_invalid",
            None,
        ),
    ),
)
async def test_period_filter_refusals(
    api, md_world, problem_json, res, params, slug, field
) -> None:
    r = await api.get(f"/{res}", headers=md_world["h"]["analyst"], params=params)
    problem_json(r, 422, slug)
    if field is not None:
        assert [e["field"] for e in r.json()["errors"]] == [field]


async def test_revenue_company_is_fixed_after_creation(
    api, md_world, problem_json
) -> None:
    w, h = md_world, md_world["h"]["analyst"]
    company = str(w["refs"]["company"])
    r = await api.post(
        "/revenue",
        headers=h,
        json=md.create_body("revenue", w["refs"], product_id=None, company_id=company),
    )
    row = r.json()
    other = await api.post(
        "/companies",
        headers=h,
        json={"kind": "competitor", "name": f"Other {uuid.uuid4().hex[:6]}"},
    )
    for value in (None, other.json()["id"]):
        r = await api.patch(
            f"/revenue/{row['id']}", headers=h, json={"company_id": value}
        )
        problem_json(r, 422, "validation_failed")
        assert r.json()["errors"] == [{"field": "company_id", "code": "read_only"}]
    r = await api.get(f"/revenue/{row['id']}", headers=h)
    assert r.json() == row


async def test_units_are_refused_by_name_not_rounded(
    api, md_world, problem_json
) -> None:
    r = await api.post(
        "/sales-estimates",
        headers=md_world["h"]["analyst"],
        json=_sales_body(md_world, units="1.00001"),
    )
    problem_json(r, 422, "validation_failed")
    assert [e["field"] for e in r.json()["errors"]] == ["units"]


# ---------------------------------------------------------------------------
# V4: a period that is not a label, on both tables
# ---------------------------------------------------------------------------


async def test_v4_a_free_text_period_is_refused(api, md_world, problem_json) -> None:
    w = md_world
    r = await api.post(
        "/revenue",
        headers=w["h"]["analyst"],
        json=md.create_body("revenue", w["refs"], period="Q1 2027"),
    )
    problem_json(r, 422, "period_label_invalid")
    r = await api.post(
        "/sales-estimates",
        headers=w["h"]["analyst"],
        json=_sales_body(w, period="Q1 2027"),
    )
    problem_json(r, 422, "period_label_invalid")


# ---------------------------------------------------------------------------
# The sales detail rule, and the cross-company key
# ---------------------------------------------------------------------------


async def test_a_sales_estimate_needs_detail_and_a_matching_company(
    api, md_world, problem_json
) -> None:
    w = md_world
    h = w["h"]["analyst"]
    # No product, no branch, no units: this is a company revenue figure.
    r = await api.post(
        "/sales-estimates",
        headers=h,
        json=_sales_body(w, product_id=None, units=None),
    )
    problem_json(r, 422, "sales_detail_required")

    # A product of another company.
    r = await api.post(
        "/companies",
        headers=h,
        json={"kind": "competitor", "name": f"Other {uuid.uuid4().hex[:6]}"},
    )
    other_company = r.json()["id"]
    r = await api.post(
        "/products",
        headers=h,
        json={
            "company_id": other_company,
            "sku": f"O-{uuid.uuid4().hex[:6]}",
            "name": "Other product",
        },
    )
    other_product = r.json()["id"]
    r = await api.post(
        "/sales-estimates",
        headers=h,
        json=_sales_body(w, product_id=other_product),
    )
    problem_json(r, 422, "company_mismatch")


# ---------------------------------------------------------------------------
# Base amounts and the unconvertible count (FR-015)
# ---------------------------------------------------------------------------


async def test_revenue_list_reports_base_amounts_and_unconvertible(
    api, md_world
) -> None:
    w = md_world
    h = w["h"]["analyst"]
    company = w["refs"]["company"]
    r = await api.post(
        "/revenue",
        headers=h,
        json=md.create_body(
            "revenue", w["refs"], currency="USD", amount="10", period="2026-Q4"
        ),
    )
    row = r.json()
    await _approve(api, w, "revenue", row["id"])

    params = {"approved_only": "true", "company_id": str(company)}
    r = await api.get("/revenue", headers=h, params=params)
    body = r.json()
    item = next(i for i in body["items"] if i["id"] == row["id"])
    assert item["base_amount"] is None, "no rate yet: never a zero"
    assert body["unconvertible"] == 1

    r = await api.post(
        "/fx-rates",
        headers=h,
        json={
            "currency": "USD",
            "rate_to_base": "3.7500",
            "valid_from": "2020-01-01",
            "expected_base_currency": md.BASE_CURRENCY,
            "method": "manual",
        },
    )
    assert r.status_code == 201, r.text
    r = await api.get("/revenue", headers=h, params=params)
    body = r.json()
    item = next(i for i in body["items"] if i["id"] == row["id"])
    assert Decimal(item["base_amount"]) == Decimal("37.5")
    assert body["unconvertible"] == 0
