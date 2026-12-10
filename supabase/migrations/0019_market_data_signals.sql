-- Migration 19 — spec 004 M5 (T012): market_share, reviews, messaging,
-- headcount. market_share carries three nullable tenant-matched subject FKs
-- plus the num_nonnulls(...) = 1 CHECK (FR-009) — named
-- market_share_subject_chk so the §8 SQLSTATE map can select it by constraint
-- identity. The subject FKs and the headcount company FK are ON DELETE
-- CASCADE: a subject (or company) deletion removes the signal rows that
-- reference it (a composite SET NULL would null tenant_id, which is NOT NULL).

create table public.market_share (
  id                  uuid primary key default gen_random_uuid(),
  tenant_id           uuid not null references public.tenants(id) on delete cascade,
  value               numeric not null check (value between 0 and 1),
  period              text not null,
  subject_company_id  uuid null,
  subject_product_id  uuid null,
  subject_region_id   uuid null,
  review_state        app.review_state not null default 'draft',
  method              text not null check (method in ('manual','mapped','ai')),
  confidence          numeric(3,2) null,
  source_upload_id    uuid null,
  source_locator      text null,
  created_at          timestamptz not null default now(),
  updated_at          timestamptz not null default now(),
  constraint market_share_tenant_id_key unique (tenant_id, id),
  constraint market_share_subject_chk
    check (pg_catalog.num_nonnulls(subject_company_id, subject_product_id, subject_region_id) = 1),
  constraint market_share_tenant_company_fkey
    foreign key (tenant_id, subject_company_id) references public.companies (tenant_id, id) on delete cascade,
  constraint market_share_tenant_product_fkey
    foreign key (tenant_id, subject_product_id) references public.products (tenant_id, id) on delete cascade,
  constraint market_share_tenant_region_fkey
    foreign key (tenant_id, subject_region_id)  references public.regions  (tenant_id, id) on delete cascade,
  constraint market_share_method_ai_confidence_chk
    check (method <> 'ai' or confidence is not null),
  constraint market_share_method_non_ai_confidence_chk
    check (method = 'ai' or confidence is null),
  constraint market_share_confidence_range_chk
    check (confidence is null or confidence between 0 and 1),
  constraint market_share_method_manual_upload_chk
    check (method <> 'manual' or source_upload_id is null),
  constraint market_share_method_mapped_ai_upload_chk
    check (method in ('mapped','ai') or source_upload_id is null)
);

create table public.reviews (
  id               uuid primary key default gen_random_uuid(),
  tenant_id        uuid not null references public.tenants(id) on delete cascade,
  product_id       uuid not null,
  rating           integer not null check (rating between 1 and 5),
  title            text null,
  body             text null,
  review_state     app.review_state not null default 'draft',
  method           text not null check (method in ('manual','mapped','ai')),
  confidence       numeric(3,2) null,
  source_upload_id uuid null,
  source_locator   text null,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint reviews_tenant_id_key unique (tenant_id, id),
  constraint reviews_tenant_product_fkey
    foreign key (tenant_id, product_id) references public.products (tenant_id, id) on delete cascade,
  constraint reviews_method_ai_confidence_chk
    check (method <> 'ai' or confidence is not null),
  constraint reviews_method_non_ai_confidence_chk
    check (method = 'ai' or confidence is null),
  constraint reviews_confidence_range_chk
    check (confidence is null or confidence between 0 and 1),
  constraint reviews_method_manual_upload_chk
    check (method <> 'manual' or source_upload_id is null),
  constraint reviews_method_mapped_ai_upload_chk
    check (method in ('mapped','ai') or source_upload_id is null)
);

