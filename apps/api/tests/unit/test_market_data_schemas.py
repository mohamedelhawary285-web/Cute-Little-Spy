"""The spec 004 request/response models, without a database."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from api.schemas.market_data import MODELS, out
from py_core.domain.market_data import DIMENSIONS


@pytest.mark.parametrize("slug", sorted(MODELS))
def test_no_model_has_a_review_state_input(slug: str) -> None:
    m = MODELS[slug]
    assert "review_state" not in m.create.model_fields
    assert "review_state" not in m.update.model_fields
    assert "review_state" in m.out.model_fields
    for col in m.dim.create_only:
        assert col not in m.update.model_fields


def test_amount_is_refused_not_rounded() -> None:
    create = MODELS["prices"].create
    base = {
        "product_id": str(uuid.uuid4()),
        "currency": "USD",
        "effective_from": "2026-01-01",
    }
    assert create.model_validate({**base, "amount": "1.2345"}).amount == Decimal(
        "1.2345"
    )
    with pytest.raises(ValidationError):
        create.model_validate({**base, "amount": "1.23456"})
    with pytest.raises(ValidationError):
        create.model_validate({**base, "amount": "NaN"})
    with pytest.raises(ValidationError):
        create.model_validate({**base, "currency": "usd", "amount": "1"})


def test_locations_take_lat_and_long_together() -> None:
    create = MODELS["locations"].create
    base = {"region_id": str(uuid.uuid4()), "name": "s", "country": "SA"}
    assert create.model_validate(base).lat is None
    create.model_validate({**base, "lat": 24.7, "long": 46.6})
    with pytest.raises(ValidationError):
        create.model_validate({**base, "lat": 24.7})
    with pytest.raises(ValidationError):
        create.model_validate({**base, "lat": 91, "long": 0})


def test_fx_expected_base_is_request_only() -> None:
    m = MODELS["fx-rates"]
    assert "expected_base_currency" in m.create.model_fields
    assert "expected_base_currency" in m.update.model_fields
    assert "expected_base_currency" not in m.out.model_fields


def test_out_renders_decimals_as_strings_and_times_as_z() -> None:
    dim = DIMENSIONS["fx-rates"]
    now = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    row = {
        "id": uuid.uuid4(),
        "currency": "USD",
        "rate_to_base": Decimal("3.7500"),
        "valid_from": now.date(),
        "review_state": "draft",
        "method": "manual",
        "confidence": None,
        "source_upload_id": None,
        "source_locator": None,
        "created_at": now,
        "updated_at": now,
    }
    body = out(dim, row)
    assert body["rate_to_base"] == "3.7500"
    assert body["created_at"] == "2026-12-14T12:00:00Z"
    MODELS["fx-rates"].out.model_validate(body)
