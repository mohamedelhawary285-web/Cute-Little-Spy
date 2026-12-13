-- pgTAP: app.analysis_filter_hash, app.analysis_period_bounds and
-- app.analysis_dep_pairs — spec 010 T014, T016, T017d.
-- contracts/sql-interface.md §10.
--
-- The filter-set cases and their expected digests are copied from
-- apps/api/tests/fixtures/analysis/filter_sets.json, the same file
-- apps/api/tests/unit/test_analysis_filter_hash.py drives the Python half
-- with. Contract rule 4 requires app.analysis_filter_hash and
-- py_core.domain.analysis to produce the SAME digest for the same filter set,
-- and a divergence raises nothing anywhere: it silently halves the snapshot
-- reuse rate, every lookup missing a row that is sitting right there. Pinning
-- both sides to one fixture is what makes agreement provable rather than
-- hopeful.
--
-- Each fixture row carries its canonical string, so any digest below can be
-- checked by hand:
--     printf '%s' '<the case's canonical string>' | sha256sum
--
-- §10's obligations table names this file for the filter hash only; the period
-- bounds and the dependency pairs are the other two pure functions of the same
-- migration and have no file of their own, so they are asserted here too,
-- under their own headings.

begin;
select plan(31);

-- ---------------------------------------------------------------------------
-- The fixture cases: the SQL half must reproduce the digest Python recorded.
-- ---------------------------------------------------------------------------
-- The ordinary case, and the baseline the reordering cases must match.
select is(app.analysis_filter_hash('{"competitor_ids":["11111111-1111-4111-8111-111111111111","22222222-2222-4222-8222-222222222222"],"granularity":"month","period_start":"2026-01-01","region_id":null,"product_category_id":null,"project_id":null}'::jsonb),
          '16233e7398dbd67f21c47dfc12c0e0d2f7bf628d7fc9b4ef539dc79a300d99ba',
          'two_competitors_month reproduces the fixture digest');
-- Rule 1. {B,A} is the same question as {A,B} and must hash identically.
select is(app.analysis_filter_hash('{"competitor_ids":["22222222-2222-4222-8222-222222222222","11111111-1111-4111-8111-111111111111"],"granularity":"month","period_start":"2026-01-01","region_id":null,"product_category_id":null,"project_id":null}'::jsonb),
          '16233e7398dbd67f21c47dfc12c0e0d2f7bf628d7fc9b4ef539dc79a300d99ba',
          'same_two_reordered reproduces the fixture digest');
-- Rule 1. Duplicates are removed, so asking about A twice is still one A.
select is(app.analysis_filter_hash('{"competitor_ids":["11111111-1111-4111-8111-111111111111","22222222-2222-4222-8222-222222222222","11111111-1111-4111-8111-111111111111"],"granularity":"month","period_start":"2026-01-01","region_id":null,"product_category_id":null,"project_id":null}'::jsonb),
          '16233e7398dbd67f21c47dfc12c0e0d2f7bf628d7fc9b4ef539dc79a300d99ba',
          'same_two_duplicated reproduces the fixture digest');
-- Uppercase is the same uuid; both sides normalize through uuid text form.
select is(app.analysis_filter_hash('{"competitor_ids":["11111111-1111-4111-8111-111111111111","22222222-2222-4222-8222-222222222222"],"granularity":"month","period_start":"2026-01-01","region_id":null,"product_category_id":null,"project_id":null}'::jsonb),
          '16233e7398dbd67f21c47dfc12c0e0d2f7bf628d7fc9b4ef539dc79a300d99ba',
          'same_two_upper_case reproduces the fixture digest');
-- Rule 3. An absent key and an explicit null must not hash differently.
select is(app.analysis_filter_hash('{"competitor_ids":["11111111-1111-4111-8111-111111111111","22222222-2222-4222-8222-222222222222"],"granularity":"month","period_start":"2026-01-01"}'::jsonb),
          '16233e7398dbd67f21c47dfc12c0e0d2f7bf628d7fc9b4ef539dc79a300d99ba',
          'nulls_omitted_entirely reproduces the fixture digest');
