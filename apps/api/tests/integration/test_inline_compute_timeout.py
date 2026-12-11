"""The inline compute's timeout path leaves the transaction usable (spec 010).

`AnalysisRepository.compute_inline` runs the compute under a five-second
statement timeout and answers `None` when that bound fires — the caller then
enqueues the recompute and answers `computing` (FR-030). The bound firing is
not a failure.

It WAS one, in a way nothing reported. Postgres aborts the whole transaction
when a statement fails, and the abort survives a savepoint RELEASE. The
repository caught the cancellation and returned `None` without undoing the
failed statement, so the caller's very next statement — the
`set local statement_timeout = 0` that lifts the bound, and the enqueue after
it — failed with `InFailedSQLTransactionError` (25P02) and the request
answered 500 instead of `computing`. The figure the caller had asked for was
never wrong; the answer was simply an error where a state was owed.

The repository now runs the compute inside a SAVEPOINT and rolls back to it on
failure, which clears the abort and leaves the caller's transaction able to
finish. This test drives that path for real: the bound is shortened until the
compute is cancelled, and the assertion is that the transaction STILL WORKS
afterwards — a test that only checked the return value would have passed
before the fix and after it.

The savepoint has to be opened BEFORE the statement: SAVEPOINT itself is
refused in an already-aborted transaction.
"""

from __future__ import annotations

import os

import pytest

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)


@pytest.mark.asyncio
async def test_inline_timeout_leaves_the_transaction_usable():
    import asyncpg

    import py_core.repositories.analysis as analysis_module
    from py_core.repositories.analysis import AnalysisRepository, ViewKind

    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    transaction = conn.transaction()
    await transaction.start()
    try:
        acme = await conn.fetchval("select id from public.tenants where slug='acme'")
        assert acme is not None, "the seed must provide the acme tenant"

        repository = AnalysisRepository(conn, acme)

        # The bound the repository sets is a module constant, so the timeout
        # path is reached by shortening it: 1ms cannot outlast a compute.
        original = analysis_module.INLINE_COMPUTE_TIMEOUT
        analysis_module.INLINE_COMPUTE_TIMEOUT = "1ms"
        try:
            snapshot = await repository.compute_inline(
                ViewKind.COMPARISON,
                {
                    "competitor_ids": [],
                    "granularity": "month",
                    "period_start": "2026-12-01",
                },
            )
        finally:
            analysis_module.INLINE_COMPUTE_TIMEOUT = original

        # The bound fired: None is the answer, not an error.
        assert snapshot is None

        # THE assertion. Before the savepoint, the transaction was aborted
        # here and this statement raised 25P02 — the caller could not reset
        # the timeout, could not enqueue, and answered 500.
        await conn.execute("set local statement_timeout = 0")
        assert await conn.fetchval("select 1") == 1
    finally:
        await transaction.rollback()
        await conn.close()
