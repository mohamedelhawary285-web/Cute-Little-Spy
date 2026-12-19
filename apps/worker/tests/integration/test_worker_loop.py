"""The long-running consumer loop (spec 010 T097, FR-027 / SC-006).

Written FIRST, against `worker.main.run` before it existed. The loop is what
makes FR-027 true in a deployment: an approval enqueues a recompute in its own
transaction, and something must CONSUME `q_analysis` unattended. Every test
here drives `run()` as a task and asserts a database-observable outcome -- none
calls `handle_once` itself, which is exactly the manual action T097 removes.

The loop's connection is the service-role/superuser DSN, like
`test_compute_analysis_worker.py`: `app.analysis_compute` treats a no-identity
session on a trusted (BYPASSRLS) connection as the system.

Each test is bounded by `@bounded`, so a loop that never stops is a failure, not
a hung CI job (CI runs with `-o faulthandler_timeout=300`).
"""

from __future__ import annotations

import asyncio
import contextlib
import functools
import json
import os
import time
import uuid

import pytest

from worker.jobs.compute_analysis import MAX_ATTEMPTS

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)
PERIOD = "2026-12-01"

BASE_FILTERS = {
    "competitor_ids": [],
    "granularity": "month",
    "period_start": PERIOD,
    "region_id": None,
    "product_category_id": None,
    "project_id": None,
}
NOVEMBER_FILTERS = {**BASE_FILTERS, "period_start": "2026-11-01"}
#: Not a period start: `analysis_compute` raises at `analysis_period_bounds`.
FAILING_FILTERS = {**BASE_FILTERS, "period_start": "2026-01-15"}

pytestmark = pytest.mark.asyncio


def bounded(seconds: float):
    """Fail, don't hang: every test is wrapped in `asyncio.wait_for`."""

    def decorate(fn):
        @functools.wraps(fn)
        async def wrapper(*args, **kwargs):
            return await asyncio.wait_for(fn(*args, **kwargs), seconds)

        return wrapper

    return decorate


SETUP_SQL = """
with t as (insert into public.tenants (name, slug, country, base_currency,
                                       default_locale, status)
           values ($1::text, $1::text, 'SA', 'SAR', 'en', 'active') returning id),
     c as (insert into public.companies (tenant_id, kind, name, country, method,
                                         review_state)
           select id, 'own', $1, 'SA', 'manual', 'approved' from t returning id, tenant_id),
     p as (insert into public.products (tenant_id, company_id, sku, name, category,
                                        method, review_state)
           select tenant_id, id, 'LP-1', $1, 'widgets', 'manual', 'approved'
             from c returning id, tenant_id),
     fx as (insert into public.fx_rates (tenant_id, currency, rate_to_base,
                                         valid_from, method)
            select tenant_id, 'SAR', 1, '2000-01-01', 'manual' from p returning id),
     pr as (insert into public.prices (tenant_id, product_id, amount, currency,
                                       effective_from, method, review_state)
            select tenant_id, id, 10, 'SAR', '2026-12-01', 'manual', 'approved'
              from p returning id, tenant_id, product_id)
select t.id as tenant, c.id as company, p.id as product, pr.id as price
  from t, c, p, pr
"""


async def _connect():
    import asyncpg

    return await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)


@pytest.fixture
async def world():
    """A committed tenant (the loop opens its own connection, so a rolled-back
    fixture would be invisible to it), deleted afterwards."""
    op = await _connect()
    tag = uuid.uuid4().hex[:10]
    ids = dict(await op.fetchrow(SETUP_SQL, f"loop-{tag}"))
    try:
        yield {"op": op, "tag": tag, **ids}
    finally:
        await op.execute("delete from public.tenants where id = $1", ids["tenant"])
        await op.close()


@contextlib.asynccontextmanager
async def _loop(**kwargs):
    from worker import main as worker_main

    stop = asyncio.Event()
    task = asyncio.create_task(
        worker_main.run(stop, **{"dsn": ADMIN_DSN, "idle_sleep": 0.2, **kwargs})
    )
    try:
        yield task
    finally:
        stop.set()
        await asyncio.wait_for(task, 10)


