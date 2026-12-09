-- Migration 13 — P0.3g Security events (new, RD-02) — FR-046, FR-047, FR-048
--
-- An operator-side record that an attempt to cross a tenant boundary or exceed
-- an assigned scope was refused. Deliberately NOT part of any tenant's audit
-- trail (FR-048): the tenant whose boundary was probed has no business being
-- told, and the tenant that did the probing must not be able to erase it.
--
-- Thresholds, alert routing and retention belong to spec `014`. This migration
-- guarantees only that the signal exists and is complete at the moment of
-- refusal.

create table public.security_events (
  id               bigint generated always as identity primary key,
  -- Null when the caller was unauthenticated. ON DELETE RESTRICT for the same
  -- reason as the audit tables: the record must stay attributable (RD-03).
  actor_id         uuid null references auth.users(id) on delete restrict,
  -- No foreign key, and deliberately NOT named `tenant_id`.
  --
  -- Both choices are load-bearing. A foreign key would reject exactly the event
  -- most worth keeping: a probe at a tenant identifier that was never issued
  -- (FR-047 with FR-010). And naming the column `tenant_id` would make this
  -- table look tenant-owned to the catalogue guard and to every reader, which
  -- would invite a `tenant_id`-based RLS policy onto a table that must never
  -- have one.
  target_tenant_id uuid null,
  kind             text not null check (kind in ('cross_tenant_read','cross_tenant_write',
                                                 'out_of_scope','not_a_member','role_refused')),
  route            text null,
  method           text null check (method is null or method in
                     ('GET','HEAD','POST','PUT','PATCH','DELETE','OPTIONS')),
  entity_type      text null,
  entity_id        uuid null,
  ip               inet null,
  request_id       text null,
  created_at       timestamptz not null default now()
);
create index security_events_created_idx     on public.security_events (created_at desc);
create index security_events_actor_idx       on public.security_events (actor_id, created_at desc);
create index security_events_target_idx      on public.security_events (target_tenant_id, created_at desc);
create index security_events_kind_idx        on public.security_events (kind, created_at desc);

-- Append-only three ways, as for the audit tables (FR-040's shape).
-- Layer 1: select is the only grant.
grant select on public.security_events to authenticated;
-- TRUNCATE for the same reason as the audit tables in migration 9: a separate
-- privilege, granted by Supabase's default ACL, that fires no row trigger.
revoke insert, update, delete, truncate on public.security_events from authenticated, service_role, anon;

-- Layer 2: RLS with the four policies. `select` is platform admins ALONE — there
-- is no membership that could confer a right to read these.
alter table public.security_events enable row level security;
create policy security_events_select on public.security_events for select to authenticated
  using (app.is_platform_admin());
create policy security_events_insert on public.security_events for insert to authenticated with check (false);
create policy security_events_update on public.security_events for update to authenticated using (false);
create policy security_events_delete on public.security_events for delete to authenticated using (false);

-- Layer 3: the trigger, on update and delete only.
create trigger tg_security_events_append_only
  before update or delete on public.security_events
  for each row execute function app.tg_append_only();

-- ---------------------------------------------------------------------------
-- audit.write_security_event — the only insert path
-- ---------------------------------------------------------------------------
-- The API calls this AFTER the response is determined, in its own short
-- transaction, never inside the caller's — which may be rolled back. Two
-- consequences the caller must preserve (FR-049):
--   * recording a refusal cannot change the refusal, and
--   * the write is off the response path, so a refused call is not made
--     distinguishable from an accepted one by timing.
-- The parameter order and names are the frozen ones from
-- `contracts/sql-interface.md` section 2. This function had been written with a
-- different order (kind first, actor last), which the API would have been coded
-- against and which no test would have caught, since every call here uses
-- positional arguments.
create or replace function audit.write_security_event(
  p_actor            uuid,
  p_target_tenant    uuid,
  p_kind             text,
  p_route            text,
  p_method           text,
  p_entity_type      text default null,
  p_entity_id        uuid default null,
  p_ip               inet default null,
  p_request_id       text default null) returns bigint
language plpgsql security definer set search_path = '' as $fn$
declare v_id bigint;
begin
  insert into public.security_events (actor_id, target_tenant_id, kind, route, method,
                                      entity_type, entity_id, ip, request_id)
  values (coalesce(p_actor, auth.uid()), p_target_tenant, p_kind, p_route, p_method,
          p_entity_type, p_entity_id, p_ip, p_request_id)
  returning id into v_id;
  return v_id;
end $fn$;

-- The service role, and not `authenticated` — which is what the contract
-- specifies for this function, and what the actor parameter requires. Granted to
-- `authenticated` it let any caller fabricate a `cross_tenant_read` event naming
-- somebody else, which is worse than a missing signal: these rows are read as
-- evidence of who probed what, only platform admins can see them, and the
-- person named cannot see or contest the record. Verified exploitable against
-- the built schema before this change.
--
-- The refusal points still record events: FR-049 already requires the write to
-- happen after the response is determined and in its own transaction, which is
-- the server's work, not the end user's request.
grant execute on function audit.write_security_event(uuid,uuid,text,text,text,text,uuid,inet,text)
  to service_role;

-- As in migration 1's note: PUBLIC's default EXECUTE is revoked explicitly,
-- after which each caller is named.
revoke all on all functions in schema audit from public;
