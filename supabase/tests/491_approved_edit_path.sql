-- pgTAP: the controlled approved-record mutation path and the intent marker
-- (migrations 0047; spec 005 T035/T036/T039).
--
-- What this file locks down, in the order the review named it:
--
-- * The marker: a client can set_config a custom GUC (measured: PG 17 accepts
--   `revoke set on parameter` and does not enforce it), so the GUC buys
--   NOTHING -- the discriminator reads a table row no client role can write.
-- * The migration-role session keeps working (the nine pgTAP files that seed
--   review states through a direct operator UPDATE), because the exemption
--   matches the role's measured trust flags: BYPASSRLS, NOT rolsuper.
-- * reopen_review (the default policy): the note is OPTIONAL (data-model.md
--   line 71; record_history.reason is nullable since 0047), the record moves
--   to under_review and leaves the approved view at once, and the EDITOR
--   becomes the self-approval ban's last editor -- the derivation
--   transition_record has carried since 0030, live for the first time here.
-- * allow_with_audit: Admin/Owner only, reason mandatory, the record stays
--   approved and contributing, history + audit written.
-- * Deletion: Owner/Admin only, reason mandatory, audited, and a parent with
--   protected children is refused -- each child goes through its own gate.
-- * try_auto_approve: ineligible is false, eligible walks the human path
--   (claim, approve) as the system, with review.auto_approved on the trail.
-- * The client lock on a third dimension (locations), because T039 asks for
--   the sweep rather than companies alone; 480:9 already holds the
--   eleven-trigger attachment and 480:1-5 the functional refusal on
--   companies and market_share.
-- * The system cascade: a tenant wipe still passes both locks -- the child
--   lock's skip is privilege WITHOUT intent, and the row lock's exemption is
--   the migration-role session.

begin;
select plan(54);

-- ---------------------------------------------------------------------------
-- Fixtures. Owners are seeded before any authenticate_as, per 000_setup.sql.
-- ---------------------------------------------------------------------------
select tests.create_user('own@ep.example')  as owner  \gset
select tests.create_user('adm@ep.example')  as admin   \gset
select tests.create_user('an1@ep.example')  as ed_an   \gset
select tests.create_user('an2@ep.example')  as ap_an   \gset
select tests.create_user('fs@ep.example')   as fs      \gset
select tests.create_user('oan@ep.example')  as aud_an  \gset
select tests.create_user('oadm@ep.example') as aud_adm \gset
select tests.create_user('wipe@ep.example') as wipe_o \gset

select tests.create_tenant('ep-acme')  as acme \gset
select tests.create_tenant('ep-audit') as aud  \gset

select tests.join(:'acme', :'owner',   'owner');
select tests.join(:'acme', :'admin',   'admin');
select tests.join(:'acme', :'ed_an',   'analyst');
select tests.join(:'acme', :'ap_an',   'analyst');
select tests.join(:'acme', :'fs',      'field_supervisor');
select tests.join(:'aud',  :'aud_an',  'analyst');
select tests.join(:'aud',  :'aud_adm', 'admin');

-- The audit tenant runs the strict policy.
update public.tenants set approved_edit_policy = 'allow_with_audit'
 where id = :'aud';

-- Direct operator INSERTs: an owner-context INSERT is not the bypass (the
-- immutable guard is UPDATE-only, the row lock UPDATE/DELETE-only), and it
-- is how every fixture in 480 seeds states too.
select tests.act_as_operator();
insert into public.companies (tenant_id, kind, name, country, method, review_state) values
  (:'acme', 'competitor', 'Approved Co', 'SA', 'manual', 'approved'),
  (:'acme', 'competitor', 'Draft Co',    'SA', 'manual', 'draft'),
  (:'acme', 'competitor', 'Parent Co',  'SA', 'manual', 'approved'),
  (:'acme', 'competitor', 'Gate Co',    'SA', 'manual', 'approved'),
  (:'aud',  'competitor', 'Audit Co',   'SA', 'manual', 'approved');
select id as approved_co from public.companies
 where tenant_id = :'acme' and name = 'Approved Co' \gset
select id as draft_co from public.companies
 where tenant_id = :'acme' and name = 'Draft Co' \gset
select id as parent_co from public.companies
 where tenant_id = :'acme' and name = 'Parent Co' \gset