create table public.messaging (
  id               uuid primary key default gen_random_uuid(),
  tenant_id        uuid not null references public.tenants(id) on delete cascade,
  product_id       uuid not null,
  channel          text not null,
  content          text not null,
  published_at     timestamptz null,
  review_state     app.review_state not null default 'draft',
  method           text not null check (method in ('manual','mapped','ai')),
  confidence       numeric(3,2) null,
  source_upload_id uuid null,
  source_locator   text null,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint messaging_tenant_id_key unique (tenant_id, id),
  constraint messaging_tenant_product_fkey
    foreign key (tenant_id, product_id) references public.products (tenant_id, id) on delete cascade,
  constraint messaging_method_ai_confidence_chk
    check (method <> 'ai' or confidence is not null),
  constraint messaging_method_non_ai_confidence_chk
    check (method = 'ai' or confidence is null),
  constraint messaging_confidence_range_chk
    check (confidence is null or confidence between 0 and 1),
  constraint messaging_method_manual_upload_chk
    check (method <> 'manual' or source_upload_id is null),
  constraint messaging_method_mapped_ai_upload_chk
    check (method in ('mapped','ai') or source_upload_id is null)
);

create table public.headcount (
  id               uuid primary key default gen_random_uuid(),
  tenant_id        uuid not null references public.tenants(id) on delete cascade,
  company_id       uuid not null,
  count            integer not null check (count >= 0),
  as_of            date not null,
  review_state     app.review_state not null default 'draft',
  method           text not null check (method in ('manual','mapped','ai')),
  confidence       numeric(3,2) null,
  source_upload_id uuid null,
  source_locator   text null,
  created_at       timestamptz not null default now(),
  updated_at       timestamptz not null default now(),
  constraint headcount_tenant_id_key unique (tenant_id, id),
  constraint headcount_tenant_company_fkey
    foreign key (tenant_id, company_id) references public.companies (tenant_id, id) on delete cascade,
  constraint headcount_method_ai_confidence_chk
    check (method <> 'ai' or confidence is not null),
  constraint headcount_method_non_ai_confidence_chk
    check (method = 'ai' or confidence is null),
  constraint headcount_confidence_range_chk
    check (confidence is null or confidence between 0 and 1),
  constraint headcount_method_manual_upload_chk
    check (method <> 'manual' or source_upload_id is null),
  constraint headcount_method_mapped_ai_upload_chk
    check (method in ('mapped','ai') or source_upload_id is null)
);

create index market_share_tenant_period_idx  on public.market_share (tenant_id, period);
create index reviews_tenant_product_idx      on public.reviews     (tenant_id, product_id);
create index messaging_tenant_product_idx    on public.messaging   (tenant_id, product_id);
create index headcount_tenant_company_idx    on public.headcount   (tenant_id, company_id);

create trigger tg_market_share_tenant_id_immutable
  before update of tenant_id on public.market_share
  for each row execute function app.tg_tenant_id_immutable();
create trigger tg_market_share_updated_at
  before update on public.market_share
  for each row execute function app.tg_set_updated_at();
create trigger tg_market_share_review_state_draft_only
  before insert or update on public.market_share
  for each row execute function app.tg_review_state_draft_only();
create trigger tg_market_share_method_manual_only
  before insert or update on public.market_share
  for each row execute function app.tg_method_manual_only();
create trigger tg_market_share_audit
  after insert or update or delete on public.market_share
  for each row execute function app.tg_market_data_audit();

create trigger tg_reviews_tenant_id_immutable
  before update of tenant_id on public.reviews
  for each row execute function app.tg_tenant_id_immutable();
create trigger tg_reviews_updated_at
  before update on public.reviews
  for each row execute function app.tg_set_updated_at();
create trigger tg_reviews_review_state_draft_only
  before insert or update on public.reviews
  for each row execute function app.tg_review_state_draft_only();
create trigger tg_reviews_method_manual_only
  before insert or update on public.reviews
  for each row execute function app.tg_method_manual_only();
create trigger tg_reviews_audit
  after insert or update or delete on public.reviews
  for each row execute function app.tg_market_data_audit();

create trigger tg_messaging_tenant_id_immutable
  before update of tenant_id on public.messaging
  for each row execute function app.tg_tenant_id_immutable();
create trigger tg_messaging_updated_at
  before update on public.messaging
  for each row execute function app.tg_set_updated_at();
