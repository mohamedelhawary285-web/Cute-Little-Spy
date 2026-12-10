-- Migration 16 — spec 004 M2 (T006): the companies registry.
-- Fields per data-model.md §4.1: kind (own|competitor), name, country
-- (^[A-Z]{2}$), website, notes. The §2 provenance block applies in full
-- (companies is a dimension carrier too). House rules 1-8 and the four RLS
-- policies of contracts/sql-interface.md §4.

create table public.companies (
  id              uuid primary key default gen_random_uuid(),
  tenant_id       uuid not null references public.tenants(id) on delete cascade,
  kind            text not null check (kind in ('own','competitor')),
  name            text not null,
  country         text null check (country ~ '^[A-Z]{2}$'),
  website         text null,
  notes           text null,
  -- §2 shared provenance + review block
  review_state    app.review_state not null default 'draft',
  method          text not null check (method in ('manual','mapped','ai')),
  confidence      numeric(3,2) null,
  source_upload_id uuid null,
  source_locator  text null,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now(),
  constraint companies_tenant_id_key unique (tenant_id, id),
  -- §2 provenance integrity (contracts/sql-interface.md §2)
  constraint companies_method_ai_confidence_chk
    check (method <> 'ai' or confidence is not null),
  constraint companies_method_non_ai_confidence_chk
    check (method = 'ai' or confidence is null),
  constraint companies_confidence_range_chk
    check (confidence is null or confidence between 0 and 1),
  constraint companies_method_manual_upload_chk
    check (method <> 'manual' or source_upload_id is null),
  constraint companies_method_mapped_ai_upload_chk
    check (method in ('mapped','ai') or source_upload_id is null)
);

-- At most one own company per tenant. A unique INDEX, not a constraint,
-- because the rule is partial; §8's SQLSTATE map resolves by this index name.
create unique index companies_own_unique_per_tenant
  on public.companies (tenant_id) where kind = 'own';

-- The four triggers every Phase-2 table attaches, plus the audit trigger that
-- makes the database the sole audit writer (FR-007).
create trigger tg_companies_tenant_id_immutable
  before update of tenant_id on public.companies
  for each row execute function app.tg_tenant_id_immutable();
create trigger tg_companies_updated_at
  before update on public.companies
  for each row execute function app.tg_set_updated_at();
create trigger tg_companies_review_state_draft_only
  before insert or update on public.companies
  for each row execute function app.tg_review_state_draft_only();
create trigger tg_companies_method_manual_only
  before insert or update on public.companies
  for each row execute function app.tg_method_manual_only();
create trigger tg_companies_audit
  after insert or update or delete on public.companies
  for each row execute function app.tg_market_data_audit();

alter table public.companies enable row level security;
create policy companies_select on public.companies for select to authenticated
  using (app.is_member(tenant_id));
create policy companies_insert on public.companies for insert to authenticated
  with check (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy companies_update on public.companies for update to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy companies_delete on public.companies for delete to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));

-- Explicit grants (house rule 6). Supabase's recorded default ACL grants every
-- client role ALL on new tables in public, so it is revoked first and only the
-- intended privileges are granted back — `review_state` and the
-- server-maintained timestamps are withheld from write (FR-006, FR-008).
revoke all on public.companies from anon, authenticated, service_role;
grant select on public.companies to authenticated;
grant insert (tenant_id, kind, name, country, website, notes, method,
              confidence, source_upload_id, source_locator)
  on public.companies to authenticated;
grant update (kind, name, country, website, notes, method,
              confidence, source_upload_id, source_locator)
  on public.companies to authenticated;
grant delete on public.companies to authenticated;
