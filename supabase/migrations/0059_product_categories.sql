-- Migration 59 -- spec 015 T010: product categories (data-model.md §3-§4,
-- research R1).
--
-- `products.category` is nullable free text, so "Snacks" and "snacks " are two
-- values today while the analysis filter `product_category_id` is a uuid that
-- names nothing. One table fixes both: a segment IS a product category, and
-- the filter names a row of it. Users keep typing a category; nobody manages
-- a list.
--
-- The table is REVIEW-EXEMPT (data-model §3): a category is derived from a
-- product the review process already governs, so it has no review_state of
-- its own. Rows are written by the product trigger and by
-- app.resolve_product_category, which market share uses; clients may select,
-- never write.
--
-- Forward-only: `products` is extended, never rewritten -- the backfill only
-- fills the new column, with the updated_at and audit triggers off inside
-- this transaction, and the block below proves that row count, review_state
-- and updated_at are unchanged before it commits.

-- ---------------------------------------------------------------------------
-- app.category_key -- the matching key of research R1.
-- ---------------------------------------------------------------------------
-- Unicode-normalised (NFKC), single-spaced, trimmed, lower-cased -- in that
-- order: a tab is whitespace btrim does NOT remove, so trimming first leaves
-- "snacks " after the collapse (a second key), and NFKC is what turns a
-- non-breaking space into a space at all. Immutable so it can be used in an
-- index expression and in the backfill's DISTINCT ON. A blank or null name
-- has no key: such a product has no category at all.
create or replace function app.category_key(p_name text) returns text
language sql immutable security invoker set search_path = '' as $fn$
  select nullif(
           pg_catalog.lower(pg_catalog.btrim(pg_catalog.regexp_replace(
             pg_catalog.normalize(p_name, 'NFKC'), '\s+', ' ', 'g'))),
           '')
$fn$;

comment on function app.category_key(text) is
  'The cleaned matching key of a product category: NFKC-normalised, '
  'single-spaced, trimmed, lower-cased -- in that order (research R1). Null '
  'for a blank name.';

-- ---------------------------------------------------------------------------
-- public.product_categories
-- ---------------------------------------------------------------------------
-- `name` is the FIRST spelling seen, kept for display; `match_key` is what
-- identity is decided on. Nothing updates either: a category is created once
-- and lives until its tenant is deleted, which is why `name` is not
-- re-normalised when a later product spells it differently.
create table public.product_categories (
  id         uuid primary key default gen_random_uuid(),
  tenant_id  uuid not null references public.tenants(id) on delete cascade,
  name       text not null check (pg_catalog.btrim(name) <> ''),
  match_key  text not null check (pg_catalog.btrim(match_key) <> ''),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  -- House rule 1: the composite parent key every child reference includes.
  constraint product_categories_tenant_id_key unique (tenant_id, id),
  -- The identity: one category per cleaned key, per tenant.
  constraint product_categories_tenant_match_key unique (tenant_id, match_key)
);

create trigger tg_product_categories_tenant_id_immutable
  before update of tenant_id on public.product_categories
  for each row execute function app.tg_tenant_id_immutable();
create trigger tg_product_categories_updated_at
  before update on public.product_categories
  for each row execute function app.tg_set_updated_at();

alter table public.product_categories enable row level security;

-- ---------------------------------------------------------------------------
-- products.category_id -- data-model §4 Product.category_id
-- ---------------------------------------------------------------------------
alter table public.products
  add column category_id uuid null;

-- Composite FK (house rule 3), so a category id from another tenant cannot be
-- attached even if guessed. NO ACTION (the default): a category is never
-- deleted on its own -- only with its tenant, where both sides cascade in the
-- same statement and the check finds nothing left to complain about.
alter table public.products
  add constraint products_tenant_category_fkey
  foreign key (tenant_id, category_id)
  references public.product_categories (tenant_id, id);

-- The segment filter's access path (house rule 7).
create index products_tenant_category_idx
  on public.products (tenant_id, category_id) where category_id is not null;

comment on column public.products.category_id is
  'The product category derived from the free-text category by '
  'app.tg_product_category_sync. Never client-writable; null when category is '
  'null or blank.';

