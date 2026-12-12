-- Migration 27 — spec 010 T014, T016, T017d, T017e and the T017b grants for
-- them. The pure and read-stamping halves of the analysis function set.
--
-- app.analysis_compute (T017/T017a/T017c) and the two aggregates are NOT here.
-- They dispatch to aggregates that read `v_approved_*`, which spec 005 has
-- designed but not yet delivered, and their re-enqueue needs a job queue that
-- does not exist in this database (no pgmq extension, no q_analysis, no jobs
-- table). Writing them now would produce a function that cannot run and
-- cannot be tested; they land with those upstreams.
--
-- All functions here are `set search_path = ''` with every reference
-- schema-qualified, following the foundation's convention.

-- ---------------------------------------------------------------------------
-- T014 — app.analysis_filter_hash: the SQL half of data-model.md §6.
-- ---------------------------------------------------------------------------
-- The canonical form is built BY HAND rather than by casting a jsonb to text,
-- and that is not a stylistic choice: jsonb's text output inserts a space
-- after every comma and colon (`'["a","b"]'::jsonb::text` is `["a", "b"]`),
-- which rule 3's "no whitespace" forbids, and jsonb does not preserve key
-- order, which rule 3 fixes exactly. Either would change the digest.
--
-- Every value is validated by casting it to its real type before rendering,
-- which is also what makes the hand-built string safe: a uuid, a date and an
-- enum label cannot carry a quote or a backslash, so no escaping is needed. A
-- malformed filter set is refused by the cast rather than hashed into a
-- plausible-looking digest.
--
-- The uuid casts normalize as well as validate: 'A1B2...' and 'a1b2...' are
-- the same id and MUST reach the same snapshot, so each is rendered through
-- uuid's canonical lower-case text form.
--
-- The ten-competitor ceiling of FR-012 is deliberately NOT enforced here.
-- data-model.md §6 rule 5 assigns it to the API, which refuses an eleventh
-- with `comparison_too_many_competitors` 422 before hashing and never
-- truncates; a raise here would duplicate that with no slug of its own in the
-- contract's §9 map.
create or replace function app.analysis_filter_hash(p_filters jsonb) returns text
language plpgsql immutable security invoker set search_path = '' as $fn$
declare
  v_ids       text;
  v_canonical text;
begin
  if p_filters is null or pg_catalog.jsonb_typeof(p_filters) <> 'object' then
    raise exception 'analysis_filter_hash: the filter set must be a JSON object';
  end if;
  if p_filters ? 'competitor_ids'
     and pg_catalog.jsonb_typeof(p_filters -> 'competitor_ids') <> 'array' then
    raise exception 'analysis_filter_hash: competitor_ids must be a JSON array';
  end if;

  -- Rule 1: sorted ascending as text, duplicates removed. {A,B} and {B,A} are
  -- the same question and must hit the same stored figure -- sorting makes
  -- that true by construction instead of by luck. Our own company is implicit
  -- (FR-001) and never appears, so listing it would let two identical
  -- questions hash differently.
  select coalesce(pg_catalog.string_agg('"' || q.c || '"', ',' order by q.c), '')
    into v_ids
    from (select distinct (e.v::uuid)::text as c
            from pg_catalog.jsonb_array_elements_text(
                   coalesce(p_filters -> 'competitor_ids', '[]'::jsonb)) as e(v)) q;

  -- Rule 3: the six keys in exactly this order, no whitespace, and a null
  -- WRITTEN rather than omitted -- `->>` yields SQL NULL for both an absent
  -- key and an explicit JSON null, so the two canonicalize identically, which
  -- is what 204_analysis_filter_hash asserts.
  v_canonical :=
       '{"competitor_ids":[' || v_ids || ']'
    || ',"granularity":"'
       || ((p_filters ->> 'granularity')::app.analysis_period_granularity)::text || '"'
    || ',"period_start":"' || ((p_filters ->> 'period_start')::date)::text || '"'
    || ',"region_id":'
       || coalesce('"' || ((p_filters ->> 'region_id')::uuid)::text || '"', 'null')
    || ',"product_category_id":'
       || coalesce('"' || ((p_filters ->> 'product_category_id')::uuid)::text || '"', 'null')
    || ',"project_id":'
       || coalesce('"' || ((p_filters ->> 'project_id')::uuid)::text || '"', 'null')
    || '}';

  -- Rule 4. pg_catalog.sha256 is the in-core digest and gives byte-identical
  -- output to pgcrypto's digest(..., 'sha256'); using it keeps this function
  -- free of an extension dependency and of any assumption about which schema
  -- pgcrypto was installed into, which matters under `search_path = ''`.
  return pg_catalog.encode(
           pg_catalog.sha256(pg_catalog.convert_to(v_canonical, 'UTF8')), 'hex');
end $fn$;

comment on function app.analysis_filter_hash(jsonb) is
  'sha256 hex of the canonical filter set (data-model.md section 6). Must agree '
  'byte for byte with py_core.domain.analysis.filter_hash.';

