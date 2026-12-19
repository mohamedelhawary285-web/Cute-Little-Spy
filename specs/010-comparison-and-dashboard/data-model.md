# Phase 1 Data Model — Unified Comparison, Executive Dashboard and Snapshots

**Spec**: [spec.md](./spec.md) · **Plan**: [plan.md](./plan.md) · **Research**: [research.md](./research.md)
**Date**: 2026-12-09

This spec adds **two tables, one column on an existing table and three enum types**. It creates no
market dimension. Everything it reads belongs to specs `004` and `005`.

## 1. House rules

The nine house rules of spec `001` `data-model.md` §1 apply to both new tables unchanged and are not
repeated per table:

1. `tenant_id uuid NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE`
2. `UNIQUE (tenant_id, id)`
3. Every child reference includes the tenant: `FOREIGN KEY (tenant_id, parent_id) REFERENCES parent (tenant_id, id)`
4. `BEFORE UPDATE` trigger `app.tg_tenant_id_immutable()`
5. RLS enabled with **exactly four** policies `<table>_select|insert|update|delete`, each `TO authenticated`
6. Explicit `GRANT` per table, by column where a column must never be written by a client
7. A leading `(tenant_id, …)` index on every access path
8. `created_at`, and `updated_at` maintained by `app.tg_set_updated_at()`
9. The table's pgTAP file lands in the same pull request

**One documented departure.** House rule 5 is satisfied in form — four policies, correctly named,
all `TO authenticated`, so `020_rls_coverage` passes — but the `select` policy's predicate names four
roles explicitly instead of using `app.is_member(tenant_id)`. See §4 and research R7. This is the
database half of FR-022.

## 2. New enum types

```sql
create type app.analysis_view_kind as enum ('comparison', 'executive_dashboard');

create type app.analysis_period_granularity as enum ('month', 'quarter', 'year');

create type app.analysis_dimension as enum (
  'company', 'product', 'feature', 'product_feature',
  'price', 'market_share', 'location', 'fx_rate'
);
```

- `analysis_view_kind` grows by one value per R2 view (price positioning, market share, trends,
  locations map). That growth is why there is one snapshot table and not one per view (R1).
- `analysis_period_granularity` is the whole of FR-002a: three values, no custom range, no rolling
  window.
- `analysis_dimension` is the invalidation grain (R4). It lists only the dimensions an R1 figure
  actually consumes — not all eleven of spec `004` — so a change to, say, `headcount` cannot mark a
  snapshot stale that never read it.

## 3. New column on an existing table

```sql
alter table public.tenants
  add column timezone text not null default 'Asia/Riyadh';
```

Validated by a `BEFORE INSERT OR UPDATE` trigger, `app.tg_tenants_timezone_valid()`, which raises
`P0020` (answered by the API as `validation_failed` 422 with `errors: [{field: "timezone", code: "invalid"}]`) unless the value appears in `pg_catalog.pg_timezone_names`. A
`CHECK` cannot do this: the test requires a subquery, which `CHECK` forbids (research R9).

**Forward-only.** `public.tenants` was created by migration `0005`, which is on `origin/main`. That
file is **not edited**. The column, its default and its trigger arrive in a new migration in this
spec's set, per Principle VIII and this repository's forward-only rule.

The column joins the tenant-settings column grant alongside `default_locale` and `base_currency`, so
an Admin may change it through `PATCH /tenant`; `app.tg_columns_immutable` is not extended to it.

## 4. Entities

### 4.1 `public.analysis_snapshots`

One precomputed aggregate, for one tenant, one view and one filter set.