async def _enqueue(op, tenant, filters, *, view="executive_dashboard", read_ct=None):
    digest = await op.fetchval(
        "select app.analysis_filter_hash($1::jsonb)", json.dumps(filters)
    )
    msg_id = await op.fetchval(
        "select pgmq.send('analysis', $1::jsonb)",
        json.dumps(
            {
                "tenant_id": str(tenant),
                "view_kind": view,
                "filter_hash": digest,
                "filters": filters,
            }
        ),
    )
    if read_ct is not None:
        await op.execute(
            "update pgmq.q_analysis set read_ct = $1, vt = now() - interval '1 second'"
            " where msg_id = $2",
            read_ct,
            msg_id,
        )
    return msg_id, digest


async def _wait_for(check, what: str, timeout: float = 60) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        if await check():
            return
        await asyncio.sleep(0.2)
    raise AssertionError(f"timed out after {timeout}s waiting for {what}")


async def _snapshot(op, tenant, view, digest):
    return await op.fetchrow(
        "select id, stale_at, computed_at, compute_error from public.analysis_snapshots"
        " where tenant_id = $1 and view_kind = $2::app.analysis_view_kind"
        " and filter_hash = $3",
        tenant,
        view,
        digest,
    )


async def _wait_fresh(op, tenant, view, digest, *, after=None, timeout=60):
    async def check():
        row = await _snapshot(op, tenant, view, digest)
        return (
            row is not None
            and row["stale_at"] is None
            and (after is None or row["computed_at"] > after)
        )

    await _wait_for(check, f"a fresh {view} snapshot", timeout)


async def _archived(op, msg_id) -> bool:
    return bool(
        await op.fetchval(
            "select count(*) from pgmq.a_analysis where msg_id = $1", msg_id
        )
    )


def _recording_connect(monkeypatch):
    """Patch the loop's connect to record every connection it opens."""
    import asyncpg

    opened = []
    real_connect = asyncpg.connect

    async def recording_connect(*args, **kwargs):
        conn = await real_connect(*args, **kwargs)
        opened.append(conn)
        return conn

    monkeypatch.setattr("worker.main.asyncpg.connect", recording_connect)
    return opened


@bounded(120)
async def test_sc006_an_approval_reaches_the_figure_within_60s_through_the_loop(world):
    """The manual action T097 removes: approve, and the LOOP makes it fresh."""
    op, tenant = world["op"], world["tenant"]
    await op.execute("select pgmq.purge_queue('analysis')")
    _, digest = await _enqueue(op, tenant, BASE_FILTERS)

    async with _loop():
        await _wait_fresh(op, tenant, "executive_dashboard", digest)
        first = (await _snapshot(op, tenant, "executive_dashboard", digest))[
            "computed_at"
        ]

        # A record the snapshot consumed: approving it marks the snapshot stale
        # and enqueues the recompute in the approving transaction.
        new_price = await op.fetchval(
            "insert into public.prices (tenant_id, product_id, amount, currency,"
            " effective_from, method, review_state)"
            " values ($1, $2, 20, 'SAR', '2026-12-05', 'manual', 'draft') returning id",
            tenant,
            world["product"],
        )
        approved_at = time.monotonic()
        await op.execute(
            "update public.prices set review_state = 'approved' where id = $1",
            new_price,
        )

        await _wait_fresh(op, tenant, "executive_dashboard", digest, after=first)
        elapsed = time.monotonic() - approved_at
        assert elapsed < 60, f"SC-006: {elapsed:.1f}s from approval to fresh"
        row = await _snapshot(op, tenant, "executive_dashboard", digest)
        assert row["computed_at"] > first, "the figure was recomputed, not just re-read"


@bounded(120)
async def test_a_backlog_drains_without_idling_between_messages(world):
    """ONE deadline for all five: a loop that slept `idle_sleep` (10 s) between
    messages could not finish in 8 s, however generous each individual wait is.
    """
    op, tenant = world["op"], world["tenant"]
    await op.execute("select pgmq.purge_queue('analysis')")
    digests = []
    for month in ("2026-12-01", "2026-11-01", "2026-10-01", "2026-09-01", "2026-08-01"):
        _, digest = await _enqueue(op, tenant, {**BASE_FILTERS, "period_start": month})
        digests.append(digest)

    async with _loop(idle_sleep=10.0):

        async def all_fresh() -> bool:
            for digest in digests:
                row = await _snapshot(op, tenant, "executive_dashboard", digest)
                if row is None or row["stale_at"] is not None:
                    return False
            return True

        started = time.monotonic()
        await _wait_for(all_fresh, "five fresh snapshots", timeout=8)
        assert time.monotonic() - started < 8
    assert await op.fetchval("select count(*) from pgmq.q_analysis") == 0