-- ---------------------------------------------------------------------------
-- T016 — app.analysis_period_bounds: FR-002a.
-- ---------------------------------------------------------------------------
-- "Whole calendar month" is meaningless without a timezone: in Asia/Riyadh,
-- 2026-01-01 00:00 local is 2025-12-31 21:00Z, so a UTC-resolved January
-- would both omit three hours of the tenant's January and include three hours
-- of its December. The range is half-open [start, end) so no instant belongs
-- to two periods.
create or replace function app.analysis_period_bounds(
  p_tenant_id   uuid,
  p_granularity app.analysis_period_granularity,
  p_period_start date
) returns tstzrange
language plpgsql stable security invoker set search_path = '' as $fn$
declare
  v_tz     text;
  v_unit   text;
  v_length interval;
begin
  select t.timezone into v_tz
    from public.tenants t where t.id = p_tenant_id;
  if v_tz is null then
    -- Either no such tenant, or none this caller may read: RLS applies here
    -- because this function is security invoker. Both are the same refusal
    -- from the caller's point of view, and neither may silently fall back to
    -- UTC -- that would answer a different question than the one asked.
    raise exception 'analysis_period_bounds: no readable tenant %', p_tenant_id
      using errcode = 'P0022';
  end if;

  -- The truncation unit and the period's LENGTH are not the same lookup, and
  -- conflating them is a trap: date_trunc accepts 'quarter', but the interval
  -- type has no quarter unit at all, so `interval '1 quarter'` is a syntax
  -- error (22007) rather than three months. They are mapped separately.
  v_unit := p_granularity::text;   -- 'month' | 'quarter' | 'year': all valid date_trunc units
  v_length := case p_granularity
                when 'month'   then interval '1 month'
                when 'quarter' then interval '3 months'
                when 'year'    then interval '1 year'
              end;

  -- The date must be the FIRST day of its period. Accepting any date inside
  -- the period would let 2026-01-17 and 2026-01-01 describe the same January
  -- through two different filter sets, and so two different digests and two
  -- stored copies of one figure (FR-023, FR-024).
  if p_period_start <> pg_catalog.date_trunc(v_unit, p_period_start::timestamp)::date then
    raise exception
      '% is not the first day of its %; use %',
      p_period_start, v_unit,
      pg_catalog.date_trunc(v_unit, p_period_start::timestamp)::date
      using errcode = 'P0022';
  end if;

  return pg_catalog.tstzrange(
           p_period_start::timestamp at time zone v_tz,
           (p_period_start::timestamp + v_length) at time zone v_tz,
           '[)');
end $fn$;

comment on function app.analysis_period_bounds(uuid, app.analysis_period_granularity, date) is
  'Resolves a period to a half-open instant range in the tenant timezone '
  '(FR-002a). Raises P0022 for a date that is not the period first day.';

-- ---------------------------------------------------------------------------
-- T017d — app.analysis_dep_pairs: what a view kind and filter set will read.
-- ---------------------------------------------------------------------------
-- Derived from the filter set alone and never from the data, which is what
-- lets app.analysis_compute write the dependency rows BEFORE running any
-- aggregate (T017c). "Never from the data" means never from which rows turned
-- out to be approved -- the answer must be knowable before the read, or the
-- register-before-read order buys nothing.
--
-- Both R1 views consume the same dimensions, because the executive KPIs are
-- derived from the same aggregates as the comparison (FR-017). They are
-- separated into per-company and tenant-wide pairs because that is the grain
-- at which invalidation can answer "does this snapshot care?" from a changed
-- row alone (research R4):
--
--   per company  company, product, product_feature, price, market_share, location
--   tenant-wide  fx_rate (a retroactive rate restates every converted figure)
--                feature  -- RESERVED, and currently INERT. Intended for a
--                  tenant-wide feature DICTIONARY, which does not exist:
--                  `public.features` is per-product and invalidates via the
--                  per-company `product_feature` dimension above. 0038's
--                  table->dimension map has no `feature` entry, so nothing
--                  can fire this row. Kept so the shape is ready, not because
--                  it does anything today. See A26.
--
-- NOTE -- our own company is absent here, necessarily: this function's
-- signature carries no tenant id, and our company is implicit in the filter
-- set (FR-001, data-model.md §6 rule 1) rather than listed. Emitting its pairs
-- is therefore app.analysis_compute's job at register time, where p_tenant_id
-- is in hand and `companies.kind = 'own'` is a single deterministic lookup
-- that does not depend on approval state. Without that step a change to our
-- own company would leave a snapshot that read it marked fresh, breaching
-- FR-025 -- so it is recorded as part of T017c rather than left implicit.
create or replace function app.analysis_dep_pairs(
  p_view_kind app.analysis_view_kind,
  p_filters   jsonb,
  out dimension  app.analysis_dimension,
  out company_id uuid
) returns setof record
language sql immutable security invoker set search_path = '' as $fn$
  select d.dimension, c.company_id
    from (select unnest(array[
                   'company', 'product', 'product_feature',
                   'price', 'market_share', 'location'
                 ]::app.analysis_dimension[]) as dimension) d
    cross join (select distinct (e.v::uuid) as company_id
                  from pg_catalog.jsonb_array_elements_text(
                         coalesce(p_filters -> 'competitor_ids', '[]'::jsonb)) as e(v)) c
  union all
  select d.dimension, null::uuid
    from (select unnest(array['feature', 'fx_rate']::app.analysis_dimension[]) as dimension) d;
