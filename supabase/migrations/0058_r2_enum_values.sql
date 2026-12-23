-- Migration 58 -- spec 015 T009: the R2 types and values (data-model.md §2).
--
-- Committed BEFORE anything uses them, and that is the whole reason this is a
-- migration of its own (research R6): Postgres forbids using a new enum value
-- in the same transaction that adds it, and Supabase runs each migration file
-- in one transaction. The next file (0059) may therefore reference these.
--
-- `app.reviewable_dimension` is deliberately NOT extended here (tasks.md T009:
-- "except the app.reviewable_dimension additions"). It is a domain, not an
-- enum, and each reviewable table's own migration registers its dimension
-- when the table lands -- 0063 for sales_estimates, 0064 for campaigns and
-- promotions -- so a dimension can never name a table that does not exist.

-- ---------------------------------------------------------------------------
-- Three new enum types
-- ---------------------------------------------------------------------------
-- How a figure was obtained: published by the company, our estimate, or
-- observed in the field. `revenue.basis` and `sales_estimates.basis` use it.
create type app.figure_basis as enum ('reported', 'estimated', 'observed');

-- The closed promotion vocabulary (data-model §7).
create type app.promotion_mechanic as enum ('discount', 'bundle', 'gift', 'other');
create type app.promotion_value_kind as enum ('percent', 'amount');

-- ---------------------------------------------------------------------------
-- app.analysis_view_kind -- the six R2 views
-- ---------------------------------------------------------------------------
-- One snapshot table discriminated by this value, not one table per view
-- (0024's own note). Each new view is a value rather than a migration plus
-- four RLS policies, an immutability trigger, grants and an RLS-coverage
-- allow-list entry.
alter type app.analysis_view_kind add value if not exists 'price_positioning';
alter type app.analysis_view_kind add value if not exists 'market_share';
alter type app.analysis_view_kind add value if not exists 'trends';
alter type app.analysis_view_kind add value if not exists 'branch_map';
alter type app.analysis_view_kind add value if not exists 'positioning_map';
alter type app.analysis_view_kind add value if not exists 'gaps';

-- ---------------------------------------------------------------------------
-- app.analysis_dimension -- the three new invalidation grains
-- ---------------------------------------------------------------------------
-- The grain at which a changed row can stale a snapshot (research R7): the
-- R2 views read revenue, headcount and review dates, so a change to any of
-- them must be able to mark exactly the snapshots that consumed it.
alter type app.analysis_dimension add value if not exists 'revenue';
alter type app.analysis_dimension add value if not exists 'headcount';
alter type app.analysis_dimension add value if not exists 'review';
