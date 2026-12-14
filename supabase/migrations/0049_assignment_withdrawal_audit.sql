-- 0049 — audit every assignment withdrawn by a role change (spec 001 T067,
-- FR-036a, FR-039, D51).
--
-- D51 specifies `app.tg_withdraw_assignments_on_role_change` as "withdraws
-- live scope on re-role away from Field Supervisor, AUDITING EACH
-- WITHDRAWAL". Migration 0007 shipped the withdrawal and not the audit: a
-- supervisor re-roled to Viewer lost every assignment with no trace in the
-- tenant's audit trail, so FR-039's "every change to an assignment writes one
-- audit entry" had a silent path. Found by `supabase/tests/120_assignment_
-- integrity.sql`, written first and failing 3 of 9 against 0007's body.
--
-- Forward-only: 0007 is on `main`, so its body is replaced here under the same
-- name. `create or replace` keeps the function's ACL (no EXECUTE for any
-- client) and the trigger binding, both of which 0007 established.
--
-- The audit row goes through `audit.write`, the one sanctioned insert path.
-- This trigger runs as its definer, but `audit.write` resolves the caller from
-- the effective role (0040), so a client's role change is attributed to that
-- client (actor_type 'user', actor = auth.uid()), and an operator's to no one —
-- the same attribution every other audited write receives.

create or replace function app.tg_withdraw_assignments_on_role_change() returns trigger
language plpgsql security definer set search_path = '' as $fn$
declare v_id uuid;
begin
  if old.role = 'field_supervisor' and new.role <> 'field_supervisor' then
    for v_id in
      update public.user_assignments
         set revoked_at = pg_catalog.now()
       where tenant_id = old.tenant_id
         and user_id   = old.user_id
         and revoked_at is null
      returning id
    loop
      perform audit.write(
        old.tenant_id, 'assignment.revoked', 'user_assignment', v_id,
        pg_catalog.jsonb_build_object(
          'reason',    'role_changed',
          'user_id',   old.user_id,
          'from_role', old.role,
          'to_role',   new.role));
    end loop;
  end if;
  return new;
end $fn$;
