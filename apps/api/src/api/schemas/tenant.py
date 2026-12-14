"""The `PATCH /tenant` request (spec 001 contract §2.3, data-model §4.1)."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints

__all__ = ["TENANT_READ_ONLY", "TENANT_WRITABLE", "TenantPatch"]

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
#: `status` and `slug` are read-only here by design (FR-050); the auto-approval
#: settings move only through spec 005's own path (`app.set_auto_approval`),
#: whose client grants are revoked; the rest are maintained by the database.
TENANT_READ_ONLY: frozenset[str] = frozenset(
    {
        "id",
        "status",
        "slug",
        "created_by",
        "created_at",
        "updated_at",
        "auto_approve_enabled",
        "ai_confidence_threshold",
        "auto_approve_dimensions",
    }
)

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
Country = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
Timezone = Annotated[str, StringConstraints(min_length=1, max_length=100)]


class TenantPatch(BaseModel):
    """Every field optional; a field given as `null` is invalid -- every
    column here is `not null`, so null cannot mean "clear it".

    The `= None` defaults are never validated, which is what makes an explicit
    `null` fail the declared (non-optional) type while an absent key is fine.
    `model_fields_set` says which keys the caller actually sent.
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
