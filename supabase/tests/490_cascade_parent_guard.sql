-- 490_cascade_parent_guard.sql -- spec 005 T038.
--
-- THE BYPASS. `app.tg_reviewed_row_lock()` (0030, widened by 0045) refuses a
-- client-session UPDATE or DELETE of a row that is under review or approved.
-- It does NOT hold against an `ON DELETE CASCADE`, because PostgreSQL runs a
-- referential action as the **referencing table's owner**: inside the cascaded
-- delete `current_user` is the table owner, which does hold UPDATE on
-- `review_state`, so `app.review_writer_context()` returns true and the lock
-- waves the row through. Measured on PG 17.12 with a probe trigger before this
-- file existed: an Analyst deleted a DRAFT company and the cascade destroyed
-- its APPROVED market_share child, with no Owner/Admin gate, no reason and no
-- audit entry.
--
-- It is not a regression from 0045. The same probe with a SUBMITTED child -- a
-- state 0030 has guarded since spec 005 landed -- is destroyed too. 0045
-- inherited a porous guard. `480_approved_row_lock.sql` could not catch it
-- because the draft row in its no-widening assertion has no children.
--
-- THE GUARD HERE is at the parent, which is the only place the bypass can be
-- opened: a client-initiated parent delete. At that point the cascade has not
-- begun, `current_user` is still the client, and the existing discriminator
-- works correctly. The alternative -- requiring an unforgeable intent marker in
-- addition to the privilege, so a cascade is refused for lacking it -- closes
-- the class rather than the instance, but it redefines
-- `app.review_writer_context` and every caller and test that depends on it.
-- Recorded on T038; this is the containment step.
--
-- Assertions 6-8 are the load-bearing ones. A guard that simply refused parent
-- deletes would satisfy 1-5 and make the product unusable: ordinary draft work
-- must still be deletable, and a rejected child must not pin its parent forever.
begin;
select plan(11);

select tests.create_user('own@cpg.example') as owner   \gset
select tests.create_user('an@cpg.example')  as analyst \gset
select tests.create_tenant('cpg-acme') as acme \gset
select tests.join(:'acme', :'owner',   'owner');
select tests.join(:'acme', :'analyst', 'analyst');

select tests.act_as_operator();

insert into public.regions (tenant_id, name_en, name_ar, country)
  values (:'acme', 'CPG Region', 'CPG Region AR', 'SA');
select id as region from public.regions where tenant_id = :'acme' \gset

-- Five draft companies, differing only in the state of their cascade child.
insert into public.companies (tenant_id, kind, name, method) values
  (:'acme', 'competitor', 'Has Approved Child',  'manual'),
  (:'acme', 'competitor', 'Has Submitted Child', 'manual'),
  (:'acme', 'competitor', 'Has Draft Child',     'manual'),
  (:'acme', 'competitor', 'Has No Child',        'manual'),
  (:'acme', 'competitor', 'Has Rejected Child',  'manual'),
  (:'acme', 'own',        'Owns A Product',      'manual');
select id as co_appr  from public.companies where tenant_id=:'acme' and name='Has Approved Child'  \gset
select id as co_subm  from public.companies where tenant_id=:'acme' and name='Has Submitted Child' \gset
select id as co_draft from public.companies where tenant_id=:'acme' and name='Has Draft Child'     \gset
select id as co_none  from public.companies where tenant_id=:'acme' and name='Has No Child'        \gset
select id as co_rej   from public.companies where tenant_id=:'acme' and name='Has Rejected Child'  \gset
select id as co_prod  from public.companies where tenant_id=:'acme' and name='Owns A Product'      \gset

insert into public.market_share (tenant_id, value, period, subject_company_id, method) values
  (:'acme', 0.10, '2026-12', :'co_appr',  'manual'),
  (:'acme', 0.11, '2026-12', :'co_subm',  'manual'),
  (:'acme', 0.12, '2026-12', :'co_draft', 'manual'),
  (:'acme', 0.13, '2026-12', :'co_rej',   'manual');
select id as share_appr from public.market_share
 where tenant_id=:'acme' and subject_company_id=:'co_appr' \gset
update public.market_share set review_state='approved'
 where subject_company_id = :'co_appr';
update public.market_share set review_state='submitted'
 where subject_company_id = :'co_subm';
update public.market_share set review_state='rejected'
 where subject_company_id = :'co_rej';

-- A product with an approved price, to prove the guard is not companies-only.
insert into public.products (tenant_id, company_id, sku, name, method)
  values (:'acme', :'co_prod', 'CPG-1', 'Guarded Product', 'manual');
select id as prod from public.products where tenant_id=:'acme' \gset
insert into public.prices (tenant_id, product_id, amount, currency, effective_from, method)
  values (:'acme', :'prod', 10, 'SAR', '2026-12-01', 'manual');
update public.prices set review_state='approved' where product_id = :'prod';

-- A region with an approved location: regions carry NO review_state of their
-- own, so the guard must protect a parent that is not itself reviewable.
insert into public.locations (tenant_id, region_id, name, country, method)
  values (:'acme', :'region', 'Guarded Location', 'SA', 'manual');
update public.locations set review_state='approved' where region_id = :'region';

-- ---------------------------------------------------------------------------
-- 1-3. THE BYPASS, both halves: the approved child 0045 added, and the
-- submitted child 0030 always claimed to protect.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('an@cpg.example');

