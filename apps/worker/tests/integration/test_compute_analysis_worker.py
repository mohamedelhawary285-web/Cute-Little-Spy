"""The `compute_analysis` retry contract (spec 010 T022, T067).

It lives in the worker package because that is the only place it can: `worker`
is not a dependency of `api`, so the module is not importable from the API's
test root -- the first draft of this file sat there and failed to collect with
ModuleNotFoundError. The Python gate is therefore TWO commands, and both belong
in CI:

    uv run --package api    pytest
    uv run --package worker pytest

The connection here is NOT an `api_user` one. The worker
runs as the service role, for which RLS does not filter at all — that is the
whole reason `app.analysis_compute` takes `p_tenant_id` explicitly and guards
itself (research R3). Pointing this at `api_user` would test the wrong path.

Every assertion is about a TERMINAL state for the message. The failure mode
that matters is not losing work — pgmq redelivers on its own — it is a message
that can never succeed spinning forever and taking the consumer down with it.
"""

from __future__ import annotations

import json
import os
import uuid

import pytest
import pytest_asyncio

from worker.jobs.compute_analysis import MAX_ATTEMPTS, QUEUE_NAME, Outcome, handle_once

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)

#: A filter set that hashes fine and registers a snapshot, then fails inside
#: the aggregate: period_start is not the first day of its month, so
#: `app.analysis_period_bounds` raises P0022. That ordering is what the
#: dead-letter assertions need — the snapshot must EXIST for the failure to be
#: recorded on it.
FAILING_FILTERS = {
    "competitor_ids": [],
    "granularity": "month",
    "period_start": "2026-01-15",
}

#: Explicit, so this module does not depend on WHICH config file pytest picks.
#: The worker's own pyproject sets `asyncio_mode = "auto"`, but a run that
#: collects apps/api and apps/worker together resolves to the repository-root
#: config instead, and in strict mode an unmarked async test or fixture is a
#: setup error. Marking the module and using `pytest_asyncio.fixture` works in
#: either mode.
pytestmark = pytest.mark.asyncio

GOOD_FILTERS = {
    "competitor_ids": [],
    "granularity": "month",
    "period_start": "2026-01-01",
}


@pytest_asyncio.fixture
async def conn():
    """A service-role-equivalent connection in a rolled-back transaction."""
    import asyncpg

    c = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    tx = c.transaction()
    await tx.start()
    try:
        yield c
    finally:
        await tx.rollback()
        await c.close()


async def _tenant(conn) -> uuid.UUID:
    return await conn.fetchval(
        """
        insert into public.tenants (name, slug, country, base_currency,
                                    default_locale, status)
        values ('w', 'w-' || substr(gen_random_uuid()::text, 1, 8), 'SA', 'SAR',
                'en', 'active')
        returning id
        """
    )


async def _send(conn, tenant_id: uuid.UUID, filters: dict) -> int:
    """Queue a message directly, bypassing the dedupe entry point.

    `app.enqueue_analysis_recompute` reads the filter set from an existing
    snapshot row, so it cannot queue work for a question never computed — which
    is exactly the cold hand-off this worker has to handle.
    """
    return await conn.fetchval(
        "select pgmq.send($1, $2::jsonb)",
        QUEUE_NAME,
        json.dumps(
            {
                "tenant_id": str(tenant_id),
                "view_kind": "comparison",
                "filter_hash": "0" * 64,
                "filters": filters,
            }
        ),
    )


async def test_idle_queue_is_not_an_error(conn) -> None:
    await conn.execute("select pgmq.purge_queue($1)", QUEUE_NAME)
    assert (await handle_once(conn)).outcome is Outcome.IDLE


async def test_a_good_message_computes_and_is_deleted(conn) -> None:
    await conn.execute("select pgmq.purge_queue($1)", QUEUE_NAME)
    tenant_id = await _tenant(conn)
    await _send(conn, tenant_id, GOOD_FILTERS)

    result = await handle_once(conn)
    assert result.outcome is Outcome.COMPUTED, result.detail

    # Deleted, not archived: a succeeded message must not reserve the
    # idempotence key, or the next approval would enqueue nothing.
    assert (
        await conn.fetchval(
            "select count(*) from pgmq.q_analysis where msg_id = $1", result.msg_id
        )
        == 0
    )
    assert (
        await conn.fetchval(
            "select count(*) from public.analysis_snapshots where tenant_id = $1",
            tenant_id,
        )
        == 1
    )

    # This was a COLD compute, so it does not publish (migration 0043): it
    # registered the very rows a concurrent invalidation would have to join to,
    # and those are invisible outside its transaction, so it stores the figures,
    # leaves the snapshot STALE and asks for exactly one more pass.
    assert await conn.fetchval("select count(*) from pgmq.q_analysis") == 1
    assert await conn.fetchval(
        "select stale_at is not null from public.analysis_snapshots"
        " where tenant_id = $1",
        tenant_id,
    ), "a cold compute must not publish a registration only it can see"

    # And that pass TERMINATES. The registration is findable now, so the warm
    # compute publishes and enqueues nothing further -- two passes for a new
    # filter set, never a loop.
    assert (await handle_once(conn)).outcome is Outcome.COMPUTED
    assert await conn.fetchval("select count(*) from pgmq.q_analysis") == 0
    assert await conn.fetchval(
        "select stale_at is null from public.analysis_snapshots where tenant_id = $1",
        tenant_id,
    ), "the warm pass publishes, so the cold rule costs one extra compute and stops"