| Column | Type | Notes |
|---|---|---|
| `id` | `uuid` PK, `default gen_random_uuid()` | |
| `tenant_id` | `uuid NOT NULL` | House rule 1; `UNIQUE (tenant_id, id)` per rule 2 |
| `view_kind` | `app.analysis_view_kind NOT NULL` | Which view this serves |
| `filter_hash` | `text NOT NULL CHECK (filter_hash ~ '^[0-9a-f]{64}$')` | sha256 hex of the canonical filter set (§6) |
| `filters` | `jsonb NOT NULL` | The canonical filter set verbatim — FR-002's "state which filter set produced the figures", and FR-011's drill-through input |
| `project_id` | `uuid NULL` | FR-032. **No foreign key yet**: `research_projects` arrives in spec `009`, which adds the tenant-matched composite FK forward-only |
| `payload` | `jsonb NOT NULL` | The aggregate values. Named `payload`, not `values` — `values` is reserved |
| `record_counts` | `jsonb NOT NULL` | Approved-record count behind each figure (FR-010), stored with the payload so the two can never disagree (research R12) |
| `computed_at` | `timestamptz NOT NULL default now()` | The `as of` time every figure must carry (FR-015, FR-026) |
| `computed_ms` | `integer NOT NULL CHECK (computed_ms >= 0)` | How long the computation took — makes a slow aggregate measurable (Principle VIII) |
| `stale_at` | `timestamptz NULL` | `NULL` means fresh. Set by invalidation; cleared by recomputation — but only under the `stale_gen` test below |
| `stale_gen` | `bigint NOT NULL default 0` | Bumped by **every** invalidation that matches this snapshot, whether or not it was already stale. A recomputation clears `stale_at` only if this is unchanged since it began, which is what stops an approval arriving mid-compute from being lost (FR-025, FR-027) |
| `compute_failed_at` | `timestamptz NULL` | Set when recomputation exhausts its attempts (FR-028) |
| `compute_error` | `text NULL` | The error shown with the figure (FR-028) |
| `last_read_at` | `timestamptz NOT NULL default now()` | Retention input for FR-029's sweep |
| `created_at`, `updated_at` | `timestamptz NOT NULL default now()` | House rule 8 |

**Constraints and indexes**

```sql
constraint analysis_snapshots_tenant_id_unique unique (tenant_id, id)            -- rule 2
constraint analysis_snapshots_identity unique (tenant_id, view_kind, filter_hash) -- FR-023, FR-024
```

- `(tenant_id, view_kind, filter_hash)` — the unique identity, and the only lookup the request path
  performs (rule 7).
- `(tenant_id, stale_at)` `where stale_at is not null` — the backstop sweep's access path (FR-029).
- `(tenant_id, last_read_at)` — the retention delete's access path (FR-029).
- `(tenant_id, project_id)` `where project_id is not null` — FR-032's separation of project-filtered
  from unfiltered snapshots.

**Why `project_id` is in the identity by way of `filter_hash`, not beside it.** The project is one
of the five canonical filter fields (§6), so a project-filtered snapshot and an unfiltered one hash
differently and occupy different rows. The separate `project_id` column exists for the index and for
spec `009`'s future FK, not for lookup. FR-032 is therefore satisfied structurally: there is no path
by which a request without a project filter can reach a row computed with one.

### 4.2 `public.analysis_snapshot_deps`

What a snapshot consumed, at the grain invalidation needs (research R4).

| Column | Type | Notes |
|---|---|---|
| `id` | `uuid` PK, `default gen_random_uuid()` | |
| `tenant_id` | `uuid NOT NULL` | House rule 1 |
| `snapshot_id` | `uuid NOT NULL` | Tenant-matched composite FK (rule 3): `FOREIGN KEY (tenant_id, snapshot_id) REFERENCES public.analysis_snapshots (tenant_id, id) ON DELETE CASCADE` |
| `dimension` | `app.analysis_dimension NOT NULL` | Which dimension was read |
| `company_id` | `uuid NULL` | The company whose data was read. `NULL` means a **tenant-wide** dependency. Today that is **`fx_rate` only** in practice: a retroactive rate restates every converted figure. The enum also reserves a tenant-wide **`feature`** dimension for a feature *dictionary*, but no such table exists — `public.features` is per-product and invalidates through the per-company `product_feature` dimension (`0038_analysis_invalidation.sql:249`). The reserved `feature` dependency is written and currently **inert**: no table maps to it, so no trigger can fire it. See **A26** |
| `created_at` | `timestamptz NOT NULL default now()` | |

**Constraints and indexes**

```sql
constraint analysis_snapshot_deps_tenant_id_unique unique (tenant_id, id)
constraint analysis_snapshot_deps_unique
  unique nulls not distinct (tenant_id, snapshot_id, dimension, company_id)
```

`UNIQUE NULLS NOT DISTINCT` is Postgres 15+ and is what lets the nullable `company_id` participate
in uniqueness; without it two identical tenant-wide dependency rows could coexist. The project is on
Postgres 17.

- `(tenant_id, dimension, company_id)` — the invalidation lookup, which arrives from a changed row
  knowing exactly those three things (rule 7).