select throws_ok(
  format($$delete from public.companies where id = %L$$, :'co_appr'),
  '42501'::char(5), NULL::text,
  'deleting a draft company is refused while a cascade child is APPROVED -- the '
  'reported bypass: the cascade ran as the table owner and the row lock let it '
  'through'::text);

select throws_ok(
  format($$delete from public.companies where id = %L$$, :'co_subm'),
  '42501'::char(5), NULL::text,
  'and while a cascade child is SUBMITTED -- this half was reachable before '
  '0045 too, so the gap predates it'::text);

select tests.act_as_operator();
select is((select count(*) from public.market_share where id = :'share_appr'),
          1::bigint,
          'the approved child survived: the refusal happened before the cascade, '
          'not after it');

-- ---------------------------------------------------------------------------
-- 4-5. Not companies-only, and not reviewable-parents-only.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('an@cpg.example');
select throws_ok(
  format($$delete from public.products where id = %L$$, :'prod'),
  '42501'::char(5), NULL::text,
  'a product with an approved price is protected too -- the guard follows the '
  'cascade graph, not one table'::text);

select tests.authenticate_as('own@cpg.example');
select throws_ok(
  format($$delete from public.regions where id = %L$$, :'region'),
  '42501'::char(5), NULL::text,
  'and a REGION with an approved location, though regions carry no review_state '
  'of their own -- an Owner holds the delete policy here, so the role is not '
  'what protects the data'::text);

-- ---------------------------------------------------------------------------
-- 6-8. NO WIDENING. Without these the guard could simply refuse every parent
-- delete and still pass everything above.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('an@cpg.example');

select lives_ok(
  format($$delete from public.companies where id = %L$$, :'co_draft'),
  'a draft company whose children are all DRAFT is still deletable -- ordinary '
  'work is untouched'::text);

select lives_ok(
  format($$delete from public.companies where id = %L$$, :'co_none'),
  'a childless draft company is still deletable (the 480 no-widening case, '
  'reasserted here because this guard is the one that could break it)'::text);

select lives_ok(
  format($$delete from public.companies where id = %L$$, :'co_rej'),
  'a REJECTED child does not pin its parent: rejected is not a protected state, '
  'so it must not become undeletable by proxy'::text);

-- ---------------------------------------------------------------------------
-- 9. The controlled path is still reachable, which is what keeps T035
-- buildable: app.edit_approved_record will run as the owner, exactly as
-- app.transition_record does.
-- ---------------------------------------------------------------------------
select tests.act_as_operator();
select lives_ok(
  format($$delete from public.companies where id = %L$$, :'co_appr'),
  'a writer context may still delete a parent with an approved child -- the '
  'discriminator is the context, not the child state'::text);

-- ---------------------------------------------------------------------------
-- 10. DRIFT GUARD. Every cascade FK into a table that carries review_state
-- must have a parent guard on its parent. A new dimension or a new cascade
-- added later fails here rather than silently reopening the bypass.
-- ---------------------------------------------------------------------------
select is((select count(*)
             from pg_constraint con
             join pg_class src on src.oid = con.conrelid
             join pg_class tgt on tgt.oid = con.confrelid
            where con.contype = 'f'
              and con.confdeltype = 'c'
              and tgt.relname <> 'tenants'
              and exists (select 1 from pg_attribute ra
                           where ra.attrelid = con.conrelid
                             and ra.attname = 'review_state' and ra.attnum > 0)
              and not exists (select 1 from pg_trigger t
                               join pg_proc p on p.oid = t.tgfoid
                              where t.tgrelid = con.confrelid
                                and not t.tgisinternal
                                and p.proname = 'tg_reviewed_child_lock')),
          0::bigint,
          'every cascade FK into a reviewable table has a parent guard on its '
          'parent -- no uncovered cascade path remains');

-- ---------------------------------------------------------------------------
-- 11. Assertion 10 accepts ANY guard on the parent. This one needs the guard to
-- name the child: 0062 and 0063 added cascades to parents that already had one.
-- ---------------------------------------------------------------------------
select is((select string_agg(src.relname || ':' || a.attname || ' on ' || tgt.relname, ', '
                             order by src.relname, a.attname)
             from pg_constraint con
             join pg_class src on src.oid = con.conrelid
             join pg_class tgt on tgt.oid = con.confrelid
             cross join lateral unnest(con.conkey, con.confkey) as k(child, parent)
             join pg_attribute a  on a.attrelid  = con.conrelid  and a.attnum  = k.child
             join pg_attribute pa on pa.attrelid = con.confrelid and pa.attnum = k.parent
                                 and pa.attname = 'id'
            where con.contype = 'f'
              and con.confdeltype = 'c'
              and tgt.relname <> 'tenants'
              and exists (select 1 from pg_attribute ra
                           where ra.attrelid = con.conrelid
                             and ra.attname = 'review_state' and ra.attnum > 0)
              and not exists (select 1 from pg_trigger t
                               join pg_proc p on p.oid = t.tgfoid
                              where t.tgrelid = con.confrelid
                                and not t.tgisinternal
                                and p.proname = 'tg_reviewed_child_lock'
                                and pg_get_triggerdef(t.oid)
                                    like '%''' || src.relname || ':' || a.attname || '''%')),
          null::text,
          'every cascade pair is named in its parent''s guard, not just any guard');

select * from finish();
rollback;
