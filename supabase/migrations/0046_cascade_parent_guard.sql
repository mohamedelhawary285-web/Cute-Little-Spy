-- 0046_cascade_parent_guard.sql
--
-- Closes the cascade bypass recorded as spec 005 T038.
--
-- `app.tg_reviewed_row_lock()` (0030, widened to approved rows by 0045) refuses
-- a client-session UPDATE or DELETE of a row that is under review or approved.
-- It does not hold against an `ON DELETE CASCADE`. PostgreSQL executes a
-- referential action as the **referencing table's owner**, so inside the
-- cascaded delete `current_user` is the table owner, which does hold UPDATE on
-- `review_state`; `app.review_writer_context()` therefore returns true and the
-- lock permits the delete. Measured on PG 17.12 with a probe trigger: an
-- Analyst deleted a DRAFT company and the cascade destroyed its APPROVED
-- market_share child -- no Owner/Admin gate, no reason, no audit entry.
--
-- Not a regression from 0045: the same probe with a SUBMITTED child, a state
-- 0030 has guarded since spec 005 landed, is destroyed too. 0045 inherited a
-- porous guard. `480_approved_row_lock.sql` could not catch it because the
-- draft row in its no-widening assertion has no children.
--
-- WHY THE GUARD IS AT THE PARENT. The bypass has exactly one entry point: a
-- client-initiated delete of a parent row. At that moment the cascade has not
-- begun, `current_user` is still the client, and the existing discriminator
-- works correctly -- so the parent is the one place where the client's identity
-- is still visible. The alternative is to make the discriminator itself
-- unforgeable: require the privilege AND a transaction-local intent marker that
-- only the controlled path sets, so a cascade, holding the privilege but not
-- the marker, is refused. That closes the class rather than this instance, but
-- it redefines `app.review_writer_context` and every caller and test that
-- depends on it -- including an assertion that the owner IS a writer context
-- with no marker set. Both options are recorded on T038; this is the
-- containment step, chosen deliberately for being additive.
--
-- The pairs below are derived from the FK catalog at migration time, not
-- hand-listed, so this cannot drift from the schema as written today;
-- `490_cascade_parent_guard.sql` assertion 10 fails if a cascade FK is added
-- later without a guard.

create or replace function app.tg_reviewed_child_lock() returns trigger
language plpgsql security invoker set search_path = '' as $fn$
declare
  v_spec  text;
  v_child text;
  v_col   text;
  v_found boolean;
begin
  -- Each argument is 'child_table:referencing_column'. Every cascade FK into a
  -- reviewable table is (tenant_id, X) -> (tenant_id, id), so the tenant stays
  -- on the same side of the join and X is the only varying part.
  foreach v_spec in array tg_argv loop
    v_child := pg_catalog.split_part(v_spec, ':', 1);
    v_col   := pg_catalog.split_part(v_spec, ':', 2);

    -- The privilege is checked against the CHILD, not the parent. Two reasons:
    -- the child is the table whose rows would actually be destroyed, and
    -- `regions` carries no `review_state` of its own, so asking
    -- has_column_privilege about the parent would raise undefined_column.
    if app.review_writer_context(
         ('public.' || pg_catalog.quote_ident(v_child))::regclass) then
      continue;
    end if;

    execute pg_catalog.format(
      'select exists (select 1 from public.%I c
                       where c.tenant_id = $1 and c.%I = $2
                         and c.review_state in
                             (''submitted'', ''under_review'',
                              ''resubmitted'', ''approved''))',
      v_child, v_col)
      into v_found using old.tenant_id, old.id;

    -- `rejected` is deliberately absent, as is `draft`. A rejected record is
    -- terminal but not protected, and if it were listed here it would pin its
    -- parent permanently -- 490 assertion 8 holds that line.
    if v_found then
      raise exception
        'deleting %.% would cascade to public.% rows that are under review or '
        'approved, which cannot be destroyed from a client session; resolve or '
        'reopen those records first, or use app.edit_approved_record, which '
        'applies the tenant approved_edit_policy, requires a reason and writes '
        'the audit entry (spec 005 FR-009/FR-010, T038)',
        tg_table_schema, tg_table_name, v_child
        using errcode = '42501';
    end if;
  end loop;

  return old;
end $fn$;

comment on function app.tg_reviewed_child_lock() is
  'BEFORE DELETE guard on a parent whose ON DELETE CASCADE children carry '
  'review_state. Refuses the parent delete from a client session when any such '
  'child is submitted, under_review, resubmitted or approved. Exists because a '
  'referential action runs as the referencing table owner, so the per-row lock '
  'app.tg_reviewed_row_lock() sees a privileged current_user and permits the '
  'cascaded delete (spec 005 T038). Children are passed as trigger arguments '
  'of the form child_table:referencing_column.';

-- `create function` grants EXECUTE to PUBLIC, so a new function in `app` is
-- reachable by `anon` until revoked -- `010_grants.sql` assertion 6 enforces
-- that and caught this. 0045 did not need the revoke because it only REPLACED
-- a function, and `create or replace` preserves the grants 0030 had already
-- set. A trigger function invoked outside a trigger context errors out, so the
-- exposure was slim, but the invariant is the point: nothing in `app` is
-- callable by an unauthenticated role.
revoke all on function app.tg_reviewed_child_lock() from public;

do $do$
declare
  r record;
  v_trigger text;
begin
  for r in
    select tgt.relname as parent,
           pg_catalog.string_agg(
             pg_catalog.quote_literal(src.relname || ':' || x.childcol),
             ', ' order by src.relname, x.childcol) as args
      from pg_constraint con
      join pg_class src on src.oid = con.conrelid
      join pg_class tgt on tgt.oid = con.confrelid
      cross join lateral (
        -- Exactly one referencing column other than tenant_id. If a future FK
        -- breaks that shape this subquery raises cardinality_violation and the
        -- migration fails loudly rather than installing a half-guard.
        select a.attname as childcol
          from unnest(con.conkey) u(att)
          join pg_attribute a
            on a.attrelid = con.conrelid and a.attnum = u.att
         where a.attname <> 'tenant_id'
      ) x
     where con.contype = 'f'
       and con.confdeltype = 'c'
       and tgt.relname <> 'tenants'   -- no client holds delete on tenants
       and exists (select 1 from pg_attribute ra
                    where ra.attrelid = con.conrelid
                      and ra.attname = 'review_state' and ra.attnum > 0)
     group by tgt.relname
  loop
    v_trigger := pg_catalog.format('tg_%s_reviewed_child_lock', r.parent);
    execute pg_catalog.format(
      'drop trigger if exists %I on public.%I', v_trigger, r.parent);
    -- Sorts before tg_<parent>_reviewed_row_lock, so when a parent is itself
    -- protected AND has protected children this message arrives first. Both
    -- refuse with 42501, so the order changes only which reason is reported.
    execute pg_catalog.format(
      'create trigger %I before delete on public.%I for each row '
      'execute function app.tg_reviewed_child_lock(%s)',
      v_trigger, r.parent, r.args);
    raise notice 'parent guard on public.% covering %', r.parent, r.args;
  end loop;
end $do$;
