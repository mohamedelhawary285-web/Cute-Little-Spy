-- Migration 25 — spec 010 T009/T010/T012/T013: public.analysis_snapshots.
-- One precomputed aggregate, for one tenant, one view and one filter set.
-- Fields per data-model.md §4.1; house rules 1-8 of spec 001 data-model.md §1.

create table public.analysis_snapshots (
  id                uuid primary key default gen_random_uuid(),
  tenant_id         uuid not null references public.tenants(id) on delete cascade,
  view_kind         app.analysis_view_kind not null,
  -- sha256 hex of the canonical filter set (data-model.md §6). The CHECK is
  -- what stops a truncated or upper-cased digest becoming a second identity
  -- for the same question.
  filter_hash       text not null check (filter_hash ~ '^[0-9a-f]{64}$'),
  -- The canonical filter set verbatim. FR-002 requires a figure to state which
  -- filter set produced it, and FR-011's drill-through must reconstruct the
  -- query -- neither is possible from a digest, which cannot be reversed.
  filters           jsonb not null,
  -- FR-032. No foreign key yet: research_projects arrives in spec 009, which
  -- adds the tenant-matched composite FK forward-only -- the same deferral
  -- pattern spec 004 used for source_upload_id.
  project_id        uuid null,
  -- Named payload, not values: VALUES is reserved.
  payload           jsonb not null,
  -- The approved-record count behind each figure (FR-010), written in the same
  -- statement as the payload so the two can never disagree. Recomputing the
  -- count at read time would open a window in which a figure and its own
  -- provenance drift apart, invisibly (research R12).
  record_counts     jsonb not null,
  computed_at       timestamptz not null default now(),
  -- Makes a slow aggregate measurable rather than anecdotal (Principle VIII).
  computed_ms       integer not null check (computed_ms >= 0),
  -- NULL means fresh. Set by invalidation; cleared by recomputation, but only
  -- under the stale_gen test below.
  stale_at          timestamptz null,
  -- Bumped by EVERY invalidation that matches this snapshot, whether or not it
  -- was already stale. A recomputation clears stale_at only if this is
  -- unchanged since it began, which is what stops an approval arriving
  -- mid-compute from being lost: the earlier design matched only
  -- `where stale_at is null`, so an approval landing during a recompute marked
  -- nothing, enqueued nothing, and was then overwritten by a payload that
  -- predated it -- leaving the snapshot reading fresh while missing an
  -- approved record, with FR-029's backstop unable to recover it because it
  -- sweeps only snapshots still marked stale (FR-025, FR-027; data-model.md §7).
  stale_gen         bigint not null default 0,
  -- Set when recomputation exhausts its attempts; the figure is still served,
  -- with the error visible (FR-028).
  compute_failed_at timestamptz null,
  compute_error     text null,
  -- The retention sweep's only input (FR-029). Written only through
  -- app.analysis_touch_read, which arrives with the function migration.
  last_read_at      timestamptz not null default now(),
  created_at        timestamptz not null default now(),
  updated_at        timestamptz not null default now(),
  constraint analysis_snapshots_tenant_id_unique unique (tenant_id, id),
  -- FR-023/FR-024: the identity a repeated question reuses. {A,B} and {B,A}
  -- are the same question, which the canonicalization of §6 makes true by
  -- construction before the digest is taken.
  constraint analysis_snapshots_identity unique (tenant_id, view_kind, filter_hash)
);

-- analysis_snapshots_identity already provides the (tenant_id, view_kind,
-- filter_hash) index the request path looks up by, so it is not repeated here
-- (house rule 7). The remaining three access paths each get their own.
create index analysis_snapshots_tenant_stale_idx
  on public.analysis_snapshots (tenant_id, stale_at) where stale_at is not null;
create index analysis_snapshots_tenant_last_read_idx
  on public.analysis_snapshots (tenant_id, last_read_at);
-- FR-032's separation of project-filtered from unfiltered snapshots. The
-- project is one of the five canonical filter fields, so the two populations
-- already hash differently and occupy different rows; this index serves the
-- lookup, and spec 009's future FK will attach to the column.
create index analysis_snapshots_tenant_project_idx
  on public.analysis_snapshots (tenant_id, project_id) where project_id is not null;

create trigger tg_analysis_snapshots_tenant_id_immutable
  before update of tenant_id on public.analysis_snapshots
  for each row execute function app.tg_tenant_id_immutable();
create trigger tg_analysis_snapshots_updated_at
  before update on public.analysis_snapshots
  for each row execute function app.tg_set_updated_at();

alter table public.analysis_snapshots enable row level security;

-- THE DOCUMENTED DEPARTURE FROM HOUSE RULE 5 (research R7, FR-022).
--
-- Every market-data table uses `app.is_member(tenant_id)` for select. This one
-- must not: app.is_member is true for a Field Supervisor, and a snapshot is a
-- tenant-wide aggregate, so the usual policy would hand a region-scoped user
-- precisely the disclosure FR-022 forbids. Naming the four permitted roles
-- puts the narrowing in the database, where it is visible, instead of leaving
-- the FastAPI dependency as the only thing standing between a Field
-- Supervisor and the whole tenant's figures (Principle VI: no layer may assume
-- another has already checked).
--
-- Roles are never compared ordinally in this project, so an explicit array is
-- the only correct form (roles-and-permissions.md §1). Deliberately no
-- `OR app.is_platform_admin()`: membership and platform-admin status are
-- mutually exclusive, and a platform admin reads no tenant business data.
--
-- The form of house rule 5 is still satisfied -- four policies, correctly
-- named, each TO authenticated -- so 020_rls_coverage passes unchanged (T018).
create policy analysis_snapshots_select on public.analysis_snapshots
  for select to authenticated
  using (app.has_role(tenant_id,
         array['owner','admin','analyst','viewer']::app.member_role[]));

-- Deny policies, the same posture audit_log takes: present so the four-policy
-- convention holds and the coverage gate passes, and unsatisfiable so no
-- authenticated session can write a figure. A snapshot is written only by the
-- worker and by app.analysis_compute, which is security definer.
create policy analysis_snapshots_insert on public.analysis_snapshots
  for insert to authenticated with check (false);
create policy analysis_snapshots_update on public.analysis_snapshots
  for update to authenticated using (false);
create policy analysis_snapshots_delete on public.analysis_snapshots
  for delete to authenticated using (false);

-- Explicit grants (house rule 6). Supabase's recorded default ACL grants every
-- client role ALL on new tables in public, so it is revoked first and only
-- SELECT is granted back. service_role is left intact: data-model.md §5 names
-- the worker as a writer, and it runs with that role. No TRUNCATE and no
-- TRIGGER to client roles, matching the foundation tables; anon keeps nothing.
revoke all on public.analysis_snapshots from anon, authenticated;
grant select on public.analysis_snapshots to authenticated;
