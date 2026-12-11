"""Snapshot reads, the inline-compute call, and the read stamp (spec 010 T020).

Contracts: `research.md` R6 (the 5-second bound), `contracts/sql-interface.md` §9
(the SQLSTATE map) and §5 rule 7 (`last_read_at`), `data-model.md` §4.1 and §10
(the three observable states).

Nothing here constructs SQL from caller input. Every call is a parameterised
statement against a named `app.*` function, which is what keeps the filter set
— attacker-controlled JSON in the general case — out of the query text.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol
from uuid import UUID

__all__ = [
    "INLINE_COMPUTE_TIMEOUT",
    "AnalysisRepository",
    "SnapshotState",
    "SnapshotView",
    "ViewKind",
]

#: FR-030 / SC-013. Enforced with `set local statement_timeout`, server-side.
#:
#: A Python-side timeout (`asyncio.wait_for`) would abandon the request while
#: leaving the query running in Postgres, consuming exactly the resources the
#: bound exists to cap. `set local` also dies with the transaction, which
#: matters behind Supavisor in transaction mode: a session-level `set` would
#: leak to the next borrower of the connection.
INLINE_COMPUTE_TIMEOUT = "5s"

#: Postgres raises this when `statement_timeout` fires. It is NOT an error on
#: the inline path — it means the 5-second bound did its job (contract §9), and
#: the API converts it into the `computing` state.
SQLSTATE_QUERY_CANCELED = "57014"

#: Two users asking the same new question at once. Also not an error: the loser
#: adopts the winner's snapshot (contract §9).
SQLSTATE_UNIQUE_VIOLATION = "23505"


class ViewKind(StrEnum):
    COMPARISON = "comparison"
    EXECUTIVE_DASHBOARD = "executive_dashboard"


class SnapshotState(StrEnum):
    """The three observable states of `data-model.md` §10, and no others.

    `COMPUTING` and `STALE` are told apart by whether a payload was ever
    computed, not by `stale_at` alone: `app.analysis_compute` registers a
    snapshot **born stale** with an empty payload before it reads anything, so a
    row can be stale and have no figures yet. `computed_at` cannot be the
    marker — the column is NOT NULL default now(), so it is set at
    registration too; the empty payload is what marks never-computed. Serving
    that as `STALE` would promise the reader values it does not have.
    """

    FRESH = "fresh"
    STALE = "stale"
    COMPUTING = "computing"


@dataclass(frozen=True, slots=True)
class SnapshotView:
    """One snapshot as the API serves it."""

    snapshot_id: UUID
    state: SnapshotState
    filters: dict[str, Any]
    figures: dict[str, Any]
    record_counts: dict[str, Any]
    computed_at: Any | None
    stale_since: Any | None
    computed_ms: int | None
    compute_error: str | None


class _Conn(Protocol):
    """The slice of asyncpg's connection this module uses.

    A Protocol rather than an import so py-core does not depend on asyncpg: the
    worker and the API both supply a connection, and the tests can supply a
    recorder.
    """

    async def fetchrow(self, query: str, *args: Any) -> Any: ...
    async def execute(self, query: str, *args: Any) -> Any: ...


def _state_of(row: Any) -> SnapshotState:
    if row["stale_at"] is None:
        return SnapshotState.FRESH
    # Stale AND never computed is the computing state — the born-stale row
    # app.analysis_compute writes before it reads (data-model §7). The
    # discriminator is the empty payload, read through `_as_dict`: asyncpg
    # hands jsonb back as text unless a codec is registered, and `'{}'` as
    # text is truthy, so testing the raw column classified every born-stale
    # row as STALE — found by forcing the 5-second bound and repeating the
    # request: it answered stale while carrying no figures at all.
    if row["computed_at"] is None or not _as_dict(row["payload"]):
        return SnapshotState.COMPUTING
    return SnapshotState.STALE


def _as_dict(value: Any) -> dict[str, Any]:
    """asyncpg hands back jsonb as `str` unless a codec is registered."""
    if value is None:
        return {}
    if isinstance(value, (str, bytes)):
        return json.loads(value)
    return dict(value)


class AnalysisRepository:
    """Tenant-scoped snapshot access.

    `tenant_id` is passed to every call explicitly and never inferred from the
    connection. On the request path RLS is the backstop; on the worker path it
    does not filter at all, because the service role is not subject to it — so
    the argument is the isolation there (`research.md` R3).
    """

    def __init__(self, conn: _Conn, tenant_id: UUID) -> None:
        self._conn = conn
        self._tenant_id = tenant_id

    async def get(self, view_kind: ViewKind, filter_hash: str) -> SnapshotView | None:
        row = await self._conn.fetchrow(
            """
            select id, filters, payload, record_counts, computed_at,
                   stale_at, computed_ms, compute_error
              from public.analysis_snapshots
             where tenant_id = $1 and view_kind = $2::app.analysis_view_kind
               and filter_hash = $3
            """,
            self._tenant_id,
            str(view_kind),
            filter_hash,
        )
        if row is None:
            return None
        return SnapshotView(
            snapshot_id=row["id"],
            state=_state_of(row),
            filters=_as_dict(row["filters"]),
            figures=_as_dict(row["payload"]),
            record_counts=_as_dict(row["record_counts"]),
            computed_at=row["computed_at"],
            stale_since=row["stale_at"],
            computed_ms=row["computed_ms"],
            compute_error=row["compute_error"],
        )

    async def touch_read(self, snapshot_id: UUID) -> None:
        """Stamp `last_read_at` through the one authorized write path.

        FR-029's retention needs the timestamp on every served read, **including
        a 304**. It must go through `app.analysis_touch_read`: the table grants
        `authenticated` SELECT only and backs it with an `update using (false)`
        deny policy, so a direct update from the request connection raises
        42501 and would fail the read itself (contract §5 rule 7).

        Deliberately not awaited-and-checked for a row count. A stamp that
        matches nothing means the snapshot was deleted between the read and the
        stamp — a retention sweep landing mid-request — and failing the request
        the reader already has an answer for would be worse than losing one
        timestamp.
        """
        await self._conn.execute(
            "select app.analysis_touch_read($1, $2)", self._tenant_id, snapshot_id
        )

    async def compute_inline(
        self, view_kind: ViewKind, filters: dict[str, Any]
    ) -> SnapshotView | None:
        """Compute one snapshot under the 5-second bound (FR-030).

        Returns the snapshot on success, or `None` when the bound fired — the
        caller then enqueues and answers `computing`. The distinction is the
        whole point: `None` is not a failure, it is the bound working.

        The timeout is `set local`, so it applies to this transaction only and
        is discarded with it; the caller must therefore run this inside a
        transaction. Outside one, asyncpg autocommits each statement and the
        `set local` would be gone before the compute began — the bound would
        silently not apply, which is the failure mode R6 names.

        The compute runs inside a SAVEPOINT, and the savepoint is rolled back
        on failure. Postgres aborts the whole transaction when a statement
        fails, and the abort survives a savepoint RELEASE — so without this
        the two expected failures would leave the transaction unusable: the
        caller's `set local statement_timeout = 0` would fail with
        InFailedSQLTransactionError (25P02) and the request would 500
        instead of answering `computing`. Rolling back TO the savepoint
        undoes the failed statement and clears the abort, so the caller can
        still reset the timeout, enqueue the recompute and commit. The
        savepoint must be opened BEFORE the statement: SAVEPOINT itself is
        refused in an already-aborted transaction.
        """
        await self._conn.execute(
            f"set local statement_timeout = '{INLINE_COMPUTE_TIMEOUT}'"
        )
        savepoint = self._conn.transaction()
        await savepoint.start()
        try:
            await self._conn.execute(
                "select app.analysis_compute($1, $2::app.analysis_view_kind, $3::jsonb)",
                self._tenant_id,
                str(view_kind),
                json.dumps(filters),
            )
        except Exception as exc:  # noqa: BLE001 — re-raised unless it is one of two expected codes
            code = getattr(exc, "sqlstate", None) or getattr(exc, "pgcode", None)
            if code == SQLSTATE_QUERY_CANCELED:
                # The bound did its job. Not an error, and not logged as one.
                # Undo the cancelled statement first, so the caller's next
                # statement can run in this transaction.
                await savepoint.rollback()
                return None
            if code == SQLSTATE_UNIQUE_VIOLATION:
                # Two users asked the same new question at once; the loser
                # adopts the winner's snapshot (contract §9), so fall through
                # to the read below rather than failing. The loser's own
                # writes are undone — the winner's row is the one that counts.
                await savepoint.rollback()
            else:
                await savepoint.rollback()
                raise
        else:
            # Release the savepoint: the computed snapshot stays in the
            # caller's transaction.
            await savepoint.commit()

        from py_core.domain.analysis import filter_hash  # noqa: PLC0415 — avoids a cycle

        return await self.get(view_kind, filter_hash(filters))
