-- Migration 11 — P0.3f Regions table + cycle guard

create table public.regions (
  id               uuid not null default gen_random_uuid(),
  tenant_id        uuid not null references public.tenants(id) on delete cascade,
  name_en          text not null check (length(btrim(name_en)) between 1 and 160),
  name_ar          text not null check (length(btrim(name_ar)) between 1 and 160),
  parent_region_id uuid null,
  country          text not null check (country ~ '^[A-Z]{2}$'),
  geom             extensions.geometry(MultiPolygon, 4326) null,
  created_by       uuid null references auth.users(id) on delete set null,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  primary key (id),
  constraint regions_tenant_id_key unique (tenant_id, id),
  constraint regions_parent_fk foreign key (tenant_id, parent_region_id)
    references public.regions (tenant_id, id) on delete restrict,
  constraint regions_name_en_unique unique (tenant_id, name_en)
);
create index regions_tenant_parent_idx on public.regions (tenant_id, parent_region_id);
create index regions_geom_gist on public.regions using gist (geom);

create or replace trigger tg_regions_tenant_id_immutable
  before update of tenant_id on public.regions
  for each row execute function app.tg_tenant_id_immutable();
create or replace trigger tg_regions_updated_at
  before update on public.regions
  for each row execute function app.tg_set_updated_at();

-- ---------------------------------------------------------------------------
-- app.tg_region_no_cycle — FR-031, FR-032, RD-08
-- ---------------------------------------------------------------------------
-- The composite parent FK keeps a parent inside the same tenant; it cannot see a
-- cycle (A -> B -> A) or an over-deep chain, because both are legal row by row.
--
-- Both matter to authorization, not just to tidiness: `app.region_descendants`
-- caps its recursion at 8 by contract, so a chain deeper than 8 would silently
-- truncate a supervisor's scope — they would hold an assignment over a region
-- whose lower levels they could not see, with no error anywhere. Refusing the
-- shape on write is what lets the capped read stay correct.
--
-- The walk is bounded at nine iterations, so a cycle that somehow already exists
-- cannot spin here.
create or replace function app.tg_region_no_cycle() returns trigger
language plpgsql security definer set search_path = '' as $fn$
declare
  v_parent uuid := new.parent_region_id;
  v_depth  int  := 1;
  v_height int;
begin
  if v_parent is null then
    return new;          -- a root is always valid
  end if;

  -- One lock per tenant's region tree, taken before any ancestor is read.
  -- Reading ancestors and then writing is a check against a snapshot: two
  -- concurrent reparentings, A under B and B under A, each read the other's
  -- parent as it was before the other wrote, each saw no cycle, and both
  -- committed — producing exactly the cycle this function exists to refuse.
  -- Reparenting a region is a rare administrative act, so serializing it per
  -- tenant costs nothing that matters.
  perform pg_catalog.pg_advisory_xact_lock(
    pg_catalog.hashtextextended('app.region_tree:' || new.tenant_id::text, 0));
  if v_parent = new.id then
    raise exception 'region % cannot be its own parent', new.id using errcode = 'P0006';
  end if;

  while v_parent is not null and v_depth <= 9 loop
    if v_parent = new.id then
      raise exception 'region parent chain forms a cycle at %', new.id
        using errcode = 'P0006';
    end if;
    v_depth := v_depth + 1;
    select r.parent_region_id into v_parent
      from public.regions r
     where r.tenant_id = new.tenant_id and r.id = v_parent;
  end loop;

  -- The ancestors are only half the measurement. Counting upward alone, moving
  -- an existing four-deep subtree under a five-deep node passed this guard and
  -- produced a nine-level tree — verified against the built schema. The levels
  -- BELOW the moved region travel with it, and it is the total that
  -- `app.region_descendants` truncates at 8, silently shortening a
  -- supervisor's scope rather than failing.
  --
  -- On insert the row does not exist yet, so the subtree is just itself and the
  -- height is 1. The walk is bounded for the same reason as the one above.
  with recursive sub as (
    select r.id, 1 as h from public.regions r
      where r.tenant_id = new.tenant_id and r.id = new.id
    union all
    select r.id, sub.h + 1 from public.regions r
      join sub on r.parent_region_id = sub.id
     where r.tenant_id = new.tenant_id and sub.h <= 9
  )
  select coalesce(max(h), 1) into v_height from sub;

  if v_depth + v_height - 1 > 8 then
    raise exception
      'region hierarchy would be % levels deep, over the limit of 8',
      v_depth + v_height - 1 using errcode = 'P0007';
  end if;
  return new;
end $fn$;

create trigger tg_region_no_cycle
  before insert or update of parent_region_id on public.regions
  for each row execute function app.tg_region_no_cycle();

alter table public.regions enable row level security;
create policy regions_select on public.regions for select to authenticated
  using (app.is_member(tenant_id) or app.is_platform_admin());
create policy regions_insert on public.regions for insert to authenticated
  with check (app.has_role(tenant_id, array['owner','admin']::app.member_role[]));
create policy regions_update on public.regions for update to authenticated
  using (app.has_role(tenant_id, array['owner','admin']::app.member_role[]));
create policy regions_delete on public.regions for delete to authenticated
  using (app.has_role(tenant_id, array['owner','admin']::app.member_role[]));

grant select (id, tenant_id, name_en, name_ar, parent_region_id, country, geom,
              created_by, created_at, updated_at)
  on public.regions to authenticated;
grant insert (tenant_id, name_en, name_ar, parent_region_id, country, geom, created_by)
  on public.regions to authenticated;
grant update (name_en, name_ar, parent_region_id, country, geom, updated_at)
  on public.regions to authenticated;
grant delete on public.regions to authenticated;

-- PUBLIC's built-in EXECUTE default cannot be revoked by default privileges
-- (see the note in migration 1), so it is revoked explicitly here. Trigger
-- functions need no grant at all: Postgres does not check EXECUTE on a function
-- invoked by a trigger, so withholding it costs nothing and closes a direct
-- call path.
revoke all on all functions in schema app from public;
