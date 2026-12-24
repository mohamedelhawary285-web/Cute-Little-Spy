"""The spec 004 market-data core, without a database (T030-T032).

* the registry never lets `review_state` into a write, and its slugs are the
  contract's eleven;
* `amount_fits` mirrors `prices_amount_bounds_chk` -- refuses, never rounds;
* the repository builds a write from the registry only, turns a zero-row
  UPDATE/DELETE into `RecordNotFound`, and puts lat/long into PostGIS
  longitude-first;
* the service defaults `method`, refuses `review_state`, never calls
  `audit.write`, and hands an FX expected base to the 0055 trigger.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import pytest
from py_core.domain.market_data import (
    COMPANIES,
    DIMENSIONS,
    REVIEW_STATES,
    amount_fits,
    by_slug,
)
from py_core.repositories.base import RecordNotFound
from py_core.repositories.market_data import repository_for
from py_core.services.market_data_service import MarketDataService

TENANT = uuid.uuid4()


class _Conn:
    """Records every statement; answers writes with `status`/`row`."""

    def __init__(
        self, *, row: Any = None, status: str = "DELETE 1", value: Any = None
    ) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []
        self.row = row
        self.status = status
        self.value = value

    async def fetchrow(self, query: str, *args: Any) -> Any:
        self.calls.append((query, args))
        return self.row

    async def fetch(self, query: str, *args: Any) -> list[Any]:
        self.calls.append((query, args))
        return []

    async def fetchval(self, query: str, *args: Any) -> Any:
        self.calls.append((query, args))
        return self.value

    async def execute(self, query: str, *args: Any) -> str:
        self.calls.append((query, args))
        return self.status


def test_the_contracts_twelve_slugs() -> None:
    assert set(DIMENSIONS) == {
        "products",
        "features",
        "prices",
        "market-share",
        "revenue",
        "reviews",
        "messaging",
        "headcount",
        "locations",
        "store-images",
        "fx-rates",
        "sales-estimates",
    }
    assert by_slug("companies") is COMPANIES
    assert DIMENSIONS["market-share"].table == "market_share"
    assert DIMENSIONS["store-images"].table == "store_images"
    assert DIMENSIONS["fx-rates"].table == "fx_rates"
    assert DIMENSIONS["sales-estimates"].table == "sales_estimates"


def test_review_states_are_the_seven_enum_values() -> None:
    assert REVIEW_STATES == (
        "draft",
        "submitted",
        "under_review",
        "correction_requested",
        "resubmitted",
        "approved",
        "rejected",
    )


@pytest.mark.parametrize("dim", [COMPANIES, *DIMENSIONS.values()], ids=lambda d: d.slug)
def test_review_state_is_read_never_written(dim) -> None:
    assert "review_state" in dim.columns
    assert "review_state" not in dim.writable
    assert "review_state" not in dim.updatable
    assert set(dim.updatable) <= set(dim.writable)


@pytest.mark.parametrize(
    ("value", "fits"),
    [
        ("12.3456", True),
        ("-99999999999999.9999", True),  # 18 digits, scale 4
        ("123456789012345678", True),  # 18 digits, scale 0
        ("1234567890123456789", False),  # 19 digits
        ("12.34567", False),  # scale 5 -- refused, not rounded
        ("1.00000", False),  # trailing zeros keep their scale, as in Postgres
        ("1E+3", True),
        ("NaN", False),
        ("Infinity", False),
        ("-Infinity", False),
    ],
)
def test_amount_fits_mirrors_the_check(value: str, fits: bool) -> None:
    assert amount_fits(Decimal(value)) is fits


async def test_insert_names_only_registry_columns() -> None:
    conn = _Conn(row={"id": uuid.uuid4()})
    repo = repository_for(DIMENSIONS["products"], conn, TENANT)
    with pytest.raises(ValueError):
        await repo.insert({"company_id": uuid.uuid4(), "review_state": "approved"})
    assert conn.calls == []


async def test_update_of_a_create_only_column_is_a_programming_error() -> None:
    repo = repository_for(DIMENSIONS["prices"], _Conn(), TENANT)
    with pytest.raises(ValueError):
        await repo.update(uuid.uuid4(), {"product_id": uuid.uuid4()})


async def test_zero_row_update_is_not_found() -> None:
    repo = repository_for(DIMENSIONS["products"], _Conn(row=None), TENANT)
    entity = uuid.uuid4()
    with pytest.raises(RecordNotFound) as caught:
        await repo.update(entity, {"name": "x"})
    assert caught.value.write is True
    assert caught.value.entity_id == entity


async def test_zero_row_delete_is_not_found() -> None:
    repo = repository_for(DIMENSIONS["reviews"], _Conn(status="DELETE 0"), TENANT)
    with pytest.raises(RecordNotFound):
        await repo.delete(uuid.uuid4())


async def test_geom_is_built_longitude_first() -> None:
    conn = _Conn(row={})
    repo = repository_for(DIMENSIONS["locations"], conn, TENANT)
    await repo.insert({"name": "s", "geom": (24.7, 46.6)})  # (lat, long)
    sql, args = conn.calls[0]
    assert "st_makepoint($3, $4)" in sql
    assert args[2:] == (46.6, 24.7)  # x = longitude, y = latitude
    assert "as lat" in sql and "as long" in sql


async def test_list_filters_are_the_declared_ones_only() -> None:
    conn = _Conn()
    repo = repository_for(DIMENSIONS["features"], conn, TENANT)
    with pytest.raises(ValueError):
        await repo.page({"region_id": uuid.uuid4()}, after=None, limit=10)
    company = uuid.uuid4()
    await repo.page({"company_id": company, "product_id": None}, after=None, limit=10)
    sql, args = conn.calls[0]
    assert "p.company_id = $2" in sql
    assert "order by created_at desc, id desc" in sql
    assert args == (TENANT, company, 11)


async def test_service_defaults_method_and_never_audits() -> None:
    conn = _Conn(row={})
    await MarketDataService(conn, TENANT).create(
        DIMENSIONS["products"], {"company_id": uuid.uuid4(), "sku": "s", "name": "n"}
    )
    sql, args = conn.calls[-1]
    assert "method" in sql and "manual" in args
    assert all("audit.write" not in q for q, _ in conn.calls)
    assert all("review_state" not in q.split("returning")[0] for q, _ in conn.calls)


async def test_service_refuses_review_state() -> None:
    svc = MarketDataService(_Conn(), TENANT)
    with pytest.raises(ValueError):
        await svc.create(DIMENSIONS["products"], {"review_state": "draft"})
    with pytest.raises(ValueError):
        await svc.update(
            DIMENSIONS["products"], uuid.uuid4(), {"review_state": "draft"}
        )


async def test_fx_write_hands_the_expected_base_to_the_database() -> None:
    conn = _Conn(row={})
    await MarketDataService(conn, TENANT).delete(
        DIMENSIONS["fx-rates"], uuid.uuid4(), expected_base_currency="SAR"
    )
    first, args = conn.calls[0]
    assert "set_config('app.expected_base_currency', $1, true)" in first
    assert args == ("SAR",)
    assert conn.calls[1][0].startswith("delete from public.fx_rates")


async def test_fx_write_without_a_base_clears_any_earlier_one() -> None:
    """Review finding: the setting lives for the whole transaction, so a write
    naming no base must CLEAR it rather than inherit an earlier write's."""
    conn = _Conn(row={})
    svc = MarketDataService(conn, TENANT)
    await svc.delete(DIMENSIONS["fx-rates"], uuid.uuid4(), expected_base_currency="SAR")
    await svc.delete(DIMENSIONS["fx-rates"], uuid.uuid4())
    setter, args = conn.calls[2]
    assert "set_config('app.expected_base_currency', $1, true)" in setter
    assert args == ("",)  # read as absent: the database refuses with P0024