- **House rule 8 does not apply**: a dependency row is written once and deleted with its snapshot, so
  it carries `created_at` and **no `updated_at`**, and no `app.tg_set_updated_at()` trigger. **House
  rule 4 does apply**: `020_rls_coverage` assertion 6 requires `app.tg_tenant_id_immutable()`,
  enabled, on every table carrying `tenant_id`, and that assertion says nothing about `updated_at`.

**Cardinality**: at most 11 companies × 8 dimensions, plus the tenant-wide rows — bounded at roughly
90 rows per snapshot, against the unbounded list that storing record ids would produce.

## 5. RLS, grants and the narrowed reader set

Both tables, identically.

**Four policies** (house rule 5, `020_rls_coverage`):

| Policy | Command | Predicate |
|---|---|---|
| `<table>_select` | `SELECT` | `app.has_role(tenant_id, array['owner','admin','analyst','viewer']::app.member_role[])` |
| `<table>_insert` | `INSERT` | `with check (false)` |
| `<table>_update` | `UPDATE` | `using (false)` |
| `<table>_delete` | `DELETE` | `using (false)` |

The `select` predicate is the departure from house rule 5's usual `app.is_member(tenant_id)`, and it
is deliberate: `app.is_member` is true for a Field Supervisor, and FR-022 forbids serving a
tenant-wide aggregate to a region-scoped user. Naming the four roles puts the narrowing in the
database, so the API dependency is a second layer rather than the only one (Principle VI; research
R7). As elsewhere in this project there is no `OR app.is_platform_admin()`: membership and
platform-admin status are mutually exclusive, and a platform admin reads no tenant business data.

The three write policies are **deny policies**, the same posture `audit_log` takes: present so the
four-policy convention holds and the coverage gate passes, and unsatisfiable so no authenticated
session can write a figure.

**Grants** (house rule 6):

- `SELECT` to `authenticated` on all columns of both tables.
- **No** `INSERT`, `UPDATE` or `DELETE` grant to `authenticated` at all. A snapshot is written only
  by the worker (service role) and by the inline-compute function (§7), which is `security definer`.
- No `TRUNCATE` and no `TRIGGER` to client roles, matching the foundation tables.
- `anon` keeps no privilege; the foundation's revoke baseline holds.

## 6. The canonical filter set

The contract that makes the same question reuse the same figure (research R2). Produced by
`py_core.domain.analysis` and by `app.analysis_filter_hash()`, which **must** agree — a pgTAP/pytest
pair asserts they produce the same digest for the same input.

```json
{
  "competitor_ids": ["<uuid>", "<uuid>"],
  "granularity": "month|quarter|year",
  "period_start": "YYYY-MM-DD",
  "region_id": "<uuid>|null",
  "product_category_id": "<uuid>|null",
  "project_id": "<uuid>|null"
}
```

Rules, all of them normative:

1. `competitor_ids` sorted ascending as text, duplicates removed. Our company is **implicit** and
   never appears — it is always in the comparison set (FR-001), so listing it would let two
   identical questions hash differently.
2. `period_start` is the first day of the period in the tenant's `timezone` (§3). No end date: the
   granularity determines it.
3. Keys in exactly the order above. No whitespace. A `null` is written, never omitted — an absent key
   and a null key must not hash differently.
4. `filter_hash` = `encode(digest(canonical_json, 'sha256'), 'hex')`.
5. At most **ten** `competitor_ids` (FR-012). An eleventh is refused before hashing, by the API, with
   `comparison_too_many_competitors` 422 — never truncated.

## 7. Functions

All `set search_path = ''`, all schema-qualified, following the foundation's convention.

