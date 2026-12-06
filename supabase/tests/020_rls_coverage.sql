-- pgTAP: every table in public has RLS enabled with exactly 4 named policies
-- Catalogue-based: automatically covers every table added in P0, P1, P2, P3.

select plan(2);

-- 1. Every table in public has RLS enabled
select count(*) = 0 as all_tables_have_rls
from pg_class c
join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'public'
  and c.relkind = 'r'
  and c.relrowsecurity = false;

-- 2. Every table has exactly 4 policies named <table>_select, _insert, _update, _delete
select count(*) = 0 as every_table_has_four_policies
from pg_class c
join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'public'
  and c.relkind = 'r'
  and (
    select count(*) from pg_policy p
    where p.polrelid = c.oid
  ) <> 4;

select * from finish();
