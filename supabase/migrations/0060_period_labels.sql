-- Migration 60 -- spec 015 T011: period labels (data-model.md §8, research R2).
--
-- A period is `YYYY`, `YYYY-Q1`..`YYYY-Q4` or `YYYY-01`..`YYYY-12` -- exactly the
-- labels app.analysis_comparison already matches. One function defines them,
-- and one trigger applies that definition to market_share and revenue.
--
-- A TRIGGER, not a CHECK, and that is load-bearing: existing rows whose label
-- does not fit must be left alone, still able to move through review, and
-- excluded from period figures (counted as unplaced_periods) instead. A CHECK
-- would refuse the next state transition of a legacy row. The trigger
-- validates INSERTs and CHANGES only.
--
-- Months are never added up into a quarter: a figure uses only records whose
-- label has the same granularity as the filter, which the aggregates already do
-- by matching the label the filter set implies.

-- ---------------------------------------------------------------------------
-- app.period_label_range -- the one definition of a label
-- ---------------------------------------------------------------------------
-- Returns the half-open date range the label spans, or null for anything else.
-- Immutable and invoker: it reads no table.
create or replace function app.period_label_range(p_label text) returns daterange
language plpgsql immutable security invoker set search_path = '' as $fn$
declare
  v_year   integer;
  v_start  date;
  v_length interval;
begin
  if p_label is null then
    return null;
  end if;

  if p_label ~ '^[0-9]{4}$' then
    v_year   := p_label::integer;
    -- Year 0000 is not a label: make_date(0, 1, 1) raises a date error, and
    -- the caller must answer null so the trigger raises its NAMED 23514.
    if v_year = 0 then
      return null;
    end if;
    v_start  := pg_catalog.make_date(v_year, 1, 1);
    v_length := interval '1 year';
  elsif p_label ~ '^[0-9]{4}-Q[1-4]$' then
    v_year   := pg_catalog.split_part(p_label, '-', 1)::integer;
    if v_year = 0 then
      return null;
    end if;
    v_start  := pg_catalog.make_date(
                  v_year,
                  (pg_catalog.ltrim(pg_catalog.split_part(p_label, '-', 2), 'Q')::integer - 1) * 3 + 1,
                  1);
    v_length := interval '3 months';
  elsif p_label ~ '^[0-9]{4}-(0[1-9]|1[0-2])$' then
    v_year   := pg_catalog.split_part(p_label, '-', 1)::integer;
    if v_year = 0 then
      return null;
    end if;
    v_start  := pg_catalog.make_date(
                  v_year, pg_catalog.split_part(p_label, '-', 2)::integer, 1);
    v_length := interval '1 month';
  else
    return null;
  end if;

  return pg_catalog.daterange(v_start, (v_start + v_length)::date, '[)');
end $fn$;

comment on function app.period_label_range(text) is
  'The half-open date range of a period label (YYYY, YYYY-Qn, YYYY-MM), or null '
  'for anything else (data-model.md section 8).';

-- ---------------------------------------------------------------------------
-- app.tg_period_label_valid -- the guard
-- ---------------------------------------------------------------------------
-- Invoker: it reads nothing, and reads only the row being written.
--
-- The 23514 and the constraint name are what the API maps: contracts/
-- sql-interface.md §4 names `*_period_label_chk` -> `period_label_invalid`.
-- `constraint` carries tg_table_name's prefix, so the same function serves
-- both tables.
--
-- An UPDATE that leaves the label unchanged returns immediately: the legacy
-- value must still move through review (data-model §8, the whole reason this
-- is a trigger). `before update of period` would fire even for `set period =
-- period`, so the check is on the VALUE, not on the statement.
create or replace function app.tg_period_label_valid() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
begin
  if tg_op = 'UPDATE' and new.period is not distinct from old.period then
    return new;
  end if;
  if new.period is not null and app.period_label_range(new.period) is null then
    raise exception '% is not a period label (YYYY, YYYY-Qn or YYYY-MM)', new.period
      using errcode = '23514',
            constraint = tg_table_name || '_period_label_chk';
  end if;
  return new;
end $fn$;

create trigger tg_market_share_period_label_valid
  before insert or update of period on public.market_share
  for each row execute function app.tg_period_label_valid();
create trigger tg_revenue_period_label_valid
  before insert or update of period on public.revenue
  for each row execute function app.tg_period_label_valid();

revoke all on function app.period_label_range(text) from public;
revoke all on function app.tg_period_label_valid() from public;
grant execute on function app.period_label_range(text) to authenticated, service_role;