@bounded(180)
async def test_terminal_failures_do_not_stop_the_loop(world):
    """A malformed message and an exhausted one end archived (with the error on
    the figure), and the next good message still computes."""
    op, tenant = world["op"], world["tenant"]
    await op.execute("select pgmq.purge_queue('analysis')")

    # A snapshot that exists and is stale, so the dead-letter has a figure to
    # annotate (the worker leaves stale_at set and writes the error beside it).
    failing_digest = await op.fetchval(
        "select app.analysis_filter_hash($1::jsonb)", json.dumps(FAILING_FILTERS)
    )
    await op.execute(
        "insert into public.analysis_snapshots"
        " (tenant_id, view_kind, filter_hash, filters, payload, record_counts,"
        "  computed_at, computed_ms, stale_at, stale_gen)"
        " values ($1, 'executive_dashboard', $2, $3::jsonb,"
        "  '{\"kpis\":{\"sentinel\":true}}'::jsonb, '{}'::jsonb, now(), 1, now(), 1)",
        tenant,
        failing_digest,
        json.dumps(FAILING_FILTERS),
    )
    malformed = await op.fetchval(
        "select pgmq.send('analysis', $1::jsonb)", json.dumps({"nonsense": True})
    )
    exhausted, _ = await _enqueue(op, tenant, FAILING_FILTERS, read_ct=MAX_ATTEMPTS)
    good, good_digest = await _enqueue(op, tenant, NOVEMBER_FILTERS)

    async with _loop():
        await _wait_fresh(op, tenant, "executive_dashboard", good_digest)
        await _wait_for(
            lambda: _archived(op, malformed), "the malformed message to be archived"
        )
        await _wait_for(
            lambda: _archived(op, exhausted), "the exhausted message to be archived"
        )
        row = await _snapshot(op, tenant, "executive_dashboard", failing_digest)
        assert row["stale_at"] is not None, "a dead-letter never clears staleness"
        assert row[
            "compute_error"
        ], "the reader is told why the figure stopped updating"
        # The loop kept running and computed the next good message.
        assert (await _snapshot(op, tenant, "executive_dashboard", good_digest))[
            "stale_at"
        ] is None
    assert (
        await op.fetchval(
            "select count(*) from pgmq.q_analysis where msg_id = $1", good
        )
        == 0
    )


@bounded(60)
async def test_stop_ends_the_loop_and_closes_its_connection(world, monkeypatch):
    """Shutdown: `stop` ends `run` within idle_sleep + margin, connection closed."""
    opened = _recording_connect(monkeypatch)
    from worker import main as worker_main

    stop = asyncio.Event()
    task = asyncio.create_task(worker_main.run(stop, dsn=ADMIN_DSN, idle_sleep=0.5))
    await _wait_for(lambda: _truthy(opened), "the loop to connect", timeout=10)

    stop.set()
    await asyncio.wait_for(task, 5)
    assert opened[-1].is_closed(), "the loop closes its own connection"


async def _truthy(value) -> bool:
    return bool(value)


@bounded(120)
async def test_the_loop_reconnects_after_its_backend_is_terminated(world, monkeypatch):
    """A killed backend is logged and reconnected, and work continues.

    The pid is read client-side (`get_server_pid`) -- a query on the loop's own
    connection would race the loop and could itself trigger a reconnect.
    """
    pids = []
    import asyncpg

    real_connect = asyncpg.connect

    async def recording_connect(*args, **kwargs):
        conn = await real_connect(*args, **kwargs)
        pids.append(conn.get_server_pid())
        return conn

    monkeypatch.setattr("worker.main.asyncpg.connect", recording_connect)
    op, tenant = world["op"], world["tenant"]
    await op.execute("select pgmq.purge_queue('analysis')")

    async with _loop():
        await _wait_for(lambda: _truthy(pids), "the loop to connect", timeout=10)
        await op.execute("select pg_terminate_backend($1)", pids[0])

        _, digest = await _enqueue(op, tenant, NOVEMBER_FILTERS)
        await _wait_fresh(op, tenant, "executive_dashboard", digest, timeout=60)
        assert len(pids) >= 2, "the loop reconnected instead of exiting"
        assert pids[1] != pids[0], "the second connection is a new backend"


