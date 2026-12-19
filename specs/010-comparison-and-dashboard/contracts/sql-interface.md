# SQL Interface — Unified Comparison, Executive Dashboard and Snapshots (spec 010)

Authored by Claude Code; never delegated (Principle IX). Full column detail is in
[`../data-model.md`](../data-model.md); this file is the interface contract the implementation and
pgTAP are written against.

## 1. Enum types

```sql
app.analysis_view_kind           ('comparison', 'executive_dashboard')
app.analysis_period_granularity  ('month', 'quarter', 'year')
app.analysis_dimension           ('company','product','feature','product_feature',
                                  'price','market_share','location','fx_rate')
```

`analysis_view_kind` gains one value per R2 view; nothing else changes when it does. That is the
whole justification for one snapshot table (research R1).

## 2. `tenants.timezone`

```sql
alter table public.tenants add column timezone text not null default 'Asia/Riyadh';
```

- Validated by `app.tg_tenants_timezone_valid()`, `BEFORE INSERT OR UPDATE`, against
  `pg_catalog.pg_timezone_names`. Raises `P0020`, which the API answers as `validation_failed` 422 with `errors: [{field: "timezone", code: "invalid"}]` (no dedicated slug; decision 2026-12-19). A `CHECK` cannot do
  this — it would need a subquery.
- Added in a **new** migration. `0005_foundation_tenants.sql` is on `origin/main` and is not edited.
- Joins the tenant-settings column grant beside `default_locale` and `base_currency`, so an Admin
  may change it via `PATCH /tenant`. Not added to `app.tg_columns_immutable`.

## 3. Tables and key invariants

| Table | Identity | Invariants beyond the house rules |
|---|---|---|
| `public.analysis_snapshots` | `unique (tenant_id, view_kind, filter_hash)` | `filter_hash ~ '^[0-9a-f]{64}$'` · `computed_ms >= 0` · `stale_at is null` means fresh · `payload` and `record_counts` are written in the same statement and never separately |
| `public.analysis_snapshot_deps` | `unique nulls not distinct (tenant_id, snapshot_id, dimension, company_id)` | Tenant-matched composite FK to `analysis_snapshots (tenant_id, id) ON DELETE CASCADE` · `company_id is null` means a tenant-wide dependency · at most ~90 rows per snapshot |

`UNIQUE NULLS NOT DISTINCT` requires Postgres 15+; the project is on 17.

`analysis_snapshots.project_id` is `uuid NULL` with **no foreign key**. Spec `009` adds the
tenant-matched composite FK to `research_projects` forward-only — the same deferral pattern spec
`004` used for `source_upload_id`.

## 4. RLS and grants (house rule 5/6, with one documented departure)

Four policies per table, each `TO authenticated`, named `<table>_select|insert|update|delete` so
`020_rls_coverage` passes:

- `select`: **`app.has_role(tenant_id, array['owner','admin','analyst','viewer']::app.member_role[])`**
  — **not** `app.is_member(tenant_id)`. This is the database half of FR-022: `app.is_member` is true
  for a Field Supervisor, who must not receive a tenant-wide aggregate. Naming the roles keeps the
  narrowing in the database so the FastAPI dependency is a second layer, not the only one
  (Principle VI). Roles are never compared ordinally, so an explicit array is the only correct form.
  Deliberately no `OR app.is_platform_admin()`: membership and platform-admin status are mutually
  exclusive, and a platform admin reads no tenant business data.
- `insert`: `with check (false)` · `update`: `using (false)` · `delete`: `using (false)` — deny
  policies, the same posture `audit_log` takes.

Grants:

- `SELECT` to `authenticated` on all columns of both tables.
- **No `INSERT`, `UPDATE` or `DELETE` grant to `authenticated`.** The only writers are the worker
  (service role) and `app.analysis_compute` (`security definer`).
- No `TRUNCATE`, no `TRIGGER` to client roles. `anon` keeps no privilege.

## 5. Functions

All `set search_path = ''`, all arguments schema-qualified.

