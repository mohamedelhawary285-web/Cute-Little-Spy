-- Migration 24 — spec 010 T008: the three analysis enum types.
-- Fields per data-model.md §2.

-- One snapshot table discriminated by this value, not one table per view
-- (research R1). R2 adds four more values -- price positioning, market share,
-- trends, locations map -- and each is then an enum value rather than a
-- migration plus four RLS policies, an immutability trigger, its own grants
-- and its own entry in 020_rls_coverage's allow-lists.
create type app.analysis_view_kind as enum ('comparison', 'executive_dashboard');

-- The whole of FR-002a: three granularities, no custom range and no rolling
-- window. That closed set is what keeps the reachable filter-set space small
-- enough for snapshot reuse to be worth having (research R2).
create type app.analysis_period_granularity as enum ('month', 'quarter', 'year');

-- The invalidation grain (research R4). It lists only the dimensions an R1
-- figure actually consumes -- not all eleven of spec 004 -- so a change to,
-- say, headcount cannot mark a snapshot stale that never read it. 'fx_rate' is
-- here because a retroactive rate change restates every base-currency figure,
-- and it is the canonical tenant-wide dependency: its rows belong to the
-- tenant, not to a company, so analysis_snapshot_deps.company_id is null for
-- it.
create type app.analysis_dimension as enum (
  'company', 'product', 'feature', 'product_feature',
  'price', 'market_share', 'location', 'fx_rate'
);
