-- Migration 15 — spec 004 M1 (T004): the review_state enum TYPE and the two
-- shared guard functions every market-data table attaches, plus the generic
-- audit trigger function that makes the per-table trigger (FR-007) the sole
-- audit writer.
--
-- Type only: the transition semantics, app.transition_record() and the
-- v_approved_* views are spec 005. The method guard is what keeps unverifiable
-- mapped/ai provenance out of the tables while `uploads` does not exist; it is
-- dropped by the spec 006 migration that adds the tenant-matched FK.

create type app.review_state as enum
  ('draft','submitted','under_review','correction_requested','resubmitted','approved','rejected');

-- FR-006: no client may move a row out of draft until spec 005's transition
-- function takes over. The column is also withheld from every client write
-- grant; this guard is the defence-in-depth layer behind that.
create or replace function app.tg_review_state_draft_only() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
begin
  if new.review_state <> 'draft' then
    raise exception 'review_state is not writable by clients in spec 004'
      using errcode = 'P0009';
  end if;
  return new;
end $fn$;

-- Provenance integrity while `uploads` does not exist: a non-null
-- source_upload_id would prove nothing (no FK to validate it against), so any
-- method other than 'manual' is refused outright. P0010
-- provenance_method_not_yet_supported (422) per contracts/sql-interface.md §5.
create or replace function app.tg_method_manual_only() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
begin
  if new.method <> 'manual' then
    raise exception 'provenance method not yet supported'
      using errcode = 'P0010';
  end if;
  return new;
end $fn$;

-- FR-007: the per-table database trigger is the SOLE audit writer for every
-- write path — API service, security-definer function and a direct database
-- write by an authorized role alike. Each create/edit/delete records exactly
-- one audit row in the same transaction as the change; if the audit row write
-- fails, the data change rolls back with it. The CRUD service does NOT call
-- audit.write, so no path can produce a duplicate row or skip the audit.
--
-- SECURITY DEFINER so the audit row is written with the function owner's
-- rights (audit_log denies insert to every client role by policy and grant —
-- an end user must never hold a direct insert path into the trail), while
-- auth.uid() still resolves to the caller inside audit.write, attributing the
-- row to whoever made the change.
create or replace function app.tg_market_data_audit() returns trigger
language plpgsql security definer set search_path = '' as $fn$
declare
  v_action text;
begin
  -- The same cascade exemption as app.tg_audit_log_append_only in migration
  -- 0009, but NOT the same test -- see below. Deleting a tenant cascades into
  -- every table here, and auditing those rows is not merely pointless but
  -- impossible: audit_log.tenant_id itself references tenants ON DELETE
  -- CASCADE, so the insert's own RI check finds no parent and raises 23503,
  -- aborting the whole tenant delete. (With an end user it fails earlier still,
  -- at audit.write's membership guard, the memberships having cascaded too.)
  --
  -- 0009's `pg_trigger_depth() > 1` conjunct is deliberately absent, because it
  -- does not hold for THIS trigger. 0009's is a BEFORE trigger, which runs
  -- inside the RI cascade's own statement and so observes depth 2. Every
  -- market-data audit trigger is an AFTER ROW trigger, and an AFTER ROW event
  -- raised by a cascaded delete is queued onto the OUTER statement and fired
  -- once the RI trigger has already returned -- so it observes depth 1, exactly
  -- as a caller's own `delete from public.companies` does. The depth test
  -- therefore cannot tell the two apart here, and including it made the
  -- exemption dead code: the tenant delete of 310_market_data_audit.sql aborted
  -- with 23503.
  --
  -- The missing-tenant test alone is the exact discriminator, and needs no
  -- help. tenant_id is a foreign key to tenants, so a caller-issued delete can
  -- only ever see its tenant present; an absent tenant means that tenant is
  -- being destroyed and nothing else. An ordinary cascade WITHIN a live tenant
  -- -- companies -> products -> prices -- keeps its full audit trail.
  if tg_op = 'DELETE'
     and not exists (select 1 from public.tenants t where t.id = old.tenant_id) then
    return old;
  end if;

  v_action := case tg_op
    when 'INSERT' then 'market_data.created'
    when 'UPDATE' then 'market_data.updated'
    when 'DELETE' then 'market_data.deleted'
  end;
  if tg_op = 'DELETE' then
    perform audit.write(old.tenant_id, v_action, tg_table_name, old.id);
    return old;
  end if;
  perform audit.write(new.tenant_id, v_action, tg_table_name, new.id);
  return new;
end $fn$;

-- As in migration 1's note: PUBLIC's default EXECUTE is revoked explicitly;
-- trigger functions need no grant at all (Postgres does not check EXECUTE on a
-- function invoked by a trigger).
revoke all on all functions in schema app from public;