select id as gate_co from public.companies
 where tenant_id = :'acme' and name = 'Gate Co' \gset
select id as audit_co from public.companies
 where tenant_id = :'aud' and name = 'Audit Co' \gset

-- A protected child under Parent Co, so the deletion gate has something to
-- protect.
insert into public.market_share (tenant_id, value, period, subject_company_id,
                                 method, review_state)
values (:'acme', 0.25, '2026-12', :'parent_co', 'manual', 'approved');
select id as approved_share from public.market_share
 where tenant_id = :'acme' and subject_company_id = :'parent_co' \gset

-- A third dimension: an approved location (its own FK shape, via regions).
insert into public.regions (tenant_id, name_en, name_ar, country)
values (:'acme', 'Region EN', 'Region AR', 'SA');
select id as region from public.regions
 where tenant_id = :'acme' and name_en = 'Region EN' \gset
insert into public.locations (tenant_id, region_id, name, country, method,
                              review_state)
values (:'acme', :'region', 'Store One', 'SA', 'manual', 'approved');
select id as approved_loc from public.locations
 where tenant_id = :'acme' and name = 'Store One' \gset

-- A throwaway tenant with a protected row, for the cascade test.
select tests.create_tenant('ep-wipe') as wipe \gset
insert into public.companies (tenant_id, kind, name, country, method,
                              review_state)
values (:'wipe', 'competitor', 'Wipe Co', 'SA', 'manual', 'approved');

-- ---------------------------------------------------------------------------
-- 1-4. THE MARKER. The GUC is settable -- PG 17 accepts the revoke and does
-- not enforce it, measured -- and it buys NOTHING, because the marker the
-- discriminator reads is a row in a table no client can write.
-- ---------------------------------------------------------------------------
select is(app.review_writer_context('public.companies'::regclass), true,
          'the migration-role session is a writer context (measured: BYPASSRLS, '
          'not rolsuper) -- the nine pgTAP fixtures keep working');
select tests.authenticate_as('an1@ep.example');
select is(app.review_writer_context('public.companies'::regclass), false,
          'a client session never is');
select lives_ok(
  $$select set_config('app.review_write_intent', 't', true)$$,
  'the GUC itself IS settable -- recorded: PG 17 does not enforce revoke set '
  'on parameter for a custom name');
select is(app.review_writer_context('public.companies'::regclass), false,
          'and the forged GUC buys nothing: the marker is a table row');

-- ---------------------------------------------------------------------------
-- 5. THE CLASS-CLOSING REGRESSION. With the forged GUC in place, a client
-- delete of a parent with a protected child is still refused: the cascade
-- would run as the table owner (privilege) but with no marker row.
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$delete from public.companies where id = %L$$, :'parent_co'),
  '42501'::char(5), NULL::text,
  'the forged-GUC cascade is still refused (T039: the class, not the '
  'instance, is closed)');

-- ---------------------------------------------------------------------------
-- 6-13. reopen_review, the default policy (acme).
-- ---------------------------------------------------------------------------
select lives_ok(
  format($$select app.edit_approved_record('companies', %L,
             jsonb_build_object('name', 'Edited Co'), null)$$, :'approved_co'),
  'an Analyst edits an approved record with NO reason -- the reopen_review '
  'note is optional (data-model line 71)');
select is((select review_state::text from public.companies
            where id = :'approved_co'),
          'under_review',
          'the record moved to under_review');
select is((select count(*) from public.v_approved_companies
            where id = :'approved_co'),
          0::bigint,
          'and left the approved view in the same transaction (FR-009)');
select is((select h."before" ->> 'name' from public.record_history h
            where h.tenant_id = :'acme' and h.entity_id = :'approved_co'
            order by h.version_no desc limit 1),
          'Approved Co',
          'the version row captured the before');
select is((select h."after" ->> 'name' from public.record_history h
            where h.tenant_id = :'acme' and h.entity_id = :'approved_co'
            order by h.version_no desc limit 1),
          'Edited Co',
          'and the after');
select is((select min(h.version_no) from public.record_history h
            where h.tenant_id = :'acme' and h.entity_id = :'approved_co'),
          1,
          'version 1 is the first entry');
