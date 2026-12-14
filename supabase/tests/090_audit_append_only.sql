-- pgTAP: the audit trail is append-only, three ways — spec 001 T078, FR-040,
-- SC-009.
--
-- `audit_log`, `platform_audit_log` and `security_events` refuse UPDATE and
-- DELETE for a client (no grant, deny policies) AND for the table owner, who
-- holds every grant and bypasses RLS — only `app.tg_append_only` can refuse
-- the owner, so those assertions are the trigger's. `audit.write` is the
-- sanctioned insert path, and the action CHECK rejects a malformed action.
-- `150_audit_integrity.sql` covers who may WRITE through `audit.write`.

begin;
select plan(19);

select tests.create_user('ow@ao.example') as ow \gset
select tests.create_user('ad@ao.example') as ad \gset
select tests.create_tenant('ao-acme', 'active') as t \gset
select tests.join(:'t', :'ow', 'owner');
select tests.join(:'t', :'ad', 'admin');

-- One row in each table, written by the operator.
select audit.write(:'t', 'tenant.suspended', 'tenant', :'t') as audit_id \gset
select audit.write_platform('platform_admin.bootstrapped', 'platform_admin', :'ow') as paudit_id \gset
insert into public.security_events (kind, route, method)
  values ('not_a_member', '/tenant', 'GET') returning id as sec_id \gset

-- 1-6. the table owner: every grant, no RLS — the trigger alone refuses.
select is((select relowner::regrole::text from pg_class where oid = 'public.audit_log'::regclass),
  current_user::text, 'this block runs as the table owner');
select throws_ok(format('update public.audit_log set action = %L where id = %s', 'tenant.renamed', :audit_id),
  '42501'::char(5), NULL::text, 'table owner: UPDATE audit_log refused by tg_append_only'::text);
select throws_ok(format('delete from public.audit_log where id = %s', :audit_id),
  '42501'::char(5), NULL::text, 'table owner: DELETE audit_log refused by tg_append_only'::text);
select throws_ok(format('update public.platform_audit_log set action = %L where id = %s', 'x.y', :paudit_id),
  '42501'::char(5), NULL::text, 'table owner: UPDATE platform_audit_log refused'::text);
select throws_ok(format('delete from public.platform_audit_log where id = %s', :paudit_id),
  '42501'::char(5), NULL::text, 'table owner: DELETE platform_audit_log refused'::text);
select throws_ok(format('delete from public.security_events where id = %L', :'sec_id'),
  '42501'::char(5), NULL::text, 'table owner: DELETE security_events refused'::text);

-- 7-10. an owner of the tenant
select tests.authenticate_as('ow@ao.example');
select throws_ok(format('update public.audit_log set action = %L where id = %s', 'tenant.renamed', :audit_id),
  '42501'::char(5), NULL::text, 'tenant owner: UPDATE audit_log refused'::text);
select throws_ok(format('delete from public.audit_log where id = %s', :audit_id),
  '42501'::char(5), NULL::text, 'tenant owner: DELETE audit_log refused'::text);
select throws_ok(format('update public.security_events set route = %L where id = %L', '/x', :'sec_id'),
  '42501'::char(5), NULL::text, 'tenant owner: UPDATE security_events refused'::text);
select throws_ok(format('delete from public.platform_audit_log where id = %s', :paudit_id),
  '42501'::char(5), NULL::text, 'tenant owner: DELETE platform_audit_log refused'::text);

-- 11-13. an admin of the tenant
select tests.authenticate_as('ad@ao.example');
select throws_ok(format('update public.audit_log set action = %L where id = %s', 'tenant.renamed', :audit_id),
  '42501'::char(5), NULL::text, 'tenant admin: UPDATE audit_log refused'::text);
select throws_ok(format('delete from public.audit_log where id = %s', :audit_id),
  '42501'::char(5), NULL::text, 'tenant admin: DELETE audit_log refused'::text);
select throws_ok(format('delete from public.security_events where id = %L', :'sec_id'),
  '42501'::char(5), NULL::text, 'tenant admin: DELETE security_events refused'::text);

-- 14-16. nothing changed
select tests.act_as_operator();
select is((select action from public.audit_log where id = :audit_id), 'tenant.suspended',
  'the audit row is unchanged');
select is((select count(*) from public.platform_audit_log where id = :paudit_id), 1::bigint,
  'the platform audit row still exists');
select is((select count(*) from public.security_events where id = :'sec_id'), 1::bigint,
  'the security event still exists');

-- 17. an append-only trigger is attached to all three, for both UPDATE and
-- DELETE. audit_log carries its own variant, `tg_audit_log_append_only` (0009),
-- which exempts only a tenant deletion's RI cascade (FR-050); the other two use
-- the generic `tg_append_only`.
select is(
  (select array_agg(c.relname::text order by c.relname)
     from pg_trigger tg join pg_class c on c.oid = tg.tgrelid
     join pg_proc p on p.oid = tg.tgfoid
    where p.proname in ('tg_append_only', 'tg_audit_log_append_only')
      and (tg.tgtype & 8) <> 0 and (tg.tgtype & 16) <> 0),
  array['audit_log', 'platform_audit_log', 'security_events']::text[],
  'an append-only trigger fires on UPDATE and DELETE of all three tables');

-- 18-19. audit.write inserts; a malformed action is rejected by the CHECK
select tests.authenticate_as('ow@ao.example');
select lives_ok(format('select audit.write(%L, %L, %L)', :'t', 'tenant.suspended', 'tenant'),
  'audit.write inserts for a member of the tenant');
select throws_ok(format('select audit.write(%L, %L, %L)', :'t', 'Tenant Renamed!', 'tenant'),
  '23514'::char(5), NULL::text,
  'a malformed action is rejected by the action CHECK'::text);

select * from finish();
rollback;
