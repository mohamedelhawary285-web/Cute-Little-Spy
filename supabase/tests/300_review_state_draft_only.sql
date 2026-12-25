-- pgTAP: who may write review_state — spec 004 T025 (FR-006), rewritten by
-- spec 005 T008.
--
-- THE HANDOVER THIS FILE RECORDS. In spec 004 review_state was draft-only
-- everywhere: app.tg_review_state_draft_only() refused any non-draft value,
-- because no lifecycle existed to move it legitimately. Spec 005 delivers that
-- lifecycle, so migration 0030 drops the draft-only guard from the eleven
-- reviewable dimensions and replaces it with two narrower ones -- in the same
-- transaction, per research R2, so there is no window in which the column is
-- both writable and unguarded.
--
-- This file flips with that migration rather than after it: the old P0009
-- assertions and the new guard cannot both hold, and leaving them would have
-- made the suite red between the two changes. The companies-level refusal is
-- now 42501 from app.tg_review_state_immutable and is asserted in
-- 420_transition_matrix.sql alongside the rest of the machine; what stays here
-- is the part spec 004 still owns -- the grant layer, the default, and the
-- review-exempt table that keeps the old guard.
--
-- fx_rates is the one dimension that KEEPS app.tg_review_state_draft_only():
-- it is tenant-maintained operational config, exempt from the review gate by
-- spec 004 §4.12, so it gains no transition path and must not be movable at
-- all.

begin;
select plan(7);

select tests.create_user('rs@mdr.example') as owner \gset
select tests.create_tenant('mdr-acme', 'active') as acme \gset
select tests.join(:'acme', :'owner', 'owner');

-- ---------------------------------------------------------------------------
-- 1. the review-exempt table keeps spec 004's guard, and it still fires for a
-- context holding every privilege -- so a pass here proves the TRIGGER is the
-- refuser, not a grant.
-- ---------------------------------------------------------------------------
select tests.act_as_operator();
select throws_ok(
  format($$insert into public.fx_rates (tenant_id, currency, rate_to_base, valid_from, method, review_state)
          values (%L, 'USD', 3.75, current_date, 'manual', 'submitted')$$, :'acme'),
  'P0009'::char(5), NULL::text,
  'fx_rates still refuses a non-draft review_state (P0009): review-exempt, so it '
  'gains no lifecycle and must not move'::text);

-- ---------------------------------------------------------------------------
-- 2. the draft-only trigger is gone from the reviewable dimensions and present
-- on fx_rates. Asserted on the catalog, because this is the structural half of
-- the handover and a silent reattachment would reintroduce a guard the
-- lifecycle has to work around.
-- ---------------------------------------------------------------------------
select is((select coalesce(string_agg(c.relname, ', ' order by c.relname), '')
             from pg_trigger t
             join pg_class c on c.oid = t.tgrelid
            where not t.tgisinternal
              and t.tgfoid = 'app.tg_review_state_draft_only'::regproc),
          'fx_rates',
          'exactly one table still carries the draft-only guard, and it is fx_rates');

-- ---------------------------------------------------------------------------
-- 3. the grant layer: a client naming the column at all is refused before any
-- trigger runs.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('rs@mdr.example');
select throws_ok(
  format($$insert into public.companies (tenant_id, kind, name, method, review_state)
          values (%L, 'own', 'Client Co', 'manual', 'draft')$$, :'acme'),
  '42501'::char(5), NULL::text,
  'naming review_state at all is refused: the column carries no client write grant'::text);

-- ---------------------------------------------------------------------------
-- 4-5. the legitimate path: no review_state named, the row lands at draft.
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$insert into public.companies (tenant_id, kind, name, method)
          values (%L, 'own', 'Draft Co', 'manual')$$, :'acme'),
  'a write that does not name review_state succeeds');
select is((select review_state::text from public.companies
            where tenant_id = :'acme' and name = 'Draft Co'),
          'draft',
          'and the row lands at draft -- the only entry state a client can reach');

-- ---------------------------------------------------------------------------
-- 6. the new guard, from the client side: an UPDATE of the column is refused
-- 42501 even though the row is at draft and so not row-locked. 420 proves the
-- same for an Owner and proves the transition function may move it.
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$update public.companies set review_state = 'submitted' where tenant_id = %L$$, :'acme'),
  '42501'::char(5), NULL::text,
  'a client session cannot update review_state (tg_review_state_immutable)'::text);

-- ---------------------------------------------------------------------------
-- 7. no client role holds a write grant on the column, on any dimension.
-- ---------------------------------------------------------------------------
select is((select count(*) from information_schema.column_privileges
            where table_schema = 'public'
              and table_name in ('companies','products','features','prices','revenue',
                                 'market_share','reviews','messaging','headcount',
                                 'locations','store_images','campaigns','promotions','fx_rates')
              and column_name = 'review_state'
              and grantee in ('anon','authenticated','service_role')
              and privilege_type in ('INSERT','UPDATE')),
          0::bigint,
          'review_state carries no INSERT/UPDATE grant for any client role');

select * from finish();
rollback;
