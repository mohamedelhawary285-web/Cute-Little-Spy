"""The `PATCH /tenant` request (spec 001 contract §2.3, data-model §4.1;
spec 005 T024 extends it with the auto-approval fields)."""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints

__all__ = ["AUTO_APPROVAL_FIELDS", "TENANT_READ_ONLY", "TENANT_WRITABLE", "TenantPatch"]

#: The columns this route writes -- and, not by coincidence, the columns the
#: `authenticated` role holds UPDATE on.
TENANT_WRITABLE: tuple[str, ...] = (
    "name",
    "country",
    "default_locale",
    "base_currency",
    "timezone",
    "approved_edit_policy",
    "ai_external_allowed",
)

#: Real tenant columns a body may name only to be refused with `read_only`.
#: `status` and `slug` are read-only here by design (FR-050); the rest are
#: maintained by the database. The three auto-approval settings LEFT this set
#: in spec 005 (T024): they are accepted on the body now, and the route
#: writes them only through `app.set_auto_approval` (0051) -- Owner-only and
#: audited as their own action (FR-011).
TENANT_READ_ONLY: frozenset[str] = frozenset(
    {
        "id",
        "status",
        "slug",
        "created_by",
        "created_at",
        "updated_at",
    }
)

#: The auto-approval settings (spec 005 data-model §2): accepted on the
#: PATCH body, written ONLY through `app.set_auto_approval`. The dimension
#: list carries the API's dimension slugs; the route translates them to
#: the entity types the function validates against.
AUTO_APPROVAL_FIELDS: tuple[str, ...] = (
    "auto_approve_enabled",
    "ai_confidence_threshold",
    "auto_approve_dimensions",
)

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
Country = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
Timezone = Annotated[str, StringConstraints(min_length=1, max_length=100)]
#: The AI confidence threshold's own bounds (data-model §2: nullable in the
#: abstract, but the column keeps spec 001's NOT NULL default 0.90 -- a body
#: value, not the absence of one, is what changes it).
Threshold = Annotated[Decimal, Field(ge=0, le=1, decimal_places=2, allow_inf_nan=False)]


class TenantPatch(BaseModel):
    """Every field optional; a field given as `null` is invalid -- every
    column here is `not null`, so null cannot mean "clear it".

    The `= None` defaults are never validated, which is what makes an explicit
    `null` fail the declared (non-optional) type while an absent key is fine.
    `model_fields_set` says which keys the caller actually sent.

    The three auto-approval fields (spec 005 T024) are the exception to the
    route's other rule -- they never reach the ordinary column write below:
    `app.set_auto_approval` is their one write path, and a NULL argument to
    it means "leave unchanged", which is exactly what an absent key here
    becomes.
    """

    model_config = ConfigDict(extra="forbid")

    name: Name = Field(default=None)  # type: ignore[assignment]
    country: Country = Field(default=None)  # type: ignore[assignment]
    default_locale: Literal["en", "ar"] = Field(default=None)  # type: ignore[assignment]
    base_currency: Currency = Field(default=None)  # type: ignore[assignment]
    timezone: Timezone = Field(default=None)  # type: ignore[assignment]
    approved_edit_policy: Literal["reopen_review", "allow_with_audit"] = Field(
        default=None  # type: ignore[assignment]
    )
    ai_external_allowed: StrictBool = Field(default=None)  # type: ignore[assignment]
    auto_approve_enabled: StrictBool = Field(default=None)  # type: ignore[assignment]
    ai_confidence_threshold: Threshold = Field(default=None)  # type: ignore[assignment]
    auto_approve_dimensions: list[Annotated[str, StringConstraints(max_length=64)]] = (
        Field(default=None)  # type: ignore[assignment]
    )
