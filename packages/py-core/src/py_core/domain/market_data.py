"""The market-data dimension registry and its value objects (spec 004 T030).

Cites `data-model.md` §2 (the shared provenance + review block), §3 (the
`app.review_state` enum) and §4 (each entity's own fields), and
`contracts/http-api.md` for the URL slugs and the list filters.

**Nothing here is input.** Every table and column name below is a constant the
repository interpolates into SQL, so each one is checked against a strict
identifier pattern when the registry is built -- a typo fails at import, never
at a request.

`review_state` appears only as a READ column. It is withheld from every client
write grant (FR-006), so the write path must never name it: a dimension's
`writable` set is what the service may put in an INSERT or UPDATE, and
`review_state` is in none of them by construction.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Mapping

__all__ = [
    "COMPANIES",
    "DEFAULT_METHOD",
    "DIMENSIONS",
    "PROVENANCE_READ",
    "PROVENANCE_WRITABLE",
    "REVIEW_STATES",
    "Dimension",
    "Method",
    "ReviewState",
    "amount_fits",
    "by_slug",
]

_IDENT = re.compile(r"^[a-z_][a-z0-9_]*$")


class ReviewState(StrEnum):
    """`app.review_state`, in declaration order (data-model §3). Type only:
    no transition lives in spec 004; a client never writes it."""

    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    CORRECTION_REQUESTED = "correction_requested"
    RESUBMITTED = "resubmitted"
    APPROVED = "approved"
    REJECTED = "rejected"


REVIEW_STATES: tuple[str, ...] = tuple(s.value for s in ReviewState)


class Method(StrEnum):
    """The `method` CHECK set (data-model §2). Only `manual` is writable until
    spec 006 drops `app.tg_method_manual_only()` (P0010); the other two are
    still valid VALUES, so they reach the database and are refused there as
    `provenance_method_not_yet_supported`, not as a shape error."""

    MANUAL = "manual"
    MAPPED = "mapped"
    AI = "ai"


#: What a create that names no `method` records: spec 004's only write path is
#: manual entry.
DEFAULT_METHOD = Method.MANUAL

#: The provenance columns a client may write (data-model §2, the column grants).
PROVENANCE_WRITABLE: tuple[str, ...] = (
    "method",
    "confidence",
    "source_upload_id",
    "source_locator",
)

#: The provenance + review block every response carries.
PROVENANCE_READ: tuple[str, ...] = (
    "review_state",
    *PROVENANCE_WRITABLE,
    "created_at",
    "updated_at",
)


@dataclass(frozen=True)
class Dimension:
    """One market-data table as the API sees it.

    `fields` are the table's own data columns, in response order. `create_only`
    are columns a create sets but no update may change -- the parent ids the
    `authenticated` UPDATE grant omits. `read_only` are returned but never
    written by a client. `filters` are the list parameters http-api.md's
    T042 table names for this dimension, and nothing else.

    Two R2 additions, both about the *client body* rather than the table:

    `request_only` are body keys that are never columns: they are accepted,
    handed to a service rule, and dropped before any SQL (`category` on a
    market share is resolved to `category_id` by `app.resolve_product_category`).

    `server_managed` are columns that exist in the table and the response but
    that no client body may name: the database trigger or the service is their
    only writer (`products.category_id`, `market_share.category_id`).

    `analysis_only` marks what a Field Supervisor may not read (D66, D78):
    campaigns and company-wide figures, which belong to no region. Row-level
    security agrees.

    `has_place` marks what a Field Supervisor may send in for a region assigned
    to them (D79, ADR 0020). The database decides which region that is.
    """

    slug: str
    table: str
    entity: str
    fields: tuple[str, ...]
    create_only: tuple[str, ...] = ()
    read_only: tuple[str, ...] = ()
    filters: tuple[str, ...] = ()
    decimals: tuple[str, ...] = ()
    geo: bool = False
    fx: bool = False
    request_only: tuple[str, ...] = ()
    server_managed: tuple[str, ...] = ()
    analysis_only: bool = False
    has_place: bool = False

    def __post_init__(self) -> None:
        for name in (
            self.table,
            *self.fields,
            *self.read_only,
            *self.filters,
            *self.request_only,
            *self.server_managed,
        ):
            if not _IDENT.fullmatch(name):
                raise ValueError(f"{self.slug}: {name!r} is not a plain identifier")
        if "review_state" in self.fields or "review_state" in self.create_only:
            raise ValueError(f"{self.slug}: review_state is never client-writable")
        if not set(self.create_only) <= set(self.fields):
            raise ValueError(f"{self.slug}: create_only must be a subset of fields")
        if not set(self.server_managed) <= set(self.fields):
            raise ValueError(f"{self.slug}: server_managed must be a subset of fields")
        if set(self.request_only) & set(self.fields):
            raise ValueError(
                f"{self.slug}: {sorted(set(self.request_only) & set(self.fields))} "
                "cannot be both request-only and a column"
            )

    @property
    def writable(self) -> tuple[str, ...]:
        """Every column a create may name (the INSERT grant, minus tenant_id)."""
        return (*self.fields, *PROVENANCE_WRITABLE)

    @property
    def updatable(self) -> tuple[str, ...]:
        """Every column an update may name (the UPDATE grant)."""
        return tuple(c for c in self.writable if c not in self.create_only)

    @property
    def columns(self) -> tuple[str, ...]:
        """Plain columns a read returns (`geom` is returned as lat/long)."""
        own = tuple(c for c in self.fields if c != "geom")
        return ("id", *own, *self.read_only, *PROVENANCE_READ)


_PRODUCT_CHILD_FILTERS = ("product_id", "company_id")
#: One period, given as two parameters; the route turns them into the dates the
#: repository's `period` filter takes.
_PERIOD = ("granularity", "period_start")

COMPANIES = Dimension(
    slug="companies",
    table="companies",
    entity="Company",
    fields=("kind", "name", "country", "website", "notes"),
    read_only=("archived_at",),
)

DIMENSIONS: Mapping[str, Dimension] = MappingProxyType(
    {
        d.slug: d
        for d in (
            Dimension(
                slug="products",
                table="products",
                entity="Product",
                fields=("company_id", "sku", "name", "category", "category_id"),
                create_only=("company_id",),
                # Set by app.tg_product_category_sync from the category text;
                # never named by a client body (data-model §4).
                server_managed=("category_id",),
                filters=("company_id", "category_id"),
            ),
            Dimension(
                slug="features",
                table="features",
                entity="Feature",
                fields=("product_id", "name", "description", "holds"),
                create_only=("product_id",),
                filters=(*_PRODUCT_CHILD_FILTERS, "category_id", "name"),
            ),
            Dimension(
                slug="prices",
                table="prices",
                entity="Price",
                fields=(
                    "product_id",
                    "amount",
                    "currency",
                    "effective_from",
                    # Where it was seen (0063); the note is `source_locator`.
                    "source_kind",
                ),
                create_only=("product_id",),
                decimals=("amount",),
            ),
            Dimension(
                slug="market-share",
                table="market_share",
                entity="MarketShare",
                fields=(
                    "value",
                    "period",
                    "subject_company_id",
                    "subject_product_id",
                    "subject_region_id",
                    "category_id",
                ),
                # `category` is a request key only: the service resolves it to
                # category_id, and the response reads the name back through a
                # scalar subquery (data-model §4).
                request_only=("category",),
                read_only=("category",),
                server_managed=("category_id",),
                filters=(
                    "company_id",
                    "product_id",
                    "region_id",
                    "category_id",
                    "overall",
                ),
                decimals=("value",),
                has_place=True,
            ),
            # `public.revenue` exists but is parked (D68, A35): deliberately not
            # registered here, so no route, model or review action reaches it.
            Dimension(
                slug="reviews",
                table="reviews",
                entity="Review",
                fields=("product_id", "rating", "title", "body"),
                create_only=("product_id",),
                filters=(*_PRODUCT_CHILD_FILTERS, "category_id"),
                analysis_only=True,
            ),
            Dimension(
                slug="messaging",
                table="messaging",
                entity="Messaging",
                fields=("product_id", "channel", "content", "published_at"),
                create_only=("product_id",),
                filters=_PRODUCT_CHILD_FILTERS,
                analysis_only=True,
            ),
            Dimension(
                slug="headcount",
                table="headcount",
                entity="Headcount",
                fields=("company_id", "count", "as_of"),
                create_only=("company_id",),
                filters=("company_id", "latest"),
                analysis_only=True,
            ),
            Dimension(
                slug="locations",
                table="locations",
                entity="Location",
                fields=(
                    "region_id",
                    "company_id",
                    "name",
                    "address",
                    "country",
                    "geom",
                ),
                geo=True,
                has_place=True,
            ),
            Dimension(
                slug="store-images",
                table="store_images",
                entity="StoreImage",
                # The subject of a picture is a product or a branch, never both.
                fields=("product_id", "location_id", "url", "alt_text", "taken_on"),
                create_only=("product_id", "location_id"),
                # The stored file: its path here, a signed address once the API
                # has replaced it. No client body names it.
                read_only=("src",),
                filters=(*_PRODUCT_CHILD_FILTERS, "location_id"),
                has_place=True,
            ),
            Dimension(
                slug="fx-rates",
                table="fx_rates",
                entity="FxRate",
                fields=("currency", "rate_to_base", "valid_from"),
                filters=("currency",),
                decimals=("rate_to_base",),
                fx=True,
            ),
            Dimension(
                slug="campaigns",
                table="campaigns",
                entity="Campaign",
                fields=(
                    "company_id",
                    "name",
                    "channel",
                    "objective",
                    "starts_on",
                    "ends_on",
                    "spend_estimate",
                    "currency",
                    "description",
                ),
                create_only=("company_id",),
                filters=("company_id", "channel", "status", *_PERIOD),
                decimals=("spend_estimate",),
                analysis_only=True,
            ),
            Dimension(
                slug="promotions",
                table="promotions",
                entity="Promotion",
                fields=(
                    "company_id",
                    "campaign_id",
                    "product_id",
                    "region_id",
                    "location_id",
                    "title",
                    "mechanic",
                    "value",
                    "value_kind",
                    "currency",
                    "starts_on",
                    "ends_on",
                ),
                create_only=("company_id",),
                filters=("company_id", "campaign_id", "product_id", *_PERIOD),
                decimals=("value",),
                has_place=True,
            ),
        )
    }
)


def by_slug(slug: str) -> Dimension:
    """The dimension for a URL slug, or `KeyError` (a programming error)."""
    if slug == COMPANIES.slug:
        return COMPANIES
    return DIMENSIONS[slug]


#: data-model §4.4/§4.6: at most four decimal places, at most eighteen digits.
MAX_SCALE = 4
MAX_DIGITS = 18


def amount_fits(value: Decimal) -> bool:
    """True when `value` is stored as given by `prices`/`revenue.amount`.

    Mirrors `prices_amount_bounds_chk` exactly, so a refusal happens HERE --
    before storage, never by rounding: finite, `scale <= 4`, and at most 18
    digits in the fixed-point text Postgres prints for it (sign and point
    removed). The scale is the value's own, trailing zeros included, as
    Postgres keeps it: `1.00000` has scale 5 and is refused, like the CHECK.
    """
    exponent = value.as_tuple().exponent
    # A NaN or an infinity has a letter here, not a number.
    if not isinstance(exponent, int) or -exponent > MAX_SCALE:
        return False
    return fixed_width(value) <= MAX_DIGITS


#: The widest `rate_to_base` or market-share `value` accepted, in fixed-point
#: digits (the common DECIMAL(38) ceiling). Neither column is bounded by the
#: contract, but an unbounded one lets `1E+999999999` through validation, and
#: the driver would then expand it digit by digit to encode it.
MAX_NUMERIC_WIDTH = 38


def fixed_width(value: Decimal) -> int:
    """Digits in the fixed-point text Postgres prints for a finite `value`
    (sign and point removed), computed from (coefficient, exponent) WITHOUT
    expanding it: `format(Decimal("1E+999999999"), "f")` would build a
    billion-character string from a twelve-byte body before any length check
    ran. The integer part is at least "0"; then exactly `scale` digits."""
    sign_digits_exponent = value.as_tuple()
    exponent = sign_digits_exponent.exponent
    if not isinstance(exponent, int):
        raise ValueError("finite values only")
    coefficient = len(sign_digits_exponent.digits)
    if exponent >= 0:
        return coefficient + exponent if value else 1
    scale = -exponent
    return max(coefficient - scale, 1) + scale
