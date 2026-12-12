# 0014 — An invalidation may retry what the backstop refuses to

**Status:** **Accepted** · **Date:** 2026-12-12 · **Migration:** `0044_dead_letter_reenqueue.sql`
**Spec:** `010-comparison-and-dashboard` · **Requirements:** FR-025, FR-027, FR-028, FR-029 · **SC-006**

Taken in session on 2026-12-12 by the repository owner, after a CodeRabbit review raised the
enqueue gap and five specialist reviews were run against the proposed fix. **No decision ID is
minted here**, on the same grounds as ADR 0013: `docs/open-items.md` registers decisions through a
product-owner step. D57 remains the next free number. See the handoff note — this ADR carries a
reader-visible change that may need one.

## Context

`app.invalidate_analysis_snapshots` matches every snapshot consuming a changed record and bumps its
`stale_gen`, but enqueued a recompute only when the snapshot was not **already** stale — the
pre-update `s.stale_at is null`, read as `newly_stale` (`0038_analysis_invalidation.sql:36`, gate at
`:64`). The same gate repeats in the tenant-wide `app.invalidate_analysis_snapshots_all` (`:93`,
`:110`).

The review reported this as a latency defect: recovery would fall to FR-029's backstop, missing
FR-027/SC-006's 60-second target. **That understated it, and so did the first two framings of this
fix.** A dead-lettered snapshot has no recovery path at all:

- the worker sets `compute_failed_at`/`compute_error` and deliberately leaves `stale_at` set
  (`apps/worker/src/worker/jobs/compute_analysis.py:188-201`);
- the backstop filters `and s.compute_failed_at is null` **on purpose** — "re-enqueueing it every
  tick would hammer a computation that is already known to fail" (`0039_analysis_cron.sql:52-56`);
- the read path enqueues only for an **absent** or **computing** snapshot; a merely stale one is
  served as-is (`apps/api/src/api/routers/analysis.py:315-346`);
- `compute_failed_at` is cleared only by a **successful** compute (`0043:213-226`), which requires an
  enqueue nothing performs.

So once a snapshot dead-lettered, nothing recomputed it again. Every later approval bumped a counter
nobody read, and the figure served stale-with-an-error permanently. That is an unbounded FR-025
breach, the same failure class as ADR 0013: **a counter cannot defend a row nothing will act on.**

Separately confirmed while investigating, and not fixed here: the production backstop is **hourly,
not five-minutely**. `0039` reads `app.cron_backstop_schedule` once inside a `DO` block at migration
time (`0039:96-99`, `:110`); `pg_cron` then serves the stored `cron.job.schedule`. Live `cron.job`
shows `analysis_recompute_backstop` at `0 * * * *` with no `app.cron%` row in `pg_settings`. Because
migrations are forward-only the block never re-runs, so `alter database … set` after the fact
reschedules nothing. The fallback this defect leaned on is both an hour wide and blind to
dead-lettered rows.

```mermaid
sequenceDiagram
    participant W as worker
    participant S as analysis_snapshots
    participant A as approval (later)
    participant B as backstop (pg_cron)
    W->>S: attempts exhausted -> compute_failed_at, stale_at kept
    A->>S: invalidate: bump stale_gen
    Note over A,S: stale_at already set, so newly_stale is FALSE<br/>no message enqueued
    B->>S: sweep
    Note over B,S: predicate excludes compute_failed_at is not null<br/>row is skipped, by design
    Note over S: no enqueue, ever. figure serves stale + error permanently.
```

The binding constraint on any fix: FR-027 requires the approving transaction to stay short, and
anything added to the invalidation path is paid inside it, once per matched snapshot **per approved
record**.

## Options considered

