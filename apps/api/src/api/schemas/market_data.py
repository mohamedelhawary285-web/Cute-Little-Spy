"""Request and response models for companies and the market-data dimensions
(spec 004 `contracts/http-api.md`, `data-model.md` §2 and §4).

The models are built from one table of field types per dimension, so a
dimension's create, update and response shapes cannot drift apart. Three rules
shape them:

* **Decimals travel as strings.** `amount`, `rate_to_base`, `value` and
  `confidence` are accepted as a JSON string or number and parsed as `Decimal`
  -- the body is decoded with `parse_float=Decimal`, so a number never passes
  through a binary float -- and returned as fixed-point strings. `amount` is
  refused (`validation_failed`) when it has more than four decimal places or
  eighteen digits, never rounded (data-model §4.4).
* **`review_state` is never a field.** A body naming it is refused as
  `review_state_not_writable` by `read_body`, before any validation or SQL.
* **An update is partial.** A NOT NULL column given as `null` is invalid; a
  nullable column given as `null` is cleared. A parent id the UPDATE grant
  omits (e.g. a price's `product_id`) is refused with code `read_only`.
"""

from __future__ import annotations

import json
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal, TypeVar
from uuid import UUID

from fastapi import Request
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    ValidationError,
    create_model,
    model_validator,
)
from py_core.domain.market_data import (
    COMPANIES,
    DIMENSIONS,
    PROVENANCE_READ,
    Dimension,
    MAX_NUMERIC_WIDTH,
    amount_fits,
    fixed_width,
)

from api.pagination import iso_z
from api.problems import problem
from api.schemas.patch_body import _bounded_body, _code

__all__ = ["MODELS", "DeleteReason", "DimensionModels", "out", "read_body"]

M = TypeVar("M", bound=BaseModel)


def _money(value: Decimal) -> Decimal:
    if not amount_fits(value):
        raise ValueError("more than 4 decimal places or 18 digits")
    return value


def _finite(value: Decimal) -> Decimal:
    """Finite and at most MAX_NUMERIC_WIDTH fixed-point digits, checked
    without expanding the value (see `fixed_width`)."""
    if not value.is_finite():
        raise ValueError("not a finite number")
    if fixed_width(value) > MAX_NUMERIC_WIDTH:
        raise ValueError(f"more than {MAX_NUMERIC_WIDTH} digits")
    return value


Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)
]
LongText = Annotated[str, StringConstraints(max_length=20_000)]
Url = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2048)
]
Country = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
Money = Annotated[Decimal, Field(allow_inf_nan=False), AfterValidator(_money)]
Rate = Annotated[Decimal, Field(gt=0, allow_inf_nan=False), AfterValidator(_finite)]
Share = Annotated[
    Decimal, Field(ge=0, le=1, allow_inf_nan=False), AfterValidator(_finite)
]
#: A sales value or unit count: 0 or more, at most 4 decimals / 18 digits (0063).
SalesNumber = Annotated[
    Decimal, Field(ge=0, allow_inf_nan=False), AfterValidator(_money)
]
Basis = Literal["reported", "estimated", "observed"]
Confidence = Annotated[
    Decimal, Field(ge=0, le=1, decimal_places=2, allow_inf_nan=False)
]
Latitude = Annotated[float, Field(ge=-90, le=90, allow_inf_nan=False)]
Longitude = Annotated[float, Field(ge=-180, le=180, allow_inf_nan=False)]

#: How a column behaves on create: `req` must be given; `null` may be omitted
#: or null; `dflt` may be omitted (the database default applies) but not null.
Kind = Literal["req", "null", "dflt"]