create trigger tg_messaging_review_state_draft_only
  before insert or update on public.messaging
  for each row execute function app.tg_review_state_draft_only();
create trigger tg_messaging_method_manual_only
  before insert or update on public.messaging
  for each row execute function app.tg_method_manual_only();
create trigger tg_messaging_audit
  after insert or update or delete on public.messaging
  for each row execute function app.tg_market_data_audit();

create trigger tg_headcount_tenant_id_immutable
  before update of tenant_id on public.headcount
  for each row execute function app.tg_tenant_id_immutable();
create trigger tg_headcount_updated_at
  before update on public.headcount
  for each row execute function app.tg_set_updated_at();
create trigger tg_headcount_review_state_draft_only
  before insert or update on public.headcount
  for each row execute function app.tg_review_state_draft_only();
create trigger tg_headcount_method_manual_only
  before insert or update on public.headcount
  for each row execute function app.tg_method_manual_only();
create trigger tg_headcount_audit
  after insert or update or delete on public.headcount
  for each row execute function app.tg_market_data_audit();

alter table public.market_share enable row level security;
create policy market_share_select on public.market_share for select to authenticated
  using (app.is_member(tenant_id));
create policy market_share_insert on public.market_share for insert to authenticated
  with check (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy market_share_update on public.market_share for update to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy market_share_delete on public.market_share for delete to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));

alter table public.reviews enable row level security;
create policy reviews_select on public.reviews for select to authenticated
  using (app.is_member(tenant_id));
create policy reviews_insert on public.reviews for insert to authenticated
  with check (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy reviews_update on public.reviews for update to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy reviews_delete on public.reviews for delete to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));

alter table public.messaging enable row level security;
create policy messaging_select on public.messaging for select to authenticated
  using (app.is_member(tenant_id));
create policy messaging_insert on public.messaging for insert to authenticated
  with check (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy messaging_update on public.messaging for update to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy messaging_delete on public.messaging for delete to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));

alter table public.headcount enable row level security;
create policy headcount_select on public.headcount for select to authenticated
  using (app.is_member(tenant_id));
create policy headcount_insert on public.headcount for insert to authenticated
  with check (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy headcount_update on public.headcount for update to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));
create policy headcount_delete on public.headcount for delete to authenticated
  using (app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[]));

revoke all on public.market_share from anon, authenticated, service_role;
revoke all on public.reviews     from anon, authenticated, service_role;
revoke all on public.messaging   from anon, authenticated, service_role;
revoke all on public.headcount   from anon, authenticated, service_role;
grant select on public.market_share to authenticated;
grant select on public.reviews     to authenticated;
grant select on public.messaging   to authenticated;
grant select on public.headcount   to authenticated;
grant insert (tenant_id, value, period, subject_company_id, subject_product_id, subject_region_id,
              method, confidence, source_upload_id, source_locator)
  on public.market_share to authenticated;
grant update (value, period, subject_company_id, subject_product_id, subject_region_id,
              method, confidence, source_upload_id, source_locator)
  on public.market_share to authenticated;
grant delete on public.market_share to authenticated;
grant insert (tenant_id, product_id, rating, title, body, method,
              confidence, source_upload_id, source_locator)
  on public.reviews to authenticated;
grant update (rating, title, body, method, confidence, source_upload_id, source_locator)
  on public.reviews to authenticated;
grant delete on public.reviews to authenticated;
grant insert (tenant_id, product_id, channel, content, published_at, method,
              confidence, source_upload_id, source_locator)
  on public.messaging to authenticated;
grant update (channel, content, published_at, method, confidence, source_upload_id, source_locator)
  on public.messaging to authenticated;
grant delete on public.messaging to authenticated;
grant insert (tenant_id, company_id, count, as_of, method,
              confidence, source_upload_id, source_locator)
  on public.headcount to authenticated;
grant update (count, as_of, method, confidence, source_upload_id, source_locator)
  on public.headcount to authenticated;
grant delete on public.headcount to authenticated;
