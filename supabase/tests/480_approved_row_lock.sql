-- 480_approved_row_lock.sql -- spec 005, the approved-row half of FR-008.
--
-- `app.tg_reviewed_row_lock()` as shipped in 0030 guards only `submitted`,
-- `under_review` and `resubmitted`. An **approved** row was left out, and the
-- per-dimension delete policy grants DELETE to `analyst`, so an Analyst could
-- permanently delete an approved record through an ordinary client session --
-- no Owner/Admin check, no mandatory reason, no audit entry. Verified by hand
-- 2026-12-12 against the live stack: `DELETE 1`.
--
-- Spec 005 requires an approved record to change only through
-- `app.edit_approved_record` (FR-009 / FR-010, contract section 5), which
-- applies the tenant's `approved_edit_policy`, demands a reason and writes
-- `review.approved_edited` / `review.deleted_approved`. That function does not
-- exist yet (tracked as T035). This file asserts the **guard**: until the
-- controlled path lands, nothing outside a writer context may touch an
-- approved row. The guard and the path are separate deliverables on purpose --
-- a lock with no path means approved records cannot be corrected at all, so
-- T035 remains blocking.
--
-- The assertion that keeps this honest is 6: ordinary draft work must still be
-- deletable. A guard that froze everything would satisfy 1-5 and be useless.
begin;
select plan(9);

select tests.create_user('own@arl.example') as owner   \gset
select tests.create_user('an@arl.example')  as analyst \gset
select tests.create_tenant('arl-acme') as acme \gset
select tests.join(:'acme', :'owner',   'owner');
select tests.join(:'acme', :'analyst', 'analyst');

select tests.act_as_operator();
insert into public.companies (tenant_id, kind, name, method) values
  (:'acme', 'competitor', 'Approved Co',  'manual'),
  (:'acme', 'competitor', 'Draft Co',     'manual'),
  (:'acme', 'competitor', 'Submitted Co', 'manual');
select id as approved_co from public.companies
 where tenant_id = :'acme' and name = 'Approved Co' \gset
select id as draft_co from public.companies
 where tenant_id = :'acme' and name = 'Draft Co' \gset
select id as submitted_co from public.companies
 where tenant_id = :'acme' and name = 'Submitted Co' \gset

update public.companies set review_state = 'approved'  where id = :'approved_co';
update public.companies set review_state = 'submitted' where id = :'submitted_co';

-- A second dimension, to prove the guard is not a one-table patch.
insert into public.market_share (tenant_id, value, period, subject_company_id, method)
  values (:'acme', 0.25, '2026-12', :'approved_co', 'manual');  -- a fraction, not a percent
select id as approved_share from public.market_share
 where tenant_id = :'acme' and period = '2026-12' \gset
update public.market_share set review_state = 'approved' where id = :'approved_share';

-- ---------------------------------------------------------------------------
-- 1-3. THE FINDING. An Analyst holds DELETE and UPDATE on the dimension by
-- policy, and that is correct for ordinary work -- but not against an approved
-- record, whose only legitimate route is the controlled function.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('an@arl.example');

select throws_ok(
  format($$delete from public.companies where id = %L$$, :'approved_co'),
  '42501'::char(5), NULL::text,
  'an Analyst cannot DELETE an approved record from a client session -- the '
  'reported hole: it bypassed the Owner/Admin gate, the mandatory reason and '
  'the review.deleted_approved audit entry'::text);

select throws_ok(
  format($$update public.companies set name = 'Renamed' where id = %L$$, :'approved_co'),
  '42501'::char(5), NULL::text,
  'nor EDIT one -- an approved edit must apply the tenant approved_edit_policy, '
  'which only app.edit_approved_record does'::text);

select tests.act_as_operator();
select is((select count(*) from public.companies where id = :'approved_co'),
          1::bigint,
          'and the row is still there: the refusal is a refusal, not an error '
          'raised after the write');

-- ---------------------------------------------------------------------------
-- 4. The lock is role-independent. An Owner may delete an approved record, but
-- only through the controlled path -- the gate is the reason and the audit
-- entry, not the role, so the raw client path is closed to them too.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('own@arl.example');
select throws_ok(
  format($$delete from public.companies where id = %L$$, :'approved_co'),
  '42501'::char(5), NULL::text,
  'an Owner is refused on the raw client path as well: the controlled function '
  'is what carries the reason and the audit row, so the role alone is not '
  'authority to delete an approved record'::text);

-- ---------------------------------------------------------------------------
-- 5. Every reviewable dimension, not just companies.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('an@arl.example');
select throws_ok(
  format($$delete from public.market_share where id = %L$$, :'approved_share'),
  '42501'::char(5), NULL::text,
  'the guard reaches a second dimension -- market_share, not only companies'::text);

-- ---------------------------------------------------------------------------
-- 6. NO WIDENING. This is the assertion that makes 1-5 worth having: a guard
-- that froze ordinary draft work would pass all of them and break the product.
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$delete from public.companies where id = %L$$, :'draft_co'),
  'a DRAFT record is still deletable by a writer -- the guard must not freeze '
  'work that has never been approved'::text);

-- ---------------------------------------------------------------------------
-- 7. The pre-existing in-review lock is untouched (0030, FR-008).
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$delete from public.companies where id = %L$$, :'submitted_co'),
  '42501'::char(5), NULL::text,
  'a submitted record is still frozen -- this migration adds a state, it does '
  'not replace the ones 0030 already guarded'::text);

-- ---------------------------------------------------------------------------
-- 8. The writer context still passes, which is what makes T035 buildable:
-- app.edit_approved_record will be a security-definer function owned by the
-- role that holds UPDATE on review_state, exactly like app.transition_record.
-- If this failed, the guard would have locked approved records out of reach of
-- their own future controlled path.
-- ---------------------------------------------------------------------------
select tests.act_as_operator();
select lives_ok(
  format($$update public.companies set name = 'Renamed By Writer' where id = %L$$, :'approved_co'),
  'a writer context may still mutate an approved row -- the discriminator is '
  'the context, not the state, so the controlled path remains possible'::text);

-- ---------------------------------------------------------------------------
-- 9. Attached everywhere, so a dimension added later cannot silently miss it.
-- ---------------------------------------------------------------------------
select is((select count(*) from pg_trigger t
            join pg_class c on c.oid = t.tgrelid
            join pg_namespace n on n.oid = c.relnamespace
            join pg_proc p on p.oid = t.tgfoid
           where n.nspname = 'public'
             and p.proname = 'tg_reviewed_row_lock'
             and not t.tgisinternal),
          13::bigint,
          'all thirteen reviewable dimensions carry the row lock');

select * from finish();
rollback;