async def test_non_fx_write_ignores_an_expected_base() -> None:
    """A non-FX write never touches the FX setting, whatever the caller named.

    Since spec 005 T022 the write first reads the row's review_state to
    decide the approved path, so a non-approved target is two statements:
    the state read, then the ordinary delete -- and never `set_config`.

    The read takes no lock, and that is safe against a concurrent
    approval by design (the CodeRabbit #2/#7 race): `tg_reviewed_row_lock`
    (0045) refuses a client UPDATE or DELETE of an approved row, so a
    record that becomes approved after this read is refused at the write
    itself, never modified through the ordinary path.
    """
    conn = _Conn(row={"review_state": "draft"})
    await MarketDataService(conn, TENANT).delete(
        DIMENSIONS["products"], uuid.uuid4(), expected_base_currency="SAR"
    )
    assert len(conn.calls) == 2
    assert all("set_config" not in q for q, _ in conn.calls)
    assert conn.calls[0][0].startswith("select")
    assert "review_state" in conn.calls[0][0]
    assert conn.calls[1][0].startswith("delete from public.products")


def test_r2_registry_columns_and_request_keys() -> None:
    """spec 015 T014: the category surface is declared, and never client-writable."""
    products = DIMENSIONS["products"]
    assert "category_id" in products.columns
    assert "category_id" in products.server_managed
    share = DIMENSIONS["market-share"]
    assert "category" in share.columns
    assert "category" in share.request_only
    assert "category_id" in share.server_managed
    # Neither server-managed id can be smuggled in through `writable`'s body
    # vocabulary by the service: only the trigger (products) or the resolver
    # (market share) supplies them.
    assert "category" not in share.writable


