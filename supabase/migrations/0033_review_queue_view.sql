-- Migration 33 — spec 005 T016: v_review_queue.
-- The reviewer-facing read surface over the pending population (contract §7,
-- FR-014).
--
-- NEVER READ BY ANY AGGREGATE (research R8). This view is the one place in the
-- product where non-approved data is legitimately visible, and that makes it
-- the obvious wrong turn: an aggregate that read it would pull pending records
-- into a figure and breach FR-018 of spec 010 and Principle V at once. The
-- aggregates read v_approved_* and nothing else; spec 010's dashboard LINKS to
-- the queue route and does not query it (that spec's R14 is the same boundary
-- seen from the other side -- its item 8 carries no count precisely because a
-- pending count is this surface's business, not a figure's).
--
-- The role gate sits ABOVE this view, at the route (Analyst/Admin/Owner). The
-- view itself is security_invoker, so a Viewer querying it directly gets
-- nothing: migration 0032 narrowed every base-table select policy to approved
-- rows for Viewers, and every row here is non-approved by construction. The
-- two layers agree without either assuming the other (Principle VI).

create view public.v_review_queue with (security_invoker = true) as
with pending as (
  -- One branch per reviewable dimension, normalised to the shape contract §7
  -- names. fx_rates is absent: review-exempt (spec 004 §4.12), so it has no
  -- pending population to queue.
  select 'companies'::app.reviewable_dimension as entity_type,
         tenant_id, id, review_state, method, confidence, source_locator,
         created_at, updated_at
    from public.companies
  union all
  select 'products', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.products
  union all
  select 'features', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.features
  union all
  select 'prices', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.prices
  union all
  select 'revenue', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.revenue
  union all
  select 'market_share', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.market_share
  union all
  select 'reviews', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.reviews
  union all
  select 'messaging', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.messaging
  union all
  select 'headcount', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.headcount
  union all
  select 'locations', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.locations
  union all
  select 'store_images', tenant_id, id, review_state, method, confidence,
         source_locator, created_at, updated_at from public.store_images
)
select p.tenant_id,
       p.entity_type,
       p.id            as entity_id,
       p.review_state  as state,
       p.method,
       p.confidence,
       p.source_locator,
       p.created_at,
       p.updated_at,
       -- The submitter's own entry: who put this in the queue and when. Taken
       -- from the EARLIEST submitted entry rather than the latest, so a record
       -- that went round the correction loop still shows when it first entered
       -- review -- which is the age a reviewer triaging the queue cares about.
       sub.actor_id    as submitted_by,
       sub.created_at  as submitted_at
  from pending p
  left join lateral (
    select r.actor_id, r.created_at
      from public.record_reviews r
     where r.tenant_id   = p.tenant_id
       and r.entity_type = p.entity_type
       and r.entity_id   = p.id
       and r.to_state    = 'submitted'
     order by r.created_at
     limit 1
  ) sub on true
 where p.review_state in ('submitted', 'under_review',
                          'correction_requested', 'resubmitted');

-- LEFT join, not inner: a record created directly at `submitted` by a service
-- path has its first entry written with from_state null, but one promoted into
-- the queue by some future path might have no submitted entry at all. An inner
-- join would drop such a row from the queue entirely -- a record stuck pending
-- and invisible to the only surface that could clear it.

revoke all on public.v_review_queue from anon, authenticated;
grant select on public.v_review_queue to authenticated;

comment on view public.v_review_queue is
  'The pending population across the eleven reviewable dimensions (FR-014). '
  'Role gate is at the route; never read by any aggregate (research R8).';
