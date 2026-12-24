"""Branches with their distance to ours, and the fields of a picture upload
(spec 015 T111, contracts/http-api.md §3)."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, StringConstraints

__all__ = ["BranchList", "PictureFields"]


class NearestBranch(BaseModel):
    branch_id: UUID
    name: str
    metres: float


class Branch(BaseModel):
    id: UUID
    name: str
    address: str | None
    #: Null together, for a branch that is not on the map.
    lat: float | None
    lng: float | None
    review_state: str
    #: Null without a location, before approval, for our own company, and when
    #: we have no approved branch on the map.
    nearest: NearestBranch | None
    pictures: int
    latest_picture_on: date | None


class OwnBranch(BaseModel):
    id: UUID
    name: str
    lat: float
    lng: float


class BranchList(BaseModel):
    items: list[Branch]
    own: list[OwnBranch]
    unplaced: int


def _blank_is_absent(value: Any) -> Any:
    """A form sends an empty field as an empty string."""
    return None if value == "" else value


class PictureFields(BaseModel):
    """The text fields beside the file."""

    model_config = ConfigDict(extra="forbid")

    alt_text: Annotated[
        str,
        # A NUL cannot be stored in a Postgres text.
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=300, pattern=r"^[^\x00]*$"
        ),
    ]
    taken_on: Annotated[date | None, BeforeValidator(_blank_is_absent)] = None
    location_id: Annotated[UUID | None, BeforeValidator(_blank_is_absent)] = None
    product_id: Annotated[UUID | None, BeforeValidator(_blank_is_absent)] = None
