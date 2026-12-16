"""Request and response models for the review routes (spec 005 T020/T027).

Bodies are read through `api.schemas.patch_body.read_patch`, not declared
as FastAPI parameters, so every refusal is the RFC 9457 `validation_failed`
document with `errors[]` -- the same one-path rule the rest of the API
follows. `dimension` is deliberately a loose string: an unknown dimension
is `not_found` (the route's closed vocabulary is never confirmed by a
422), so the model has nothing to validate it against.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

__all__ = [
    "BulkApproveBody",
    "BulkApproveResult",
    "QueueItem",
    "QueuePage",
    "TransitionBody",
    "TransitionResult",
]

#: `app.review_state`'s values (data-model §3), as the wire accepts them.
ToState = Literal[
    "draft",
    "submitted",
    "under_review",
    "correction_requested",
    "resubmitted",
    "approved",
    "rejected",
]

#: A reason or note, as the transition body carries it. Non-BLANK is a
#: per-transition rule the route enforces (`REASON_REQUIRED`); the length
#: cap is the only unconditional bound.
Reason = Annotated[str | None, StringConstraints(max_length=2000)]

#: A confidence floor: same bounds as the provenance block's `confidence`
#: (numeric(3,2), 0..1) -- the bulk action and the queue filter accept
#: exactly what the columns can hold.
Confidence = Annotated[
    Decimal, Field(ge=0, le=1, decimal_places=2, allow_inf_nan=False)
]


class TransitionBody(BaseModel):
    """`{to_state, reason?}` -- the reason is required for a rejection or a
    correction request, decided by the route (never the database)."""

    model_config = ConfigDict(extra="forbid")

    to_state: ToState
    reason: Reason = Field(default=None)


class BulkApproveBody(BaseModel):
    """`{dimension, confidence_min}`: approve the AI records of one
    dimension at or above the floor."""

    model_config = ConfigDict(extra="forbid")

    dimension: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    confidence_min: Confidence


class TransitionResult(BaseModel):
    """The record's new state (http-api: "Responses: the record's new
    state")."""

    review_state: str


class BulkApproveResult(BaseModel):
    """The count the bulk action approved -- every candidate, or the request
    failed and approved nothing (fail-all, never skip-and-count)."""

    approved: int


class QueueItem(BaseModel):
    """One pending record, normalised: the queue's columns under the API's
    own dimension slugs. No base-table column, no amount, no name."""

    dimension: str
    id: UUID
    state: str
    method: str
    confidence: str | None
    source_locator: str | None
    created_at: str
    updated_at: str
    submitted_by: str | None
    submitted_at: str | None


class QueuePage(BaseModel):
    """The shared list shape (`{items, next_cursor}`, spec 001 http-api §1)."""

    items: list[QueueItem]
    next_cursor: str | None
