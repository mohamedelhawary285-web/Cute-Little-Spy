"""Snapshot invalidation lifecycle (spec 010 T061) — DB-level smoke.

Freshness model (0025): stale_at NULL = fresh, stale_at set = stale/pending recompute;
stale_gen bumps on every invalidation. There is NO `status` column.

Runs inside a rolled-back transaction so it cannot delete or clobber shared state.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
import uuid
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import _market_data_fixtures as md  # noqa: E402

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)
PERIOD = "2026-12-01"


@pytest.mark.asyncio
async def test_invalidate_marks_pending_and_enqueue_is_idempotent():
    import asyncpg

    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    tr = conn.transaction()
    await tr.start()
    try:
        acme = await conn.fetchval("select id from public.tenants where slug='acme'")
        # a fake current (fresh) snapshot row (scoped to this rolled-back tx)
        filt = (
            '{"competitor_ids":[],"granularity":"month","period_start":"2026-12-01",'
            '"region_id":null,"product_category_id":null,"project_id":null}'
        )
        fh = await conn.fetchval("select app.analysis_filter_hash($1::jsonb)", filt)
        snap_id = await conn.fetchval(
            """
            insert into public.analysis_snapshots
              (tenant_id, view_kind, filter_hash, filters, project_id, payload, record_counts,
               computed_at, computed_ms, stale_at, stale_gen)
            values ($1, 'executive_dashboard', $2, $3::jsonb, null,
                    '{"kpis":{}}'::jsonb, '{}'::jsonb, now(), 1, null, 0)
            on conflict (tenant_id, view_kind, filter_hash) do update
              set stale_at = null, stale_gen = 0, computed_at = now(),
                  payload = '{"kpis":{}}'::jsonb, record_counts = '{}'::jsonb
            returning id
            """,
            acme,
            fh,
            filt,
        )

        # register a dependency so the per-dimension invalidation can match it.
        company_id = uuid.uuid4()
        await conn.execute(
            """
            insert into public.analysis_snapshot_deps (tenant_id, snapshot_id, dimension, company_id)
            values ($1, $2, 'company', $3)
            on conflict do nothing
            """,
            acme,
            snap_id,
            company_id,
        )

        before = await conn.fetchrow(
            "select stale_at, stale_gen from public.analysis_snapshots where id=$1",
            snap_id,
        )
        assert before["stale_at"] is None

        # invalidate by dimension (matches the dep; bumps stale_gen, sets stale_at)
        n = await conn.fetchval(
            "select app.invalidate_analysis_snapshots($1,'company',$2)",
            acme,
            company_id,
        )
        assert isinstance(n, int)
        assert n >= 1

        row = await conn.fetchrow(
            "select stale_at, stale_gen from public.analysis_snapshots where id=$1",
            snap_id,
        )
        # freshness model: invalidation marks stale (stale_at set) and bumps stale_gen
        assert row["stale_at"] is not None
        assert row["stale_gen"] >= before["stale_gen"] + 1

        # enqueue twice -> one row (idempotent)
        await conn.execute(
            "select app.enqueue_analysis_recompute($1,'executive_dashboard'::app.analysis_view_kind,$2)",
            acme,
            fh,
        )
        await conn.execute(
            "select app.enqueue_analysis_recompute($1,'executive_dashboard'::app.analysis_view_kind,$2)",
            acme,
            fh,
        )
        # The queue is pgmq's own table (migration 0034) — there is no
        # public.analysis_recompute_queue. The message payload carries the
        # (tenant_id, view_kind, filter_hash) key, so the count is scoped to
        # THIS question rather than to the whole queue.
        count = await conn.fetchval(
            """
            select count(*)
              from pgmq.q_analysis q
             where q.message ->> 'tenant_id'   = $1
               and q.message ->> 'view_kind'   = $2
               and q.message ->> 'filter_hash' = $3
            """,
            str(acme),
            "executive_dashboard",
            fh,
        )
        assert int(count) == 1
    finally:
        # Roll back the whole transaction: removes inserted rows and preserves any
        # pre-existing snapshot/queue state this test may have overwritten.
        await tr.rollback()
        await conn.close()


# ---------------------------------------------------------------------------
# T061: the US12 acceptance scenarios through the real API and the real
# triggers. Each test gets its own tenant pair (md.world) so nothing depends
# on the shared seed, and everything is deleted afterwards.
#
# Scenario map: 1-3 below, 4 double delivery, 5 failed recompute, 6 concurrent
# approvals, 7 retention.
# ---------------------------------------------------------------------------


@pytest.fixture
async def api(jwks):
    async with md.client(jwks) as ac:
        yield ac


@pytest.fixture
async def world(token_factory):
    async with md.world(token_factory) as w:
        yield w


def _params(w, competitors: bool = True) -> dict:
    p: dict = {"granularity": "month", "period_start": PERIOD}
    if competitors:
        p["competitor_ids"] = [str(w["refs"]["company"])]
    return p


async def _comparison(api, w) -> dict:
    r = await api.get(
        "/analysis/comparison", headers=w["h"]["owner"], params=_params(w)
    )
    assert r.status_code == 200, r.text
    return r.json()


async def _dashboard(api, w) -> dict:
    r = await api.get(
        "/analysis/dashboard/executive",
        headers=w["h"]["owner"],
        params=_params(w, False),
    )
    assert r.status_code == 200, r.text
    return r.json()


async def _warm(op, tenant, view: str, filters: dict) -> None:
    """The warm pass the worker runs: publishes (clears stale_at)."""
    await op.execute(
        "select app.analysis_compute($1, $2::app.analysis_view_kind, $3::jsonb)",
        tenant,
        view,
        json.dumps(filters),
    )


async def _snap(op, tenant, view: str):
    return await op.fetchrow(
        "select id, filter_hash, stale_at, stale_gen, computed_at, payload,"
        " record_counts, compute_error from public.analysis_snapshots"
        " where tenant_id = $1 and view_kind = $2::app.analysis_view_kind"
        " order by computed_at desc, id limit 1",
        tenant,
        view,
    )


async def _pending(op, tenant, view: str, digest: str) -> int:
    return int(
        await op.fetchval(
            "select count(*) from pgmq.q_analysis"
            " where message ->> 'tenant_id' = $1"
            " and message ->> 'view_kind' = $2"
            " and message ->> 'filter_hash' = $3",
            str(tenant),
            view,
            digest,
        )
    )


async def _drain(op, tenant, digest: str) -> None:
    for msg_id in await op.fetch(
        "select msg_id from pgmq.q_analysis"
        " where message ->> 'tenant_id' = $1 and message ->> 'filter_hash' = $2",
        str(tenant),
        digest,
    ):
        await op.execute("select pgmq.delete('analysis', $1::bigint)", msg_id["msg_id"])


async def _new_price(op, w, amount: int) -> uuid.UUID:
    return await op.fetchval(
        "insert into public.prices"
        " (tenant_id, product_id, amount, currency, effective_from, method, review_state)"
        " values ($1, $2, $3, 'SAR', '2026-12-05', 'manual', 'draft') returning id",
        w["a"],
        w["refs"]["product"],
        amount,
    )


async def test_an_approval_marks_only_the_consuming_snapshot_and_keeps_the_last_good_figure(
    api,
    world,
):
    """US12 sc.1-3 + SC-006's 60-second target."""
    w, op, tenant = world, world["op"], world["a"]

    cold = await _comparison(api, w)  # registers, computes, stays stale
    await _warm(op, tenant, "comparison", cold["filters"])
    published = await _comparison(api, w)
    assert published["state"] == "fresh"

    # An unrelated snapshot: the dashboard with no competitors consumes only
    # tenant-wide dependencies, never the competitor's price.
    dash = await _dashboard(api, w)
    await _warm(op, tenant, "executive_dashboard", dash["filters"])
    dash_fresh = await _dashboard(api, w)
    assert dash_fresh["state"] == "fresh"

    before = await _snap(op, tenant, "comparison")
    dash_before = await _snap(op, tenant, "executive_dashboard")

    price = await _new_price(op, w, 20)
    approved_at = time.monotonic()
    await op.execute(
        "update public.prices set review_state = 'approved' where id = $1", price
    )

    after = await _snap(op, tenant, "comparison")
    assert after["stale_at"] is not None, "sc.1: the consuming snapshot is stale"
    assert after["stale_gen"] == before["stale_gen"] + 1
    assert (await _snap(op, tenant, "executive_dashboard"))[
        "stale_at"
    ] is None, "sc.1: a snapshot that did not consume the record is untouched"
    assert (await _snap(op, tenant, "executive_dashboard"))["stale_gen"] == dash_before[
        "stale_gen"
    ]

    # sc.2: still answers, with the last computed value, its own as-of and a
    # stale marker -- never an error or a blank.
    served = await _comparison(api, w)
    assert served["state"] == "stale"
    assert served["figures"] == published["figures"]
    assert served["computed_at"] == published["computed_at"]
    assert served["stale_since"] is not None

    # sc.3: the recomputation returns the new value, a new as-of, fresh.
    await _warm(op, tenant, "comparison", served["filters"])
    final = await _comparison(api, w)
    assert final["state"] == "fresh"
    assert final["computed_at"] != published["computed_at"]
    assert final["figures"]["prices"][str(w["refs"]["company"])]["records"] == 2
    assert (
        time.monotonic() - approved_at < 60
    ), "SC-006: 60 seconds from approval to fresh"


