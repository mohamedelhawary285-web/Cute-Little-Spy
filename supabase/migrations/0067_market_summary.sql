-- Migration 67 -- spec 015 T118 (US14): the figures of the dashboard, and the
-- price changes of one month.
--
-- Contracts: data-model.md §8, http-api.md §5, sql-interface.md §1. Both read
-- live data and save no snapshot (research R6). Both refuse a Field Supervisor's
-- request (FR-003): the summary itself, and the route of the list.

-- ---------------------------------------------------------------------------
-- 1. Indexes
-- ---------------------------------------------------------------------------
-- The row-level security of these tables calls a function for every row read,
-- so a figure is as fast as the rows it leaves unread. At 50,000 records the
-- dashboard took 5.3 s before these.
create index prices_steps_idx
  on public.prices (tenant_id, product_id, effective_from, created_at, id)
  where review_state = 'approved';
-- The list of one month's changes, newest first.
create index prices_month_idx
  on public.prices (tenant_id, effective_from desc, created_at desc, id desc)
  where review_state = 'approved';

-- What a reviewer can decide now: few rows, whatever the size of the table.
do $$
declare v_table text;
begin
  foreach v_table in array array['companies','products','features','prices','market_share',
    'reviews','messaging','headcount','locations','store_images','campaigns','promotions'] loop
    execute pg_catalog.format(
      'create index %I on public.%I (tenant_id)
         where review_state in (''submitted'', ''under_review'', ''resubmitted'')',
      v_table || '_awaiting_idx', v_table);
  end loop;
end $$;

-- ---------------------------------------------------------------------------
-- 2. Price changes of tracked competitors
-- ---------------------------------------------------------------------------
-- A change is a step with a price before it in the same currency and another
-- amount: the rows of v_approved_price_steps with a change that is not 0, in
-- the same order. That view computes every price of the tenant first; this one
-- looks up the price before for the rows asked for. 540_market_summary.sql
-- holds the two equal. The dashboard counts these rows and the list shows
-- them, so those two cannot disagree either (FR-006).
create view public.v_competitor_price_changes with (security_invoker = true) as
  select s.id, s.tenant_id, p.company_id, c.name as company,
         s.product_id, p.name as product,
         s.amount, s.currency, b.amount as previous_amount,
         s.amount - b.amount as change,
         case when b.amount > 0
              then round((s.amount - b.amount) * 100 / b.amount, 1) end as change_pct,
         s.effective_from, s.created_at
    from public.prices s
    join public.v_approved_products p
      on p.tenant_id = s.tenant_id and p.id = s.product_id
    join public.v_approved_companies c
      on c.tenant_id = p.tenant_id and c.id = p.company_id and c.kind = 'competitor'
   cross join lateral (
      select x.amount, x.currency from public.prices x
       where x.tenant_id = s.tenant_id and x.product_id = s.product_id
         and x.review_state = 'approved'
         and (x.effective_from, x.created_at, x.id) < (s.effective_from, s.created_at, s.id)
       order by x.effective_from desc, x.created_at desc, x.id desc
       limit 1) b
   where s.review_state = 'approved'
     and b.currency = s.currency and b.amount <> s.amount;
comment on view public.v_competitor_price_changes is
  'Approved prices of tracked competitors that differ from the approved price '
  'before them in the same currency. Not a first price, and not a price in '
  'another currency.';
revoke all on public.v_competitor_price_changes from anon, authenticated;
grant select on public.v_competitor_price_changes to authenticated;

-- How many rows of that view start in a month. `security definer`, unlike the
-- view above: a count has to read every price of the month, and at
-- 26,000 prices the check on each row took 3 s. It checks membership once
-- instead, and gives two numbers about approved prices, which every member of
-- an active tenant may read one by one (prices_select, 0021).
create function app.price_change_counts(p_tenant_id uuid, p_month date,
                                        out up bigint, out down bigint)
language plpgsql stable security definer set search_path = '' as $fn$
begin
  if not app.is_member(p_tenant_id) then
    raise exception 'price_change_counts: not a member of tenant %', p_tenant_id
      using errcode = '42501';
  end if;
  select count(*) filter (where v.change > 0), count(*) filter (where v.change < 0)
    into up, down
    from public.v_competitor_price_changes v
   where v.tenant_id = p_tenant_id
     and v.effective_from >= p_month
     and v.effective_from < (p_month + interval '1 month')::date;
end $fn$;

