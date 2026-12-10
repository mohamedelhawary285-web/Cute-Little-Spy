-- Migration 31 — spec 005 T012: the approved views and v_prices_base_currency.
-- Contract §6; chains per data-model.md §5 and research R4.
--
-- Every view is SECURITY INVOKER: it runs inside the caller's own RLS session,
-- so isolation comes from the base tables' policies and never from the view
-- itself. A security_definer view here would be a tenant-isolation hole
-- wearing the shape of a convenience -- it would read as the view's owner and
-- hand every tenant's approved rows to anyone holding the SELECT grant.
--
-- Each view filters on two things (FR-012, SC-002):
--   1. review_state = 'approved', and
--   2. the owning company is not archived.
--
-- Archiving is not an un-approval: the rows keep their state and simply stop
-- appearing here (spec 005 data-model §2). That is why the archive test lives
-- in the view rather than in a trigger that would rewrite review_state.
--
-- fx_rates gets NO approved view. It is tenant-maintained operational config,
-- exempt from the review gate by spec 004 §4.12, and its rows are consumed the
-- moment they are inserted -- v_prices_base_currency below reads it directly,
-- regardless of review_state, which is the whole reason a tenant's own rate
-- never waits for approval.

-- ---------------------------------------------------------------------------
-- Tier 1 — companies: its own flag.
-- ---------------------------------------------------------------------------
create view public.v_approved_companies with (security_invoker = true) as
  select c.* from public.companies c
   where c.review_state = 'approved'
     and c.archived_at is null;

-- ---------------------------------------------------------------------------
-- Tier 2 — the company's direct children: products, headcount.
-- ---------------------------------------------------------------------------
create view public.v_approved_products with (security_invoker = true) as
  select p.* from public.products p
   join public.companies c
     on c.tenant_id = p.tenant_id and c.id = p.company_id
   where p.review_state = 'approved'
     and c.archived_at is null;

create view public.v_approved_headcount with (security_invoker = true) as
  select h.* from public.headcount h
   join public.companies c
     on c.tenant_id = h.tenant_id and c.id = h.company_id
   where h.review_state = 'approved'
     and c.archived_at is null;

-- ---------------------------------------------------------------------------
-- Tier 3 — the product's children, which reach the company through it:
-- features, prices, revenue, reviews, messaging, store_images.
-- ---------------------------------------------------------------------------
-- The join to products is NOT filtered on the product's own review_state, and
-- that is a deliberate reading of §5: the chain resolves the ARCHIVE flag, and
-- the clause the spec states is "the owning company is not archived". Making a
-- price's visibility depend on its product's approval as well would be a
-- second, unstated rule -- and it would make a figure change when a product
-- was reviewed, not when the price was.
--
-- Every join carries the tenant on both sides (house rule 3's shape, applied
-- to reads): a join on id alone would be a cross-tenant leak the moment two
-- tenants held the same uuid, and the composite keys make that unrepresentable.
create view public.v_approved_features with (security_invoker = true) as
  select f.* from public.features f
   join public.products p on p.tenant_id = f.tenant_id and p.id = f.product_id
   join public.companies c on c.tenant_id = p.tenant_id and c.id = p.company_id
   where f.review_state = 'approved' and c.archived_at is null;

create view public.v_approved_prices with (security_invoker = true) as
  select pr.* from public.prices pr
   join public.products p on p.tenant_id = pr.tenant_id and p.id = pr.product_id
   join public.companies c on c.tenant_id = p.tenant_id and c.id = p.company_id
   where pr.review_state = 'approved' and c.archived_at is null;

create view public.v_approved_revenue with (security_invoker = true) as
  select r.* from public.revenue r
   join public.products p on p.tenant_id = r.tenant_id and p.id = r.product_id
   join public.companies c on c.tenant_id = p.tenant_id and c.id = p.company_id
   where r.review_state = 'approved' and c.archived_at is null;

create view public.v_approved_reviews with (security_invoker = true) as
  select rv.* from public.reviews rv
   join public.products p on p.tenant_id = rv.tenant_id and p.id = rv.product_id
   join public.companies c on c.tenant_id = p.tenant_id and c.id = p.company_id
   where rv.review_state = 'approved' and c.archived_at is null;

create view public.v_approved_messaging with (security_invoker = true) as
  select m.* from public.messaging m
   join public.products p on p.tenant_id = m.tenant_id and p.id = m.product_id
   join public.companies c on c.tenant_id = p.tenant_id and c.id = p.company_id
   where m.review_state = 'approved' and c.archived_at is null;

