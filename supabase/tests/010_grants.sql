-- pgTAP: anon has zero privileges on every table in public (and no usage on the schema)
-- Catalogue-based: automatically covers every table added in P0, P1, P2, P3.

select plan(4);

-- 1. anon has no USAGE on schema public
select has_no_privilege('anon', 'public', 'USAGE',
  'anon has no USAGE on schema public') as t1;

-- 2. No table in public is granted to anon (any privilege)
select count(*) = 0 as anon_has_no_table_grants
from information_schema.table_privileges tp
join information_schema.tables t on t.table_name = tp.table_name
   and t.table_schema = tp.table_schema
where tp.grantee = 'anon'
  and t.table_schema = 'public';

-- 3. No sequence in public is granted to anon
select count(*) = 0 as anon_has_no_sequence_grants
from information_schema.sequence_privileges sp
where sp.grantee = 'anon';

-- 4. authenticated has no insert/update/delete on audit_log or platform_audit_log
select count(*) = 0 as authenticated_no_audit_mutating_grants
from information_schema.table_privileges tp
where tp.grantee = 'authenticated'
  and tp.table_schema = 'public'
  and tp.table_name in ('audit_log','platform_audit_log')
  and tp.privilege_type in ('INSERT','UPDATE','DELETE');

select * from finish();