async def test_a_malformed_message_is_archived_immediately(conn) -> None:
    """Not retried three times first: the outcome would be identical."""
    await conn.execute("select pgmq.purge_queue($1)", QUEUE_NAME)
    await conn.fetchval(
        "select pgmq.send($1, $2::jsonb)", QUEUE_NAME, json.dumps({"nonsense": True})
    )

    result = await handle_once(conn)
    assert result.outcome is Outcome.MALFORMED
    assert await conn.fetchval("select count(*) from pgmq.q_analysis") == 0


async def test_handle_once_never_raises_on_a_failing_compute(conn) -> None:
    """A bad filter set must not take the consumer down.

    A loop that dies here stops processing every OTHER tenant's work, which
    turns one unlucky filter set into an outage.
    """
    await conn.execute("select pgmq.purge_queue($1)", QUEUE_NAME)
    tenant_id = await _tenant(conn)
    await _send(conn, tenant_id, FAILING_FILTERS)

    result = await handle_once(conn)  # must not raise
    assert result.outcome is Outcome.RETRY
    assert result.detail is not None


async def test_an_unknown_view_kind_is_archived_not_retried(conn) -> None:
    """A view kind the enum does not have must not escape the failure path.

    The label reaches the database as a CAST, and the cast is repeated in the
    failure annotation: `where view_kind = $2::app.analysis_view_kind`. With
    an invalid label the compute raises, the handler catches it, and the
    annotation then raises the SAME error again -- outside the savepoint, in
    the one place that must not throw. The consumer loop would die on it.

    Validating the label while the message is parsed turns it into the
    malformed outcome the contract already names: archived at once, reported,
    and never computed.
    """
    await conn.execute("select pgmq.purge_queue($1)", QUEUE_NAME)
    tenant_id = await _tenant(conn)
    await conn.fetchval(
        "select pgmq.send($1, $2::jsonb)",
        QUEUE_NAME,
        json.dumps(
            {
                "tenant_id": str(tenant_id),
                "view_kind": "not_a_view_kind",
                "filter_hash": "0" * 64,
                "filters": GOOD_FILTERS,
            }
        ),
    )

    result = await handle_once(conn)  # must not raise
    assert result.outcome is Outcome.MALFORMED
    assert "view_kind" in (result.detail or "")
    # Archived, not left in the queue for a redelivery that would fail the
    # same way three times.
    assert await conn.fetchval("select count(*) from pgmq.q_analysis") == 0
    # Scoped to THIS message: the archive is durable, so a committed
    # dead-letter elsewhere (the API's failure tests leave two) must not make
    # a terminal-state assertion read the whole table.
    assert (
        await conn.fetchval(
            "select count(*) from pgmq.a_analysis where msg_id = $1", result.msg_id
        )
        == 1
    )


async def test_attempts_remaining_leaves_the_message_for_redelivery(conn) -> None:
    await conn.execute("select pgmq.purge_queue($1)", QUEUE_NAME)
    tenant_id = await _tenant(conn)
    await _send(conn, tenant_id, FAILING_FILTERS)

    assert (await handle_once(conn)).outcome is Outcome.RETRY

    # Still in the queue: pgmq redelivers when the visibility timeout expires.
    # Nothing was written to the snapshot either -- a transient failure is not
    # something a reader needs to see on a figure.
    assert await conn.fetchval("select count(*) from pgmq.q_analysis") == 1
    assert (
        await conn.fetchval(
            """
            select count(*) from public.analysis_snapshots
             where tenant_id = $1 and compute_failed_at is not null
            """,
            tenant_id,
        )
        == 0
    )


async def test_exhausted_attempts_on_a_COLD_compute_leave_no_snapshot(conn) -> None:
    """A cold compute that never succeeds is terminal for the message, and
    leaves nothing behind.

    `app.analysis_compute` runs in ONE transaction (contract section 5 rule 3),
    so the savepoint rollback undoes its register-before-read insert along with
    everything else. There is therefore no snapshot for the dead-letter to
    annotate -- which is coherent, because there is also no figure on screen to
    annotate. The update simply matches no row.
    """
    await conn.execute("select pgmq.purge_queue($1)", QUEUE_NAME)
    tenant_id = await _tenant(conn)
    await _send(conn, tenant_id, FAILING_FILTERS)

    assert (await handle_once(conn)).outcome is Outcome.RETRY
    await conn.execute(
        "update pgmq.q_analysis set read_ct = $1, vt = now() - interval '1 second'",
        MAX_ATTEMPTS,
    )

    result = await handle_once(conn)
    assert result.outcome is Outcome.DEAD_LETTERED, result.detail

    # Terminal for the message: archived, not left visible to spin on.
    assert await conn.fetchval("select count(*) from pgmq.q_analysis") == 0
    assert (
        await conn.fetchval(
            "select count(*) from public.analysis_snapshots where tenant_id = $1",
            tenant_id,
        )
        == 0
    ), "the atomic compute rolled back its own registration"