| Function | Security | Volatility | Returns |
|---|---|---|---|
| `app.analysis_filter_hash(jsonb)` | invoker | immutable | `text` — sha256 hex of the canonical form |
| `app.analysis_period_bounds(uuid, app.analysis_period_granularity, date)` | invoker | stable | `tstzrange` in the tenant's timezone |
| `app.analysis_comparison(uuid, jsonb)` | **invoker** | stable | `jsonb` — payload + record counts |
| `app.analysis_executive(uuid, jsonb)` | **invoker** | stable | `jsonb` — the KPIs + record counts |
| `app.analysis_unconvertible_prices(uuid, jsonb)` | invoker | stable | `integer` |
| `app.analysis_dep_pairs(app.analysis_view_kind, jsonb)` | invoker | immutable | `setof (dimension, company_id)` — derived from the filter set alone, never from the data, which is what lets rule 6 write the dependency rows before any aggregate runs |
| `app.analysis_compute(uuid, app.analysis_view_kind, jsonb)` | **definer** | volatile | `uuid` — the snapshot id |
| `app.invalidate_analysis_snapshots(uuid, app.analysis_dimension, uuid)` | **definer** | volatile | `integer` — snapshots newly marked stale |
| `app.invalidate_analysis_snapshots_all(uuid)` | **definer** | volatile | `integer` — the tenant-wide sweep of §7 |
| `app.analysis_touch_read(uuid, uuid)` | **definer** | volatile | `void` — sets `last_read_at`; see rule 7 |

**Contract rules that are not negotiable in implementation:**

1. The two aggregate functions are **`security invoker`**. Invoker is what keeps a **direct** call
   reading through the caller's own RLS, preserving Principle VI's three layers on the drill-through
   reads of FR-011. The worker calls the same functions as the service role, where RLS does not
   filter — which is exactly why `tenant_id` is an explicit argument and never derived from the
   session. Changing these to `definer` silently removes one authorization layer from every direct
   request.

   **This guarantee stops at `app.analysis_compute`.** Inside a `definer` function the effective
   role is the definer, and a nested `invoker` function runs as the current role — so the aggregates
   called *through* `analysis_compute` read as the function owner and RLS does not filter them.
   `p_tenant_id` is then the only isolation on that path, so `analysis_compute` MUST itself reject a
   caller with no analysis role in `p_tenant_id` (`42501`), exactly as
   `audit.write` does in `0009_foundation_audit.sql`. See `data-model.md` §7.

   **The guard is keyed on the caller's ROLE, not on the presence of an identity** (corrected by
   migration `0040`). A caller whose role holds `BYPASSRLS` — the table owner, the service role — is
   the trusted worker and needs no guard; every other caller must prove membership in `p_tenant_id`.
   The earlier form, "when `auth.uid()` is not null", left the guard switched off for any session
   with no identity, and the API opens exactly such a session for every request without a verifiable
   token: `apps/api/src/api/main.py` calls `request_connection(user_id=… if user else None)`, which
   sets no claims and still assumes the client role. Verified against the built schema — as
   `authenticated` with no claims, `analysis_compute` wrote a snapshot for a tenant the caller did
   not belong to, and `audit.write` wrote a row into another tenant's audit trail.

1a. **Function grants are explicit.** `revoke all on function` ... `from public` accompanies every
   function here: Postgres grants `PUBLIC` EXECUTE on a new function by default, and `0015`'s
   blanket revoke does not reach functions created later. **Both** invalidation entry points —
   `app.invalidate_analysis_snapshots` and `app.invalidate_analysis_snapshots_all` — are
   trigger-only and get **no grant to any client role**: each takes a tenant id and marks that
   tenant's snapshots stale, so an `authenticated` EXECUTE on either would let any member stale
   another tenant's figures and enqueue work for it, and Postgres does not check EXECUTE on a
   trigger function, so no grant is needed for their real callers. `app.analysis_compute` is
   granted to `service_role`, and to `authenticated` only on the strength of rule 1's in-function
   guard. `app.analysis_touch_read` is granted to `authenticated` on the same strength (rule 7).
2. The aggregates read **`v_approved_*` only**. No aggregate may read a base dimension table
   directly, because the base table carries non-approved rows (FR-018).