async def test_market_share_category_text_is_resolved_before_insert() -> None:
    """spec 015 T014: `category` is request-only; the service stores its id."""
    category = uuid.uuid4()
    conn = _Conn(row={"id": uuid.uuid4()}, value=category)
    await MarketDataService(conn, TENANT).create(
        DIMENSIONS["market-share"],
        {
            "value": Decimal("0.1"),
            "period": "2026-12",
            "subject_company_id": uuid.uuid4(),
            "category": "Snacks",
        },
    )
    resolve_sql, resolve_args = conn.calls[0]
    assert "app.resolve_product_category" in resolve_sql
    assert resolve_args == (TENANT, "Snacks")
    insert_sql, insert_args = conn.calls[1]
    columns = insert_sql.split(" values ")[0]
    assert "category_id" in columns
    assert "category" not in columns.replace("category_id", "")
    assert category in insert_args


def test_sales_estimate_is_registered_with_its_rules() -> None:
    """spec 015 T027: the sales estimate is a dimension with its own filters."""
    se = DIMENSIONS["sales-estimates"]
    assert se.table == "sales_estimates"
    assert se.create_only == ("company_id",)
    assert {"company_id", "product_id", "location_id", "basis"} <= set(se.filters)
    assert {"value", "units"} <= set(se.decimals)
    assert se.base_view == "v_sales_base_currency"
    assert "review_state" not in se.writable


def test_revenue_carries_a_company_and_a_basis() -> None:
    """spec 015 T027: the company is a real column and the basis is writable."""
    rev = DIMENSIONS["revenue"]
    assert rev.fields[:2] == ("company_id", "product_id")
    assert "basis" in rev.fields
    # Neither parent changes after creation.
    assert rev.create_only == ("company_id", "product_id")
    assert {"basis", "level", "convertible"} <= set(rev.filters)


async def test_revenue_company_filter_uses_the_column_not_the_product() -> None:
    """spec 015 T028: a company-level row has no product to reach its company."""
    conn = _Conn()
    repo = repository_for(DIMENSIONS["revenue"], conn, TENANT)
    company = uuid.uuid4()
    await repo.page({"company_id": company}, after=None, limit=10)
    sql, args = conn.calls[0]
    assert "company_id = $2" in sql
    assert "select p.id from public.products" not in sql
    assert args == (TENANT, company, 11)


def test_revenue_create_needs_a_company_or_a_product() -> None:
    """http-api.md §1: one of the two, and the company may be omitted."""
    from pydantic import ValidationError

    from api.schemas.market_data import MODELS

    Create = MODELS["revenue"].create
    with pytest.raises(ValidationError):
        Create(amount=Decimal("10"), currency="SAR", period="2026-01")
    row = Create(
        company_id=uuid.uuid4(), amount=Decimal("10"), currency="SAR", period="2026-01"
    )
    assert row.product_id is None
    assert row.basis is None  # the database default is estimated


def test_sales_estimate_numbers_and_detail() -> None:
    """The model bounds both numbers; the detail rule is the database's named
    check, so a create and an update answer the same `sales_detail_required`."""
    from pydantic import ValidationError

    from api.schemas.market_data import MODELS

    Create = MODELS["sales-estimates"].create
    common = dict(
        company_id=uuid.uuid4(),
        period="2026-01",
        value=Decimal("10"),
        currency="SAR",
        basis="reported",
    )
    assert Create(**common).units is None
    assert Create(**common, units=Decimal("2")).units == Decimal("2")
    for bad in ("1.00001", "-1"):
        with pytest.raises(ValidationError):
            Create(**common, units=Decimal(bad))


def test_create_rules_are_published() -> None:
    """The document states what a create must name at least one of (non-null)."""
    from api.contract import openapi_document
    from api.main import create_app

    doc = openapi_document(create_app())
    for path, names in (
        ("/revenue", ["company_id", "product_id"]),
        ("/sales-estimates", ["product_id", "location_id", "units"]),
    ):
        body = doc["paths"][path]["post"]["requestBody"]["content"]
        (rule,) = body["application/json"]["schema"]["allOf"]
        assert [b["required"] for b in rule["anyOf"]] == [[n] for n in names]
        for name, branch in zip(names, rule["anyOf"], strict=True):
            assert list(branch["properties"]) == [name]
            assert "null" not in str(branch["properties"][name])