async def test_double_delivery_does_not_double_count(api, world):
    """US12 sc.4: the same recomputation delivered twice stores one aggregate."""
    w, op, tenant = world, world["op"], world["a"]
    first = await _comparison(api, w)
    await _warm(op, tenant, "comparison", first["filters"])
    before = await _snap(op, tenant, "comparison")

    await _warm(op, tenant, "comparison", first["filters"])
    after = await _snap(op, tenant, "comparison")

    assert after["payload"] == before["payload"]
    assert after["record_counts"] == before["record_counts"]
    assert after["stale_gen"] == before["stale_gen"]
    assert after["stale_at"] is None
    assert (await _comparison(api, w))["figures"]["prices"][str(w["refs"]["company"])][
        "records"
    ] == 1


async def test_a_failed_recompute_keeps_figures_and_exposes_the_error(api, world):
    """US12 sc.5's reader half; T062 proves the dead-letter that writes it."""
    w, op, tenant = world, world["op"], world["a"]
    first = await _comparison(api, w)
    await _warm(op, tenant, "comparison", first["filters"])
    published = await _comparison(api, w)
    assert published["state"] == "fresh"

    await op.execute(
        "update public.analysis_snapshots"
        " set stale_at = now(), compute_failed_at = now(),"
        "     compute_error = 'TimeoutError: aggregate exceeded its budget'"
        " where tenant_id = $1 and view_kind = 'comparison'",
        tenant,
    )
    served = await _comparison(api, w)
    assert served["state"] == "stale"
    assert (
        served["figures"] == published["figures"]
    ), "the last good value is still served"
    assert served["compute_error"] == "TimeoutError: aggregate exceeded its budget"