| Function | Security | Purpose |
|---|---|---|
| `app.analysis_filter_hash(filters jsonb) → text` | invoker, `immutable` | Canonicalize and digest. The SQL half of §6 |
| `app.analysis_period_bounds(tenant_id uuid, granularity app.analysis_period_granularity, period_start date) → tstzrange` | invoker, `stable` | Resolve a period to an instant range in the tenant's timezone (FR-002a) |
| `app.analysis_comparison(tenant_id uuid, filters jsonb) → jsonb` | **invoker** | The comparison aggregate: feature matrix, price min/avg/max and index, share, presence, and the per-figure record counts. Reads `v_approved_*` only |
| `app.analysis_executive(tenant_id uuid, filters jsonb) → jsonb` | **invoker** | The nine KPIs, each derived from the same aggregates as the comparison (FR-017) |
| `app.analysis_unconvertible_prices(tenant_id uuid, filters jsonb) → integer` | invoker, `stable` | FR-006's count, as the set difference between `v_approved_prices` and `v_prices_base_currency` (research R8) |
| `app.analysis_compute(tenant_id uuid, view_kind app.analysis_view_kind, filters jsonb) → uuid` | **definer** | Compute, upsert the snapshot, replace its dependency rows, clear `stale_at`, return the snapshot id. The only writer besides the worker |
| `app.invalidate_analysis_snapshots(tenant_id uuid, dimension app.analysis_dimension, company_id uuid) → integer` | **definer** | Mark matching snapshots stale and enqueue one `compute_analysis` per newly-stale snapshot. Returns how many it marked |
| `app.invalidate_analysis_snapshots_all(tenant_id uuid) → integer` | **definer** | The tenant-wide sweep: same marking, no dependency join at all. For a `tenants.timezone` or `tenants.base_currency` change, which moves every figure but no `filter_hash` (§8.1) |

**Why `analysis_comparison` and `analysis_executive` are `security invoker`** — the reason is in
research R3 and it is worth repeating here because it is easy to "fix" wrongly: invoker means the API
path reads through the caller's own RLS, keeping Principle VI's three layers intact. The worker calls
the same function as the service role, where RLS does not filter, which is exactly why `tenant_id` is
an explicit argument and not derived from the session. Making these `definer` would silently remove
one authorization layer from every request.

`app.analysis_compute` **is** `definer`, because it writes to a table that grants no client write.
It calls the same aggregates, but **that call does not carry the caller's RLS**, and the design must
not pretend otherwise. Inside a `definer` function the effective role is the definer, and a nested
`security invoker` function runs as the *current* role — so under `analysis_compute` the aggregates
read as the function owner and RLS does not filter them. The caller-RLS guarantee above is therefore
true of the **direct** aggregate path only (the drill-through reads of FR-011), not of anything
reached through `analysis_compute`.

That leaves `analysis_compute`'s `p_tenant_id` argument as the *only* isolation on its path, so the
function MUST establish the caller's right to that tenant itself:

```sql
-- first statements of app.analysis_compute, before any read or write
if not app.is_trusted_execution() then
  if not app.has_role(p_tenant_id,
         array['owner','admin','analyst','viewer']::app.member_role[]) then
    raise exception 'analysis_compute: no analysis access in tenant %', p_tenant_id
      using errcode = '42501';
  end if;
end if;
```

This is not a new pattern: `audit.write` in `0009_foundation_audit.sql` is a `definer` function
granted to `authenticated` that takes a tenant as an argument, and it guards itself exactly this way
("when there is an end user, the arguments stop being theirs to choose"). The trusted branch — a
caller whose role holds `BYPASSRLS`, the service role — legitimately computes for any tenant.

**Corrected (migration `0040`): the condition is the caller's ROLE, not the presence of an
identity.** The `auth.uid() is null` branch was read as "the worker running as the service role",
but a null identity is also what the API produces for every request without a verifiable token, so
the guard was switched off on a path an end user could reach. Verified against the built schema: as
`authenticated` with no claims, `analysis_compute` wrote a snapshot for a tenant the caller did not
belong to, and `audit.write` wrote a row into another tenant's audit trail attributing it to any
user the caller named. Trust is a property of the role: a role that holds `BYPASSRLS` can already do
what RLS would have prevented, so it needs no in-function guard; every other caller must prove
membership, and a client session with no identity has no membership to prove.
`app.effective_role()` and `app.is_trusted_execution()` are the single definition of that, so the
three guards cannot drift apart.

The guard is required **and** the grant is narrowed — neither alone:

- `revoke all on function app.analysis_compute(...) from public;` in the same migration. Postgres
  grants `PUBLIC` EXECUTE on a new function by default, and migration `0015`'s blanket
  `revoke all on all functions in schema app from public` was a point-in-time statement, not a
  default privilege: it does not reach a function created later.
- `app.invalidate_analysis_snapshots` is reached only from triggers, and Postgres does not check
  EXECUTE on a trigger function, so it gets **no** grant at all.
- `app.analysis_compute` is granted to `service_role` for the worker. If the inline path of FR-030
  needs it too, `authenticated` may hold EXECUTE **because** of the guard above; the role narrowing
  in the policy, the `require_role` dependency and this guard are the three layers of Principle VI,
  and none of them assumes another.

