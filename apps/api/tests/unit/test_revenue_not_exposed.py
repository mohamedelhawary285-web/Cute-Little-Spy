"""D68 / A35: the `revenue` table stays, and nothing in the API reaches it."""

from pathlib import Path

from api.contract import openapi_document
from api.main import create_app
from py_core.domain.market_data import DIMENSIONS
from py_core.domain.reviews import REVIEWABLE_DIMENSIONS, reviewable_table

ROOT = Path(__file__).resolve().parents[4]


def test_no_route_or_schema_names_revenue() -> None:
    document = openapi_document(create_app())
    assert [p for p in document["paths"] if "revenue" in p.lower()] == []
    schemas = document["components"]["schemas"]
    assert [s for s in schemas if "revenue" in s.lower()] == []


def test_revenue_is_neither_a_dimension_nor_reviewable() -> None:
    assert "revenue" not in DIMENSIONS
    assert "revenue" not in REVIEWABLE_DIMENSIONS
    assert reviewable_table("revenue") is None


def test_the_stable_contract_does_not_list_revenue() -> None:
    stable = (ROOT / "contracts" / "stable.txt").read_text(encoding="utf-8")
    assert "/revenue" not in stable