async def test_concurrent_approvals_collapse_to_one_recomputation(api, world):
    """US12 sc.6: both approvals land on one stale generation and one job."""
    import asyncpg

    w, op, tenant = world, world["op"], world["a"]
    first = await _comparison(api, w)
    await _warm(op, tenant, "comparison", first["filters"])
    before = await _snap(op, tenant, "comparison")
    await _drain(op, tenant, before["filter_hash"])

    one, two = await _new_price(op, w, 20), await _new_price(op, w, 30)
    other = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    try:
        # Two transactions; the trigger's `for update` serialises them on the
        # snapshot row, so the second sees stale_at already set.
        await asyncio.gather(
            op.execute(
                "update public.prices set review_state='approved' where id=$1", one
            ),
            other.execute(
                "update public.prices set review_state='approved' where id=$1", two
            ),
        )
    finally:
        await other.close()

    after = await _snap(op, tenant, "comparison")
    assert after["stale_at"] is not None
    assert (
        after["stale_gen"] == before["stale_gen"] + 2
    ), "stale once per approval, not once total"
    assert (
        await _pending(op, tenant, "comparison", before["filter_hash"]) == 1
    ), "one recomputation for both approvals"

    await _warm(op, tenant, "comparison", first["filters"])
    final = await _comparison(api, w)
    assert final["state"] == "fresh"
    assert (
        final["figures"]["prices"][str(w["refs"]["company"])]["records"] == 3
    ), "the one recomputation reflects both approvals"


async def test_retention_removes_an_unread_snapshot_and_the_next_request_recomputes(
    api,
    world,
):
    """US12 sc.7, run in a rolled-back transaction: the sweep deletes the row,
    and the next request for that filter set computes it again."""
    w, op, tenant = world, world["op"], world["a"]
    first = await _comparison(api, w)
    await _warm(op, tenant, "comparison", first["filters"])
    snap = await _snap(op, tenant, "comparison")

    tr = op.transaction()
    await tr.start()
    try:
        await op.execute(
            "update public.analysis_snapshots"
            " set last_read_at = now() - interval '31 days' where id = $1",
            snap["id"],
        )
        await op.execute("select app.analysis_snapshot_retention()")
        assert (
            await op.fetchval(
                "select count(*) from public.analysis_snapshots where id = $1",
                snap["id"],
            )
            == 0
        ), "an unread snapshot past the retention window is removed"

        # The next request for the same filter set: no row, so it computes.
        await op.execute(
            "select app.analysis_compute($1, 'comparison', $2::jsonb)",
            tenant,
            json.dumps(first["filters"]),
        )
        assert (
            await op.fetchval(
                "select count(*) from public.analysis_snapshots"
                " where tenant_id = $1 and view_kind = 'comparison'",
                tenant,
            )
            == 1
        )
    finally:
        await tr.rollback()
