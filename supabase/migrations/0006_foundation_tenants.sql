-- Migration 6 — P0.3f Tenants table

create table public.tenants (
  id                      uuid primary key default gen_random_uuid(),
  name                    text not null check (length(btrim(name)) between 1 and 200),
  slug                    text not null check (slug ~ '^[a-z0-9][a-z0-9-]{1,62}$'),
  country                 text not null check (country ~ '^[A-Z]{2}$'),
  default_locale          text not null default 'en' check (default_locale in ('en','ar')),
  base_currency           text not null check (base_currency ~ '^[A-Z]{3}$'),
  status                  app.tenant_status not null default 'active',
  auto_approve_enabled    boolean not null default false,
  ai_confidence_threshold numeric(3,2) not null default 0.90
                            check (ai_confidence_threshold between 0 and 1),
  approved_edit_policy    app.approved_edit_policy not null default 'reopen_review',
  ai_external_allowed     boolean not null default true,
  created_by              uuid null references auth.users(id) on delete set null,
  created_at              timestamptz not null default now(),
  updated_at              timestamptz not null default now(),
  constraint tenants_slug_unique unique (slug)
);

create or replace trigger tg_tenants_updated_at
  before update on public.tenants
  for each row execute function app.tg_set_updated_at();

alter table public.tenants enable row level security;
create policy tenants_select on public.tenants for select to authenticated
  using (app.has_membership(id) or app.is_platform_admin());
create policy tenants_insert on public.tenants for insert to authenticated with check (false);
create policy tenants_update on public.tenants for update to authenticated
  using (app.has_role(id, array['owner','admin']::app.member_role[]));
create policy tenants_delete on public.tenants for delete to authenticated using (false);

grant select (id, name, slug, country, default_locale, base_currency, status,
              auto_approve_enabled, ai_confidence_threshold, approved_edit_policy,
              ai_external_allowed, created_by, created_at, updated_at)
  on public.tenants to authenticated;
grant update (status, auto_approve_enabled, ai_confidence_threshold,
              approved_edit_policy, ai_external_allowed, updated_at)
  on public.tenants to authenticated;