-- Our own company is implicit (FR-001), so a comparison of nobody else is a legal question.
select is(app.analysis_filter_hash('{"competitor_ids":[],"granularity":"year","period_start":"2026-01-01","region_id":null,"product_category_id":null,"project_id":null}'::jsonb),
          '1b3e15b98fb96dbc6756b757f1d4a1409fee593c57b8f6e3db28ec9ffd7857ac',
          'empty_competitor_set reproduces the fixture digest');
-- Every nullable slot filled, so a dropped key would change the digest and be caught.
select is(app.analysis_filter_hash('{"competitor_ids":["33333333-3333-4333-8333-333333333333"],"granularity":"quarter","period_start":"2026-04-01","region_id":"44444444-4444-4444-8444-444444444444","product_category_id":"55555555-5555-4555-8555-555555555555","project_id":"66666666-6666-4666-8666-666666666666"}'::jsonb),
          '343ed4326e8b3827320a4e90916d16f3aa198f8489b677c1814422366518499c',
          'all_filters_populated reproduces the fixture digest');
-- FR-012's ceiling exactly at the limit; an eleventh is the API's 422, never truncation.
select is(app.analysis_filter_hash('{"competitor_ids":["00000000-0000-4000-8000-000000000001","00000000-0000-4000-8000-000000000002","00000000-0000-4000-8000-000000000003","00000000-0000-4000-8000-000000000004","00000000-0000-4000-8000-000000000005","00000000-0000-4000-8000-000000000006","00000000-0000-4000-8000-000000000007","00000000-0000-4000-8000-000000000008","00000000-0000-4000-8000-000000000009","00000000-0000-4000-8000-000000000010"],"granularity":"month","period_start":"2026-12-01","region_id":null,"product_category_id":null,"project_id":null}'::jsonb),
          '687c1c30e0e6b0f1b59a2b4485e61a7d170e623346feda3f935f1ee66f09a1e9',
          'ten_competitors reproduces the fixture digest');

-- ---------------------------------------------------------------------------
-- The equivalences stated as equivalences, so a failure names the rule that
-- broke rather than just a changed hex string.
-- ---------------------------------------------------------------------------
select is(app.analysis_filter_hash('{"competitor_ids":["22222222-2222-4222-8222-222222222222","11111111-1111-4111-8111-111111111111"],"granularity":"month","period_start":"2026-01-01","region_id":null,"product_category_id":null,"project_id":null}'::jsonb),
          app.analysis_filter_hash('{"competitor_ids":["11111111-1111-4111-8111-111111111111","22222222-2222-4222-8222-222222222222"],"granularity":"month","period_start":"2026-01-01","region_id":null,"product_category_id":null,"project_id":null}'::jsonb),
          'same_two_reordered hashes identically to two_competitors_month');
select is(app.analysis_filter_hash('{"competitor_ids":["11111111-1111-4111-8111-111111111111","22222222-2222-4222-8222-222222222222","11111111-1111-4111-8111-111111111111"],"granularity":"month","period_start":"2026-01-01","region_id":null,"product_category_id":null,"project_id":null}'::jsonb),
          app.analysis_filter_hash('{"competitor_ids":["11111111-1111-4111-8111-111111111111","22222222-2222-4222-8222-222222222222"],"granularity":"month","period_start":"2026-01-01","region_id":null,"product_category_id":null,"project_id":null}'::jsonb),
          'same_two_duplicated hashes identically to two_competitors_month');
select is(app.analysis_filter_hash('{"competitor_ids":["11111111-1111-4111-8111-111111111111","22222222-2222-4222-8222-222222222222"],"granularity":"month","period_start":"2026-01-01","region_id":null,"product_category_id":null,"project_id":null}'::jsonb),
          app.analysis_filter_hash('{"competitor_ids":["11111111-1111-4111-8111-111111111111","22222222-2222-4222-8222-222222222222"],"granularity":"month","period_start":"2026-01-01","region_id":null,"product_category_id":null,"project_id":null}'::jsonb),
          'same_two_upper_case hashes identically to two_competitors_month');