@bounded(120)
async def test_the_loop_reconnects_while_postgres_is_starting_up(world, monkeypatch):
    """A refused connect (57P03) is a backoff, not an exit."""
    from asyncpg.exceptions import CannotConnectNowError

    import asyncpg

    op, tenant = world["op"], world["tenant"]
    await op.execute("select pgmq.purge_queue('analysis')")
    _, digest = await _enqueue(op, tenant, BASE_FILTERS)

    real_connect = asyncpg.connect
    calls = {"n": 0}

    async def starting_up(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] <= 2:
            raise CannotConnectNowError("the database system is starting up")
        return await real_connect(*args, **kwargs)

    monkeypatch.setattr("worker.main.asyncpg.connect", starting_up)
    monkeypatch.setattr("worker.main.INITIAL_BACKOFF", 0.05)

    async with _loop():
        await _wait_fresh(op, tenant, "executive_dashboard", digest, timeout=30)
    assert calls["n"] >= 3


@bounded(120)
async def test_an_unexpected_error_does_not_stop_the_loop(world, monkeypatch):
    """The last-resort handler: a non-connection error backs off and reconnects."""
    from worker import main as worker_main

    op, tenant = world["op"], world["tenant"]
    await op.execute("select pgmq.purge_queue('analysis')")
    _, digest = await _enqueue(op, tenant, BASE_FILTERS)

    real_handle = worker_main.handle_once
    calls = {"n": 0}

    async def flaky(conn):
        calls["n"] += 1
        if calls["n"] == 1:
            raise ValueError("boom")
        return await real_handle(conn)

    monkeypatch.setattr("worker.main.handle_once", flaky)
    monkeypatch.setattr("worker.main.INITIAL_BACKOFF", 0.05)

    async with _loop():
        await _wait_fresh(op, tenant, "executive_dashboard", digest, timeout=30)
    assert calls["n"] >= 2


async def test_the_timeouts_stay_inside_the_visibility_window():
    """The invariant compute_analysis states but nothing enforced."""
    from worker import main as worker_main
    from worker.jobs.compute_analysis import VISIBILITY_TIMEOUT

    assert worker_main.STATEMENT_TIMEOUT_MS / 1000 < VISIBILITY_TIMEOUT
    assert worker_main.COMMAND_TIMEOUT_S > worker_main.STATEMENT_TIMEOUT_MS / 1000
    assert worker_main.LOCK_TIMEOUT_MS < worker_main.STATEMENT_TIMEOUT_MS


@bounded(60)
async def test_stop_cancels_a_blocked_cycle_after_the_grace(world, monkeypatch):
    """An in-flight cycle is not waited on forever: grace, then cancel.

    The message is not lost -- pgmq redelivers it after its visibility timeout.
    """
    from worker import main as worker_main

    op = world["op"]
    await op.execute("select pgmq.purge_queue('analysis')")
    await _enqueue(op, world["tenant"], BASE_FILTERS)
    monkeypatch.setattr("worker.main.SHUTDOWN_GRACE_S", 0.5)

    opened = _recording_connect(monkeypatch)
    locker = await _connect()
    tr = locker.transaction()
    await tr.start()
    await locker.execute("lock table pgmq.q_analysis in access exclusive mode")
    stop = asyncio.Event()
    task = asyncio.create_task(worker_main.run(stop, dsn=ADMIN_DSN, idle_sleep=0.1))
    try:

        async def blocked_on_lock() -> bool:
            if not opened:
                return False
            return (
                await op.fetchval(
                    "select wait_event_type = 'Lock' from pg_stat_activity where pid = $1",
                    opened[-1].get_server_pid(),
                )
                is True
            )

        await _wait_for(blocked_on_lock, "the loop to block on the lock", timeout=10)
        started = time.monotonic()
        stop.set()
        await asyncio.wait_for(task, 10)
        assert time.monotonic() - started < 0.5 + 3
    finally:
        if not task.done():
            task.cancel()
        await tr.rollback()
        await locker.close()