**A — Drop the gate; let `0042`'s dedup absorb the duplicates.** The obvious fix, and the one first
proposed. Correct, and it covers every reason a stale snapshot might lack a job rather than an
enumerated subset. **Rejected on cost.** That dedup probe is an unindexed sequential scan of
`pgmq.q_analysis`: the queue table carries indexes on `msg_id` and `vt` only, and the
`(read_ct = 0 or vt <= clock_timestamp())` disjunction defeats the `vt` index. Measured at ~1.4 ms
per probe on a 5,000-row queue, with *hits* paying a near-full scan because `pgmq.send` appends and
the scan starts at page 0. It runs once per matched snapshot per approved record, inside the window
where `for update` is held on every matched row (`0038:50`; the `matched` CTE cannot be inlined — a
`for update` CTE is never inlined — so locks are taken before the loop's first iteration and held to
commit). A write to `fx_rates` crosses the approved boundary unconditionally (`0038:181-182`) and
matches tenant-wide dependencies, so a 500-row rate import against ~200 snapshots is ~100,000 scans:
**≈140 s of lock-held transaction time** where today it costs nothing.

**B — Widen the gate to `newly_stale or compute_failed_at is not null`, and stop there.** No new
query: `compute_failed_at` is already on the row the matcher selects. **Rejected as incomplete.**
`newly_stale` is self-limiting across the repeated trigger calls of one transaction — call 1 writes
`stale_at`, so calls 2..500 see it false. A persistent `failed` flag is not. Worse than the
in-transaction cost, it is unbounded *across* transactions: `MAX_ATTEMPTS` bounds attempts per
**message**, not messages per **snapshot**, and a message in retry backoff has `read_ct > 0` and
`vt` in the future, so it is invisible to `0042`'s pending-only dedup for ≈240 s of its life
(`VISIBILITY_TIMEOUT = 120`, `MAX_ATTEMPTS = 3`). Every approval arriving in that window would send
another message, each re-stamping the flag that keeps the gate open. Approvals at one per 10 s would
sustain ~24 messages per cycle, every one a failing compute of the same aggregate.

**C — Widen the gate *and* clear the failure in the marking update.** *(chosen)*

**An index on the queue's message fields** would make option A cheap and was declined separately:
`pgmq.q_analysis` belongs to an extension that may recreate it, so the index is not ours to rely on.

## Decision

In `0044`, to both invalidation functions:

1. `matched` gains `(s.compute_failed_at is not null) as failed`, from the pre-update row.
2. `bumped` gains `compute_failed_at = null, compute_error = null`.
3. the gate becomes `if v_row.newly_stale or v_row.failed then`.

The clear is what makes the new condition self-limiting, so a dead-letter episode costs **exactly
one** message rather than one per approved record. It also returns the row to `0039`'s backstop,
which skips a failed snapshot — the snapshot regains **both** recovery paths instead of depending
solely on this enqueue.

**Both columns, not just `compute_failed_at`.** The API never reads `compute_failed_at`:
`py_core/repositories/analysis.py:137` selects `stale_at, computed_ms, compute_error`, and
`routers/analysis.py:407` passes `compute_error` to the reader unconditionally. Clearing one without
the other would leave a stale error displayed on a figure no longer marked failed.

The principle that reconciles this with `0039`'s deliberate refusal: **the backstop declines to
retry a known-failing computation on a timer, because nothing has changed. An invalidation is new
information — an input moved — so the recorded failure of a compute over the old inputs is no longer
evidence about the next attempt.** Retrying on an event is justified where retrying on a clock is
not.

**A sibling change outside the migration.** The worker's dead-letter annotation matched on
`(tenant_id, view_kind, filter_hash)` with no recency guard, so it stamped whatever row it found.
Two live messages for one payload is deliberate — an enqueue while another is running sends a second
one (`supabase/tests/205_analysis_queue.sql:43-47`), which is what lets a compute re-enqueue itself
when `stale_gen` moved — so a late failure could stamp a row a sibling had already published, and
the reader was served `state: fresh` carrying `compute_error`. `and stale_at is not null` is added to
that update. This defect **pre-dates** this change (`0043:245` already re-enqueues while a message
runs); the fix would have made it routine, so it is corrected here rather than deferred.

## Consequences