_FIELDS: dict[str, dict[str, tuple[Any, Kind]]] = {
    "companies": {
        "kind": (Literal["own", "competitor"], "req"),
        "name": (Text, "req"),
        "country": (Country, "null"),
        "website": (Url, "null"),
        "notes": (LongText, "null"),
    },
    "products": {
        "company_id": (UUID, "req"),
        "sku": (Text, "req"),
        "name": (Text, "req"),
        "category": (Text, "null"),
        # Server-managed: set by the category trigger, returned, never sent.
        "category_id": (UUID, "null"),
    },
    "features": {
        "product_id": (UUID, "req"),
        "name": (Text, "req"),
        "description": (LongText, "null"),
        "holds": (StrictBool, "dflt"),
    },
    "prices": {
        "product_id": (UUID, "req"),
        "amount": (Money, "req"),
        "currency": (Currency, "req"),
        "effective_from": (date, "req"),
    },
    "market-share": {
        "value": (Share, "req"),
        "period": (Text, "req"),
        "subject_company_id": (UUID, "null"),
        "subject_product_id": (UUID, "null"),
        "subject_region_id": (UUID, "null"),
        # Request key `category` (text) is resolved by the service; the id is
        # server-managed; both are returned.
        "category": (Text, "null"),
        "category_id": (UUID, "null"),
    },
    "revenue": {
        "company_id": (UUID, "null"),
        "product_id": (UUID, "null"),
        "amount": (Money, "req"),
        "currency": (Currency, "req"),
        "period": (Text, "req"),
        # The database default is `estimated`; an explicit null is refused.
        "basis": (Basis, "dflt"),
    },
    "sales-estimates": {
        "company_id": (UUID, "req"),
        "product_id": (UUID, "null"),
        "location_id": (UUID, "null"),
        "period": (Text, "req"),
        "value": (SalesNumber, "req"),
        "currency": (Currency, "req"),
        "units": (SalesNumber, "null"),
        "basis": (Basis, "req"),
    },
    "reviews": {
        "product_id": (UUID, "req"),
        "rating": (Annotated[int, Field(ge=1, le=5)], "req"),
        "title": (Text, "null"),
        "body": (LongText, "null"),
    },
    "messaging": {
        "product_id": (UUID, "req"),
        "channel": (Text, "req"),
        "content": (
            Annotated[str, StringConstraints(min_length=1, max_length=20_000)],
            "req",
        ),
        "published_at": (datetime, "null"),
    },
    "headcount": {
        "company_id": (UUID, "req"),
        # Mirrors headcount.count: Postgres `integer`, CHECK (count >= 0). An
        # unbounded schema let a generated 2**31 overflow the bind and answer
        # 500 instead of the 422 the contract promises.
        "count": (Annotated[int, Field(ge=0, le=2_147_483_647)], "req"),
        "as_of": (date, "req"),
    },
    "locations": {
        "region_id": (UUID, "req"),
        "company_id": (UUID, "null"),
        "name": (Text, "req"),
        "address": (LongText, "null"),
        "country": (Country, "req"),
    },
    "store-images": {
        "product_id": (UUID, "req"),
        "url": (Url, "req"),
        "alt_text": (Text, "null"),
    },
    "fx-rates": {
        "currency": (Currency, "req"),
        "rate_to_base": (Rate, "req"),
        "valid_from": (date, "req"),
    },
}

_PROVENANCE_IN: dict[str, tuple[Any, Kind]] = {
    "method": (Literal["manual", "mapped", "ai"], "dflt"),
    "confidence": (Confidence, "null"),
    "source_upload_id": (UUID, "null"),
    "source_locator": (Text, "null"),
}

#: The approved-edit reason on a PATCH body (spec 005 T022): request-only,
#: never a column. Whitespace-only is as absent as no key -- the DATABASE
#: refuses a blank reason under `allow_with_audit`, so the model does not.
_Reason = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


