"""The `compute_analysis` consumer (spec 010 T022, T067).

Reads `q_analysis`, calls `app.analysis_compute` and nothing else — one
implementation, two callers (`research.md` R5). The API computes inline on a
cold miss and this consumes the queue; neither re-implements an aggregate, so a
KPI and the comparison figure behind it cannot disagree (FR-017).

THE RETRY CONTRACT, which is the part that must not go wrong
------------------------------------------------------------
pgmq gives each message a visibility timeout and a `read_ct`. A message read
but not deleted becomes visible again when its timeout expires, so a crash is
*already* a retry — the danger is not losing work, it is spinning forever on a
message that can never succeed, and taking the worker down with it.

So every outcome is terminal for the message:

* success          -> `pgmq.delete`, the message is gone.
* failure, attempts remain -> left alone. Its visibility timeout expires and
  pgmq redelivers it. Nothing is written, nothing is logged as fatal.
* failure, attempts exhausted -> `pgmq.archive` (dead-letter) **and**
  `compute_failed_at` / `compute_error` on the snapshot, so FR-028's reader
  sees the error on the figure itself. The figure keeps answering with its old
  values; it is never blanked.
* a message that cannot even be parsed -> archived immediately. Retrying a
  malformed payload three times would just defer the same outcome.

`handle_once` never raises. A consumer loop that dies on a bad message stops
processing every *other* tenant's work too, which turns one unlucky filter set
into an outage. Failures are returned as an outcome, not thrown.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol
from uuid import UUID

__all__ = [
    "MAX_ATTEMPTS",
    "QUEUE_NAME",
    "VISIBILITY_TIMEOUT",
    "Outcome",
    "Result",
    "handle_once",
]

log = logging.getLogger(__name__)

QUEUE_NAME = "analysis"

#: Three attempts, then dead-letter (T022).
MAX_ATTEMPTS = 3

#: Seconds a message stays invisible after a read. It must comfortably exceed
#: the inline bound of 5s plus the aggregate's own time, or a slow compute would
#: be redelivered to a second worker while the first is still running it — two
#: workers computing one snapshot, and the loser's write losing the stale_gen
#: test and re-enqueueing. 120s leaves room without stalling a genuine crash
#: for long.
VISIBILITY_TIMEOUT = 120

#: The labels of `app.analysis_view_kind` (migration 0027). The message
#: carries the view kind as a STRING, so nothing stops a malformed payload
#: from naming a label the enum does not have -- and the enum cast then
#: rejects it, in the compute call AND in the failure annotation, which is
#: the one place the exception must not escape.
#:
#: Validating the label HERE turns that into an ordinary malformed message:
#: archived, reported as MALFORMED, and never reaching the compute at all.
#: The set is duplicated from the database on purpose -- a worker must not
#: query the database to decide whether a message is well-formed, since a
#: message is parsed precisely when the database is least available.
VIEW_KINDS = frozenset({"comparison", "executive_dashboard"})


class Outcome(StrEnum):
    COMPUTED = "computed"
    RETRY = "retry"
    DEAD_LETTERED = "dead_lettered"
    MALFORMED = "malformed"
    IDLE = "idle"


@dataclass(frozen=True, slots=True)
class Result:
    outcome: Outcome
    msg_id: int | None = None
    detail: str | None = None


class _Conn(Protocol):
    async def fetchrow(self, query: str, *args: Any) -> Any: ...
    async def execute(self, query: str, *args: Any) -> Any: ...
    #: asyncpg's `transaction()` nests: inside an open transaction it issues a
    #: SAVEPOINT, outside one it begins a real transaction. Both are what the
    #: compute call below needs.
    def transaction(self) -> Any: ...


def _as_obj(value: Any) -> dict[str, Any]:
    if isinstance(value, (str, bytes)):
        return json.loads(value)
    return dict(value)


async def handle_once(conn: _Conn) -> Result:
    """Read at most one message and bring it to a terminal state.

    Returns rather than raises, always — see the module docstring.
    """
    row = await conn.fetchrow(
        "select msg_id, read_ct, message from pgmq.read($1, $2, 1)",
        QUEUE_NAME,
        VISIBILITY_TIMEOUT,
    )
    if row is None:
        return Result(Outcome.IDLE)

    msg_id = row["msg_id"]
    read_ct = row["read_ct"]

    # Parse first. The payload carries the canonical FILTER SET, not only its
    # hash: filter_hash is a one-way digest, so a worker holding the hash alone
    # could not reconstruct the period, the competitors or the granularity on a
    # cold hand-off (`plan.md` §2).
    try:
        message = _as_obj(row["message"])
        tenant_id = UUID(str(message["tenant_id"]))
        view_kind = str(message["view_kind"])
        if view_kind not in VIEW_KINDS:
            # The enum would reject this label -- and reject it again in the
            # failure annotation, where the exception would escape
            # `handle_once` and take the consumer loop down. Archiving it as
            # malformed is the outcome the contract already names.
            raise ValueError(
                f"view_kind must be one of {sorted(VIEW_KINDS)}, got {view_kind!r}"
            )
        filters = message["filters"]
        if not isinstance(filters, dict):
            raise TypeError(f"filters must be an object, got {type(filters).__name__}")
    except Exception as exc:  # noqa: BLE001 — a bad message must not take the loop down
        # No savepoint needed here: the failure is a Python parse error, not a
        # SQL one, so the transaction is still clean and the archive will run.
        await conn.execute("select pgmq.archive($1, $2::bigint)", QUEUE_NAME, msg_id)
        log.error(
            "compute_analysis: archived malformed message %s: %s", msg_id, exc
        )
        return Result(Outcome.MALFORMED, msg_id, str(exc))

    # THE COMPUTE RUNS INSIDE A SAVEPOINT, and that is not a refinement.
    #
    # Catching the Python exception does NOT recover the database transaction:
    # in Postgres a failed statement aborts the whole transaction, and every
    # statement after it raises InFailedSQLTransactionError until a rollback.
    # Without this savepoint the handler caught the compute failure and then
    # could not archive the message, could not record the error on the snapshot
    # and could not delete anything -- so the message stayed visible and the
    # worker span on it forever against a poisoned connection, which is worse
    # than the crash the retry contract exists to avoid. Measured: the first
    # version failed exactly that way in
    # test_attempts_remaining_leaves_the_message_for_redelivery.
    #
    # `conn.transaction()` nests, so this is a SAVEPOINT when the caller holds
    # an outer transaction -- which is how a message should be handled, so that
    # the compute and the delete commit together -- and a real transaction when
    # it does not.
    try:
        async with conn.transaction():
            await conn.execute(
                "select app.analysis_compute($1, $2::app.analysis_view_kind, $3::jsonb)",
                tenant_id,
                view_kind,
                json.dumps(filters),
            )
    except Exception as exc:  # noqa: BLE001 — see the retry contract
        detail = f"{type(exc).__name__}: {exc}"
        if read_ct >= MAX_ATTEMPTS:
            await conn.execute(
                "select pgmq.archive($1, $2::bigint)", QUEUE_NAME, msg_id
            )
            # FR-028: the failure belongs on the figure, where a reader will see
            # it. Written with compute_failed_at, and deliberately NOT touching
            # stale_at — the snapshot stays stale and keeps serving its old
            # values with the error beside them, rather than being blanked.
            await conn.execute(
                """
                update public.analysis_snapshots
                   set compute_failed_at = now(),
                       compute_error     = $4
                 where tenant_id = $1
                   and view_kind = $2::app.analysis_view_kind
                   and filter_hash = app.analysis_filter_hash($3::jsonb)
                   -- Only a snapshot that is still STALE may be stamped.
                   -- Two live messages for one payload is deliberate: an
                   -- enqueue while another is running sends a second one,
                   -- which is what lets a compute re-enqueue itself when
                   -- stale_gen moved under it (205_analysis_queue.sql). So
                   -- this annotation can arrive AFTER a sibling message
                   -- already published the figure. A published row has
                   -- stale_at null, and without this clause the late
                   -- failure stamped it anyway -- the reader then saw
                   -- `state: fresh` carrying compute_error, an error
                   -- reported against a figure that is current. Served by
                   -- the same unique index, so it costs nothing.
                   and stale_at is not null
                """,
                tenant_id,
                view_kind,
                json.dumps(filters),
                detail[:1000],
            )
            log.error(
                "compute_analysis: dead-lettered %s after %d attempts: %s",
                msg_id,
                read_ct,
                detail,
            )
            return Result(Outcome.DEAD_LETTERED, msg_id, detail)

        # Attempts remain. The message is left in place: its visibility timeout
        # expires and pgmq redelivers it. Nothing is written to the snapshot,
        # because a transient failure is not something a reader needs to see.
        log.warning(
            "compute_analysis: attempt %d/%d failed for %s, will retry: %s",
            read_ct,
            MAX_ATTEMPTS,
            msg_id,
            detail,
        )
        return Result(Outcome.RETRY, msg_id, detail)

    await conn.execute("select pgmq.delete($1, $2::bigint)", QUEUE_NAME, msg_id)
    return Result(Outcome.COMPUTED, msg_id)