3. `app.analysis_compute` runs **in one transaction**, and a snapshot's dependency rows always
   match its payload: a snapshot whose rows do not cannot be invalidated correctly. Note the order
   rule 6 fixes — the rows are written *before* the payload, not after it, and `stale_at` is cleared
   last and only conditionally. One transaction, three ordered steps.
4. `app.analysis_filter_hash` and `py_core.domain.analysis` must produce the **same digest** for the
   same filter set. A paired test asserts it; a divergence silently halves the reuse rate and would
   not otherwise be visible.
5. Both the aggregates and the compute function reject a tenant whose `status <> 'active'` (FR-021).
6. `app.analysis_compute` **registers the snapshot and its dependency rows before it reads** the
   aggregates, born stale, and clears `stale_at` only under the `stale_gen` test. See
   `data-model.md` §7: without that order a cold compute has nothing for a concurrent approval to
   invalidate, and publishes superseded data as fresh.
7. `last_read_at` is written **only** through `app.analysis_touch_read(p_tenant_id, p_snapshot_id)`,
   a `definer` function carrying the same caller guard as rule 1. FR-029's retention needs the
   timestamp on every served read including a `304`, but §4 grants `authenticated` `SELECT` only and
   backs it with an `update using (false)` deny policy — so a direct update from the request
   connection raises `42501` and would fail the read itself. The function is the authorized write
   path; it touches no other column. Its guard is rule 1's, and its update is scoped
   `where tenant_id = p_tenant_id and id = p_snapshot_id` — a snapshot id alone is never enough,
   so a member of tenant A cannot stamp, or confirm the existence of, tenant B's snapshot.

## 6. Invalidation

```sql
-- every match bumps stale_gen; only a fresh→stale transition enqueues a job.
-- See data-model.md §7 for the full CTE and why `stale_at is null` as an update
-- predicate loses any approval that lands mid-recompute.
with matched as (
  select s.id, s.view_kind, s.filter_hash, (s.stale_at is null) as newly_stale,
         (s.compute_failed_at is not null) as failed        -- migration 0044
    from public.analysis_snapshots s
   where s.tenant_id = p_tenant_id
     and exists (select 1 from public.analysis_snapshot_deps d
                  where d.tenant_id = s.tenant_id and d.snapshot_id = s.id
                    and d.dimension = p_dimension
                    and (d.company_id = p_company_id or d.company_id is null))
   for update
), bumped as (
  update public.analysis_snapshots s
     set stale_at = coalesce(s.stale_at, now()), stale_gen = s.stale_gen + 1,
         compute_failed_at = null, compute_error = null     -- migration 0044
    from matched m where s.tenant_id = p_tenant_id and s.id = m.id
  returning s.id
)
select id, view_kind, filter_hash from matched where newly_stale or failed;
```

**Rule 6.** `app.analysis_compute` captures `stale_gen` before it reads and clears `stale_at` only
`where stale_gen = <captured>`. On a mismatch the snapshot stays stale and the function re-enqueues
itself. Without this, a snapshot that was already stale when a compute began is published as fresh
on a payload that predates the approval, and FR-029's backstop — which sweeps only snapshots still
marked stale — can never recover it.

Then one `pgmq` message per row just marked, payload
`(tenant_id, view_kind, filter_hash, filters)`. The hash is the deduplication key; `filters` is
the canonical filter set, read from the snapshot row being marked, because `filter_hash` is a
one-way digest and the worker cannot reverse it (`plan.md` §2 and T067 both require `filters`).
Migration `0042` is the single enqueue path and sends both fields; where no snapshot row exists
the hash is unusable, so there is nothing to enqueue.

- The `newly_stale` flag is the idempotence (FR-027): a bulk approval of 500 records enqueues each
  affected snapshot once, and the enqueued jobs deduplicate by `(job_type, payload_hash)`.