$fn$;

comment on function app.analysis_dep_pairs(app.analysis_view_kind, jsonb) is
  'The (dimension, company_id) pairs a view kind and filter set will consume, '
  'from the filter set alone. Our own company is added by app.analysis_compute, '
  'which has the tenant id this signature does not.';

-- ---------------------------------------------------------------------------
-- T017e — app.analysis_touch_read: the only writer of last_read_at.
-- ---------------------------------------------------------------------------
-- FR-029's retention needs the timestamp on every served read, including a
-- 304. But §4 grants `authenticated` SELECT only and backs it with an
-- `update using (false)` deny policy, so a direct update from the request
-- connection is refused 42501 and would fail the read itself. This definer
-- function is the authorized write path, and it touches no other column.
--
-- It carries the same caller guard app.analysis_compute must (rule 1), for the
-- same reason: inside a definer function the effective role is the definer, so
-- RLS does not filter and p_tenant_id would otherwise be the caller's to
-- choose freely. The precedent is audit.write in 0009_foundation_audit.sql --
-- a definer function granted to `authenticated`, taking a tenant argument and
-- guarding itself: when there is an end user, the arguments stop being theirs
-- to choose.
--
-- The `auth.uid() is null` branch is the worker running as the service role,
-- which legitimately stamps for any tenant. It is not an anonymous-caller
-- hole: `anon` holds no EXECUTE on this function (granted below to
-- `authenticated` and `service_role` only), so a request with no session
-- cannot reach it at all, and PostgREST runs an unauthenticated request as
-- `anon` rather than with a null uid under `authenticated`.
--
-- The update is scoped by BOTH tenant_id and id. A snapshot id alone is never
-- enough: were it keyed on id only, a member of tenant A could stamp -- and by
-- the stamp's success or failure confirm the existence of -- tenant B's
-- snapshot, which is a cross-tenant oracle even though it discloses no figure.
create or replace function app.analysis_touch_read(
  p_tenant_id   uuid,
  p_snapshot_id uuid
) returns void
language plpgsql security definer set search_path = '' as $fn$
begin
  if auth.uid() is not null then
    if not app.has_role(p_tenant_id,
           array['owner','admin','analyst','viewer']::app.member_role[]) then
      raise exception 'analysis_touch_read: no analysis access in tenant %', p_tenant_id
        using errcode = '42501';
    end if;
  end if;

  update public.analysis_snapshots
     set last_read_at = now()
   where tenant_id = p_tenant_id
     and id = p_snapshot_id;
end $fn$;

comment on function app.analysis_touch_read(uuid, uuid) is
  'Sets analysis_snapshots.last_read_at and nothing else (FR-029). Definer, '
  'with the caller guard of contracts/sql-interface.md section 5 rule 1.';

-- ---------------------------------------------------------------------------
-- T017b — explicit function grants.
-- ---------------------------------------------------------------------------
-- CREATE FUNCTION grants EXECUTE to PUBLIC by default, and 0015's blanket
-- `revoke all on all functions in schema app from public` was a point-in-time
-- statement rather than a default privilege: it does not reach a function
-- created later. Each function created here is therefore revoked by name
-- (contract §5 rule 1a) and granted back only where it is needed.
revoke all on function app.analysis_filter_hash(jsonb) from public;
revoke all on function app.analysis_period_bounds(uuid, app.analysis_period_granularity, date) from public;
revoke all on function app.analysis_dep_pairs(app.analysis_view_kind, jsonb) from public;
revoke all on function app.analysis_touch_read(uuid, uuid) from public;

-- The API computes the digest in Python and resolves periods for display, and
-- the worker does both server-side; both are pure and disclose nothing.
grant execute on function app.analysis_filter_hash(jsonb)
  to authenticated, service_role;
grant execute on function app.analysis_period_bounds(uuid, app.analysis_period_granularity, date)
  to authenticated, service_role;

-- dep_pairs is reached from app.analysis_compute, which is definer and so runs
-- as the function owner; the worker may call it directly. No client role needs
-- it, so none is granted it (least privilege).
grant execute on function app.analysis_dep_pairs(app.analysis_view_kind, jsonb)
  to service_role;

-- touch_read is granted to authenticated only on the strength of its
-- in-function caller guard above.
grant execute on function app.analysis_touch_read(uuid, uuid)
  to authenticated, service_role;
