-- 0051 — auto-approval settings are written by an Owner, through one audited
-- definer path (spec 005 T004 / T015, FR-011).
--
-- spec 005 contracts/sql-interface.md §1: the `auto_approve_*` settings are
-- "writable only by the Owner route (grants to `authenticated` withheld; the
-- definer service path writes them)". What shipped was the opposite: 0005
-- granted UPDATE on `auto_approve_enabled` and `ai_confidence_threshold` to
-- `authenticated`, 0028 did the same for `auto_approve_dimensions`, and
-- `tenants_update` admits Owner AND Admin. So an Admin could switch
-- auto-approval on by a direct UPDATE, with no audit entry — FR-011 ("disabled
-- … until a Company Owner enables it, the enabling itself being audited") and
-- US4 scenario 4 ("a non-Owner attempts to enable auto-approval → refused")
-- both broken at the data layer. Found by `supabase/tests/400_review_settings.sql`,
-- written first and failing 13 of 20.
--
-- Three changes:
--   1. The three columns lose their client UPDATE grant. Reads are unchanged.
--   2. `app.set_auto_approval(...)`, security definer: Owner only (the
--      service role, for trusted execution), one `tenant.auto_approval_changed`
--      audit row per call that changes anything, in the same transaction.
--      A NULL argument leaves that setting as it is, so a caller can toggle
--      the flag without restating the rest.
--   3. A CHECK on `auto_approve_dimensions`: only reviewable dimension names,
--      no NULL element. 0047's `app.try_auto_approve` records the hole in its
--      own comment — `array[null]` stored fine and, through SQL's NULL logic,
--      made an UNLISTED dimension eligible — and guarded it in the reader only.
--      The constraint closes it where the value is written. Every existing row
--      holds '{}', so it validates in place.
--
-- `ai_confidence_threshold` keeps spec 001's NOT NULL default 0.90 (0005,
-- on `main`); 0028 records why 005 did not re-add it as nullable.

-- 1. -------------------------------------------------------------------------
revoke update (auto_approve_enabled, ai_confidence_threshold, auto_approve_dimensions)
  on public.tenants from authenticated;

-- 3. -------------------------------------------------------------------------
alter table public.tenants
  add constraint tenants_auto_approve_dimensions_valid check (
    pg_catalog.array_position(auto_approve_dimensions, null) is null
    -- The cast applies `app.reviewable_dimension`'s own CHECK to every
    -- element (0029), so the domain stays the one list of dimensions and a
    -- dimension added to it later is accepted here with no second edit.
    and (auto_approve_dimensions::app.reviewable_dimension[]) is not null);

-- 2. -------------------------------------------------------------------------
create or replace function app.set_auto_approval(
  p_tenant     uuid,
  p_enabled    boolean,
  p_threshold  numeric,
  p_dimensions text[]
) returns void
language plpgsql volatile security definer set search_path = '' as $fn$
declare
  v_before jsonb;
  v_after  jsonb;
  v_dims   text[];
begin
  if p_tenant is null then
    raise exception 'set_auto_approval requires a tenant' using errcode = '22004';
  end if;

  -- FR-011: a Company Owner's decision. Keyed on the role like every other
  -- definer guard since 0040: a client session must be an Owner of an ACTIVE
  -- tenant (has_role goes through is_member); only trusted execution is exempt.
  if not app.is_trusted_execution()
     and not app.has_role(p_tenant, array['owner']::app.member_role[]) then
    raise exception 'set_auto_approval: only an owner may change auto-approval'
      using errcode = '42501';
  end if;

  -- Sorted and de-duplicated, so the stored list — and the audit row's
  -- before/after — does not depend on the order a client happened to send.
  if p_dimensions is not null then
    select coalesce(pg_catalog.array_agg(distinct d order by d), '{}')
      into v_dims from pg_catalog.unnest(p_dimensions) d;
  end if;

  select pg_catalog.jsonb_build_object(
           'auto_approve_enabled',    t.auto_approve_enabled,
           'ai_confidence_threshold', t.ai_confidence_threshold,
           'auto_approve_dimensions', t.auto_approve_dimensions)
    into v_before
    from public.tenants t where t.id = p_tenant
     for update;
  if v_before is null then
    raise exception 'set_auto_approval: no such tenant' using errcode = '42501';
  end if;

  update public.tenants t
     set auto_approve_enabled    = coalesce(p_enabled,   t.auto_approve_enabled),
         ai_confidence_threshold = coalesce(p_threshold, t.ai_confidence_threshold),
         auto_approve_dimensions = coalesce(v_dims,      t.auto_approve_dimensions)
   where t.id = p_tenant
  returning pg_catalog.jsonb_build_object(
              'auto_approve_enabled',    t.auto_approve_enabled,
              'ai_confidence_threshold', t.ai_confidence_threshold,
              'auto_approve_dimensions', t.auto_approve_dimensions)
    into v_after;

  -- One audit row per change, as its own action (005 http-api.md, PATCH
  -- /tenant). A call that changes nothing writes nothing.
  if v_after is distinct from v_before then
    perform audit.write(p_tenant, 'tenant.auto_approval_changed', 'tenant', p_tenant,
                        pg_catalog.jsonb_build_object('before', v_before, 'after', v_after));
  end if;
end $fn$;

revoke all on function app.set_auto_approval(uuid, boolean, numeric, text[]) from public;
grant execute on function app.set_auto_approval(uuid, boolean, numeric, text[])
  to authenticated, service_role;

comment on function app.set_auto_approval(uuid, boolean, numeric, text[]) is
  'FR-011: the one write path for the auto-approval settings. Owner only '
  '(trusted execution exempt); a NULL argument leaves that setting unchanged; '
  'writes one tenant.auto_approval_changed audit row when anything changes.';