-- The approved view must see the new column: `select p.*` expands at CREATE
-- time and does not track columns added later (0035 records the same trap for
-- features and locations). CREATE OR REPLACE appends category_id at the end,
-- so every existing consumer keeps its positions and the filter clauses are
-- restated verbatim from 0031.
create or replace view public.v_approved_products with (security_invoker = true) as
  select p.* from public.products p
   join public.companies c
     on c.tenant_id = p.tenant_id and c.id = p.company_id
   where p.review_state = 'approved'
     and c.archived_at is null;

-- ---------------------------------------------------------------------------
-- Policies and grants
-- ---------------------------------------------------------------------------
-- Placed after products.category_id exists: the policy's subquery names it, and
-- Postgres resolves the columns in a policy expression when the policy is
-- created.
--
-- Read: any member, narrowed for a Viewer to the categories an approved product
-- uses (data-model §3; 0061 extends the same rule to approved shares). The
-- subquery is itself subject to the products policy, and says the approved test
-- explicitly anyway -- neither layer assumes the other (Principle VI).
create policy product_categories_select on public.product_categories
  for select to authenticated
  using (
    app.is_member(tenant_id)
    and (
      not app.has_role(tenant_id, array['viewer']::app.member_role[])
      or exists (
        select 1 from public.products p
         where p.tenant_id = product_categories.tenant_id
           and p.category_id = product_categories.id
           and p.review_state = 'approved'
      )
    )
  );
-- Write: no client path. The trigger and the resolve function are security
-- definer, so they write as the owner and need none of these.
create policy product_categories_insert on public.product_categories
  for insert to authenticated with check (false);
create policy product_categories_update on public.product_categories
  for update to authenticated using (false);
create policy product_categories_delete on public.product_categories
  for delete to authenticated using (false);

-- Explicit grants (house rule 6). service_role keeps SELECT because the worker
-- computes the aggregates as that role and a segment name is joined there;
-- authenticated is narrowed by the policy above. No write is granted to any
-- client role.
revoke all on public.product_categories from anon, authenticated, service_role;
grant select on public.product_categories to authenticated, service_role;

-- ---------------------------------------------------------------------------
-- app.find_or_create_product_category -- the shared lookup (no grant)
-- ---------------------------------------------------------------------------
-- Private on purpose: it writes without a caller guard because its only
-- callers are the product trigger (already past the products write policy) and
-- app.resolve_product_category (which carries the guard). Granting it would be
-- granting an unguarded category writer.
create or replace function app.find_or_create_product_category(
  p_tenant_id uuid,
  p_name      text
) returns uuid
language plpgsql volatile security definer set search_path = '' as $fn$
declare
  v_key text := app.category_key(p_name);
  v_id  uuid;
begin
  if v_key is null then
    return null;
  end if;
  select pc.id into v_id
    from public.product_categories pc
   where pc.tenant_id = p_tenant_id and pc.match_key = v_key;
  if v_id is null then
    -- The first spelling seen wins as the display name, cleaned exactly like
    -- the key (NFKC, one space per whitespace run, trimmed) but keeping its
    -- letter case. The conflict target is the unique key, so a concurrent
    -- writer's row is used instead of ours.
    insert into public.product_categories (tenant_id, name, match_key)
    values (p_tenant_id,
            pg_catalog.btrim(pg_catalog.regexp_replace(
              pg_catalog.normalize(p_name, 'NFKC'), '\s+', ' ', 'g')),
            v_key)
    on conflict (tenant_id, match_key) do nothing;
    select pc.id into v_id
      from public.product_categories pc
     where pc.tenant_id = p_tenant_id and pc.match_key = v_key;
  end if;
  return v_id;
end $fn$;

revoke all on function app.find_or_create_product_category(uuid, text) from public;

-- ---------------------------------------------------------------------------
-- app.tg_product_category_sync -- the product trigger (data-model §4)
-- ---------------------------------------------------------------------------
-- DefinER because it writes a table on which clients hold no write grant. It
-- rewrites category_id from category on every insert and every change of
-- category OR category_id, so a client cannot smuggle a category id in through
-- the category column -- and a write that names category_id directly (the
-- approved-edit path) cannot leave it disagreeing with the text -- and it is
-- the ONLY writer of products.category_id (the column is withheld from every
-- write grant).
create or replace function app.tg_product_category_sync() returns trigger
language plpgsql security definer set search_path = '' as $fn$
begin
  new.category_id := app.find_or_create_product_category(new.tenant_id, new.category);
  return new;