-- ---------------------------------------------------------------------------
-- 3. The dashboard
-- ---------------------------------------------------------------------------
-- `security definer` like price_change_counts, and for the same reason: with a
-- check on each row, and no statistics for the planner under row-level
-- security, it took 2.3 s at 50,000 records. The four roles checked here may
-- read every approved record of their tenant (the select policies of these
-- tables), and every figure reads the v_approved_* views.
create function app.market_summary(p_tenant_id uuid, p_month date) returns jsonb
language plpgsql stable security definer set search_path = '' as $fn$
declare
  v_today   date;
  v_zone    text;
  v_summary jsonb;
begin
  select app.tenant_today(t.id), t.timezone into v_today, v_zone
    from public.tenants t
   where t.id = p_tenant_id
     and app.has_role(t.id, array['owner','admin','analyst','viewer']::app.member_role[]);
  if v_today is null then
    raise exception 'market_summary: tenant % is not active or not open to this user', p_tenant_id
      using errcode = 'P0021';
  end if;
  if p_month is null or pg_catalog.date_trunc('month', p_month) <> p_month then
    raise exception 'market_summary: % does not begin a month', p_month
      using errcode = 'P0022';
  end if;

  with rivals as materialized (
    select c.id, c.name from public.v_approved_companies c
     where c.tenant_id = p_tenant_id and c.kind = 'competitor'
  ),
  goods as materialized (
    select p.id, p.company_id, p.name from public.v_approved_products p
     where p.tenant_id = p_tenant_id
  ),
  -- The latest change of each product, so one product is one line in the news.
  changes as materialized (
    select h.* from goods p
      join rivals r on r.id = p.company_id
     cross join lateral (
       select v.* from public.v_competitor_price_changes v
        where v.tenant_id = p_tenant_id and v.product_id = p.id
          and v.effective_from <= v_today
        order by v.effective_from desc, v.created_at desc, v.id desc
        limit 1) h
  ),
  places as materialized (
    select l.id, l.company_id, l.name, l.geom is null as unplaced,
           (l.created_at at time zone v_zone)::date as added_on, l.created_at
      from public.v_approved_locations l
     where l.tenant_id = p_tenant_id
  ),
  runs as materialized (
    select k.id, k.company_id, k.name, k.starts_on, k.created_at,
           k.starts_on <= v_today
             and (k.ends_on is null or k.ends_on >= v_today) as running,
           k.starts_on > v_today as upcoming
      from public.v_approved_campaigns k
     where k.tenant_id = p_tenant_id
  ),
  pictures as materialized (
    select i.id, i.location_id, i.product_id, i.created_at,
           coalesce(i.taken_on, (i.created_at at time zone v_zone)::date) as day
      from public.v_approved_store_images i
     where i.tenant_id = p_tenant_id
  ),
  companies as (
    select r.id, r.name,
           (select count(*) from goods g where g.company_id = r.id) as products,
           (select count(*) from places l where l.company_id = r.id) as branches,
           (select count(*) from runs k where k.company_id = r.id and k.running) as campaigns,
           (select pg_catalog.jsonb_build_object(
                     'product_id', h.product_id, 'product', h.product,
                     'change', h.change::text, 'change_pct', h.change_pct::text,
                     'currency', h.currency, 'on', h.effective_from)
              from changes h
             where h.company_id = r.id
             order by h.effective_from desc, h.created_at desc, h.id desc
             limit 1) as latest
      from rivals r
  ),
  news as (
    (select 'price' as kind, h.company_id, h.id, h.effective_from as day, h.created_at,
            pg_catalog.jsonb_build_object(
              'name', h.product, 'product_id', h.product_id,
              'direction', case when h.change > 0 then 'up' else 'down' end,
              'amount', h.amount::text, 'currency', h.currency) as data
       from changes h
      order by h.effective_from desc, h.created_at desc, h.id desc limit 10)
    union all
    (select 'campaign', k.company_id, k.id, k.starts_on, k.created_at,
            pg_catalog.jsonb_build_object('name', k.name)
       from runs k join rivals r on r.id = k.company_id
      where k.starts_on <= v_today
      order by k.starts_on desc, k.created_at desc, k.id desc limit 10)
    union all
    -- Nobody records when a branch opened, so this is when it was added.
    (select 'branch', l.company_id, l.id, l.added_on, l.created_at,
            pg_catalog.jsonb_build_object('name', l.name)
       from places l join rivals r on r.id = l.company_id
      order by l.created_at desc, l.id desc limit 10)
    union all
    (select 'picture', r.id, i.id, i.day, i.created_at,
            pg_catalog.jsonb_build_object(
              'name', coalesce(l.name, g.name),
              'product_id', g.id, 'location_id', l.id)
       from pictures i
       left join places l on l.id = i.location_id
       left join goods g on g.id = i.product_id
       join rivals r on r.id = coalesce(l.company_id, g.company_id)
      where i.day <= v_today
      order by i.day desc, i.created_at desc, i.id desc limit 10)
  )
  select pg_catalog.jsonb_build_object(
    'as_of', pg_catalog.now(),
    'month', p_month,
    'price_changes', (
      select pg_catalog.jsonb_build_object('up', n.up, 'down', n.down, 'records', n.up + n.down)
        from app.price_change_counts(p_tenant_id, p_month) n),
    'competitor_branches', (
      select pg_catalog.jsonb_build_object(
               'records', count(r.id),
               'own', count(*) filter (where c.kind = 'own'),
               'unplaced', count(r.id) filter (where l.unplaced))
        from places l
        join public.v_approved_companies c
          on c.tenant_id = p_tenant_id and c.id = l.company_id
        left join rivals r on r.id = l.company_id),
    'running_campaigns', (
      select pg_catalog.jsonb_build_object(
               'records', count(*) filter (where k.running),
               'upcoming', count(*) filter (where k.upcoming))
        from runs k join rivals r on r.id = k.company_id),
    'companies', coalesce((
      select pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
               'id', c.id, 'name', c.name, 'products', c.products,
               'branches', c.branches, 'running_campaigns', c.campaigns,
               'latest_price_change', c.latest) order by c.name, c.id)
        from companies c), '[]'::jsonb),
    'latest_changes', coalesce((
      select pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
               'kind', n.kind, 'company_id', n.company_id, 'company', n.company,
               'id', n.id, 'on', n.day, 'text_data', n.data)
               order by n.day desc, n.created_at desc, n.id desc)
        from (select w.*, r.name as company
                from news w join rivals r on r.id = w.company_id
               order by w.day desc, w.created_at desc, w.id desc
               limit 10) n), '[]'::jsonb)
  ) into v_summary;

  -- FR-073: editors only. For anyone else the key is absent, not null.
  if app.has_role(p_tenant_id, array['owner','admin','analyst']::app.member_role[]) then
    v_summary := v_summary || pg_catalog.jsonb_build_object(
      'work', app.market_work(p_tenant_id));
  end if;
  return v_summary;