### Invalidation body, in outline

```sql
-- inside app.invalidate_analysis_snapshots
with matched as (
  select s.id, s.view_kind, s.filter_hash,
         (s.stale_at is null) as newly_stale,  -- read BEFORE the update
         (s.compute_failed_at is not null) as failed        -- migration 0044
    from public.analysis_snapshots s
   where s.tenant_id = p_tenant_id
     and exists (
       select 1 from public.analysis_snapshot_deps d
        where d.tenant_id = s.tenant_id
          and d.snapshot_id = s.id
          and d.dimension = p_dimension
          and (d.company_id = p_company_id or d.company_id is null)
     )
   for update
), bumped as (
  update public.analysis_snapshots s
     set stale_at  = coalesce(s.stale_at, now()),  -- keep the FIRST staleness time
         stale_gen = s.stale_gen + 1,              -- but count EVERY invalidation
         compute_failed_at = null,                 -- 0044: makes `failed` self-
         compute_error     = null                  -- limiting, and re-arms 0039
    from matched m
   where s.tenant_id = p_tenant_id and s.id = m.id
  returning s.id
)
select id, view_kind, filter_hash from matched where newly_stale or failed;
-- then one pgmq.send per returned row, payload
-- (tenant_id, view_kind, filter_hash, filters)
```

The `newly_stale` flag is read from the pre-update row, inside `for update`, and **not** by
comparing `stale_at` to `now()`: `now()` is the transaction timestamp, so a second invalidation in
the *same* transaction would find `stale_at = now()` and look newly stale again, sending one message
per approved record — exactly the 500-message storm the design is avoiding.

**`or failed`, and why the marking clears it (migration `0044`).** A dead-lettered snapshot is
stale already, so `newly_stale` is false and the gate skipped it. Nothing else recovered it either:
FR-029's backstop filters `compute_failed_at is null` deliberately, and the read path enqueues only
for an absent or computing snapshot, so **no path recomputed a dead-lettered figure at all** — every
later approval bumped a counter nobody read. The gate now also fires on `failed`, which is read from
the same pre-update row and so costs no extra query.

The `bumped` update clears `compute_failed_at` and `compute_error` because `failed` would otherwise
**not** be self-limiting the way `newly_stale` is: the flag persists, so every approval arriving
while a retrying message is invisible to deduplication (a message in backoff has `read_ct > 0` and
`vt` in the future, and `0042` dedups against pending work only) would send another, each
re-stamping the flag. Cleared, a dead-letter episode costs exactly one message. The clear also
returns the row to the backstop, so a lost message is no longer the difference between recovery and
never. Both columns, because the API reads `compute_error` and never `compute_failed_at`.

The cost is reader-visible and recorded in ADR `docs/decisions/0014-dead-letter-reenqueue.md`: the
error disappears from the figure on the next approval, before the retry has succeeded or failed.

**Why the counter, and why the predicate moved.** An earlier draft matched only
`where stale_at is null`. That lost any approval arriving while a recomputation was in flight:

1. Snapshot S is already stale and a compute job starts at T1, reading the population as of T1.
2. At T2 a record is approved. `where stale_at is null` matches **zero** rows, so S is not touched
   and no job is enqueued.
3. The job commits at T3 and clears `stale_at`. S now reads **fresh** on a payload that predates the
   T2 approval, and nothing will ever mark it stale again — FR-029's backstop only sweeps snapshots
   that are *still* stale, so it cannot recover S.

The window is the whole compute time, seconds rather than milliseconds, and the
`(job_type, payload_hash)` job key widens it further by collapsing a new message into the in-flight
job. That breaks FR-025, FR-027, SC-006 and US12 scenario 6, so the predicate cannot stand.

The counter restores every property the old predicate was carrying:

- **Bulk approval of 500 records still enqueues once.** The *update* now touches all 500, but only
  the first transitions `stale_at` from null, so `newly_stale` is true exactly once and only one
  message is sent. Deduplication by payload hash is unchanged.
- **`stale_at` still reports when the figure first went stale**, because `coalesce` keeps the
  earliest value — which is what FR-026's stale state shows the reader.
- **A mid-compute approval is no longer lost.** `app.analysis_compute` captures `stale_gen` before
  it reads, and clears `stale_at` only `where stale_gen = <captured>`. If the counter moved, the
  snapshot **stays stale**, the new payload is still stored (it is newer than what was there), and
  the function re-enqueues itself so the next pass picks up the T2 approval:

