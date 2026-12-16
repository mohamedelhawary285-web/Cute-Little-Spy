"""The review lifecycle as value objects (spec 005 T018; data-model §7).

**The database is the enforcer.** `app.transition_record` (0030/0047) holds
the matrix, the role gates and the no-self-approval ban, and the pgTAP sweep
(`420_transition_matrix.sql`) proves them. Nothing here is a second source
of truth: the matrix is transcribed for the two jobs the HTTP layer
genuinely needs it for -- refusing a malformed request BEFORE any SQL runs
(FR-003's reasons: a rejection without a reason is the caller's error, not
the database's), and publishing what the surface does in one readable
place that the tests hold to the pgTAP reference.

The submitter / last-editor derivation (research R1) is likewise NOT
re-implemented here: it lives in the transition function, which reads the
`record_reviews` trail for the submitter and `record_history` for the
editor (0047 made the editor side live). Python re-deriving either would
be exactly the second source of truth the contract forbids; what ships
here is the VOCABULARY of that derivation, for docs and for the tests that
assert the API agrees with the database.
"""

from __future__ import annotations

from enum import StrEnum
from types import MappingProxyType
from typing import Mapping

from py_core.domain.market_data import COMPANIES, DIMENSIONS, Method, ReviewState

__all__ = [
    "ApprovedEditPolicy",
    "LEGAL_TRANSITIONS",
    "REASON_REQUIRED",
    "REVIEWABLE_DIMENSIONS",
    "REVIEWERS",
    "TRANSITION_ROLES",
    "reviewable_table",
    "slug_of",
]


class ApprovedEditPolicy(StrEnum):
    """`tenants.approved_edit_policy` (spec 001's enum, semantics per spec 005
    `data-model.md` §6): what an edit of an approved record does."""

    REOPEN_REVIEW = "reopen_review"
    ALLOW_WITH_AUDIT = "allow_with_audit"


#: The reviewable dimensions as the HTTP surface speaks them: the API slug
#: of every dimension EXCEPT `fx-rates` (review-exempt, spec 004 §4.12 --
#: it has no review_state column at all), plus `companies`, which is a
#: reviewable dimension of its own (0033 queues it). The value is the
#: entity_type each carries in `app.reviewable_dimension` and
#: `v_review_queue` -- a table name, which is what the SQL functions take.
REVIEWABLE_DIMENSIONS: Mapping[str, str] = MappingProxyType(
    {
        COMPANIES.slug: COMPANIES.table,
        **{d.slug: d.table for d in DIMENSIONS.values() if not d.fx},
    }
)


def reviewable_table(slug: str) -> str | None:
    """The entity_type of a reviewable dimension slug, or None.

    None -- not an exception -- so a route can answer an unknown dimension
    with the same `not_found` it answers an unknown id with: a vocabulary
    the caller cannot reach is never confirmed as a closed set by a 422.
    """
    return REVIEWABLE_DIMENSIONS.get(slug)


def slug_of(entity_type: str) -> str | None:
    """The API slug of an entity_type (the reverse map, for the queue)."""
    for slug, table in REVIEWABLE_DIMENSIONS.items():
        if table == entity_type:
            return slug
    return None


#: The lifecycle matrix (data-model §7): from -> the targets it lists.
#: `approved` moves only through `app.edit_approved_record` (the version
#: write is part of the move), so its set here is empty -- a transition
#: route asked to move an approved record answers `invalid_transition`,
#: which is the matrix's own voice (0047 raises it in place).
LEGAL_TRANSITIONS: Mapping[str, frozenset[str]] = MappingProxyType(
    {
        ReviewState.DRAFT.value: frozenset({ReviewState.SUBMITTED.value}),
        ReviewState.SUBMITTED.value: frozenset({ReviewState.UNDER_REVIEW.value}),
        ReviewState.UNDER_REVIEW.value: frozenset(
            {
                ReviewState.CORRECTION_REQUESTED.value,
                ReviewState.APPROVED.value,
                ReviewState.REJECTED.value,
            }
        ),
        ReviewState.CORRECTION_REQUESTED.value: frozenset(
            {ReviewState.RESUBMITTED.value}
        ),
        ReviewState.RESUBMITTED.value: frozenset(
            {ReviewState.APPROVED.value, ReviewState.REJECTED.value}
        ),
        ReviewState.APPROVED.value: frozenset(),
        ReviewState.REJECTED.value: frozenset(),
    }
)

#: The targets whose request MUST carry a non-blank reason (data-model §7's
#: note line: a rejection requires a reason, a correction request a note).
#: The route refuses these itself, as `validation_failed` 422, so the
#: SQLSTATE the functions raise for them (P0011) stays what its contract
#: says it means to the API: an invalid transition.
REASON_REQUIRED: frozenset[str] = frozenset(
    {ReviewState.REJECTED.value, ReviewState.CORRECTION_REQUESTED.value}
)

#: Who may ask for each transition (data-model §7's cells; FR-004). The
#: route admits the UNION (below) and the database decides per pair; this
#: table documents the per-pair answer the tests assert, and names the one
#: gate that is not a simple role list: resubmission belongs to the record's
#: original submitter (any role -- derived, never a column) or a reviewer.
REVIEWERS: tuple[str, ...] = ("owner", "admin", "analyst")

TRANSITION_ROLES: Mapping[tuple[str, str], tuple[str, ...]] = MappingProxyType(
    {
        ("draft", "submitted"): ("owner", "admin", "analyst", "field_supervisor"),
        ("submitted", "under_review"): REVIEWERS,
        ("under_review", "correction_requested"): REVIEWERS,
        ("under_review", "approved"): REVIEWERS,
        ("under_review", "rejected"): REVIEWERS,
        ("correction_requested", "resubmitted"): REVIEWERS,
        ("resubmitted", "approved"): REVIEWERS,
        ("resubmitted", "rejected"): REVIEWERS,
    }
)

#: The bulk-approve candidate states: pending, and a decision reachable
#: through the matrix. A `submitted` candidate is CLAIMED first (the full
#: lifecycle, FR-015 / research R6 -- the bulk action reuses the
#: single-record writer, never a second one); `correction_requested` is
#: not a candidate -- the matrix sends it back through resubmission, never
#: straight to a decision.
BULKABLE_STATES: tuple[str, ...] = (
    ReviewState.SUBMITTED.value,
    ReviewState.UNDER_REVIEW.value,
    ReviewState.RESUBMITTED.value,
)

#: The methods a queue filter accepts (the provenance block's closed set).
QUEUE_METHODS: tuple[str, ...] = tuple(m.value for m in Method)