**Reader-visible, and the one thing to weigh.** An approval against a dead-lettered snapshot now
clears the error immediately, before the new attempt has succeeded or failed. Between that
invalidation and the next compute, a reader sees a stale figure with no explanation where previously
they saw the failure. This is a departure from FR-028 as worded. It is defensible — the error
described a computation over inputs that have since changed, and a retry is genuinely pending — and
if the retry also fails the worker records it again. But it is a change, not a refinement, and the
alternative was unbounded message growth.

**Unchanged.** A snapshot that is stale but never failed still enqueues nothing: a recompute is
already owed, and re-sending per approved record is the storm `newly_stale` exists to prevent. That
is asserted directly (test 5 of the new file) and is what fails if `failed` is ever loosened to
`stale_at is not null`. The matcher, FR-025's precision clause, the `coalesce` on `stale_at` and all
grants are untouched. No authorization surface widens: the function stays trigger-only with its
revokes (`0038:294-297`), the tenant id is derived from the written row (`0038:162`) and is never
attacker-chosen, and `0042`'s role guard still binds through `app.effective_role()`.

**Cost.** Nil in the common path — no new query, no new scan, and `create or replace function` takes
no table lock and runs sub-millisecond. Rollback under forward-only is a new migration restoring the prior
body verbatim; the function has no schema footprint, so that is an exact reversal. (This said
`0045` when written; `0045_approved_row_lock.sql` has since taken that slot, so the number is
deliberately not named here -- a rollback takes whatever the next free one is at the time.)

**Residual, found in review 2026-12-12 and NOT fixed.** An approval that arrives while the retry
is in flight neither enqueues nor protects its own generation. Walk it: the gate fires, clears the
error columns and sends message M; M is read, so it is invisible to `0042`'s pending-only dedup; a
second approval now finds the snapshot already stale (`newly_stale` false) and no longer failed
(`failed` false), so it bumps `stale_gen` and sends **nothing**; M then exhausts its attempts
against the *older* inputs and the worker annotates the row, whose guard checks only
`stale_at is not null` and not the generation. The snapshot is dead-lettered again, the backstop
excludes it by design, and the newer generation has no queued work -- so it waits for a *third*
approval to fire the `failed` gate.

This is a narrowing of this ADR's guarantee, not a return to the original defect: recovery is still
event-driven and bounded by invalidation frequency rather than never. It is also the direct price of
the self-limiting clear above -- making that approval enqueue is exactly the unbounded growth the
clear exists to prevent. The clean fix is a generation-aware annotation: carry `stale_gen` in the
message and, on terminal failure, annotate only when the generation is unchanged and otherwise
re-enqueue. **That needs a payload change**, since `0042:76-81` sends only
`(tenant_id, view_kind, filter_hash, filters)`, so it is a new migration plus a worker change and
not a tightening of this one.

**Also not fixed here.** The hourly backstop (see Context) and the absence of any signal for this
defect class: there is no Sentry, no OpenTelemetry wiring and no `.github/` in this repo, so a dead-letter's
only trace is one worker log line. Both are in the handoff note.

## Verification

- `supabase/tests/320_analysis_dead_letter_reenqueue.sql`, 9 assertions: an approval against a
  dead-lettered snapshot enqueues one recompute and clears both error columns; a second approval
  arriving while that recompute is in flight adds nothing; a 500-record bulk approval sends exactly
  one message; an already-stale snapshot that never failed sends none; the tenant-wide variant
  behaves identically; and the row satisfies the backstop predicate again.
- Withholding `0044` and resetting fails **8 of those 9** (1-6, 8-9). The one that passes either way
  is the no-widening case, which is the point of it.
- **The worker guard is asserted in pytest only, on purpose.** A pgTAP version can only set
  `stale_at` to null and then run the guarded update itself, which asserts that `NULL IS NOT NULL`
  is false — a property of SQL, true whether or not the worker carries the guard. An earlier draft
  of this file contained exactly that tautology and it was removed.
  `test_a_late_dead_letter_does_not_stamp_a_PUBLISHED_figure` is the real coverage: it publishes,
  sends a straggler, exhausts its attempts, drives `handle_once`, and fails with a timestamp where
  `None` is required once the guard is taken out.