### The compute order is part of the contract

The counter can only protect a snapshot that an invalidation can **find**. On a cold request there is
no snapshot and no dependency row, so an approval committing between the aggregate read and the
insert matches nothing, bumps nothing, and the brand-new snapshot is published fresh on
already-superseded data. `app.analysis_compute` therefore **registers before it reads**, in this
order, and the order is not an implementation detail:

**Ordering alone does not close that window** — migration `0043` corrects this. The registration and
the aggregate run in one transaction, so those rows are invisible to every other session until it
**commits**. An approval committing after the aggregate read and before that commit still matches
nothing and still bumps nothing. Registering first fixes the *order* of the writes; it does not make
them *visible*. So a compute publishes only over a registration other sessions could already see:
`stale_at` is cleared only when the snapshot row already existed, committed by an earlier
transaction, **and** this compute created no new dependency row for it. Otherwise the payload is
stored, the snapshot stays stale, and a recompute is enqueued. ADR
`docs/decisions/0013-cold-compute-registration-race.md` records the options and the costs.

```sql
-- 1. Register the snapshot and its dependency rows FIRST, born stale.
--    The dependency pairs come from the filter set and the view kind alone (§4.2) —
--    never from the data — so they are fully known before any aggregate runs.
insert into public.analysis_snapshots
       (tenant_id, view_kind, filter_hash, filters, payload, record_counts,
        computed_ms, stale_at)
values (p_tenant_id, p_view_kind, v_filter_hash, v_filters,
        '{}'::jsonb, '{}'::jsonb, 0, now())      -- born stale: never served as fresh
    on conflict (tenant_id, view_kind, filter_hash)
    do update set stale_at = coalesce(public.analysis_snapshots.stale_at, now())
 returning id, stale_gen into v_snapshot_id, v_gen_at_start;

insert into public.analysis_snapshot_deps (tenant_id, snapshot_id, dimension, company_id)
select p_tenant_id, v_snapshot_id, d.dimension, d.company_id
  from app.analysis_dep_pairs(p_view_kind, v_filters) d
    on conflict do nothing;

-- 2. Only now read the aggregates (these are the seconds that need protecting).

-- 3. Store the payload, then clear staleness only if nothing moved underneath --
--    AND only if step 1 registered nothing itself (migration 0043). A row this
--    transaction created is invisible to the invalidation that would have to
--    bump stale_gen, so the counter cannot defend it and it must not publish.
if v_may_publish then          -- snapshot pre-existed AND no new dependency row
  update public.analysis_snapshots
     set payload = v_payload, record_counts = v_counts,
         computed_at = now(), computed_ms = v_ms,
         stale_at = null
   where tenant_id = p_tenant_id and id = v_snapshot_id
     and stale_gen = v_gen_at_start;      -- 0 rows ⇒ invalidated mid-compute
  v_did_publish := found;
else
  v_did_publish := false;
end if;
if not v_did_publish then
  -- Store the newer payload but leave it STALE, and ask for another pass.
  update public.analysis_snapshots
     set payload = v_payload, record_counts = v_counts,
         computed_at = now(), computed_ms = v_ms
   where tenant_id = p_tenant_id and id = v_snapshot_id;
  perform app.enqueue_analysis_recompute(p_tenant_id, p_view_kind, v_filter_hash);
end if;
```

Three consequences worth stating plainly, because all of them are load-bearing:

- **Born stale, not born fresh.** A snapshot exists from step 1 with an empty payload and
  `stale_at = now()`. The read path serves only `stale_at is null` as fresh (§10), and a stale
  snapshot with an empty `payload` is the **computing** state, not the stale state — the two are
  told apart by whether `payload` is empty, **not** by `computed_at`. `computed_at` is
  `NOT NULL default now()` (§4.1), so step 1's born-stale row already carries a computation time
  and can never report "never computed". FR-026's three states are therefore defined on `stale_at`
  together with the emptiness of `payload`.
- **A cold request answers `stale`, and that is deliberate.** Because a cold compute registers the
  rows an invalidation would need, it cannot publish (migration `0043`), so the first answer for a
  new filter set carries **real figures** with `state: stale` and one recompute is enqueued. The
  warm pass that follows publishes them. A new filter set therefore costs two computes, and FR-030's
  compute-inline-and-return still returns inline — with the honest label. The warm path, every
  repeat read, is unchanged.
