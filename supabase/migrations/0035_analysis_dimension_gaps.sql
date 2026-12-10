-- Migration 35 — two spec 004 dimension columns that spec 010's figures
-- require and that spec 004's model could not express.
--
-- Both are cross-spec design gaps found while implementing the comparison
-- aggregate, and both are schema additions rather than reinterpretations of a
-- requirement -- the alternative in each case was to amend spec 010's contract
-- to ask for less, which the product owner declined. 0017 and 0021 are not
-- edited; the columns arrive here, forward-only.

-- ---------------------------------------------------------------------------
-- features.holds — FR-003's third cell state.
-- ---------------------------------------------------------------------------
-- spec 010 spec.md line 205 is explicit: "absence of a record is 'not known';
-- only a record stating the feature is not held reads as 'does not hold'."
-- spec 004 §4.3 designs `features` as (product_id, name, description) with no
-- polarity, so until now a row could only ever assert presence and every
-- absence collapsed to `not_known`. FR-003 asks for three distinct states and
-- the model could express two.
--
-- DEFAULT TRUE is the safe default and the honest one: every row that exists
-- today was written to say "this product has this feature", which is exactly
-- `holds = true`. A default of false would silently rewrite every existing
-- feature record into a negative assertion.
--
-- The column is a plain boolean rather than a three-valued enum because the
-- third state is the ABSENCE of a row, not a value in one. A nullable
-- `holds` would create two different encodings of "not known" -- no row, and a
-- row with null -- and the aggregate would have to treat them identically
-- while the matrix cell count differed between them.
alter table public.features
  add column holds boolean not null default true;

comment on column public.features.holds is
  'True: this product has this feature. False: a record asserting it does NOT '
  '(spec 010 FR-003 does_not_hold). Absence of any row is not_known -- a third '
  'state the row cannot carry, which is why this is boolean and not nullable.';

-- It joins the client write grants: asserting that a competitor lacks a
-- feature is ordinary market-research data entry, on the same footing as the
-- feature's name. review_state still gates whether it reaches a figure.
grant insert (holds), update (holds) on public.features to authenticated;

-- ---------------------------------------------------------------------------
-- locations.company_id — FR-009's presence figure.
-- ---------------------------------------------------------------------------
-- contracts/http-api.md §4 keys presence by company
-- (`presence: { "<company_id>": { locations, region_id, includes_descendants } }`),
-- but spec 004 §4.10 gives `locations` a region and nothing else, so no
-- location could be attributed to the company whose presence it evidences.
-- The figure was not computable as specified.
--
-- NULLABLE, because a location whose operator is unknown is a real and useful
-- record -- the region's store count is still market intelligence. A NOT NULL
-- column would have forced every existing and future row to name a company,
-- including the ones that exist precisely because we do not yet know whose
-- they are. The presence figure counts the rows that DO name a company and
-- reports the region total beside it.
alter table public.locations
  add column company_id uuid null;

-- House rule 3: every child reference carries the tenant, so no row can point
-- at another tenant's company even if an id were guessed. ON DELETE CASCADE
-- matches the rest of the company chain -- a deleted company takes its
-- attributed locations with it, and the invalidation trigger of T065 fires on
-- that delete so the figures follow.
alter table public.locations
  add constraint locations_tenant_company_fkey
  foreign key (tenant_id, company_id)
  references public.companies (tenant_id, id) on delete cascade;

-- The presence aggregate's access path: by tenant and company, filtered to the
-- rows that name one (house rule 7).
create index locations_tenant_company_idx
  on public.locations (tenant_id, company_id) where company_id is not null;

comment on column public.locations.company_id is
  'The company operating this location, or null when unknown. Nullable because '
  'a region store count is useful before attribution; spec 010 FR-009 counts '
  'the attributed rows per company.';

grant insert (company_id), update (company_id) on public.locations to authenticated;

-- ---------------------------------------------------------------------------
-- The two approved views must be recreated to see the new columns.
-- ---------------------------------------------------------------------------
-- `select f.*` expands to a fixed column list at CREATE time -- a view does not
-- track columns added to its base table afterwards. Verified: immediately after
-- the ALTERs above, v_approved_features had no `holds` and v_approved_locations
-- had no `company_id`, so the aggregates reading these views would never have
-- seen either column and the two additions above would have been inert.
--
-- CREATE OR REPLACE VIEW can append columns but cannot reorder or retype
-- existing ones, and `*` re-expands on replace, so the new column lands last
-- and every existing consumer keeps its positions. The filter clauses are
-- restated verbatim from 0031 -- a replace rewrites the whole definition, so
-- omitting them would silently drop the approved-only and archive filters and
-- turn both views into unfiltered base-table reads.
create or replace view public.v_approved_features with (security_invoker = true) as
  select f.* from public.features f
   join public.products p on p.tenant_id = f.tenant_id and p.id = f.product_id
   join public.companies c on c.tenant_id = p.tenant_id and c.id = p.company_id
   where f.review_state = 'approved' and c.archived_at is null;

create or replace view public.v_approved_locations with (security_invoker = true) as
  select l.* from public.locations l
   where l.review_state = 'approved';
