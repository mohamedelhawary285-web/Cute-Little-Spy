-- Migration 26 — spec 010 T011/T012/T013: public.analysis_snapshot_deps.
-- What a snapshot consumed, at the grain invalidation needs (research R4).
-- Fields per data-model.md §4.2.
--
-- FR-025 has two halves and the second is the hard one: an approval "MUST
-- leave snapshots that did not consume it untouched". That forbids the cheap
-- answer of invalidating the tenant wholesale. These rows are what let the
-- invalidation trigger answer "does this snapshot care?" from the changed row
-- alone.

create table public.analysis_snapshot_deps (
  id          uuid primary key default gen_random_uuid(),
  tenant_id   uuid not null references public.tenants(id) on delete cascade,
  snapshot_id uuid not null,
  dimension   app.analysis_dimension not null,
  -- The company whose data was read. NULL means a TENANT-WIDE dependency.
  -- In practice today that is `fx_rate` ALONE: a retroactive rate restates
  -- every converted figure, so no single company owns the dependency.
  --
  -- The enum also reserves a tenant-wide `feature` dimension for a feature
  -- DICTIONARY, and app.analysis_dep_pairs writes it -- but no such table
  -- exists. `public.features` is per-product (product_id NOT NULL) and
  -- invalidates through the per-company `product_feature` dimension; see
  -- 0038's table->dimension map, where `feature` is deliberately absent. The
  -- reserved dependency is therefore INERT: no trigger can fire it. That is
  -- correct while there is no dictionary. If one is ever built, 0038's map
  -- must gain its row or the dependency will silently never invalidate --
  -- tracked as A26 in docs/open-items.md.
  --
  -- Deliberately no foreign key to companies. data-model.md §4.2 specifies
  -- none: this is a dimension key recording what was read, and the per-company
  -- invalidation trigger fires on a company's own delete, so the dependency
  -- row is acted on before it could dangle -- and it cascades with its
  -- snapshot regardless. Were one ever added it would have to be the
  -- tenant-matched composite form of house rule 3, never a bare company_id.
  company_id  uuid null,
  -- House rule 8 does NOT apply: a dependency row is written once and deleted
  -- with its snapshot, so it carries created_at and no updated_at, and no
  -- app.tg_set_updated_at trigger. House rule 4 DOES apply --
  -- 020_rls_coverage's assertion 6 requires app.tg_tenant_id_immutable on
  -- every table carrying tenant_id, and says nothing about updated_at.
  created_at  timestamptz not null default now(),
  constraint analysis_snapshot_deps_tenant_id_unique unique (tenant_id, id),
  -- House rule 3: every child reference includes the tenant, so no row can
  -- point at another tenant's snapshot even if an id were guessed.
  constraint analysis_snapshot_deps_snapshot_fkey
    foreign key (tenant_id, snapshot_id)
    references public.analysis_snapshots (tenant_id, id) on delete cascade,
  -- UNIQUE NULLS NOT DISTINCT (Postgres 15+; this project is on 17) is what
  -- lets the nullable company_id participate in uniqueness at all. Without it
  -- two identical tenant-wide dependency rows could coexist, because the
  -- default NULLS DISTINCT treats every NULL as its own value.
  constraint analysis_snapshot_deps_unique
    unique nulls not distinct (tenant_id, snapshot_id, dimension, company_id)
);

-- The invalidation lookup, which arrives from a changed row knowing exactly
-- these three things (house rule 7).
create index analysis_snapshot_deps_tenant_dimension_company_idx
  on public.analysis_snapshot_deps (tenant_id, dimension, company_id);

create trigger tg_analysis_snapshot_deps_tenant_id_immutable
  before update of tenant_id on public.analysis_snapshot_deps
  for each row execute function app.tg_tenant_id_immutable();

alter table public.analysis_snapshot_deps enable row level security;

-- The same narrowed reader set as analysis_snapshots, and for the same reason:
-- the dependency rows disclose which competitors a tenant tracks and which
-- dimensions it analyses, so serving them to a Field Supervisor would leak the
-- shape of the aggregate even where the figures themselves are withheld
-- (FR-022, research R7).
create policy analysis_snapshot_deps_select on public.analysis_snapshot_deps
  for select to authenticated
  using (app.has_role(tenant_id,
         array['owner','admin','analyst','viewer']::app.member_role[]));

create policy analysis_snapshot_deps_insert on public.analysis_snapshot_deps
  for insert to authenticated with check (false);
create policy analysis_snapshot_deps_update on public.analysis_snapshot_deps
  for update to authenticated using (false);
create policy analysis_snapshot_deps_delete on public.analysis_snapshot_deps
  for delete to authenticated using (false);

revoke all on public.analysis_snapshot_deps from anon, authenticated;
grant select on public.analysis_snapshot_deps to authenticated;
