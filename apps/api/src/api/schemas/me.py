"""The `PATCH /me` request (spec 001 contract §2.3, data-model §4.2)."""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

__all__ = ["PROFILE_READ_ONLY", "ProfilePatch"]

#: Profile columns a body may name only to be refused with `read_only`.
#: `erased_at` is set by `app.erase_person` alone and never cleared.
PROFILE_READ_ONLY: frozenset[str] = frozenset(
    {"user_id", "erased_at", "created_at", "updated_at"}
)

FullName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


class ProfilePatch(BaseModel):
    """`full_name`, `locale` and `theme` are `not null`, so an explicit `null`
    is invalid; `last_tenant_id` is nullable, and `null` clears it."""

    model_config = ConfigDict(extra="forbid")

    full_name: FullName = Field(default=None)  # type: ignore[assignment]
    locale: Literal["en", "ar"] = Field(default=None)  # type: ignore[assignment]
    theme: Literal["dark", "light"] = Field(default=None)  # type: ignore[assignment]
    last_tenant_id: UUID | None = None