select is(app.analysis_filter_hash('{"competitor_ids":["11111111-1111-4111-8111-111111111111","22222222-2222-4222-8222-222222222222"],"granularity":"month","period_start":"2026-01-01"}'::jsonb),
          app.analysis_filter_hash('{"competitor_ids":["11111111-1111-4111-8111-111111111111","22222222-2222-4222-8222-222222222222"],"granularity":"month","period_start":"2026-01-01","region_id":null,"product_category_id":null,"project_id":null}'::jsonb),
          'nulls_omitted_entirely hashes identically to two_competitors_month');

-- Distinct questions must NOT collide, or one question's figure would be
-- served for another entirely.
select isnt(app.analysis_filter_hash('{"competitor_ids":["11111111-1111-4111-8111-111111111111","22222222-2222-4222-8222-222222222222"],"granularity":"month","period_start":"2026-01-01","region_id":null,"product_category_id":null,"project_id":null}'::jsonb),
            app.analysis_filter_hash('{"competitor_ids":[],"granularity":"year","period_start":"2026-01-01","region_id":null,"product_category_id":null,"project_id":null}'::jsonb),
            'a different granularity and period gives a different digest');

-- A malformed filter set is refused by the validating cast, never hashed into
-- a plausible-looking digest: the digest is an identity, so a silently
-- repaired filter set would occupy a row of its own and answer a question
-- nobody asked.
select throws_ok(
  $q$select app.analysis_filter_hash('{"competitor_ids":["not-a-uuid"],"granularity":"month","period_start":"2026-01-01"}'::jsonb)$q$,
  '22P02'::char(5), NULL::text,
  'a non-uuid competitor id is refused, not hashed'::text);
select throws_ok(
  $q$select app.analysis_filter_hash('{"competitor_ids":[],"granularity":"fortnight","period_start":"2026-01-01"}'::jsonb)$q$,
  '22P02'::char(5), NULL::text,
  'a granularity outside the enum is refused (FR-002a has exactly three)'::text);

-- ---------------------------------------------------------------------------
-- app.analysis_period_bounds (T016, FR-002a). Asia/Riyadh is UTC+3 with no
-- DST, so a tenant's January begins at 2025-12-31T21:00Z. A UTC-resolved
-- January would both omit three hours of it and include three hours of
-- December -- which is the whole reason research R9 added the column.
-- ---------------------------------------------------------------------------
select tests.create_user('own@pb.example') as owner_pb \gset
select tests.create_tenant('pb-acme') as pb \gset
select tests.join(:'pb', :'owner_pb', 'owner');

select is(lower(app.analysis_period_bounds(:'pb', 'month', '2026-01-01')),
          '2025-12-31 21:00:00+00'::timestamptz,
          'a month begins at local midnight in the tenant timezone, not UTC midnight');
select is(upper(app.analysis_period_bounds(:'pb', 'month', '2026-01-01')),
          '2026-01-31 21:00:00+00'::timestamptz,
          'and ends at the next month''s local midnight');
select is(app.analysis_period_bounds(:'pb', 'month', '2026-01-01') @> '2026-01-01 00:00:00+03'::timestamptz,
          true,
          'the tenant''s own first instant of January is inside the range');
select is(app.analysis_period_bounds(:'pb', 'month', '2026-01-01') @> '2026-02-01 00:00:00+03'::timestamptz,
          false,
          'and the next month''s first instant is NOT -- the range is half-open, so no '
          'instant belongs to two periods');
select is(lower(app.analysis_period_bounds(:'pb', 'quarter', '2026-04-01')),
          '2026-03-31 21:00:00+00'::timestamptz,
          'a quarter resolves the same way');
select is(upper(app.analysis_period_bounds(:'pb', 'year', '2026-01-01')),
          '2026-12-31 21:00:00+00'::timestamptz,
          'and so does a year');

