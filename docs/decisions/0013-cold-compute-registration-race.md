# 0013 — A snapshot is published only over a registration other sessions can see

**Status:** **Accepted** · **Date:** 2026-12-12 · **Migration:** `0043_cold_compute_registration.sql`
**Spec:** `010-comparison-and-dashboard` · **Requirements:** FR-025, FR-026, FR-027, FR-029, FR-030

Taken in session on 2026-12-12 by the repository owner, after a CodeRabbit review of the spec `010`
artefacts raised the window described below. **No decision ID is minted here.** This record
corrects an implementation claim rather than choosing a new direction, and `docs/open-items.md`
registers decisions through a product-owner approval step that an engineering session must not
write on its own behalf. If the behaviour change in *Consequences* is judged to need an ID, D57 is
the next free one and `docs/open-items.md` is where it belongs — see the handoff note.

## Context

`app.analysis_compute` persists one snapshot. Its defence against an approval landing while it
reads is `stale_gen`: a counter every invalidation bumps on each snapshot that consumes the changed
record. The compute captures the counter, reads the aggregates, and clears `stale_at` only if the
counter has not moved.

Migration `0037` recognised that this counter cannot defend a snapshot an invalidation cannot
**find**, and so moved the registration — the snapshot row and its `analysis_snapshot_deps` rows —
*before* the aggregate read, commenting that the window was thereby closed. **It was not.**
Registration and aggregate run in one transaction, so those rows are invisible to every other
session until that transaction commits. An approval committing after the aggregate read and before
that commit calls `app.invalidate_analysis_snapshots`, whose matcher joins `analysis_snapshots` to
`analysis_snapshot_deps`, finds neither row, and bumps nothing. The compute's counter test then
passes on an unmoved counter and clears `stale_at`.

The result is a figure that predates an approved record, **published as fresh** — a direct FR-025
breach. It is unrecoverable rather than merely wrong: FR-029's backstop sweeps only snapshots still
marked stale, so no later pass ever revisits it. Registering before reading fixes the **order** of
the writes; it does not make them **visible**.

```mermaid
sequenceDiagram
    participant C as analysis_compute (tx 1)
    participant DB as analysis_snapshots / _deps
    participant A as approval (tx 2)
    C->>DB: register snapshot + deps (UNCOMMITTED)
    C->>C: read aggregates (seconds)
    A->>DB: approve record, invalidate_analysis_snapshots
    Note over A,DB: joins snapshots to deps -- sees NOTHING<br/>tx 1 has not committed. stale_gen not bumped.
    A-->>DB: commit
    C->>DB: stale_gen unchanged, so clear stale_at
    Note over C,DB: published FRESH on a payload predating the approval.<br/>Backstop sweeps only stale rows, so nothing recovers it.
```

Two constraints shaped the options. `request_connection` wraps each API request in **one**
transaction with no implicit savepoints, so on the inline path (FR-030) `db.transaction()` is a
SAVEPOINT and a registration there cannot be committed independently without a second pooled
connection. The worker, by contrast, owns its transaction, and deliberately commits the compute and
the queue delete together.

## Options considered

**A — Two-phase registration.** Split out `app.analysis_register`, commit it, then compute.
Textbook, and preserves response semantics exactly. Rejected for cost and reach: the worker loses
the compute-and-delete-together property, and the API inline path needs a second pooled connection —
surgery on a request pipeline that `94d5332` had just reordered.

**B — An invalidation watermark.** A tenant-and-dimension counter that approvals increment and the
compute compares before and after the aggregate. Closes the window in one transaction with **no**
change to response semantics. Rejected on coupling: it puts a shared serialization point on the
approval write path to serve an analysis concern, against the strict-decoupling principle, and adds
a table whose contention profile is worst exactly when approvals are bulk.

**C — Publish only over a visible registration.** *(chosen)* A compute that registered the rows
itself does not publish; it stores the figures, leaves the snapshot stale, and enqueues one more
pass. The next pass sees a committed, findable registration, so its counter test is meaningful.

## Decision

`app.analysis_compute` clears `stale_at` only when **both** held before the aggregate ran:

1. the snapshot row already existed, committed by an earlier transaction, and
2. this compute created **no new dependency row** for it.

Otherwise the payload and `record_counts` are stored, the snapshot stays stale, and
`app.enqueue_analysis_recompute` is called — reusing the path `0037` already had for an approval
landing mid-compute, which was already covered by tests.

Condition 2 is not redundant. A dependency row created in this transaction has exactly the same
visibility problem as a snapshot row created in it, and it is reachable on an **already-warm**
snapshot: the own-company dependency rows appear the first time a tenant has an own company. A gate
on "is this snapshot new" alone would leave that case open. The review that raised the race did not
identify this half.

The probe for condition 1 runs before the upsert, since afterwards the row exists either way. It is
conservative in both directions: a concurrent cold compute that has not committed is not visible to
it, so this compute treats the registration as its own and stays stale. That costs a pass; it never
publishes a figure it cannot defend.

## Consequences

**Accepted costs.** A cold request answers with real figures labelled `state: stale` rather than
`fresh`, and a new filter set costs two computes instead of one. FR-030 is worded as compute-inline-
and-return; it now returns inline with a `stale` label. T036 already defines serving a stale
snapshot *with* its figures, so no response shape changes and no client sees an empty payload — only
the label differs, and it is honest about what could not yet be defended.

**Unchanged.** The warm path — every repeat read of a known filter set, the common case — is
untouched: row and dependencies are already committed, no new dependency rows appear, and the
counter test governs exactly as before. The caller guard, the suspended-tenant check, dependency
registration and the own-company rows are all unmodified.

**Bounded.** The follow-up pass terminates: it finds a committed registration, publishes, and
enqueues nothing. Two passes for a new filter set, never a loop, asserted directly in the worker
suite.

**What is NOT fixed.** The genuine two-session race cannot be reproduced in pgTAP, which drives one
transaction. `209_cold_compute_registration.sql` asserts the *rule* that closes the window, and
`201` test 7 covers only the same-transaction case, where the invalidation can see the rows. Hold
the rule and the window cannot open; the absence of a true concurrency test is a real limit of the
evidence, not a claim that one passed.

## Verification

- `supabase/tests/209_cold_compute_registration.sql`, 8 assertions: the cold path stays stale with
  figures stored and one pass enqueued; the warm path publishes and does not re-enqueue; a new
  dependency row blocks publication on a warm snapshot; the gate is scoped to the snapshot computed.
- Withholding `0043` and resetting fails **4 of those 8** (1, 3, 6, 7), covering both halves of the
  rule, which is the evidence that the test tests the fix and not merely the schema.
- `pnpm run db:verify`: 39 files, **596 tests, PASS**. `uv run pytest apps/api`: **100 passed, 4
  skipped**. `apps/worker`: **8 passed**.

## Handoff note

**P0, before this is called done.** Reconcile FR-030's wording in `spec.md` with the `stale` label a
cold request now returns, and decide whether that behaviour change needs a registered decision ID.
If it does, D57 is the next free number, `docs/open-items.md` carries the range header, the decision
table and the version changelog, and the entry needs the product-owner step `D56` went through.

**P1.** T061's concurrency work is the only place the true two-session race can be demonstrated; it
should drive two connections and assert that an approval committing during a cold compute leaves the
snapshot stale. The remaining `major` findings from the same review — the dead-lettered re-enqueue
gap, project-membership invalidation, and the FR-025 period-precision question — are untouched here.
