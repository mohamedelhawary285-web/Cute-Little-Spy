# Phase 0 Research — Unified Comparison, Executive Dashboard and Snapshots

**Spec**: [spec.md](./spec.md) · **Plan**: [plan.md](./plan.md) · **Date**: 2026-12-09

Fifteen questions had to be settled before the design could be written. Five were already answered
by the product owner at `/speckit-clarify` and are not re-opened here; these fifteen are the
technical consequences of those answers plus the unknowns the spec deliberately left to the plan.

Each entry records the decision, why it was taken, and what was rejected. R14 and R15 are different
in kind: they are **defects in the spec itself** that the design work exposed, and they are reported
rather than silently resolved.

---

## R1 — One snapshot table, or one per view?

**Decision**: **One** table, `public.analysis_snapshots`, discriminated by a `view_kind` enum
(`comparison`, `executive_dashboard`) with the aggregate carried in a `jsonb` payload.

**Rationale**: R1 has two views; R2 adds four more (price positioning, market share, trends,
locations map). Each typed table would need its own four RLS policies, its own immutability trigger,
its own grants, its own pgTAP file and its own entry in the `020_rls_coverage` allow-lists —
six times over by R2, for no invariant that a single table cannot hold. FR-023 asks only that a
snapshot be *identified* by tenant, view and filter set and carry its computation time; it asks
nothing of the payload's shape. The payload is read by exactly one consumer, serialized straight to
the response, and never joined or filtered on.

**Alternatives rejected**:
- *A typed table per view*: six tables and six pgTAP files by R2; every new R2 view becomes a
  migration plus an RLS review rather than an enum value.
- *Materialized views*: cannot be filtered per tenant — `REFRESH MATERIALIZED VIEW` is global, so
  one tenant's approval would recompute every tenant's aggregate, and a matview does not honour RLS.
  That is a direct Principle I problem, not a performance preference.

---

## R2 — How is a filter set identified, so the same question reuses the same figure?

**Decision**: Canonicalize the filter set, then store **both** a stable digest and the canonical
form: `filter_hash text` (sha256 hex of the canonical JSON) and `filters jsonb` (the canonical form
verbatim). Uniqueness is `(tenant_id, view_kind, filter_hash)`.

Canonicalization rules, which are part of the contract:
1. Competitor ids sorted ascending, duplicates removed; our company is implicit and never listed.
2. Period as the pair `(granularity, period_start)` — granularity in `month|quarter|year`,
   `period_start` the first day of that period in the tenant's timezone. No end date is stored: the
   granularity determines it.
3. Region id and product-category id as single values, or JSON `null` when unfiltered.
4. Project id as a value or JSON `null`.
5. Object keys in a fixed order; no whitespace; `null` never omitted.

**Rationale**: `{A,B}` and `{B,A}` are the same question and must hit the same stored figure.
Sorting makes that true by construction instead of by luck. Keeping the canonical form beside the
digest is what lets FR-002 state which filter set produced a figure and lets a drill-through
reconstruct the query without reversing a hash. The fixed-period decision from `/speckit-clarify`
is what makes the space small enough to be worth reusing at all: with ten competitors drawn from
twenty, three granularities and a bounded region tree, the reachable set is large in theory but
tiny in practice, because analysts ask the same handful of questions repeatedly.

**Alternatives rejected**:
- *Natural-key columns* (`competitor_ids uuid[]`, `period_start`, `region_id`, …): a variable-length
  array in a unique key needs its own normalization anyway, and array equality semantics in an index
  are a worse foundation than a digest.
- *Hash only, no canonical form*: FR-002 and FR-011 both need the filter set back out.

---

## R3 — Where does the aggregation itself live?

**Decision**: In **SQL**, as `app.*` functions over the `v_approved_*` views, `security invoker`,
with `tenant_id` as an explicit first argument.

**Rationale**: FB-006's own plan note says "aggregations as SQL views/functions (RLS-safe,
`security invoker`); heavy ones precomputed by the worker" — that is the approved design, and it
follows from Principle VII (Postgres is the engine; no new infrastructure) and from the project
being database-first. Aggregating in Python would pull 50,000 approved rows across the wire to
compute nine numbers.

