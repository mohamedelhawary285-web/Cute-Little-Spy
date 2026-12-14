-- pgTAP: AI auto-approval — spec 005 T015, FR-011, US4.
--
-- `app.try_auto_approve` (0047) is the system's one auto-approval path; the
-- settings it reads are written by an Owner through `app.set_auto_approval`
-- (0051). `491_approved_edit_path.sql` proves the refusal branches it can reach
-- and the grant shape; this file proves the ELIGIBLE branch end to end.
--
-- SCAFFOLDING, AND WHY IT IS HONEST. `app.tg_method_manual_only` refuses every
-- non-manual row on insert and update ("provenance method not yet supported")
-- until spec 007's AI ingest lands, so no AI row can exist today and the
-- eligible branch is otherwise unreachable. Inside this transaction only, as
-- the table owner, the trigger is disabled on `companies` and `prices` so the
-- rows spec 007 will create can be built here; the ROLLBACK at the end
-- restores it. Nothing about the function under test is changed — the same
-- technique `070_helpers.sql` uses for a deferred constraint.
--
-- "A field observation is never auto-approved": field observations have no
-- row type until spec 008. The function refuses any method other than 'ai',
-- so the case is exercised with the two non-AI provenances that exist,
-- 'manual' and 'mapped'.

begin;
select plan(18);

select tests.create_tenant('aa-acme', 'active') as t \gset
select tests.create_user('ow@aa.example') as ow \gset
select tests.join(:'t', :'ow', 'owner');

alter table public.companies disable trigger tg_companies_method_manual_only;
alter table public.products  disable trigger tg_products_method_manual_only;
alter table public.prices    disable trigger tg_prices_method_manual_only;

-- AI-extracted records, submitted: high confidence on companies (to be
-- listed) and prices (not listed); one below the threshold.
insert into public.companies (tenant_id, kind, name, country, method, confidence, review_state)
  values (:'t', 'competitor', 'AI high', 'SA', 'ai', 0.97, 'submitted') returning id as ai_hi \gset
insert into public.companies (tenant_id, kind, name, country, method, confidence, review_state)
  values (:'t', 'competitor', 'AI low', 'SA', 'ai', 0.60, 'submitted') returning id as ai_lo \gset
insert into public.companies (tenant_id, kind, name, country, method, review_state)
  values (:'t', 'competitor', 'Manual', 'SA', 'manual', 'submitted') returning id as man \gset
insert into public.companies (tenant_id, kind, name, country, method, review_state)
  values (:'t', 'competitor', 'Mapped', 'SA', 'mapped', 'submitted') returning id as mapped \gset
insert into public.companies (tenant_id, kind, name, country, method, confidence, review_state)
  values (:'t', 'competitor', 'AI draft', 'SA', 'ai', 0.99, 'draft') returning id as ai_draft \gset
insert into public.products (tenant_id, company_id, sku, name, method, review_state)
  values (:'t', :'man', 'W-1', 'Widget', 'manual', 'approved') returning id as prod \gset
insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method, confidence, review_state)
  values (:'t', :'prod', 10, 'SAR', current_date, 'ai', 0.99, 'submitted') returning id as ai_price \gset

-- 1-2. off by default: a high-confidence AI record waits
select is(app.try_auto_approve('companies', :'ai_hi'), false,
  'auto-approval is off by default: a 0.97 AI record is not approved');
select is((select review_state::text from public.companies where id = :'ai_hi'), 'submitted',
  'and it waits in the queue');

-- 3-4. the Owner enables it through the settings write path, and it is audited
select tests.authenticate_as('ow@aa.example');
select lives_ok(format('select app.set_auto_approval(%L, true, 0.90, array[%L])', :'t', 'companies'),
  'the Owner enables auto-approval for companies at 0.90');
select tests.act_as_operator();
select is((select count(*) from public.audit_log
            where tenant_id = :'t' and action = 'tenant.auto_approval_changed' and actor_id = :'ow'),
  1::bigint, 'the enabling is audited, attributed to the Owner');

-- 5-10. eligible: approved by the system, in the shape of a human approval
select is(app.try_auto_approve('companies', :'ai_hi'), true,
  'an AI record above the threshold on a listed dimension is auto-approved');
select is((select review_state::text from public.companies where id = :'ai_hi'), 'approved',
  'and it is approved');
select is(
  (select array_agg(from_state::text || '>' || to_state::text order by created_at, to_state)
     from public.record_reviews where entity_id = :'ai_hi'),
  array['submitted>under_review', 'under_review>approved'],
  'it walked the human path: claimed, then approved');
select is(
  (select array_agg(distinct actor_type::text) from public.record_reviews where entity_id = :'ai_hi'),
  array['system'], 'every review entry is actor_type system');
select is(
  (select array_agg(distinct coalesce(actor_id::text, 'null')) from public.record_reviews where entity_id = :'ai_hi'),
  array['null'], 'with no human actor');
select is(
  (select count(*) from public.audit_log
    where entity_id = :'ai_hi' and action = 'review.auto_approved' and actor_type = 'system'),
  1::bigint, 'the approval is audited as review.auto_approved by the system');

-- 11-16. never auto-approved
select is(app.try_auto_approve('companies', :'ai_lo'), false,
  'an AI record below the threshold is not auto-approved');
select is(app.try_auto_approve('prices', :'ai_price'), false,
  'a 0.99 AI record on a dimension the tenant did not list is not auto-approved');
select is(app.try_auto_approve('companies', :'man'), false,
  'a manual entry is never auto-approved');
select is(app.try_auto_approve('companies', :'mapped'), false,
  'a mapped (non-AI) record is never auto-approved: the stand-in for a field observation until spec 008');
select is(app.try_auto_approve('companies', :'ai_draft'), false,
  'a draft is not auto-approved: only a submitted record enters the path');
select is(
  (select array_agg(review_state::text order by name) from public.companies
    where id in (:'ai_lo', :'man', :'mapped', :'ai_draft')),
  array['draft', 'submitted', 'submitted', 'submitted'],
  'and none of them moved');

-- 17-18. switching it off stops it
select tests.authenticate_as('ow@aa.example');
select app.set_auto_approval(:'t', false, null, null);
select tests.act_as_operator();
update public.companies set confidence = 0.95 where id = :'ai_lo';
select is(app.try_auto_approve('companies', :'ai_lo'), false,
  'once the Owner disables it, an eligible record is no longer auto-approved');
select is((select review_state::text from public.prices where id = :'ai_price'), 'submitted',
  'the unlisted price is still waiting for a human');

select * from finish();
rollback;
