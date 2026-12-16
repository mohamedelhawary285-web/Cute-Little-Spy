"""Recompute failure keeps serving last-good (spec 010 T062) — DB-shape smoke.

Freshness model (0025): stale_at set = stale/pending recompute, but payload remains
servable (last-good). There is NO `status` column.

Runs inside a rolled-back transaction so it cannot delete or clobber shared state.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import _market_data_fixtures as md  # noqa: E402

ADMIN_DSN = os.environ.get(
    "SUPABASE_DB_URL", "postgresql://postgres:postgres@localhost:54322/postgres"
)
PERIOD = "2026-12-01"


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


# ---------------------------------------------------------------------------
# T062: the reader's half of a dead-letter, on BOTH routes.
#
# The producer half -- attempts exhausted -> pgmq.archive + the annotation --
# is `apps/worker/tests/integration/test_compute_analysis_worker.py`'s, because
# `worker` is not importable from the API's test root. Here the message is
# archived and annotated by the worker's own SQL, then the API is asked what a
# reader sees: state stale, the figures still there, compute_error beside them,
# and the job no longer pending but archived with its error.
# ---------------------------------------------------------------------------


@pytest.fixture
async def api(jwks):
    async with md.client(jwks) as ac:
        yield ac


@pytest.fixture
async def world(token_factory):
    async with md.world(token_factory) as w:
        yield w


async def _get(api, w, view: str) -> dict:
    path = (
        "/analysis/comparison"
        if view == "comparison"
        else "/analysis/dashboard/executive"
    )
    r = await api.get(
        path,
        headers=w["h"]["owner"],
        params={
            "competitor_ids": [str(w["refs"]["company"])],
            "granularity": "month",
            "period_start": PERIOD,
        },
    )
    assert r.status_code == 200, r.text
    return r.json()


async def _warm(op, tenant, view: str, filters: dict) -> None:
    await op.execute(
        "select app.analysis_compute($1, $2::app.analysis_view_kind, $3::jsonb)",
        tenant,
        view,
        json.dumps(filters),
    )


async def _snap(op, tenant, view: str):
    return await op.fetchrow(
        "select id, filter_hash, filters, stale_at, computed_at, payload,"
        " compute_failed_at, compute_error from public.analysis_snapshots"
        " where tenant_id = $1 and view_kind = $2::app.analysis_view_kind",
        tenant,
        view,
    )


async def _dead_letter(op, tenant, view: str, snap, detail: str) -> int:
    """Archive this question's pending message and stamp the error exactly as
    `worker.jobs.compute_analysis.handle_once` does on exhausted attempts."""
    msg_id = await op.fetchval(
        "select msg_id from pgmq.q_analysis"
        " where message ->> 'tenant_id' = $1"
        " and message ->> 'view_kind' = $2"
        " and message ->> 'filter_hash' = $3"
        " order by msg_id limit 1",
        str(tenant),
        view,
        snap["filter_hash"],
    )
    assert (
        msg_id is not None
    ), "a stale snapshot with no job would be the ADR-0014 defect"
    await op.execute("select pgmq.archive('analysis', $1::bigint)", msg_id)
    # asyncpg hands jsonb back as text on a connection with no codec.
    filters = (
        json.loads(snap["filters"])
        if isinstance(snap["filters"], str)
        else snap["filters"]
    )
    await op.execute(
        """
        update public.analysis_snapshots
           set compute_failed_at = now(), compute_error = $4
         where tenant_id = $1
           and view_kind = $2::app.analysis_view_kind
           and filter_hash = app.analysis_filter_hash($3::jsonb)
           and stale_at is not null
        """,
        tenant,
        view,
        json.dumps(filters),
        detail,
    )
    return msg_id


async def test_a_dead_lettered_recompute_answers_stale_with_figures_and_the_error(
    api,
    world,
):
    """FR-028/SC-011 on both screens: the figure keeps answering, and the
    failure is visible as a job status (archived, not pending) with its error."""
    w, op, tenant = world, world["op"], world["a"]
    published = {}
    for view in ("comparison", "executive_dashboard"):
        cold = await _get(api, w, view)
        await _warm(op, tenant, view, cold["filters"])
        published[view] = await _get(api, w, view)
        assert published[view]["state"] == "fresh"
        # The cold pass's own queued message would mask the approval's enqueue.
        await op.execute(
            "delete from pgmq.q_analysis where message ->> 'tenant_id' = $1"
            " and message ->> 'view_kind' = $2",
            str(tenant),
            view,
        )

    price = await op.fetchval(
        "insert into public.prices"
        " (tenant_id, product_id, amount, currency, effective_from, method, review_state)"
        " values ($1, $2, 20, 'SAR', '2026-12-05', 'manual', 'draft') returning id",
        tenant,
        w["refs"]["product"],
    )
    await op.execute(
        "update public.prices set review_state='approved' where id=$1", price
    )

    detail = "TimeoutError: aggregate exceeded its budget"
    archived = {}
    for view in ("comparison", "executive_dashboard"):
        snap = await _snap(op, tenant, view)
        assert (
            snap["stale_at"] is not None
        ), "the approval marks every consuming snapshot"
        archived[view] = await _dead_letter(op, tenant, view, snap, detail)
        row = await _snap(op, tenant, view)
        assert row["compute_failed_at"] is not None
        assert row["compute_error"] == detail
        assert row["stale_at"] is not None, "a dead-letter never clears staleness"
        assert (
            await op.fetchval(
                "select count(*) from pgmq.a_analysis where msg_id = $1",
                archived[view],
            )
            == 1
        ), "the job is archived (dead-lettered), not silently dropped"
        assert (
            await op.fetchval(
                "select count(*) from pgmq.q_analysis where msg_id = $1", archived[view]
            )
            == 0
        )

    served = await _get(api, w, "comparison")
    assert served["state"] == "stale"
    assert served["figures"] == published["comparison"]["figures"]
    assert served["computed_at"] == published["comparison"]["computed_at"]
    assert served["stale_since"] is not None
    assert served["compute_error"] == detail
    assert served["record_counts"] == published["comparison"]["record_counts"]

    dash = await _get(api, w, "executive_dashboard")
    assert dash["state"] == "stale"
    assert dash["figures"] == published["executive_dashboard"]["figures"]
    assert (
        dash["compute_error"] == detail
    ), "the dashboard envelope must carry the error the screen renders"
    freshness = dash["figures"]["data_freshness"]
    assert (
        freshness["recomputing"] is False
    ), "a dead-letter is a failure notice, not a spinner"
    assert (
        freshness["oldest_computed_at"]
        == published["executive_dashboard"]["figures"]["data_freshness"][
            "oldest_computed_at"
        ]
    )
