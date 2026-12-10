-- Migration 28 — spec 005 T004: the review lifecycle's tenant settings and
-- companies.archived_at. Fields per 005 data-model.md §2.
--
-- MIGRATION SLOT: 005's plan.md pinned this spec to 0023-0027, recorded when
-- 004 was the newest set. Spec 010's schema has since taken 0023-0027, so this
-- spec's set is 0028-0032. plan.md's Technical Context is corrected to match;
-- the numbers are a record of the ordering, not part of the design.
--
-- TWO OF THE THREE SETTINGS ALREADY EXIST. data-model.md §2 lists
-- auto_approve_enabled and ai_confidence_threshold as additions, but migration
-- 0005 created both (along with approved_edit_policy, which §6 reads), and
-- 0005 is on origin/main. Re-adding them would fail the migration outright.
-- Only auto_approve_dimensions is new here. The design is unchanged -- the
-- settings it names are all present once this lands -- so this is a correction
-- to the data model's bookkeeping, not to its substance.

-- FR-011: the dimensions a tenant opts into for auto-approval. Empty means
-- none, which is the default and the only state until an Owner opts in, so
-- auto-approval cannot begin by accident even with the flag on and a threshold
-- set.
alter table public.tenants
  add column auto_approve_dimensions text[] not null default '{}';

-- A tenant setting an Owner administers, so it joins the tenant-settings
-- grants in both directions beside auto_approve_enabled (0005 grants that one
-- for select and update alike). An Owner who cannot read the list back cannot
-- see what they opted into.
grant select (auto_approve_dimensions) on public.tenants to authenticated;
grant update (auto_approve_dimensions) on public.tenants to authenticated;

-- ---------------------------------------------------------------------------
-- companies.archived_at
-- ---------------------------------------------------------------------------
-- Null means the company is live; a timestamp means archived.
--
-- Archiving is NOT an un-approval, and that distinction is the point: approved
-- rows on an archived company keep their review_state exactly as it was and
-- simply stop appearing in the approved views (data-model.md §5, spec.md edge
-- case). Treating it as an un-approval would rewrite history -- the records
-- were approved, and still were -- and would make un-archiving a re-approval
-- requiring a reviewer who may no longer exist.
alter table public.companies
  add column archived_at timestamptz null;

-- Withheld from every client write grant (data-model.md §2). Archiving is an
-- Admin/Owner API action whose route arrives with spec 010's company routes;
-- until then no client session can set it, and the existing
-- tg_companies_audit trigger -- AFTER UPDATE, already attached in 0016 --
-- records the change whenever it is made, so the audit half of §2 needs
-- nothing new here.
--
-- Deliberately NOT added to the insert/update column grants of 0016. 0016 is
-- on origin/main and is not edited; a column absent from a column-level grant
-- is unwritable by that role, which is the posture wanted, so there is nothing
-- to revoke either.
grant select (archived_at) on public.companies to authenticated;

-- The approved views of 0031 filter every dimension on this flag through its
-- company chain, so the lookup is on the hot path of every figure spec 010
-- computes.
create index companies_tenant_archived_idx
  on public.companies (tenant_id, archived_at);

comment on column public.companies.archived_at is
  'Null means live. Archiving removes the company from the approved views '
  'without changing any record review_state (spec 005 data-model section 2).';
comment on column public.tenants.auto_approve_dimensions is
  'The dimensions this tenant opts into for AI auto-approval (FR-011). Empty '
  'means none, which is the default.';