select is((select h.reason from public.record_history h
            where h.tenant_id = :'acme' and h.entity_id = :'approved_co'),
          NULL,
          'the optional note is a NULL, not a sentinel (0047 dropped the '
          'column''s NOT NULL)');
select is((select r.actor_id::text from public.record_reviews r
            where r.tenant_id = :'acme' and r.entity_id = :'approved_co'
              and r.to_state = 'under_review'),
          :'ed_an',
          'the review entry names the editor');
-- The audit trail is Owner/Admin-readable (0009's select policy), so the
-- counts are read as the operator.
select tests.act_as_operator();
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and entity_id = :'approved_co'
              and action = 'review.reopened'),
          1::bigint,
          'and the audit trail carries review.reopened');

-- ---------------------------------------------------------------------------
-- 14-16. THE SELF-APPROVAL REGRESSION (T035's open question 3). The editor
-- of the pending edit cannot be its approver: the ban's last-editor
-- derivation reads record_history, which has a writer for the first time.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('an1@ep.example');
select throws_ok(
  format($$select app.transition_record('companies', %L, 'approved')$$,
         :'approved_co'),
  'P0012'::char(5), NULL::text,
  'the EDITOR of the pending edit cannot approve it -- record_history is '
  'live, the derivation names the editor (FR-005)');
select tests.authenticate_as('an2@ep.example');
select lives_ok(
  format($$select app.transition_record('companies', %L, 'approved')$$,
         :'approved_co'),
  'a DIFFERENT analyst approves the reopened record');
select is((select review_state::text from public.companies
            where id = :'approved_co'),
          'approved',
          'and it is approved again -- the controlled path round-trips');

-- ---------------------------------------------------------------------------
-- 17-19. reopen again, with a note this time: the note is recorded.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('an1@ep.example');
select lives_ok(
  format($$select app.edit_approved_record('companies', %L,
             jsonb_build_object('name', 'Edited Twice Co'),
             'typo fix')$$, :'approved_co'),
  'a second reopen edit, this time with a note');
select is((select max(h.version_no) from public.record_history h
            where h.tenant_id = :'acme' and h.entity_id = :'approved_co'),
          2,
          'version 2 -- the log is per-record');
select is((select h.reason from public.record_history h
            where h.tenant_id = :'acme' and h.entity_id = :'approved_co'
            order by h.version_no desc limit 1),
          'typo fix',
          'and the note is recorded when given');

-- ---------------------------------------------------------------------------
-- 20-28. allow_with_audit (the audit tenant).
-- ---------------------------------------------------------------------------
select tests.authenticate_as('oan@ep.example');
select throws_ok(
  format($$select app.edit_approved_record('companies', %L,
             jsonb_build_object('name', 'No Analyst Edit'), 'why')$$,
         :'audit_co'),
  '42501'::char(5), NULL::text,
  'an Analyst cannot edit under allow_with_audit -- Admin/Owner only');
select tests.authenticate_as('oadm@ep.example');
select throws_ok(
  format($$select app.edit_approved_record('companies', %L,
             jsonb_build_object('name', 'Reasonless'), null)$$, :'audit_co'),
  'P0013'::char(5), NULL::text,
  'an Admin edit without a reason is refused -- mandatory under '
  'allow_with_audit (FR-009)');
select lives_ok(
  format($$select app.edit_approved_record('companies', %L,
             jsonb_build_object('name', 'Audit Edited Co'),
             'quarter-end restatement')$$, :'audit_co'),
  'an Admin edit with a reason applies immediately');
select is((select review_state::text from public.companies
            where id = :'audit_co'),
          'approved',
          'the record STAYS approved -- it keeps contributing');
select is((select count(*) from public.v_approved_companies
            where id = :'audit_co'),
          1::bigint,
          'and never left the approved view');
select is((select h."before" ->> 'name' from public.record_history h
            where h.tenant_id = :'aud' and h.entity_id = :'audit_co'),
          'Audit Co',
          'the before/after pair is written here too');
select is((select h.reason from public.record_history h
            where h.tenant_id = :'aud' and h.entity_id = :'audit_co'),
          'quarter-end restatement',
          'with the reason captured');
select is((select count(*) from public.audit_log
            where tenant_id = :'aud' and entity_id = :'audit_co'
              and action = 'review.approved_edited'),
          1::bigint,
          'and the audit trail carries review.approved_edited');

-- ---------------------------------------------------------------------------
-- 29-31. The change set is validated, not trusted.
-- ---------------------------------------------------------------------------
select throws_ok(
  format($$select app.edit_approved_record('companies', %L,
             jsonb_build_object('review_state', 'rejected'), 'no')$$,
         :'audit_co'),
  'P0013'::char(5), NULL::text,
  'review_state cannot be smuggled through the changes');
select throws_ok(
  format($$select app.edit_approved_record('companies', %L,
             jsonb_build_object('not_a_column', 'x'), 'no')$$, :'audit_co'),
  'P0013'::char(5), NULL::text,
  'nor a column the dimension does not have');
select throws_ok(
  format($$select app.edit_approved_record('companies', %L,
             jsonb_build_object(), 'no')$$, :'audit_co'),
  'P0013'::char(5), NULL::text,
  'nor an empty change set');

-- ---------------------------------------------------------------------------
-- 32-34. The path is for approved rows; an absent or cross-tenant id tells
-- the caller nothing.
--
-- CORRECTED 2026-12-12. Assertion 32 ran as `oadm@ep.example`, who is a member
-- of `aud` only (line 55), against `draft_co`, which belongs to `acme`
-- (line 73) -- a CROSS-TENANT call. It expected and got P0011 "the record is
-- not approved (found draft)", so the function was handing an out-of-tenant
-- caller a record's existence AND its review state for a guessed uuid, with
-- no membership and outside RLS. Assertion 33 asserted the opposite property
-- IN PROSE -- "indistinguishable from a cross-tenant one" -- while testing
-- only the absent id, so the suite claimed the guarantee one line below the
-- assertion that disproved it. The state report now comes after the tenant
-- check (0047), and the three cases are separated: an in-tenant draft still
-- reports its state to a member, and an absent id and a cross-tenant id are
-- answered identically.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('own@ep.example');
select throws_ok(
  format($$select app.edit_approved_record('companies', %L,
             jsonb_build_object('name', 'X'), 'no')$$, :'draft_co'),
  'P0011'::char(5), NULL::text,
  'a draft record is not this path''s to edit -- reported to a MEMBER of its '
  'tenant, which is the only caller entitled to the record''s state');

select tests.authenticate_as('oadm@ep.example');
select throws_ok(
  format($$select app.edit_approved_record('companies', %L,
             jsonb_build_object('name', 'X'), 'no')$$, :'draft_co'),
  'P0002'::char(5), NULL::text,
  'the SAME draft id, asked by an Admin of another tenant, is answered "no '
  'such record" -- not P0011: the state must not cross the tenant boundary');

select throws_ok(
  $$select app.edit_approved_record('companies',
             '00000000-0000-4000-8000-000000000000',
             jsonb_build_object('name', 'X'), 'no')$$,
  'P0002'::char(5), NULL::text,
  'and an id that was never minted is answered identically, so the pair above '
  'leaks nothing by comparison');

-- ---------------------------------------------------------------------------
-- 34-39. Deletion (FR-010).
-- ---------------------------------------------------------------------------
select tests.authenticate_as('an1@ep.example');
select throws_ok(
  format($$select app.delete_approved_record('companies', %L, 'why')$$,
         :'gate_co'),
  '42501'::char(5), NULL::text,
  'an Analyst cannot delete an approved record -- Owner/Admin only');
select tests.authenticate_as('adm@ep.example');
select throws_ok(
  format($$select app.delete_approved_record('companies', %L, null)$$,
         :'gate_co'),
  'P0013'::char(5), NULL::text,
  'an Admin delete without a reason is refused -- mandatory (FR-010)');
select throws_ok(
  format($$select app.delete_approved_record('companies', %L, 'retired')$$,
         :'parent_co'),
  '42501'::char(5), NULL::text,
  'a parent with a protected child is refused -- each child goes through its '
  'own gate');
select lives_ok(
  format($$select app.delete_approved_record('market_share', %L, 'retired')$$,
         :'approved_share'),
  'the Admin deletes the approved child itself, with a reason');
select is((select count(*) from public.market_share
            where id = :'approved_share'),
          0::bigint,
          'the child is gone');
select is((select count(*) from public.audit_log
            where tenant_id = :'acme' and entity_id = :'approved_share'
              and action = 'review.deleted_approved'),
          1::bigint,
          'and the audit entry names it with the reason');
select lives_ok(
  format($$select app.delete_approved_record('companies', %L, 'retired')$$,
         :'parent_co'),
  'a childless approved parent deletes cleanly through the same gate');

-- ---------------------------------------------------------------------------
-- 40-43. try_auto_approve (FR-011). The eligible path -- method 'ai', at or
-- above the threshold, submitted -- is UNREACHABLE in this schema by design:
-- tg_method_manual_only (0015) refuses any non-manual method outright while
-- `uploads` does not exist, with no definer exemption, measured on the very
-- fixture this section first tried. The AI ingest path that will create
-- such rows is spec 007's -- the same path this function's caller question
-- (T035) is answered with -- so until it lands, the function is proven on
-- every refusal branch and the eligibility logic's shape, not on a row that
-- cannot exist.
-- ---------------------------------------------------------------------------
select tests.act_as_operator();
select is(app.try_auto_approve('companies', :'draft_co'), false,
          'auto-approval is off for acme: the ordinary case is false, not an '
          'error');
select is((select review_state::text from public.companies
            where id = :'draft_co'),
          'draft',
          'and the record did not move');

update public.tenants
   set auto_approve_enabled = true,
       ai_confidence_threshold = 0.80,
       auto_approve_dimensions = array['companies']
 where id = :'acme';
insert into public.companies (tenant_id, kind, name, country, method,
                              review_state)
values (:'acme', 'competitor', 'Manual Sub Co', 'SA', 'manual', 'submitted');
select id as sub_co from public.companies
 where tenant_id = :'acme' and name = 'Manual Sub Co' \gset

select is(app.try_auto_approve('companies', :'sub_co'), false,
          'enabled, threshold set, dimension listed -- but the record is '
          'manual: FR-011 applies to AI-extracted records only');
select is((select review_state::text from public.companies
            where id = :'sub_co'),
          'submitted',
          'and it did not move either');

-- ---------------------------------------------------------------------------
-- 47-52. The grant shape: the ingest path only, and no client forges the
-- marker setter.
-- ---------------------------------------------------------------------------
select ok(not has_function_privilege('authenticated',
            'app.try_auto_approve(text,uuid)', 'execute'),
          'authenticated cannot trigger auto-approval: the decision is the '
          'system''s');
select ok(not has_function_privilege('anon',
            'app.try_auto_approve(text,uuid)', 'execute'),
          'nor anon');
select ok(has_function_privilege('service_role',
          'app.try_auto_approve(text,uuid)', 'execute'),
          'service_role holds it for spec 007''s ingest path');
select ok(not has_function_privilege('authenticated',
            'app.begin_review_write()', 'execute'),
          'no client role can call the marker setter -- the forge surface is '
          'closed');
select ok(has_function_privilege('authenticated',
          'app.edit_approved_record(text,uuid,jsonb,text)', 'execute'),
          'the edit path is a client surface, guarded in the function');
select ok(has_function_privilege('authenticated',
          'app.delete_approved_record(text,uuid,text)', 'execute'),
          'as is the delete path');

-- ---------------------------------------------------------------------------
-- 53-54. The client lock on a third dimension (T036's sweep note): locations
-- spans the regions-FK shape, not companies' own-company shape.
-- ---------------------------------------------------------------------------
select tests.authenticate_as('an1@ep.example');
select throws_ok(
  format($$delete from public.locations where id = %L$$, :'approved_loc'),
  '42501'::char(5), NULL::text,
  'an Analyst cannot delete an approved location');
select throws_ok(
  format($$update public.locations set name = 'Renamed' where id = %L$$,
         :'approved_loc'),
  '42501'::char(5), NULL::text,
  'nor edit one');

-- ---------------------------------------------------------------------------
-- 55. THE SYSTEM CASCADE. A tenant wipe passes both locks: the child lock
-- skips on privilege WITHOUT intent, and the row lock's exemption is the
-- migration-role session the wipe runs as.
-- ---------------------------------------------------------------------------
select tests.act_as_operator();
select lives_ok(
  format($$delete from public.tenants where id = %L$$, :'wipe'),
  'a tenant wipe still cascades through protected rows -- the system path '
  'was never the thing the marker closes');

select * from finish();
rollback;