end $fn$;

-- ---------------------------------------------------------------------------
-- 4. What waits for an editor
-- ---------------------------------------------------------------------------
-- `awaiting_review` is what a reviewer can decide now, so a record sent back
-- for correction is not in it. Records of an archived company have left every
-- count (V32), and revenue is parked and in no figure (FR-061, D68).
--
-- `companies` says where to find each record: three of the numbers name the
-- company page that shows it, and what has no page yet is in `elsewhere`.
--
-- `security definer` for the reason price_change_counts is: the access check on
-- each row took 2 s at 50,000 records. It checks the role once instead. Those
-- roles may read every record of their tenant (the select policies of these
-- tables), so it counts nothing the caller could not open.
create function app.market_work(p_tenant_id uuid) returns jsonb
language plpgsql stable security definer set search_path = '' as $fn$
begin
  if not app.has_role(p_tenant_id, array['owner','admin','analyst']::app.member_role[]) then
    raise exception 'market_work: not an editor of tenant %', p_tenant_id
      using errcode = '42501';
  end if;
  return (
  with live as materialized (
    select c.id, c.name, c.review_state from public.companies c
     where c.tenant_id = p_tenant_id and c.archived_at is null
  ),
  goods as (
    select p.id, p.company_id, p.review_state from public.products p
     where p.tenant_id = p_tenant_id
  ),
  -- On its own, so that it is read by prices_awaiting_idx and not product by
  -- product with every approved price.
  costs as materialized (
    select x.product_id, x.review_state from public.prices x
     where x.tenant_id = p_tenant_id
       and x.review_state in ('submitted', 'under_review', 'resubmitted')
  ),
  pending as materialized (
    select w.page, w.company_id from (
      select 'products' as page, g.company_id, g.review_state from goods g
      union all
      select 'products', g.company_id, x.review_state from costs x
        join goods g on g.id = x.product_id
      union all
      select 'branches', x.company_id, x.review_state from public.locations x
       where x.tenant_id = p_tenant_id
      union all
      select case when x.location_id is null then 'products' else 'branches' end,
             coalesce(l.company_id, g.company_id), x.review_state
        from public.store_images x
        left join public.locations l on l.tenant_id = x.tenant_id and l.id = x.location_id
        left join goods g on g.id = x.product_id
       where x.tenant_id = p_tenant_id
      union all
      select 'campaigns', x.company_id, x.review_state from public.campaigns x
       where x.tenant_id = p_tenant_id
      union all
      select 'campaigns', x.company_id, x.review_state from public.promotions x
       where x.tenant_id = p_tenant_id
      union all
      select 'company', v.id, v.review_state from live v
      union all
      select 'elsewhere', g.company_id, x.review_state from public.features x
        join goods g on g.id = x.product_id where x.tenant_id = p_tenant_id
      union all
      select 'elsewhere', g.company_id, x.review_state from public.reviews x
        join goods g on g.id = x.product_id where x.tenant_id = p_tenant_id
      union all
      select 'elsewhere', g.company_id, x.review_state from public.messaging x
        join goods g on g.id = x.product_id where x.tenant_id = p_tenant_id
      union all
      select 'elsewhere', x.company_id, x.review_state from public.headcount x
       where x.tenant_id = p_tenant_id
      union all
      select 'elsewhere', coalesce(x.subject_company_id, g.company_id), x.review_state
        from public.market_share x left join goods g on g.id = x.subject_product_id
       where x.tenant_id = p_tenant_id
    ) w
     where w.review_state in ('submitted', 'under_review', 'resubmitted')
       -- A record of no company (a region's share, an old branch) still waits.
       and (w.company_id is null or w.company_id in (select v.id from live v))
  ),
  unplaced as (
    select l.company_id from public.v_approved_locations l
      join public.v_approved_companies c on c.tenant_id = l.tenant_id and c.id = l.company_id
     where l.tenant_id = p_tenant_id and l.geom is null
  ),
  -- One price that waits or was sent back is not a missing price.
  unpriced as (
    select p.company_id from public.v_approved_products p
      join public.v_approved_companies c on c.tenant_id = p.tenant_id and c.id = p.company_id
     where p.tenant_id = p_tenant_id
       and not exists (select 1 from public.prices x
                        where x.tenant_id = p.tenant_id and x.product_id = p.id
                          and x.review_state <> 'rejected')
  ),
  each as (
    select v.id, v.name,
           coalesce(w.products, 0) as products, coalesce(w.branches, 0) as branches,
           coalesce(w.campaigns, 0) as campaigns,
           (select count(*) from unplaced u where u.company_id = v.id) as unplaced,
           (select count(*) from unpriced u where u.company_id = v.id) as unpriced
      from live v
      left join (select company_id,
                        count(*) filter (where page = 'products') as products,
                        count(*) filter (where page = 'branches') as branches,
                        count(*) filter (where page = 'campaigns') as campaigns
                   from pending group by company_id) w on w.company_id = v.id
  )
  select pg_catalog.jsonb_build_object(
    'awaiting_review', (select count(*) from pending),
    'branches_without_location', (select count(*) from unplaced),
    'products_without_price', (select count(*) from unpriced),
    'awaiting_companies', (select count(*) from pending where page = 'company'),
    'awaiting_elsewhere', (select count(*) from pending
                            where page = 'elsewhere'
                               or (company_id is null and page <> 'company')),
    'companies', coalesce((
      select pg_catalog.jsonb_agg(pg_catalog.jsonb_build_object(
               'id', e.id, 'name', e.name,
               'awaiting_products', e.products, 'awaiting_branches', e.branches,
               'awaiting_campaigns', e.campaigns,
               'branches_without_location', e.unplaced,
               'products_without_price', e.unpriced) order by e.name, e.id)
        from each e
       where e.products + e.branches + e.campaigns + e.unplaced + e.unpriced > 0),
      '[]'::jsonb)));
end $fn$;

comment on function app.market_summary(uuid, date) is
  'The dashboard figures of one month (http-api.md §5). Approved records of '
  'companies that are not archived. Refuses an inactive tenant and '
  'anyone who may not open the dashboard (P0021), and a '
  'date that does not begin a month (P0022).';
comment on function app.market_work(uuid) is
  'What waits for an Owner, Admin or Analyst, and at which company. Counts '
  'records that are not approved. Runs as its owner after one role check; '
  'refuses anyone else (42501).';
comment on function app.price_change_counts(uuid, date) is
  'How many price changes of tracked competitors start in a month, up and down. '
  'Runs as its owner after one membership check; refuses anyone else (42501).';
revoke all on function app.market_summary(uuid, date), app.market_work(uuid),
  app.price_change_counts(uuid, date) from public;
grant execute on function app.market_summary(uuid, date), app.market_work(uuid),
  app.price_change_counts(uuid, date) to authenticated;