end $fn$;

create trigger tg_products_category_sync
  before insert or update of category, category_id on public.products
  for each row execute function app.tg_product_category_sync();

-- ---------------------------------------------------------------------------
-- app.resolve_product_category -- the market-share entry point (contract §1)
-- ---------------------------------------------------------------------------
-- Same lookup, but callable: Owner, Admin or Analyst of that tenant only. The
-- guard is keyed on the ROLE, not on the presence of an identity (migration 40),
-- because a client session that lost its claims is still a client.
create or replace function app.resolve_product_category(
  p_tenant_id uuid,
  p_name      text
) returns uuid
language plpgsql volatile security definer set search_path = '' as $fn$
begin
  if not app.is_trusted_execution() then
    if not app.has_role(p_tenant_id,
           array['owner','admin','analyst']::app.member_role[]) then
      raise exception 'resolve_product_category: no write access in tenant %', p_tenant_id
        using errcode = '42501';
    end if;
  end if;
  return app.find_or_create_product_category(p_tenant_id, p_name);
end $fn$;

revoke all on function app.resolve_product_category(uuid, text) from public;
revoke all on function app.category_key(text) from public;
revoke all on function app.tg_product_category_sync() from public;
grant execute on function app.category_key(text) to authenticated, service_role;
grant execute on function app.resolve_product_category(uuid, text)
  to authenticated, service_role;

-- ---------------------------------------------------------------------------
-- The backfill (data-model §4): fill category_id for existing products.
-- ---------------------------------------------------------------------------
-- The two triggers a value-preserving backfill must not fire: updated_at would
-- stamp every row with now(), and audit would write one market_data.updated
-- row per product for a change no user made. Both are disabled and re-enabled
-- in this same transaction; the DO block proves the three invariants tasks.md
-- names -- row count, review_state and updated_at -- before it commits, and
-- raises (rolling the whole file back) if any moved.
alter table public.products disable trigger tg_products_updated_at;
alter table public.products disable trigger tg_products_audit;

do $do$
declare
  v_rows_before  bigint;
  v_print_before text;
  v_rows_after   bigint;
  v_print_after  text;
begin
  select count(*),
         md5(coalesce(string_agg(
               id::text || ':' || review_state::text || ':' || updated_at::text,
               ',' order by id), ''))
    into v_rows_before, v_print_before
    from public.products;

  -- One row per (tenant, key), named by the earliest product's spelling --
  -- "the first spelling seen" (data-model §3), cleaned as the trigger cleans
  -- it: NFKC, one space per whitespace run, trimmed, letter case kept.
  insert into public.product_categories (tenant_id, name, match_key)
  select distinct on (p.tenant_id, app.category_key(p.category))
         p.tenant_id,
         btrim(regexp_replace(pg_catalog.normalize(p.category, 'NFKC'), '\s+', ' ', 'g')),
         app.category_key(p.category)
    from public.products p
   where app.category_key(p.category) is not null
   order by p.tenant_id, app.category_key(p.category), p.created_at, p.id
  on conflict do nothing;

  update public.products p
     set category_id = pc.id
    from public.product_categories pc
   where pc.tenant_id = p.tenant_id
     and pc.match_key = app.category_key(p.category)
     and p.category_id is distinct from pc.id;

  select count(*),
         md5(coalesce(string_agg(
               id::text || ':' || review_state::text || ':' || updated_at::text,
               ',' order by id), ''))
    into v_rows_after, v_print_after
    from public.products;

  if v_rows_after <> v_rows_before
     or v_print_after is distinct from v_print_before then
    raise exception
      '0059 backfill changed products: rows % -> %, fingerprint % -> %',
      v_rows_before, v_rows_after, v_print_before, v_print_after;
  end if;
end $do$;

alter table public.products enable trigger tg_products_updated_at;
alter table public.products enable trigger tg_products_audit;
