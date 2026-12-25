"""The review repositories (spec 005 T019): one transition writer, one
queue reader, over the request's connection and inside its transaction.

`app.transition_record` is the ONLY writer of `review_state` (FR-002) and
this module adds no second one: the bulk action calls the same function
once per record (research R6). Everything runs on the caller's connection,
so the review entry, the audit entry and the state change commit together
(FR-007) and RLS sees the acting user's claims.

**The error translation lives HERE, at the call site** (spec 005's §9
rule: several conditions share SQLSTATEs, so the mapping is by code plus
call site, never by matching a message):

| SQLSTATE | raised for                      | raised as                     |
|----------|---------------------------------|-------------------------------|
| `P0002`  | no such record                  | `RecordNotFound` (404 + probe)|
| `P0011`  | not in the matrix / not approved anymore | `InvalidTransition` (409) |
| `P0012`  | self-approval                   | `SelfApprovalForbidden` (409) |
| `P0013`  | edit/delete validation          | `ReviewValidationFailed` (422)|
| `42501`  | role refusal                    | propagates (403 via the app)  |

`P0002` is the one that must NOT go through the global SQLSTATE map: that
map answers `invitation_invalid` for it (spec 001 froze it for the
invitation lookup). Raising `RecordNotFound` here keeps the 404 body and
the security-event probe byte-identical to every other not-found the API
serves, which is spec 001's one-refusal-path rule.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import asyncpg

from py_core.repositories.base import Connection, RecordNotFound

__all__ = [
    "InvalidTransition",
    "ReviewRepository",
    "ReviewValidationFailed",
    "SelfApprovalForbidden",
    "translate_review_error",
]


class InvalidTransition(LookupError):
    """The requested move is not in the lifecycle matrix -- including a move
    of a record that stopped being `approved` between the route's read and
    the call (the concurrent-reopen case the contract names)."""


class SelfApprovalForbidden(LookupError):
    """The actor submitted, last-edited or resubmitted the record."""


class ReviewValidationFailed(ValueError):
    """The function refused the request's own shape (P0013): the
    `allow_with_audit` reason, most usually. The route answers
    `validation_failed` naming the field."""


def translate_review_error(
    exc: asyncpg.PostgresError,
    *,
    entity_type: str,
    entity_id: UUID,
    tenant_id: UUID,
    write: bool = True,
) -> Exception:
    """The typed exception an app-level handler should see, or the original.

    `write` marks the probe a missed identifier would record: transitions,
    approved edits and approved deletions are writes.
    """
    code = getattr(exc, "sqlstate", None)
    if code == "P0002":
        # The one refusal path (spec 001 FR-003a): unknown and other-tenant
        # ids answer the same, and the probe is decided after the response.
        return RecordNotFound(entity_type, entity_id, tenant_id, write=write)
    if code == "P0011":
        return InvalidTransition(str(exc))
    if code == "P0012":
        return SelfApprovalForbidden(str(exc))
    if code == "P0013":
        return ReviewValidationFailed(str(exc))
    return exc


class ReviewRepository:
    """The transition writer and the queue reader, for one acting tenant."""

    def __init__(self, conn: Connection, tenant_id: UUID) -> None:
        self.conn = conn
        self.tenant_id = tenant_id

    async def require_visible(self, entity_type: str, entity_id: UUID) -> None:
        """Refuse an id the acting session cannot see, as the one 404.

        The definer function reads the table as its owner, so a
        cross-tenant id would reach its membership check and answer
        `forbidden` (42501) -- distinguishable from the 404 an unknown id
        answers, which the contract forbids ("unknown or other-tenant id,
        byte-identical"). This read, under RLS on the caller's own
        connection, makes both miss the same way spec 004's repositories
        do. `entity_type` is a registry value, never caller text.

        The route calls this for every role EXCEPT the Viewer (see the
        transition route's comment): 0032 narrows a Viewer's base-table
        reads to approved rows, so for them this read conflates "pending"
        with "not yours" -- and the one arm a Viewer holds (resubmitting
        their own correction) lives on pending rows.
        """
        visible = await self.conn.fetchval(
            f"select 1 from public.{entity_type}" " where tenant_id = $1 and id = $2",
            self.tenant_id,
            entity_id,
        )
        if visible is None:
            raise RecordNotFound(entity_type, entity_id, self.tenant_id, write=True)

    async def transition(
        self,
        entity_type: str,
        entity_id: UUID,
        to_state: str,
        reason: str | None = None,
    ) -> UUID:
        """Move one record; returns the new review entry's id.

        The CALLER decides whether `require_visible` runs first (the
        transition route does, except for a Viewer); this method is the
        definer call itself plus the refusal translation. Raises
        whatever `translate_review_error` maps the function's refusal
        to; a role refusal (42501) propagates as raised.
        """
        try:
            return await self.conn.fetchval(
                "select app.transition_record($1, $2, $3::app.review_state, $4)",
                entity_type,
                entity_id,
                to_state,
                reason,
            )
        except asyncpg.PostgresError as exc:
            raise translate_review_error(
                exc,
                entity_type=entity_type,
                entity_id=entity_id,
                tenant_id=self.tenant_id,
            ) from exc

    async def queue(
        self,
        *,
        state: str | None = None,
        entity_type: str | None = None,
        confidence_min: Any = None,
        method: str | None = None,
        after: tuple[Any, UUID] | None = None,
        limit: int,
    ) -> list[Any]:
        """Up to `limit + 1` pending records, oldest first, over
        `v_review_queue` under RLS on this connection.

        Oldest first because a queue is triaged from the front; the
        `(created_at, entity_id)` keyset is the same shape every other list
        uses, so the shared cursor helpers page it without skipping or
        repeating a row.
        """
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be 1..1000")
        # The view still unions the parked `revenue` table (D68, A35). A row
        # nobody can open must not sit in the queue.
        clauses = ["q.tenant_id = $1", "q.entity_type::text <> 'revenue'"]
        args: list[Any] = [self.tenant_id]
        if state is not None:
            args.append(state)
            clauses.append(f"q.state = ${len(args)}::app.review_state")
        if entity_type is not None:
            args.append(entity_type)
            clauses.append(f"q.entity_type = ${len(args)}::app.reviewable_dimension")
        if confidence_min is not None:
            args.append(confidence_min)
            clauses.append(f"q.confidence >= ${len(args)}::numeric")
        if method is not None:
            args.append(method)
            clauses.append(f"q.method = ${len(args)}::text")
        if after is not None:
            created_at, entity_id = after
            args.extend((created_at, entity_id))
            n = len(args)
            clauses.append(f"(q.created_at, q.entity_id) > (${n - 1}, ${n})")
        return await self.conn.fetch(
            "select q.entity_type, q.entity_id, q.state::text as state, q.method,"
            " q.confidence, q.source_locator, q.created_at, q.updated_at,"
            " q.submitted_by, q.submitted_at"
            " from public.v_review_queue q"
            f" where {' and '.join(clauses)}"
            " order by q.created_at, q.entity_id"
            f" limit ${len(args) + 1}",
            *args,
            limit + 1,
        )

    async def bulk_candidates(
        self, entity_type: str, confidence_min: Any, *, limit: int
    ) -> list[Any]:
        """The ids and states a bulk approval may carry to `approved`: AI
        records at or above the floor, in a state the matrix can decide
        from. Read on this connection, under RLS, in the caller's tenant,
        capped at `limit`.

        **The rows are LOCKED (`for update`) from this read until the
        request transaction ends.** The caller transitions each candidate
        afterwards, and Read Committed alone would let another transaction
        lower a candidate's confidence below the floor -- or move its
        state -- between this selection and its transition, so the
        approval would act on a version it never selected. The lock
        closes that window: a concurrent writer of a candidate blocks
        until the bulk request commits.
        """
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be 1..1000")
        return await self.conn.fetch(
            f"""
            select id, review_state::text as state
              from public.{entity_type}
             where tenant_id = $1
               and method = 'ai'
               and confidence >= $2::numeric
               and review_state = any($3::app.review_state[])
             order by created_at, id
             limit $4
               for update
            """,
            self.tenant_id,
            confidence_min,
            ["submitted", "under_review", "resubmitted"],
            limit,
        )