- **`or failed` is migration `0044`.** A dead-lettered snapshot is stale already, so `newly_stale`
  is false and nothing enqueued it — and nothing else would either: FR-029's backstop skips
  `compute_failed_at is not null` by design, and the read path enqueues only for an absent or
  computing snapshot. The figure was stranded permanently. The `bumped` update therefore also
  **clears** `compute_failed_at` and `compute_error`, which is what keeps `failed` self-limiting
  across the 500 calls of a bulk approval (one message per dead-letter episode, not one per record)
  and what returns the row to the backstop. Both columns, because the API reads `compute_error` and
  never `compute_failed_at`. ADR `docs/decisions/0014-dead-letter-reenqueue.md`.
- `d.company_id is null` matches tenant-wide dependencies, which is how a retroactive `fx_rates`
  change restates every base-currency figure.
- FR-025's "leave snapshots that did not consume it untouched" is the `exists` clause. A test asserts
  a snapshot for an unrelated competitor stays fresh.

## 7. Triggers on the consumed dimensions

`AFTER INSERT OR UPDATE OR DELETE … FOR EACH ROW` on each table named in `app.analysis_dimension`,
calling `app.invalidate_analysis_snapshots` **only** when the row crosses the approved boundary:

| Event | Invalidate |
|---|---|
| `INSERT` at `draft` | No |
| `review_state` → `approved` | **Yes** |
| `review_state` away from `approved` (incl. `reopen_review`) | **Yes** (FR-019) |
| Approved row edited, stays approved (`allow_with_audit`) | **Yes** (FR-020) |
| Non-approved row changed | No |
| `DELETE` of an approved row | **Yes** |
| `DELETE` of a non-approved row | No |
| `companies.archived_at` set or cleared | **Yes** (FR-018) |
| any `fx_rates` write | **Yes**, tenant-wide |
| `tenants.timezone` changed | **Yes**, tenant-wide |
| `tenants.base_currency` changed | **Yes**, tenant-wide |

**Why the two `tenants` columns are in this table.** Both are in `authenticated`'s update grant on
`public.tenants` (migration `0005`), so an Admin can change either at any time, and **neither is
part of the filter set** — so the `filter_hash` does not move and every existing snapshot stays
fresh while silently resting on the old setting. `timezone` fixes the period boundaries that
`app.analysis_period_bounds` derives (§6 rule 2 of `data-model.md`), so changing it re-cuts every
period; `base_currency` changes what every converted figure means and which prices are
unconvertible.

An `AFTER UPDATE OF timezone, base_currency ON public.tenants` trigger handles both, and it must
call a **separate** entry point, `app.invalidate_analysis_snapshots_all(p_tenant_id)`, which drops
the `exists` clause entirely and sweeps every snapshot of that tenant:

```sql
-- app.invalidate_analysis_snapshots_all: no dimension, no company, no deps join
with matched as (
  select s.id, s.view_kind, s.filter_hash, (s.stale_at is null) as newly_stale,
         (s.compute_failed_at is not null) as failed        -- migration 0044
    from public.analysis_snapshots s where s.tenant_id = p_tenant_id for update
), bumped as (
  update public.analysis_snapshots s
     set stale_at = coalesce(s.stale_at, now()), stale_gen = s.stale_gen + 1,
         compute_failed_at = null, compute_error = null     -- migration 0044
    from matched m where s.tenant_id = p_tenant_id and s.id = m.id
  returning s.id
)
select id, view_kind, filter_hash from matched where newly_stale or failed;
```

**It cannot reuse the per-dimension function with a null `company_id`.** The matcher in §6 reads
`(d.company_id = p_company_id or d.company_id is null)`; with `p_company_id = null` the first
disjunct is `null = null`, which is never true, so only dependency rows that are *themselves*
tenant-wide would match. Every snapshot whose dependencies are all company-specific — the ordinary
case for a comparison of named competitors — would stay fresh on the old timezone or base currency.
A timezone change is tenant-wide by nature and the sweep must be too.

**RI-cascade guard.** The trigger must not fire on a cascade from `tenants` deletion, where the
snapshots are being deleted anyway. Guard with `pg_catalog.pg_trigger_depth()`, the mechanism
migration `0009` already uses for the audit append-only exemption — depth > 1 with the parent tenant
absent from the snapshot means a cascade, not a caller's own statement.

