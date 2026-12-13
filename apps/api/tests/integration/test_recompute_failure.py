"""Recompute failure keeps serving last-good (spec 010 T062) — DB-shape smoke.

Freshness model (0025): stale_at set = stale/pending recompute, but payload remains
servable (last-good). There is NO `status` column.

Runs inside a rolled-back transaction so it cannot delete or clobber shared state.
"""

from __future__ import annotations

import json
import os

import pytest

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)


@pytest.mark.asyncio
async def test_pending_recompute_row_keeps_payload():
    import asyncpg

    conn = await asyncpg.connect(ADMIN_DSN, statement_cache_size=0)
    tr = conn.transaction()
    await tr.start()
    try:
        acme = await conn.fetchval("select id from public.tenants where slug='acme'")
        filt = (
            '{"competitor_ids":[],"granularity":"month","period_start":"2026-11-01",'
            '"region_id":null,"product_category_id":null,"project_id":null}'
        )
        fh = await conn.fetchval("select app.analysis_filter_hash($1::jsonb)", filt)
        await conn.execute(
            """
            insert into public.analysis_snapshots
              (tenant_id, view_kind, filter_hash, filters, project_id, payload, record_counts,
               computed_at, computed_ms, stale_at, stale_gen)
            values ($1, 'executive_dashboard', $2, $3::jsonb, null,
                    '{"kpis":{"sentinel":true}}'::jsonb, '{}'::jsonb, now(), 1, now(), 1)
            on conflict (tenant_id, view_kind, filter_hash) do update
              set stale_at = now(), stale_gen = public.analysis_snapshots.stale_gen + 1,
                  payload = '{"kpis":{"sentinel":true}}'::jsonb, record_counts = '{}'::jsonb
            """,
            acme,
            fh,
            filt,
        )
        row = await conn.fetchrow(
            "select stale_at, payload, stale_gen from public.analysis_snapshots where tenant_id=$1 and view_kind='executive_dashboard' and filter_hash=$2",
            acme,
            fh,
        )
        # stale (pending recompute) but last-good payload is still present/servable
        assert row["stale_at"] is not None
        assert row["payload"] is not None
        # asyncpg hands jsonb back as TEXT on a direct connection with no codec
        # registered, so the payload is decoded before it is indexed (a str would
        # index by character and TypeError, not KeyError). The isinstance guard
        # keeps the assertion honest if a jsonb codec is ever registered here.
        payload = (
            json.loads(row["payload"])
            if isinstance(row["payload"], str)
            else row["payload"]
        )
        assert payload["kpis"]["sentinel"] is True
    finally:
        # Roll back the whole transaction: preserves any pre-existing snapshot this
        # test may have overwritten and removes the inserted row.
        await tr.rollback()
        await conn.close()