- **The re-enqueue in step 3 must not be swallowed.** It carries the same `(job_type, payload_hash)`
  key as the job that is running it, so a deduplication rule covering *running* work would collapse
  the successor into its own predecessor and leave the snapshot stale until the five-minute
  backstop — missing FR-027's 60-second target by two orders of magnitude. `plan.md` §2 scopes the
  key to **pending** work only for exactly this reason.

## 8. Triggers

### 8.1 On each consumed dimension (spec `004`'s tables)

An `AFTER INSERT OR UPDATE OR DELETE … FOR EACH ROW` trigger on each table named in
`app.analysis_dimension`, calling `app.invalidate_analysis_snapshots` when — and only when — the row
**crosses the approved boundary**:

| Event | Invalidate? |
|---|---|
| `INSERT` at `draft` | No. A draft never fed a figure |
| `UPDATE` where `review_state` moves to `approved` | **Yes** |
| `UPDATE` where `review_state` moves away from `approved` (incl. `reopen_review`) | **Yes** — FR-019 |
| `UPDATE` of an approved row that stays approved (`allow_with_audit`) | **Yes** — the value changed, so the figure did (FR-020) |
| `UPDATE` of a non-approved row | No |
| `DELETE` of an approved row | **Yes** |
| `DELETE` of a non-approved row | No |
| Company `archived_at` set or cleared | **Yes** — FR-018 excludes archived companies |
| `fx_rates` insert/update/delete | **Yes**, as a tenant-wide dependency — a retroactive rate change restates every base-currency figure (spec Edge Cases) |
| `tenants.timezone` changed | **Yes**, every snapshot of the tenant — it re-cuts every period boundary `app.analysis_period_bounds` derives |
| `tenants.base_currency` changed | **Yes**, every snapshot of the tenant — it changes what every converted figure means and which prices are unconvertible |

The trigger fires in the **same transaction** as the change, which is FR-025 exactly. It must not
fire on an RI cascade from `tenants` deletion: a tenant being deleted takes its snapshots with it
through `ON DELETE CASCADE`, and marking them stale on the way out is pointless work inside a
cascade. The guard is `pg_catalog.pg_trigger_depth()`, the same mechanism migration `0009` already
uses for the audit append-only exemption.

### 8.2 On the new tables

- `app.tg_tenant_id_immutable()` — `BEFORE UPDATE OF tenant_id` on both (house rule 4,
  `020_rls_coverage` asserts its presence).
- `app.tg_set_updated_at()` — `BEFORE UPDATE` on `analysis_snapshots` (house rule 8).
- `app.tg_tenants_timezone_valid()` — `BEFORE INSERT OR UPDATE` on `public.tenants` (§3).
- `AFTER UPDATE OF timezone, base_currency ON public.tenants` — calls
  `app.invalidate_analysis_snapshots_all(tenant_id)`, **not** the per-dimension function with a null
  `company_id`: that matcher reads `d.company_id = p_company_id`, never true against null, so only
  already-tenant-wide dependency rows would match and every comparison of named competitors would stay
  fresh on the old setting. Same `pg_trigger_depth()` cascade guard as §8.1. See
  [`contracts/sql-interface.md`](./contracts/sql-interface.md) §7.

## 9. Scheduled work (`pg_cron`)

Both in the slot `database.md` §7 already reserves for snapshot invalidation (research R10).

| Job | Schedule | Does |
|---|---|---|
| `analysis_recompute_backstop` | every 5 minutes | Recompute snapshots with `stale_at is not null` that the event path did not already recompute — FR-029's backstop, not its mechanism |
| `analysis_snapshot_retention` | nightly | Delete snapshots with `last_read_at < now() - interval '30 days'`; their dependency rows cascade (FR-029) |

A suspended tenant's snapshots are neither recomputed nor served (FR-021); both jobs and the request
path filter on `tenants.status = 'active'`.

## 10. State transitions

A snapshot has three observable states and no others.

```
            ┌──────────────── app.analysis_compute ────────────────┐
            │                                                      │
   (absent) ─── first request (FR-030) ──▶  fresh  ──┐             │
                                             ▲       │             │
                                             │   invalidation      │
                        app.analysis_compute  │   (FR-025)          │
                                             │       ▼             │
                                           stale ◀───┘             │
                                             │                     │
                                   attempts exhausted              │
                                             ▼                     │
                                     stale + failed ───────────────┘
                                   (still served, FR-028)
```