## 8. Scheduled work (`pg_cron`)

| Job | Schedule | Does |
|---|---|---|
| `analysis_recompute_backstop` | `*/5 * * * *` | Recompute `stale_at is not null` snapshots the event path missed — FR-029's **backstop**, not its mechanism |
| `analysis_snapshot_retention` | nightly | Delete snapshots with `last_read_at < now() - interval '30 days'`; deps cascade |

Both skip tenants whose `status <> 'active'`.

## 9. SQLSTATE → problem map additions

Extends spec `001` §4 and spec `004` §8. Resolution is by **constraint name and operation context**,
not SQLSTATE alone.

| SQLSTATE | Raised by / constraint | Problem slug | HTTP |
|---|---|---|---|
| `P0020` | `app.tg_tenants_timezone_valid()` | `validation_failed` *(existing slug, reused; `errors: [{field: "timezone", code: "invalid"}]`)* | 422 |
| `P0021` | `app.analysis_*` on a non-active tenant | `tenant_suspended` *(existing slug, reused)* | 423 |
| `P0022` | `app.analysis_period_bounds` on an unsupported granularity or a non-period-start date | `analysis_period_invalid` | 422 |
| `42501` | `app.analysis_compute`'s caller guard (§5 rule 1) — an end user with no analysis role in `p_tenant_id` | `forbidden` *(existing slug, reused)* | 403 |
| `57014` | `statement_timeout` on the inline compute path | *not an error* — the API converts it into the **computing** response state (FR-030) | 200 |
| `23505` | `analysis_snapshots_identity` | *not an error* — concurrent first-request computations resolve by upsert | 200 |

The last two rows are the important ones: both conditions are **expected** on the inline path and
neither is a failure. A `57014` means the 5-second bound did its job; a unique violation on the
identity constraint means two users asked the same new question at once, and the loser adopts the
winner's snapshot.

## 10. pgTAP obligations

| File | Proves |
|---|---|
| `200_analysis_snapshots.sql` | Both tables: `tenant_id NOT NULL`, `unique (tenant_id, id)`, four correctly-named policies with matching commands, all `TO authenticated`, the immutability trigger, the identity unique constraint, no client write grant, and **A-cannot-see-B** for snapshots and deps |
| `201_analysis_invalidation.sql` | Approval marks exactly the consuming snapshots stale, in the same transaction · an unrelated snapshot stays fresh · 500 approvals enqueue **one** job and leave `stale_at` at the earliest time while `stale_gen` reaches 500 · **an invalidation between a compute's read and its commit leaves the snapshot stale and re-enqueues, and the snapshot is never published fresh without that record** · `reopen_review` and `allow_with_audit` both invalidate · an `fx_rates` change invalidates tenant-wide · a `tenants.timezone` change and a `tenants.base_currency` change each invalidate tenant-wide · a `tenants` cascade does **not** fire the trigger |
| `202_analysis_approved_only.sql` | With one record seeded in every non-approved state in every consumed dimension, plus an approved record on an archived company, every aggregate's record count equals the approved, non-archived population exactly |
| `203_analysis_reader_set.sql` | Owner, Admin, Analyst and Viewer can read a snapshot; a **Field Supervisor cannot**, in or out of assigned scope; a non-member cannot; `anon` cannot; a suspended tenant's member cannot · **a tenant-A member calling `app.analysis_compute` with tenant B's id is refused `42501` and writes no snapshot, dependency row or job for B** · **neither `app.invalidate_analysis_snapshots` nor `app.invalidate_analysis_snapshots_all` holds EXECUTE for `authenticated` or `anon`** · a tenant-A member calling `app.analysis_touch_read` with tenant B's id, or with B's snapshot id under A's tenant id, stamps nothing |
| `204_analysis_filter_hash.sql` | `app.analysis_filter_hash` is stable under competitor reordering and duplication, hashes an omitted key and an explicit null **identically** (`data-model.md` §6 rule 3 — a null is written, never omitted, so the two must not diverge), and agrees with the Python implementation's fixtures |
