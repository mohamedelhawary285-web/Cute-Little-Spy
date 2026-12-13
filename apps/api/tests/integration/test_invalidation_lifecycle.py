"""Snapshot invalidation lifecycle (spec 010 T061) — DB-level smoke.

Freshness model (0025): stale_at NULL = fresh, stale_at set = stale/pending recompute;
stale_gen bumps on every invalidation. There is NO `status` column.

Runs inside a rolled-back transaction so it cannot delete or clobber shared state.
"""

from __future__ import annotations

import os
import uuid

import pytest

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)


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