@bounded(60)
async def test_the_backoff_grows_and_resets_after_a_completed_cycle(world, monkeypatch):
    """Repeated failures must reach the cap; one success resets the ladder.

    The bug this pins: resetting the backoff at CONNECT makes every failure
    reconnect and start again at 1 s, so the wait never grows.
    """
    from worker import main as worker_main

    op = world["op"]
    await op.execute("select pgmq.purge_queue('analysis')")
    monkeypatch.setattr("worker.main.INITIAL_BACKOFF", 0.05)
    monkeypatch.setattr("worker.main.MAX_BACKOFF", 0.4)

    # Record the backoff ladder at its source. Patching asyncio.wait_for would
    # record EVERY wait in the process -- including _close's 5 s deadline --
    # and the assertion would be about the wrong number.
    delays = []
    real_recover = worker_main._recover

    async def recording_recover(conn, stop, backoff):
        delays.append(backoff)
        return await real_recover(conn, stop, backoff)

    monkeypatch.setattr("worker.main._recover", recording_recover)

    real_handle = worker_main.handle_once
    calls = {"n": 0}

    async def flaky(conn):
        calls["n"] += 1
        if calls["n"] <= 5 or calls["n"] == 7:
            raise RuntimeError("boom")
        return await real_handle(conn)  # one completed cycle (IDLE here)

    monkeypatch.setattr("worker.main.handle_once", flaky)

    async def six_recoveries() -> bool:
        return len(delays) >= 6

    async with _loop(idle_sleep=0.01):
        await _wait_for(six_recoveries, "six recoveries", timeout=30)

    assert delays[:5] == pytest.approx([0.05, 0.1, 0.2, 0.4, 0.4], rel=0.25), delays
    assert delays[5] == pytest.approx(
        0.05, rel=0.3
    ), "a failure after a completed cycle restarts at INITIAL_BACKOFF"


@bounded(30)
async def test_cancelling_run_cancels_its_in_flight_message(monkeypatch):
    """Cancelling `run` (the Ctrl-C path) must cancel the handler it started.

    An orphaned `handle_once` would keep running after `run`'s finally closes
    the connection under it.
    """
    from worker import main as worker_main

    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def slow(conn):
        started.set()
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            cancelled.set()
            raise

    monkeypatch.setattr("worker.main.handle_once", slow)
    before = asyncio.all_tasks()
    task = asyncio.create_task(worker_main.run(asyncio.Event(), dsn=ADMIN_DSN))
    await asyncio.wait_for(started.wait(), 10)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await asyncio.wait_for(cancelled.wait(), 5)
    leftover = asyncio.all_tasks() - before - {asyncio.current_task()}
    assert not leftover, f"orphaned tasks: {leftover}"


async def _stuck_cleanup(conn):
    """A handler whose cancellation cleanup never answers -- the ROLLBACK
    round trip that asyncpg's transaction exit issues when the compute is
    cancelled."""
    try:
        await asyncio.sleep(60)
    except asyncio.CancelledError:
        await asyncio.sleep(60)
        raise


def _spy_terminate(monkeypatch):
    import asyncpg

    terminated = []
    real_terminate = asyncpg.Connection.terminate

    def spy(self):
        terminated.append(True)
        return real_terminate(self)

    monkeypatch.setattr(asyncpg.Connection, "terminate", spy)
    return terminated


@bounded(20)
async def test_stop_bounds_a_handler_whose_cleanup_hangs(monkeypatch):
    """Grace, then terminate: shutdown cannot wait on an unanswered ROLLBACK.

    The terminated connection rolls back server-side and pgmq redelivers the
    message, so the bounded wait loses no work.
    """
    from worker import main as worker_main

    monkeypatch.setattr("worker.main.CLOSE_TIMEOUT_S", 0.5)
    monkeypatch.setattr("worker.main.SHUTDOWN_GRACE_S", 0.5)
    terminated = _spy_terminate(monkeypatch)
    started = asyncio.Event()

    async def stuck(conn):
        started.set()
        await _stuck_cleanup(conn)

    monkeypatch.setattr("worker.main.handle_once", stuck)
    stop = asyncio.Event()
    task = asyncio.create_task(worker_main.run(stop, dsn=ADMIN_DSN))
    await asyncio.wait_for(started.wait(), 10)
    began = time.monotonic()
    stop.set()
    await asyncio.wait_for(task, 10)
    assert time.monotonic() - began < 5
    assert terminated, "a hung cleanup terminates the connection"


@bounded(20)
async def test_cancelling_run_bounds_a_handler_whose_cleanup_hangs(monkeypatch):
    """The same bound on the Ctrl-C path, where `run` itself is cancelled."""
    from worker import main as worker_main

    monkeypatch.setattr("worker.main.CLOSE_TIMEOUT_S", 0.5)
    terminated = _spy_terminate(monkeypatch)
    started = asyncio.Event()

    async def stuck(conn):
        started.set()
        await _stuck_cleanup(conn)

    monkeypatch.setattr("worker.main.handle_once", stuck)
    task = asyncio.create_task(worker_main.run(asyncio.Event(), dsn=ADMIN_DSN))
    await asyncio.wait_for(started.wait(), 10)
    began = time.monotonic()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert time.monotonic() - began < 5
    assert terminated, "a hung cleanup terminates the connection"


