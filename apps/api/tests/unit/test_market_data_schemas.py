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


@pytest.mark.parametrize(
    ("slug", "field", "base"),
    [
        ("prices", "amount", {"currency": "USD", "effective_from": "2026-01-01"}),
        ("fx-rates", "rate_to_base", {"currency": "USD", "valid_from": "2026-01-01"}),
        ("market-share", "value", {"period": "2026-Q1"}),
    ],
)
@pytest.mark.parametrize("huge", ["1E+999999999", "1E-999999999", "9E+40"])
def test_a_compact_huge_number_is_refused_without_expanding_it(
    slug: str, field: str, base: dict, huge: str
) -> None:
    """Review finding: a twelve-byte exponent form passed the scale check and
    was then expanded in full (a billion characters) before the width check,
    or sent to the driver unbounded. Each is refused as invalid, and the
    width check never expands it (asserted directly, not by a wall-clock
    timer, which a paused CI worker would fail)."""
    from unittest import mock

    body = {**base, field: huge}
    if slug == "prices":
        body["product_id"] = str(uuid.uuid4())
    if slug == "market-share":
        body["subject_company_id"] = str(uuid.uuid4())
    if slug == "fx-rates":
        body["expected_base_currency"] = "SAR"
    real_format = format
    expanded: list[object] = []

    def recording_format(value: object, spec: str = "") -> str:
        # Recorded, not asserted here: pydantic would turn an AssertionError
        # raised inside a validator into the very ValidationError expected.
        if isinstance(value, Decimal) and spec == "f":
            expanded.append(value)
        return real_format(value, spec)

    with mock.patch("builtins.format", recording_format):
        with pytest.raises(ValidationError):
            MODELS[slug].create.model_validate(body)
    assert expanded == [], "the value was expanded to fixed-point text"


def test_fixed_width_matches_the_printed_form() -> None:
    from py_core.domain.market_data import fixed_width

    for text in [
        "0",
        "0.0000",
        "-0.5",
        "1E+17",
        "00012.30",
        "1E-4",
        "0E+5",
        "123.4500",
    ]:
        value = Decimal(text)
        assert fixed_width(value) == len(
            format(value, "f").replace("-", "").replace(".", "")
        ), text