async def test_exhausted_attempts_record_the_error_on_an_EXISTING_figure(conn) -> None:
    """FR-028, the path that matters: the error lands on the figure a reader
    is looking at, and the figure keeps its values.

    Driven by suspending the tenant after a successful compute. That makes the
    SAME filter set fail -- at `analysis_compute`'s tenant check, before it
    registers anything -- so the snapshot from the first pass is still there to
    carry the error, which is exactly the production shape: a figure that was
    computed once and whose recomputation now fails.
    """
    await conn.execute("select pgmq.purge_queue($1)", QUEUE_NAME)
    tenant_id = await _tenant(conn)

    # A good compute first, so a figure exists.
    await _send(conn, tenant_id, GOOD_FILTERS)
    assert (await handle_once(conn)).outcome is Outcome.COMPUTED
    # That compute was cold, so it enqueued a warm pass of its own (migration
    # 0043). It is fixture work, not the subject here -- this test is about what
    # a DEAD-LETTERED recompute records -- so clear it and start from an empty
    # queue, or the forced read_ct below would apply to it too.
    await conn.execute("select pgmq.purge_queue($1)", QUEUE_NAME)
    await conn.execute(
        "update public.analysis_snapshots set stale_at = now() where tenant_id = $1",
        tenant_id,
    )

    # Now make its recomputation fail, for the same question.
    await conn.execute(
        "update public.tenants set status = 'suspended' where id = $1", tenant_id
    )
    await _send(conn, tenant_id, GOOD_FILTERS)
    await conn.execute(
        "update pgmq.q_analysis set read_ct = $1, vt = now() - interval '1 second'",
        MAX_ATTEMPTS,
    )

    result = await handle_once(conn)
    assert result.outcome is Outcome.DEAD_LETTERED, result.detail
    assert await conn.fetchval("select count(*) from pgmq.q_analysis") == 0

    row = await conn.fetchrow(
        """
        select compute_failed_at, compute_error, stale_at, payload
          from public.analysis_snapshots where tenant_id = $1
        """,
        tenant_id,
    )
    assert row is not None
    assert row["compute_failed_at"] is not None
    assert row["compute_error"], "the reader must be told WHY it is not updating"
    assert row["stale_at"] is not None, (
        "stale_at must survive a dead-letter: the figure keeps answering with "
        "its old values and the error beside them, never blanked (FR-028)"
    )


async def test_a_late_dead_letter_does_not_stamp_a_PUBLISHED_figure(conn) -> None:
    """The annotation must not report an error against a figure that is current.

    Two live messages for one payload is deliberate: `enqueue_analysis_recompute`
    dedups against PENDING work only, so an enqueue while another message is
    running sends a second one (supabase/tests/205_analysis_queue.sql), which is
    what lets a compute re-enqueue itself when stale_gen moved under it. So a
    message that exhausts its attempts can land AFTER a sibling has already
    published the snapshot. Keyed on (tenant_id, view_kind, filter_hash) alone,
    the annotation stamped that published row anyway and the reader was served
    `state: fresh` carrying compute_error. Migration 0044's sibling change adds
    `and stale_at is not null`, which is what this asserts.
    """
    await conn.execute("select pgmq.purge_queue($1)", QUEUE_NAME)
    tenant_id = await _tenant(conn)

    # A published figure: cold pass registers and stays stale, warm pass clears
    # stale_at (migration 0043).
    await _send(conn, tenant_id, GOOD_FILTERS)
    assert (await handle_once(conn)).outcome is Outcome.COMPUTED
    assert (await handle_once(conn)).outcome is Outcome.COMPUTED
    assert await conn.fetchval(
        "select stale_at is null from public.analysis_snapshots where tenant_id = $1",
        tenant_id,
    ), "fixture: the snapshot must be published before the late failure arrives"
    await conn.execute("select pgmq.purge_queue($1)", QUEUE_NAME)

    # A straggler for the same question, failing and out of attempts.
    await conn.execute(
        "update public.tenants set status = 'suspended' where id = $1", tenant_id
    )
    await _send(conn, tenant_id, GOOD_FILTERS)
    await conn.execute(
        "update pgmq.q_analysis set read_ct = $1, vt = now() - interval '1 second'",
        MAX_ATTEMPTS,
    )
    result = await handle_once(conn)
    assert result.outcome is Outcome.DEAD_LETTERED, result.detail

    row = await conn.fetchrow(
        """
        select compute_failed_at, compute_error, stale_at
          from public.analysis_snapshots where tenant_id = $1
        """,
        tenant_id,
    )
    assert row["stale_at"] is None, "fixture: the figure is still published"
    assert row["compute_failed_at"] is None, (
        "a late dead-letter must not stamp a published figure -- the reader would "
        "be told a current figure had failed"
    )
    assert row["compute_error"] is None, (
        "and compute_error is what the API actually serves, so it is the half that "
        "would have reached the reader"
    )