@bounded(20)
async def test_a_second_cancellation_still_completes_the_bounded_cleanup(monkeypatch):
    """SIGTERM then Ctrl-C: the second cancel must not skip the reap.

    Cancelling the task that waits does not cancel the task being waited on, so
    the finally finishes the bounded cleanup before re-raising.
    """
    from worker import main as worker_main

    monkeypatch.setattr("worker.main.CLOSE_TIMEOUT_S", 0.5)
    monkeypatch.setattr("worker.main.SHUTDOWN_GRACE_S", 0.5)
    terminated = _spy_terminate(monkeypatch)
    started = asyncio.Event()
    handlers = []

    async def stuck(conn):
        started.set()
        handlers.append(asyncio.current_task())
        await _stuck_cleanup(conn)

    monkeypatch.setattr("worker.main.handle_once", stuck)
    stop = asyncio.Event()
    task = asyncio.create_task(worker_main.run(stop, dsn=ADMIN_DSN))
    await asyncio.wait_for(started.wait(), 10)
    stop.set()
    await asyncio.sleep(0.1)  # inside the 0.5 s shutdown grace
    began = time.monotonic()
    task.cancel()  # the second signal
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 10)
    assert time.monotonic() - began < 3
    assert terminated, "the bounded cleanup ran despite the second cancel"
    assert handlers and handlers[0].done(), "the handler task is finished, not pending"


@bounded(120)
async def test_a_statement_timeout_is_a_retry_and_the_loop_continues(
    world, monkeypatch
):
    """A query cancelled by statement_timeout is an ordinary failed attempt:
    handle_once answers RETRY, keeps the message, and the loop survives."""
    op, tenant = world["op"], world["tenant"]
    await op.execute("select pgmq.purge_queue('analysis')")
    msg_id, digest = await _enqueue(op, tenant, BASE_FILTERS)
    # 2 s, not 300 ms: below LOCK_TIMEOUT (10 s), so the statement timeout
    # still fires first, but the blocked window is long enough that a 0.2 s
    # poll cannot miss it on a loaded runner.
    monkeypatch.setattr("worker.main.STATEMENT_TIMEOUT_MS", 2000)

    locker = await _connect()
    tr = locker.transaction()
    await tr.start()
    # The compute reads prices; holding it makes the aggregate wait until the
    # 2 s statement timeout fires inside handle_once's savepoint.
    await locker.execute("lock table public.prices in access exclusive mode")
    stop = asyncio.Event()
    from worker import main as worker_main

    opened = _recording_connect(monkeypatch)
    task = asyncio.create_task(worker_main.run(stop, dsn=ADMIN_DSN, idle_sleep=0.1))

    async def backend_state(column: str, expected: str) -> bool:
        if not opened:
            return False
        return (
            await op.fetchval(
                f"select {column} = $2 from pg_stat_activity where pid = $1",
                opened[-1].get_server_pid(),
                expected,
            )
            is True
        )

    try:
        # Ordered, not timed: the compute first blocks on the lock, then the
        # timeout ends the cycle and the loop goes back to idle. Only then is
        # "it was a RETRY, not a dead-letter" a statement about the outcome.
        await _wait_for(
            lambda: backend_state("wait_event_type", "Lock"),
            "the compute to block on the lock",
            timeout=30,
        )
        await _wait_for(
            lambda: backend_state("state", "idle"),
            "the timed-out cycle to end",
            timeout=30,
        )
        assert (
            await op.fetchval(
                "select read_ct from pgmq.q_analysis where msg_id = $1", msg_id
            )
            == 1
        ), "the message was read once and kept for redelivery"
        assert not task.done(), "the loop survives a timed-out compute"
        assert await _snapshot(op, tenant, "executive_dashboard", digest) is None
    finally:
        stop.set()
        await asyncio.wait_for(task, 10)
        await tr.rollback()
        await locker.close()
        # This message stays invisible for its visibility timeout; the next
        # test purges anyway, but each test cleans up after itself.
        await op.execute("select pgmq.purge_queue('analysis')")
