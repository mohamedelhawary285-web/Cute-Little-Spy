"""The long-running consumer loop (spec 010 T097, FR-027 / SC-006).

Written FIRST, against `worker.main.run` before it exists. The loop is what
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
        await asyncio.wait_for(task, 5)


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
    """Five messages with no idle window between them: a per-message sleep of
    `idle_sleep` (5 s here) would not fit in the budget."""
    op, tenant = world["op"], world["tenant"]
    await op.execute("select pgmq.purge_queue('analysis')")
    digests = []
    for month in ("2026-12-01", "2026-11-01", "2026-10-01", "2026-09-01", "2026-08-01"):
        _, digest = await _enqueue(op, tenant, {**BASE_FILTERS, "period_start": month})
        digests.append(digest)

    async with _loop(idle_sleep=5.0):
        for digest in digests:
            await _wait_fresh(op, tenant, "executive_dashboard", digest, timeout=20)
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


async def _archived(op, msg_id) -> bool:
    return bool(
        await op.fetchval(
            "select count(*) from pgmq.a_analysis where msg_id = $1", msg_id
        )
    )


@bounded(60)
async def test_stop_ends_the_loop_and_closes_its_connection(world, monkeypatch):
    """Shutdown: `stop` ends `run` within idle_sleep + margin, connection closed."""
    import asyncpg

    opened = []
    real_connect = asyncpg.connect

    async def recording_connect(*args, **kwargs):
        conn = await real_connect(*args, **kwargs)
        opened.append(conn)
        return conn

    monkeypatch.setattr("worker.main.asyncpg.connect", recording_connect)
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
    """A killed backend is logged and reconnected, and work continues."""
    import asyncpg

    opened = []
    real_connect = asyncpg.connect

    async def recording_connect(*args, **kwargs):
        conn = await real_connect(*args, **kwargs)
        opened.append(conn)
        return conn

    monkeypatch.setattr("worker.main.asyncpg.connect", recording_connect)
    op, tenant = world["op"], world["tenant"]
    await op.execute("select pgmq.purge_queue('analysis')")

    async with _loop():
        await _wait_for(lambda: _truthy(opened), "the loop to connect", timeout=10)
        pid = await opened[-1].fetchval("select pg_backend_pid()")
        await op.execute("select pg_terminate_backend($1)", pid)

        _, digest = await _enqueue(op, tenant, NOVEMBER_FILTERS)
        await _wait_fresh(op, tenant, "executive_dashboard", digest, timeout=60)
        assert len(opened) >= 2, "the loop reconnected instead of exiting"