#: The DELETE body of a reviewable dimension (spec 005 T022): `{reason}`,
#: mandatory only when the row is `approved` (FR-010).
class DeleteReason(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: _Reason | None = None


#: Keys a body may name only to be refused with `read_only`.
_SERVER_COLUMNS = frozenset(
    {"id", "tenant_id", "created_at", "updated_at", "archived_at"}
)


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _GeoBody(_Body):
    """`{lat, long}` together or not at all (http-api.md, `locations`)."""

    @model_validator(mode="after")
    def _both_or_neither(self) -> _GeoBody:
        given = {"lat", "long"} & self.model_fields_set
        if len(given) == 1:
            raise ValueError("lat and long are given together")
        if given and (getattr(self, "lat") is None) != (getattr(self, "long") is None):
            raise ValueError("lat and long are both null or both set")
        return self


class _RevenueCreate(_Body):
    """A revenue figure names a company or a product (http-api.md §1).

    The trigger fills company_id from the product, and a company-level figure
    names only a company -- so at least one of the two must be given.
    """

    @model_validator(mode="after")
    def _company_or_product(self) -> _RevenueCreate:
        if (
            getattr(self, "company_id", None) is None
            and getattr(self, "product_id", None) is None
        ):
            raise ValueError("company_id or product_id is required")
        return self


def _field(tp: Any, kind: Kind, *, update: bool) -> tuple[Any, Any]:
    if kind == "null":
        return (tp | None, None)
    if kind == "req" and not update:
        return (tp, ...)
    # Optional but never null: the `None` default is not validated, so an
    # absent key passes while an explicit `null` fails the declared type.
    return (tp, Field(default=None))


def _build_in(dim: Dimension, *, update: bool) -> type[BaseModel]:
    spec = {**_FIELDS[dim.slug], **_PROVENANCE_IN}
    fields: dict[str, Any] = {
        name: _field(tp, kind, update=update)
        for name, (tp, kind) in spec.items()
        if not (update and name in dim.create_only)
        # Server-managed columns are real, returned columns a client body may
        # never name -- the trigger or the service is their only writer.
        and name not in dim.server_managed
    }
    base: type[BaseModel] = _Body
    if dim.geo:
        fields["lat"] = (Latitude | None, None)
        fields["long"] = (Longitude | None, None)
        base = _GeoBody
    elif not update and dim.slug == "revenue":
        base = _RevenueCreate
    if dim.fx:
        # Request-only, never a column: handed to the 0055 trigger.
        fields["expected_base_currency"] = (Currency | None, None)
    elif update:
        # Request-only, never a column (spec 005 T022): the approved-edit
        # reason, carried to `app.edit_approved_record`. Mandatory only
        # where the tenant's policy makes it so -- `allow_with_audit` --
        # which the database decides, so the model accepts any string and
        # the function's own blank-refusal is the rule.
        fields["reason"] = (_Reason | None, None)
    suffix = "Update" if update else "Create"
    return create_model(f"{dim.entity}{suffix}", __base__=base, **fields)


def _out_type(dim: Dimension, name: str, tp: Any) -> Any:
    if name in dim.decimals or name == "confidence":
        return str
    if tp is datetime:
        return str
    return tp


def _build_out(dim: Dimension) -> type[BaseModel]:
    spec = _FIELDS[dim.slug]
    fields: dict[str, Any] = {"id": (UUID, ...)}
    for name, (tp, kind) in spec.items():
        t = _out_type(dim, name, tp)
        fields[name] = (t | None, ...) if kind == "null" else (t, ...)
    if dim.geo:
        fields["lat"] = (float | None, ...)
        fields["long"] = (float | None, ...)
    for name in dim.read_only:
        # setdefault: a read-only name that also has an entry in _FIELDS keeps
        # its real type (a market share's category_id is a UUID, not a string).
        fields.setdefault(name, (str | None, ...))
    if dim.base_view is not None:
        # The approved base-currency amount, or null (not approved, or no rate
        # at the period's last day). Read-only: computed by the repository.
        fields["base_amount"] = (str | None, ...)
    fields.update(
        review_state=(str, ...),
        method=(str, ...),
        confidence=(str | None, ...),
        source_upload_id=(UUID | None, ...),
        source_locator=(str | None, ...),
        created_at=(str, ...),
        updated_at=(str, ...),
    )
    return create_model(dim.entity, **fields)


class MarketPage(BaseModel):
    """A list page, with spec 015 T018's opt-in `total`.

    `total` is present only when the caller asked `approved_only=true`
    (contracts/http-api.md §3) -- a page is a window on the full matching set,
    and the count is what lets a drill-through agree with its figure.
    `exclude_if` omits it when absent rather than sending null, so a client
    never has to tell "no total" from "total unknown". `next_cursor` stays
    REQUIRED and nullable: null means the last page (spec 001 §1).
    """

    total: int | None = Field(default=None, exclude_if=lambda v: v is None)


class DimensionModels:
    """The four published models of one dimension."""

    def __init__(self, dim: Dimension) -> None:
        self.dim = dim
        self.create = _build_in(dim, update=False)
        self.update = _build_in(dim, update=True)
        self.out = _build_out(dim)
        page_fields: dict[str, Any] = {
            "items": (list[self.out], ...),  # type: ignore[name-defined]
            # Required and nullable (http-api §1: present on every page, null
            # on the last), as the foundation `Page` declares it.
            "next_cursor": (str | None, ...),
        }
        if dim.base_view is not None:
            # The rows the filters matched that are approved but could not be
            # converted (no rate at the period's last day) -- a count, never a
            # zero substituted for their base amount (FR-015).
            page_fields["unconvertible"] = (int, ...)
        self.page = create_model(
            f"{dim.entity}Page", __base__=MarketPage, **page_fields
        )


MODELS: dict[str, DimensionModels] = {
    d.slug: DimensionModels(d) for d in (COMPANIES, *DIMENSIONS.values())
}


class ProductCategory(BaseModel):
    """One row of `GET /product-categories` (contracts/http-api.md §2)."""

    id: UUID
    name: str


class ProductCategoryPage(BaseModel):
    items: list[ProductCategory]
    next_cursor: str | None


def out(dim: Dimension, row: Any) -> dict[str, Any]:
    """A row as the response body: decimals as fixed-point strings,
    timestamps as ISO-8601 Z, `geom` as `{lat, long}`."""
    keys = [
        *dim.columns,
        *(("lat", "long") if dim.geo else ()),
        *(("base_amount",) if dim.base_view is not None else ()),
    ]
    body: dict[str, Any] = {}
    for key in keys:
        value = row[key]
        if isinstance(value, Decimal):
            value = format(value, "f")
        elif isinstance(value, datetime):
            value = iso_z(value)
        body[key] = value
    assert set(PROVENANCE_READ) <= set(body)
    return body


async def read_body(
    request: Request, model: type[M], *, read_only: frozenset[str] = frozenset()
) -> M:
    """`read_patch`'s contract (spec 001) for a create or an update body, plus
    the two things a market-data body needs that it does not do:

    * `review_state` anywhere in the body is `review_state_not_writable` 422,
      decided before validation and long before SQL (http-api.md);
    * numbers are decoded as `Decimal`, never as a binary float, so an amount
      reaches its precision check exactly as the caller wrote it.
    """
    raw = await _bounded_body(request)
    try:
        data = json.loads(raw, parse_float=Decimal) if raw else None
    except (ValueError, UnicodeDecodeError):
        data = None
    if not isinstance(data, dict):
        raise problem(
            request, "validation_failed", errors=[{"field": "", "code": "invalid_body"}]
        )
    if "review_state" in data:
        raise problem(request, "review_state_not_writable")

    refused = read_only | _SERVER_COLUMNS
    errors: list[dict[str, Any]] = [
        {"field": key, "code": "read_only"} for key in sorted(data) if key in refused
    ]
    candidate = {k: v for k, v in data.items() if k not in refused}
    try:
        parsed = model.model_validate(candidate)
    except ValidationError as exc:
        for err in exc.errors():
            loc = err.get("loc") or ()
            errors.append({"field": str(loc[0]) if loc else "", "code": _code(err)})
        parsed = None
    if errors:
        raise problem(request, "validation_failed", errors=errors)
    assert parsed is not None
    return parsed