The explicit `tenant_id` argument is not redundant with RLS. `security invoker` means the function
honours whoever calls it — correct for the inline API path, where RLS is the backstop — but the
worker calls the same function **as the service role**, for which RLS does not filter at all
(`backend.md` §5: "Jobs run with the service role and therefore pass `tenant_id` explicitly to every
query"). Without the argument, the worker's aggregate would span every tenant. The argument is the
isolation on the worker path; RLS is the isolation on the request path; both are always present.

**Correction from code review.** The sentence above is true of a **direct** call only. Inside a
`security definer` function the effective role is the definer, and a nested `security invoker`
function runs as the *current* role — so the aggregates called through `app.analysis_compute`
(itself `definer`, because it writes a table with no client write grant) read as the function owner,
and RLS does not filter them. On that path `p_tenant_id` is the only isolation, so
`analysis_compute` must check the caller's own analysis role in `p_tenant_id` when `auth.uid()` is
not null, and its EXECUTE must be revoked from `PUBLIC` explicitly — a new function gets
`PUBLIC` EXECUTE by default, and `0015`'s blanket revoke does not reach functions created later.
`audit.write` in `0009_foundation_audit.sql` is the precedent: a `definer` function, granted to
`authenticated`, taking a tenant argument, guarding itself. See `data-model.md` §7.

**Alternatives rejected**:
- *`security definer` aggregation functions*: would make the direct API path bypass RLS, removing one
  of the three authorization layers Principle VI requires and breaking FR-011's promise that a
  drill-through is read as the caller.
- *Python aggregation in `py-core`*: 50k rows over the wire; duplicate logic to keep in step with
  the worker; nothing gained.

---

## R4 — How is a snapshot invalidated *precisely*, as FR-025 requires?

**Decision**: A companion table `public.analysis_snapshot_deps` records, per snapshot, the
`(dimension, company_id)` pairs it consumed — `company_id` nullable for a tenant-wide dependency
such as FX rates. Invalidation matches on those pairs.

**Rationale**: FR-025 has two halves, and the second is the hard one: "MUST leave snapshots that did
not consume it untouched." That forbids the cheap answer of invalidating the tenant wholesale. The
dependency grain is deliberately coarse — dimension and company, not record id — because that is the
grain at which the question "does this snapshot care?" can be answered from the changed row alone,
and because the cardinality is bounded: at most eleven companies × eight dimensions ≈ 88 rows per
snapshot, against an unbounded list if record ids were stored.

Postgres 17's `UNIQUE NULLS NOT DISTINCT` is what makes the nullable `company_id` workable in a
uniqueness constraint; a surrogate `id` carries the primary key.

**Alternatives rejected**:
- *Store consumed record ids*: precise, and unbounded — a 50,000-row tenant would store 50,000
  dependency rows per snapshot.
- *Invalidate every snapshot in the tenant on any approval*: fails FR-025's second half, and turns
  one approval into a recompute storm across every filter set anyone has ever opened.
- *A per-`(dimension, company)` version counter compared lazily at read time*: elegant, and it
  cannot satisfy FR-025's "marked stale in the same transaction" literally — staleness would be
  derived at read rather than recorded at write, so nothing would be observable to a test asserting
  the transaction's effect.

---

## R5 — Two code paths compute figures. How do they not drift?

**Decision**: **One** implementation, two callers. The aggregation functions of R3 are called
inline by the API on a cold miss and by the worker's `compute_analysis` job for precomputation.
Neither re-implements anything.

**Rationale**: FR-017 requires that a KPI and the comparison figure behind it can never disagree.
Two implementations make that a promise nobody can keep and no test can prove. One implementation
makes it structural.

**Alternatives rejected**:
- *Inline path computes a "quick" approximation*: two sources of truth for the same number, which is
  the precise failure FR-017 exists to prevent.

---

## R6 — How is FR-030's 5-second inline bound actually enforced?

**Decision**: `set local statement_timeout = '5s'` on the inline-compute transaction. On timeout,
the API enqueues `compute_analysis` and returns the view in the "computing" state.

**Rationale**: The bound has to be enforced where the work happens. A timeout in Python abandons the
request but leaves the query running in Postgres, consuming the resources the bound was meant to
cap. `set local` dies with the transaction, which matters on Supavisor transaction-mode pooling,
where a session-level `set` would leak to the next borrower of the connection
(`design/p0-core-schema.md` §9, already a standing rule in this repo).

**Alternatives rejected**:
- *`asyncio.wait_for` around the query*: the server-side query survives the client giving up.
- *No bound, rely on the aggregate being fast*: SC-013 is a measurable criterion; "it should be
  fast" is not an enforcement mechanism.

---

## R7 — The snapshot reader set is narrower than every other tenant table. How?

**Decision**: `analysis_snapshots_select` uses
`app.has_role(tenant_id, array['owner','admin','analyst','viewer']::app.member_role[])` — **not**
`app.is_member(tenant_id)`, which every market-data table uses.

**Rationale**: This is a deliberate, documented departure from spec `004`'s house rule, and it is
the database half of FR-022. `app.is_member` is true for a Field Supervisor, so the usual policy
would hand a region-scoped user a tenant-wide aggregate — exactly the disclosure FR-022 forbids.
Naming the four roles explicitly makes the narrowing visible in the policy rather than hidden in the
API layer, and it keeps all three authorization layers in agreement instead of relying on the
FastAPI dependency alone (Principle VI: "no layer may assume another has already checked").

Roles are never compared ordinally in this project, so an explicit array is the only correct form
(`roles-and-permissions.md` §1).

**Alternatives rejected**:
- *`app.is_member` plus a role check only in FastAPI*: one layer, and the database would happily
  serve the row to anything holding a valid session for that tenant.
- *A per-assignment snapshot for Field Supervisors*: that is the R2 requirement assumption 5 names,
  not a way to satisfy R1.

---

## R8 — Who counts the prices that could not be converted?

**Decision**: This spec computes the unconvertible count itself, as the difference between the
approved price population and the population that `v_prices_base_currency` returns, rather than
depending on that view exposing a marker column.

**Rationale**: FR-006 requires the count to be reported so a figure never silently drops money. The
converting view belongs to spec `005`, which is not yet written; requiring it to grow an
`is_convertible` column would reach across a spec boundary and couple this design to a document that
does not exist. A set difference needs nothing from spec `005` beyond the view it is already
committed to deliver, and it is self-evidently correct.

**Alternatives rejected**:
- *Require `v_prices_base_currency.is_convertible`*: a cross-spec demand on an unwritten spec.
- *Treat an unconvertible price as zero*: silently wrong money, which FR-006 exists to prevent.

---

## R9 — FR-002a needs the tenant's timezone. There is no such column.

**Decision**: This spec adds `public.tenants.timezone text not null default 'Asia/Riyadh'`, in a
**new forward-only migration**, validated by a `BEFORE INSERT OR UPDATE` trigger against
`pg_catalog.pg_timezone_names`.

**Rationale**: `tenants` (migration `0005`) carries `default_locale`, `base_currency`, `country`,
`auto_approve_enabled`, `ai_confidence_threshold`, `approved_edit_policy` and `ai_external_allowed`
— and no timezone. FR-002a resolves a period in the tenant's timezone, and "whole calendar month"
is meaningless without one; a Gulf tenant's January is not UTC's January at the boundary. The
default is the Gulf default the project already assumes elsewhere (Saudi working calendar, D31).

A `CHECK` constraint cannot do the validation, because checking a name against
`pg_timezone_names` requires a subquery and a `CHECK` may not contain one; the trigger is the only
correct enforcement. Migration `0005` is on `origin/main` and is **not edited** — the column arrives
in a new file, per Principle VIII and this repo's forward-only rule.

**Alternatives rejected**:
- *Resolve periods in UTC*: wrong at every period boundary for every tenant in scope, which is all
  of them.
- *Resolve periods in the user's browser timezone*: two users in one tenant would read different
  figures for "January", which is precisely what FR-002a's "two readers read the same question" rules
  out.
- *Derive the timezone from `tenants.country`*: a country is not a timezone, and several have more
  than one.

---

## R10 — Who runs the retention and backstop sweep?

**Decision**: `pg_cron`, in the slot the architecture already reserves for it.

**Rationale**: `database.md` §7 already lists "snapshot invalidation" among the `pg_cron` jobs
alongside the nightly usage rollup, invitation expiry and export cleanup. No new scheduler, no new
infrastructure (Principle VII). Two jobs: recompute anything stale that the event path missed
(FR-029's backstop), and delete snapshots unread for 30 days.

**Alternatives rejected**:
- *A worker loop polling for stale snapshots*: duplicates a scheduler the database already has.

---

## R11 — Which chart library, given Arabic and RTL?

**Decision**: **Recharts**, with axis reversal driven by the active direction. Revisit at R2.

**Rationale**: FB-006's plan note requires the choice be made here, and the honest input to the
choice is how little charting R1 actually contains: a feature matrix (a table, not a chart), a price
index comparison (one bar chart), presence counts (numbers), and nine KPI tiles. Recharts renders
SVG with DOM text, so Arabic labels inherit `dir` and the font stack from the document instead of
needing a library-specific text shaper; colours come from CSS custom properties, which is what lets
one chart satisfy both themes from the design tokens (D47, FR-035); and it is small, boring and
well documented (Principle VII).

The R2 views — trends, a positioning map, a locations map — have materially different needs, and the
right time to weigh a heavier library against them is when they are specified, not now. Choosing
ECharts today for charts nobody has specified is the speculative generality Principle VII's YAGNI
rule names.

**Alternatives rejected**:
- *ECharts*: canvas rendering puts chart text outside the accessibility tree, which fights the
  axe-core gate at Gate 3, and the bundle is large for one bar chart.
- *visx*: more control, much more code for standard marks.
- *Chart.js*: canvas, same accessibility objection as ECharts.

**Implementation note**: the project's charting conventions — palette, mark specs, legend and axis
rules, light/dark parity — are governed by the `dataviz` skill, which is to be read before the first
chart is written, not at review time.

---

## R12 — Does a snapshot store record counts, or recompute them on read?

**Decision**: Store them, in a `record_counts jsonb` column beside the payload.

**Rationale**: FR-010 requires every figure to state the number of approved records behind it, and
SC-004 requires that number to reconcile with what a drill-through returns — at two levels since the
**C16** amendment: the stored set-wide value equals the sum of the per-company counts, and each
per-company count equals its own drill-through's row count. If the count were recomputed at
read time it could disagree with a payload computed earlier — the figure and its provenance would
drift apart, and the drift would be invisible. Computed together, stored together, they are
consistent by construction.

**Alternatives rejected**:
- *Count on read*: introduces a window in which a figure and its own record count disagree.

---

## R13 — Two approvals, one snapshot, same instant.

**First decision, withdrawn.** The original resolution made staleness idempotent with
`update … where stale_at is null` and leaned entirely on the `(job_type, payload_hash)` job
contract. Code review showed that predicate **loses** any approval that lands while a
recomputation is in flight: the update matches zero rows for a snapshot that is already stale, so
nothing is marked and nothing enqueued, and the in-flight job then clears `stale_at` on a payload it
read *before* that approval. The snapshot reads fresh while missing an approved record, and FR-029's
backstop sweeps only snapshots still marked stale, so nothing ever recovers it — a silent breach of
FR-025, FR-027, SC-006 and US12 scenario 6, across a window as long as the whole compute.

**Decision (adopted)**: Separate "is it stale" from "has it changed since this compute began", with a
`stale_gen` counter on the snapshot:

- Invalidation matches **every** consuming snapshot, stale or not, and bumps `stale_gen`. It keeps
  the earliest `stale_at` via `coalesce`, and enqueues a job only for a snapshot that was fresh
  before the update — the fresh→stale transition, read inside `for update` from the pre-update row.
- `app.analysis_compute` captures `stale_gen` before it reads, and clears `stale_at` only
  `where stale_gen = <captured>`. On a mismatch it stores the newer payload, leaves the snapshot
  **stale**, and re-enqueues itself.

The `compute_analysis` job stays keyed by `(job_type, payload_hash)` over
`(tenant_id, view_kind, filter_hash)`, with the lifetime scope `plan.md` §2 now states explicitly:
the key collapses **pending** work only. It must not be reserved by a job that has succeeded (the
next approval is new work), nor by one that is **running** (the self re-enqueue above carries the
same key and would be collapsed into its own predecessor, discarding the very approval this
mechanism exists to catch), nor by one that is **dead-lettered** (a later attempt may succeed where
the exhausted one did not). A completed recomputation must never suppress the next one.

**Rationale**: the counter is one `bigint` and no new infrastructure, so Principle VII is satisfied.
It preserves everything the withdrawn predicate was carrying — a bulk approval of 500 records still
enqueues once, and `stale_at` still reports when the figure *first* went stale — while closing the
lost-update window. The `newly_stale` flag is deliberately not computed as `stale_at = now()`:
`now()` is the transaction timestamp, so that test would read true for every record in a bulk
approval and send 500 messages.

**Alternatives rejected**:
- *An advisory lock around recomputation*: serialises recomputes per snapshot and makes an approval
  wait on a compute it should simply invalidate. The counter needs no lock beyond the row's own.
- *Re-marking stale unconditionally at the end of every compute*: would never converge — every
  compute would leave its own snapshot stale and re-enqueue forever.
- *Comparing `computed_at` against the latest approval time*: needs a tenant-wide "last approval"
  clock per dimension and still races; the counter is already per-snapshot and exact.

---

## R14 — **Spec defect, now corrected**: KPI 8 contradicted FR-018 and the Viewer rule

**Finding, not a decision.** The confirmed KPI set includes **(8) records awaiting review**. A
record awaiting review is by definition *not approved*, so that KPI cannot be computed from approved
data — and FR-018 says every figure "MUST derive every figure solely from approved, non-archived
data … by any code path". As written, FR-016(8) and FR-018 cannot both hold.

There is a second, sharper problem. `roles-and-permissions.md` §2, rule 3: "**Viewers see approved
data only.** Draft, submitted and rejected records are invisible to them." US10's acceptance
scenario 1 has a Viewer reading all nine KPIs. A pending-record count is information about
non-approved records, so showing it to a Viewer contradicts approved architecture.

**First resolution, withdrawn.** This file originally proposed exempting KPI 8 from FR-018 on the
grounds that FR-018 governs "market facts" and a workflow count is not one. `/speckit-analyze`
correctly flagged that as CRITICAL: Principle V is a MUST, and narrowing a MUST by reading a
distinction into it is reinterpretation, which a design note may not do. A MUST is satisfied, or the
spec/plan/tasks change, or the constitution is amended in its own explicit update.

**Resolution adopted, 2026-12-09:**

1. **Item 8 keeps its place and loses its number.** It becomes a way through to the review queue — a
   navigation affordance with **no count and no figure**. The response field `review_queue.count` is
   `null` by contract, and populating it is a constitution violation rather than a feature.
2. The pending count is not lost; it was never the dashboard's to hold. It lives on spec `005`'s
   **review queue**, whose readers are already exactly the roles permitted to see pending work. The
   dashboard links there.
3. Item 8 is shown to **Owner, Admin and Analyst** only, because `roles-and-permissions.md` §2 rule 3
   makes non-approved work invisible to a Viewer. A **Viewer's dashboard is complete at eight**
   items — no gap, no placeholder, no disabled tile.
4. **FR-018 needs no exemption**, and the spec claims none. New **FR-016a** states the prohibition
   positively: no count derived from non-approved records appears anywhere on either screen.

The product intent survives: someone who can review work still sees from the landing screen that
there is work to review. The two alternatives stay rejected — dropping item 8 discards a confirmed
product decision, and showing a pending count to Viewers breaks approved architecture.

---

## R15 — **Spec gap**: FR-037 audits a drill-through, but drill-through has no endpoint here

**Finding.** FR-037 requires an audit entry for "each export or drill-through disclosure of approved
data initiated from these screens". Exports are spec `012`. Drill-through, per FR-011, returns a list
of approved records — which is spec `004`'s existing dimension-read surface, **`GET /{dimension}`
filtered by `?company_id=`** (`specs/004-market-data-model/contracts/http-api.md` §Dimensions), not a
new endpoint in this spec.

> **Corrected 2026-12-12 (C15).** This paragraph previously named
> `GET /companies/{id}/{dimension}` and attributed it to spec `004`. Spec `004` never defined that
> path — it came from `docs/architecture/api-contracts.md:47`, which defined a per-company
> sub-resource the spec did not. The misattribution propagated into spec 010's **T036a** and from
> there into `drill_through_target`, which emitted the wrong path for a day. The flat form above is
> the shape ruled canonical by the product owner on 12 Dec.

**First resolution, withdrawn.** It read: FR-037's drill-through half "is satisfied by whatever spec
`004`'s dimension-read path already does". Code review asked whether that path audits a disclosure.
It does not. The audit action set in `packages/py-core/src/py_core/domain/audit_actions.py` is
**closed** by its own header ("adding an action is a deliberate edit to this file") and holds only
`market_data.created`, `market_data.updated` and `market_data.deleted` for this area — no read or
disclosure action exists anywhere in the project. Spec `004`'s read path writes no audit row, which
is correct for an ordinary read. So "whatever spec `004` already does" is **nothing**, and the
positive half of FR-037 is owned by no spec at all. Delegating a requirement to a path that does not
implement it is not a resolution; it leaves a MUST silently unmet.

**Resolution taken**: the negative half stands and is tested (T058) — an ordinary figure read writes
no audit row. The positive half needs an explicit owner, and that is a **scope decision for the
product owner**, recorded here rather than guessed:

- **(a) This spec owns it.** Add an `analysis.drill_through` action to the closed set and write the
  audit row where the drill-through is *initiated* — the link construction of T036a — rather than
  where it lands. Honest about what is being recorded (a disclosure was offered and followed), and
  keeps FR-037 whole in the spec that states it.
- **(b) Defer it explicitly**, as FR-037's export half is already deferred to spec `012`. FR-037 is
  then amended to state that its drill-through half lands with the spec that owns the dimension-read
  surface, and this spec's traceability shows the deferral instead of a false delegation.

Until one is chosen, FR-037 is **partially implemented** and must not be reported as covered.

---

## Resolved unknowns

| Unknown entering Phase 0 | Resolution |
|---|---|
| Snapshot storage shape | R1, R12 — one table, `jsonb` payload plus stored record counts |
| Filter-set identity | R2 — canonical form plus sha256 digest |
| Aggregation location and isolation | R3 — `security invoker` SQL functions with an explicit `tenant_id` |
| Precise invalidation | R4 — `(dimension, company_id)` dependency rows |
| Drift between inline and precomputed paths | R5 — one implementation, two callers |
| Enforcing the 5-second bound | R6 — `set local statement_timeout` |
| Narrowed reader set | R7 — explicit four-role policy, not `app.is_member` |
| Unconvertible price count | R8 — set difference, no cross-spec demand |
| Tenant timezone | R9 — new column, new migration, trigger-validated |
| Sweep ownership | R10 — `pg_cron`, existing slot |
| Chart library | R11 — Recharts for R1, revisited at R2 |
| Concurrent invalidation | R13 — `stale_gen` generation counter (enqueue on fresh→stale only; compute clears `stale_at` only if the counter is unchanged) plus payload-hash job keying |
| KPI 8 vs approved-only | **R14 — corrected: item 8 is a route to the review queue, not a count; no principle exemption claimed** |
| FR-037 ownership | **R15 — spec gap, resolved as a test rather than a task** |

No `NEEDS CLARIFICATION` markers remain in the Technical Context.