create view public.v_approved_store_images with (security_invoker = true) as
  select s.* from public.store_images s
   join public.products p on p.tenant_id = s.tenant_id and p.id = s.product_id
   join public.companies c on c.tenant_id = p.tenant_id and c.id = p.company_id
   where s.review_state = 'approved' and c.archived_at is null;

-- ---------------------------------------------------------------------------
-- Tier 4 — locations: a region has no company, so the state filter is the
-- whole rule (§5).
-- ---------------------------------------------------------------------------
create view public.v_approved_locations with (security_invoker = true) as
  select l.* from public.locations l
   where l.review_state = 'approved';

-- ---------------------------------------------------------------------------
-- Tier 5 — market_share: an exclusive arc, so the chain depends on which
-- subject the row carries (§5, research R4).
-- ---------------------------------------------------------------------------
-- LEFT joins, not inner: a region-subject row has no company to join to, and
-- an inner join would silently drop every one of them. The archive test is
-- then "no archived company anywhere in this row's chain", which is true by
-- default for a region subject -- the state filter alone, exactly as §5 says.
create view public.v_approved_market_share with (security_invoker = true) as
  select ms.* from public.market_share ms
   left join public.companies sc
     on sc.tenant_id = ms.tenant_id and sc.id = ms.subject_company_id
   left join public.products sp
     on sp.tenant_id = ms.tenant_id and sp.id = ms.subject_product_id
   left join public.companies spc
     on spc.tenant_id = sp.tenant_id and spc.id = sp.company_id
   where ms.review_state = 'approved'
     and (ms.subject_company_id is null or sc.archived_at is null)
     and (ms.subject_product_id is null or spc.archived_at is null);

-- ---------------------------------------------------------------------------
-- v_prices_base_currency — FR-013, research R5.
-- ---------------------------------------------------------------------------
-- Conversion at each price's OWN effective date, not at today's rate: the rate
-- row with the greatest valid_from that is still ≤ the price's effective_from.
-- A retroactive rate correction therefore restates the figures it should and
-- leaves the others alone, which is what spec 010's fx_rate tenant-wide
-- dependency exists to catch.
--
-- A price with NO rate effective at its date is EXCLUDED rather than zeroed or
-- passed through unconverted. Zeroing would be silently wrong money; passing
-- it through would mix currencies in one total. Spec 010 counts the difference
-- between this view and v_approved_prices and reports it (FR-006 there), which
-- is only possible because the exclusion is clean.
--
-- The lateral is the open-ended lookup: ORDER BY valid_from DESC LIMIT 1 over
-- the rates at or before the price's date. fx_rates is read WITHOUT a
-- review_state filter, per spec 004 §4.12's exemption.
create view public.v_prices_base_currency with (security_invoker = true) as
  select ap.*,
         fx.rate_to_base                as rate,
         ap.amount * fx.rate_to_base    as base_amount
    from public.v_approved_prices ap
   cross join lateral (
     select f.rate_to_base
       from public.fx_rates f
      where f.tenant_id = ap.tenant_id
        and f.currency  = ap.currency
        and f.valid_from <= ap.effective_from
      order by f.valid_from desc
      limit 1
   ) fx;

-- ---------------------------------------------------------------------------
-- Grants: read-only surfaces (contract §6).
-- ---------------------------------------------------------------------------
-- SELECT to authenticated and nothing else. A view over a base table whose own
-- policies deny writes could not accept one anyway, but the grant is withheld
-- explicitly so the surface cannot become writable by someone later marking a
-- view auto-updatable.
do $do$
declare v text;
begin
  foreach v in array array['v_approved_companies','v_approved_products',
                           'v_approved_features','v_approved_prices',
                           'v_approved_revenue','v_approved_market_share',
                           'v_approved_reviews','v_approved_messaging',
                           'v_approved_headcount','v_approved_locations',
                           'v_approved_store_images','v_prices_base_currency']
  loop
    execute pg_catalog.format('revoke all on public.%I from anon, authenticated', v);
    execute pg_catalog.format('grant select on public.%I to authenticated', v);
  end loop;
end $do$;

comment on view public.v_prices_base_currency is
  'Approved prices converted at the rate effective on each price own date '
  '(FR-013). A price with no effective rate is excluded, not zeroed; spec 010 '
  'counts the difference against v_approved_prices.';