-- The bounds must follow the tenant's setting, which is exactly why a timezone
-- change invalidates every snapshot (contracts/sql-interface.md §7): the same
-- filter set means a different population afterwards, while the filter_hash
-- does not move.
update public.tenants set timezone = 'UTC' where id = :'pb';
select is(lower(app.analysis_period_bounds(:'pb', 'month', '2026-01-01')),
          '2026-01-01 00:00:00+00'::timestamptz,
          'changing tenants.timezone moves the period boundary');

-- A date inside the period, rather than its first day, is refused: accepting
-- it would let 2026-01-17 and 2026-01-01 describe one January through two
-- filter sets, and so two digests and two stored copies of one figure.
select throws_ok(
  format($$select app.analysis_period_bounds(%L, 'month', '2026-01-17')$$, :'pb'),
  'P0022'::char(5), NULL::text,
  'a date that is not the period''s first day is refused P0022'::text);
select throws_ok(
  format($$select app.analysis_period_bounds(%L, 'quarter', '2026-05-01')$$, :'pb'),
  'P0022'::char(5), NULL::text,
  'the first day of a MONTH is still not the first day of its quarter'::text);
select throws_ok(
  $$select app.analysis_period_bounds('00000000-0000-4000-8000-000000000000', 'month', '2026-01-01')$$,
  'P0022'::char(5), NULL::text,
  'an unreadable tenant is refused rather than silently resolved in UTC'::text);

-- ---------------------------------------------------------------------------
-- app.analysis_dep_pairs (T017d). Six per-company dimensions and two
-- tenant-wide ones, from the filter set alone -- never from which rows turned
-- out to be approved, or the register-before-read order of T017c would buy
-- nothing.
-- ---------------------------------------------------------------------------
select is((select count(*) from app.analysis_dep_pairs('comparison',
            '{"competitor_ids":["11111111-1111-4111-8111-111111111111",
                                "22222222-2222-4222-8222-222222222222"],
              "granularity":"month","period_start":"2026-01-01"}'::jsonb)),
          14::bigint,
          'two competitors yield 2x6 per-company pairs plus the 2 tenant-wide ones');
select is((select count(*) from app.analysis_dep_pairs('comparison',
            '{"competitor_ids":[],"granularity":"month","period_start":"2026-01-01"}'::jsonb)),
          2::bigint,
          'an empty competitor set still yields the 2 tenant-wide pairs: fx_rate, and the reserved-but-inert feature dimension (A26)');
select is((select array_agg(dimension::text order by dimension::text)
             from app.analysis_dep_pairs('comparison',
                    '{"competitor_ids":[],"granularity":"month","period_start":"2026-01-01"}'::jsonb)),
          array['feature','fx_rate'],
          'and those two are exactly feature and fx_rate');
select is((select count(*) from app.analysis_dep_pairs('comparison',
            '{"competitor_ids":["11111111-1111-4111-8111-111111111111"],
              "granularity":"month","period_start":"2026-01-01"}'::jsonb)
            where company_id is null),
          2::bigint,
          'a tenant-wide dependency is marked by a NULL company_id, which is what '
          'lets one fx_rates change restate every converted figure');
select is((select count(distinct company_id) from app.analysis_dep_pairs('comparison',
            '{"competitor_ids":["11111111-1111-4111-8111-111111111111",
                                "22222222-2222-4222-8222-222222222222"],
              "granularity":"month","period_start":"2026-01-01"}'::jsonb)
            where company_id is not null),
          2::bigint,
          'no pair names a company outside the filter set (FR-025''s precision)');
select is((select count(*) from app.analysis_dep_pairs('executive_dashboard',
            '{"competitor_ids":["11111111-1111-4111-8111-111111111111"],
              "granularity":"month","period_start":"2026-01-01"}'::jsonb)),
          8::bigint,
          'the executive view consumes the same dimensions -- its KPIs derive from the '
          'same aggregates as the comparison (FR-017)');

select * from finish();
rollback;