- **The self-limiting clear is pinned separately**, because the obvious test for it is vacuous. A
  bulk statement cannot make its first message invisible to deduplication: all 500 trigger calls see
  it at `read_ct = 0`, where `0042` collapses them regardless of the clear, so a bulk-only assertion
  passes with or without it. Replaying `0044` with the clear replaced by a no-op proves the point —
  the bulk assertion passes, and only the two-approval case (approve, read the queue so the message
  goes invisible, approve again) fails. That shape is what the file now asserts.
- `apps/worker/tests/integration/test_compute_analysis_worker.py::test_a_late_dead_letter_does_not_stamp_a_PUBLISHED_figure`
  drives the real handler. Without the guard it fails with `compute_failed_at` holding a timestamp
  where `None` is required.
- `pnpm run db:verify`: 40 files, **605 tests, PASS**. `uv run pytest apps/api`: **100 passed, 4
  skipped**. `apps/worker`: **9 passed**. `pnpm run db:check` OK, 44 migrations, forward-only.
- No existing assertion required changing — audited per assertion across `201`, `205`, `208`, `209`,
  `203`, `test_invalidation_lifecycle.py` (the only pytest that calls the invalidation function
  directly), the worker suite and `test_recompute_failure.py`. `create or replace` with an unchanged
  signature preserves the ACL, so `0042`-style defensive `revoke` lines are not needed.
- **One pre-existing test-isolation defect fixed in the same change.**
  `supabase/tests/205_analysis_queue.sql` sent its first message without purging, so it inherited
  whatever `pgmq.q_analysis` already held. The api and worker suites commit real messages, so
  `pnpm run db:test` after `uv run pytest` failed 205's tests 3 and 5 with `have: 9, want: 1`.
  `db:verify` masked it because `db:reset` empties the queue first. That matters here beyond
  tidiness: `205:45` is the one existing assertion pinning the running-dedup semantics this fix
  reasons from, and on residue it passed or failed for the wrong reason. A `purge_queue` now precedes
  its first send; verified by running `db:test` with 8 messages resident.

## Handoff note

**P0, and arguably more urgent than the defect this ADR fixes — DELIVERED 2026-12-12.**
`supabase/scripts/tighten_analysis_backstop.sql` is the production call: it re-registers the
backstop directly —
`select cron.schedule('analysis_recompute_backstop', '*/5 * * * *', 'select app.analysis_recompute_backstop()');`
— and runs the post-deploy check
`select jobname, schedule from cron.job where jobname like 'analysis%';` in the same output, so the
operator sees the evidence with the change. A set GUC is not evidence of a scheduled job, and
nothing in the runbook currently catches the difference. One more measured fact is recorded in the
script's comments: `alter database ... set` on a custom parameter requires a parameter privilege
Supabase's `postgres` does not hold (locally or hosted — it is not a superuser), so the script
records the GUC best-effort and the registered schedule is authoritative; re-run the script after
any migration replay that re-reads the GUC's hourly default. When the P3.7 runbook exists, the
script's tail query is its entry.

**P0.** Decide whether the FR-028 change in *Consequences* needs a registered decision ID, and
reconcile FR-028's wording in `spec.md` with it. D57 is the next free number and `docs/open-items.md`
is where it registers.

**P1.** One SQL-side signal for this defect class — a count and max age of rows where
`stale_at < now() - interval '60 seconds'`, split by `compute_failed_at is null` — served by the
existing `analysis_snapshots_tenant_stale_idx`. The two buckets are different incidents: behind
versus broken. Alerting needs a CI substrate that does not exist yet.

**P1.** `field_supervisor` is in `app.member_role` but absent from `0042`'s allowed roles; its only
transitions are submit/resubmit, which do not cross the approved boundary, so it never reaches the
enqueue. That holds today by accident of the transition matrix rather than by assertion, and is worth
a regression test.