- **fresh** — `stale_at is null`. Served directly (FR-024).
- **stale** — `stale_at is not null`. **Still served**, with its original `computed_at` and the
  recomputing marker (FR-026). Never blanked, never an error.
- **stale + failed** — `compute_failed_at is not null`. Still served, with the error visible
  (FR-028). Recoverable: the backstop sweep retries.
- **absent** — no row. First request computes inline up to 5 s, else returns the computing state
  (FR-030).

A snapshot is never deleted for being stale. It is deleted only for being unread for 30 days, or
with its tenant.

## 11. Requirement → enforcer map

| Requirement | Enforced by |
|---|---|
| FR-001, FR-003–FR-005, FR-007–FR-009 | `app.analysis_comparison` over `v_approved_*` |
| FR-002 | `filters jsonb` stored verbatim with the snapshot (§4.1) |
| FR-002a | `app.analysis_period_bounds` + `analysis_period_granularity` + `tenants.timezone` |
| FR-006 | `v_prices_base_currency` for conversion; `app.analysis_unconvertible_prices` for the count |
| FR-010 | `record_counts jsonb`, computed with the payload (§4.1, research R12) |
| FR-011 | Spec `004`'s dimension-read path, called as the caller; `filters` makes the query reconstructible |
| FR-012 | API-side ceiling of ten before hashing (§6 rule 5) |
| FR-013 | API response shape + the UI contract; no figure is a bare zero |
| FR-014, FR-015, FR-016, FR-017 | `app.analysis_executive`, sharing aggregates with the comparison |
| FR-016a | `app.analysis_executive` computes **no** non-approved count; item 8 is a route the API returns only for Owner, Admin and Analyst, with no numeric payload |
| FR-018 | Aggregates read `v_approved_*` exclusively; pgTAP `202_analysis_approved_only` proves it. **No exemption** — see the spec's post-analyze correction |
| FR-019, FR-020 | §8.1's crossing table — both approved-edit policies invalidate |
| FR-021 | RLS on both tables + `tenants.status = 'active'` filter on every path + `app.analysis_compute`'s own caller guard (§7), which is the only isolation on the definer path |
| FR-022 | `<table>_select` policy naming four roles (§5) **and** `require_role` in FastAPI |
| FR-023, FR-024 | `analysis_snapshots_identity` unique constraint; `stale_at is null` read path |
| FR-025 | §8.1 row triggers, in-transaction, matched through `analysis_snapshot_deps`; plus the `tenants.timezone` / `tenants.base_currency` trigger, neither being part of the filter set |
| FR-026 | `computed_at` + `stale_at` returned with the payload; §10 |
| FR-027 | `stale_gen` + the `newly_stale or failed` enqueue test (§7) + job idempotence by `(job_type, payload_hash)`, scoped to live work only (`plan.md` §2) |
| FR-028 | `compute_failed_at`, `compute_error`, and the job's visible status |
| FR-029 | The two `pg_cron` jobs (§9) |
| FR-030 | `set local statement_timeout = '5s'` on the inline path; `app.analysis_compute` |
| FR-031 | House rules 1–8 on both tables; pgTAP `200_analysis_snapshots` |
| FR-032 | `project_id` inside the canonical filter set, so the hash separates the two populations |
| FR-033 | The project filter narrows the `competitor_ids` the API will accept; **no policy consults project membership** (D25) |
| FR-034–FR-036 | Frontend; see [`contracts/ui-contract.md`](./contracts/ui-contract.md) |
| FR-037 | A pytest assertion that a figure read writes no audit row. The positive half belongs to specs `004` and `012` (research R15) |

## 12. Deliberately not here

- **No new market dimension.** Companies, products, features, prices, shares, locations and
  `fx_rates` are spec `004`.
- **No `v_approved_*` view and no transition logic.** Spec `005` owns both; this spec reads them.
- **No `analysis_insights` table, no `ai_insight` job, no AI call.** Traceability row 21, R2.
- **No `reports` or `exports` table.** Spec `012`.
- **No `research_projects` table and no FK to it.** Spec `009`; `project_id` is created nullable and
  unconstrained, and spec `009`'s migration adds the composite FK forward-only — the same pattern
  spec `004` used for `source_upload_id`.
- **No per-assignment aggregate.** FR-022 refuses the route to Field Supervisors; a scope-narrowed
  dashboard is the R2 requirement the spec's assumption 5 names.
