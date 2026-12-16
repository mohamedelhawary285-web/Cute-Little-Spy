# Quickstart: Review Lifecycle (spec 005)

End-to-end scenarios proving the lifecycle on a fresh `pnpm db:reset` + seeded stack. Each scenario
names the acceptance scenario(s) it demonstrates. Seed shape follows spec `004`'s quickstart
(two tenants, Acme holding an own company, a competitor, products, features, prices in two
currencies, shares, locations in two regions).

## V1 — The lifecycle walks a record end to end (US1 sc.1)

As an Analyst (not the submitter): claim a `submitted` price → `under_review` → approve. The
record's state is `approved`; one review entry and one audit entry exist per step, written in the
same transaction.

## V2 — The bans hold (US1 sc.2–5)

- The price's submitter attempts to approve it → `self_approval_forbidden` 409, state unchanged.
- A `draft` record: attempt approval → `invalid_transition` 409.
- An in-scope Field Supervisor requests a correction with a note → `correction_requested`; the same
  supervisor attempts to approve → `forbidden` 403. The submitter resubmits → `resubmitted`; the
  resubmitter attempts to approve → `self_approval_forbidden` 409.
- Attempt to return the rejected record to `draft` → `invalid_transition` 409.

## V3 — Only approved data is visible (US2 sc.1–2)

Seed one record per dimension in every pending state plus an approved record on an archived
company. Read each approved view as a member: exactly the approved, non-archived rows come back.
The queue shows the pending ones; the approved views never do.

## V4 — Conversion at the record's own date (US2 sc.3)

Seed an approved price dated before a mid-period rate change and one after; read
`v_prices_base_currency`: each converts at its own date's rate. A price with no effective rate is
absent from the view and countable as unconvertible.

## V5 — The two policies (US3 sc.1–4)

With `reopen_review` (default): an Admin edits the approved price → new version written, record at
`under_review`, absent from the approved view immediately; a second person re-approves → visible
again. Switch to `allow_with_audit`: an Owner edits with a reason → stays visible, version history
carries before/after/reason; an Analyst edits → `forbidden` 403; an Owner edits without a reason →
`validation_failed` 422.

## V6 — Auto-approval is a tenant decision (US4 sc.1–4)

A fresh tenant: an AI record above any threshold waits in review. The Owner enables auto-approval
for listed dimensions (audited; an Admin attempt → `forbidden` 403); the next AI record above the
threshold on a listed dimension is approved with a system-attributed review entry; a field
observation is still queued.

## V7 — The queue and bulk approval (US5 sc.1–3)

Ten AI records above a floor and one field observation: bulk-approve by confidence → ten approvals,
each with its own entries; the observation untouched. A Viewer on `GET /reviews/queue` → `forbidden` 403
(the queue's path is `/reviews/queue`, not the contract table's original `GET /reviews` — that path is
spec 004's frozen `reviews` dimension; correction recorded in `contracts/http-api.md`).

## Definition of Done

- [ ] V1–V7 pass against a fresh reset
- [ ] `npm run db:verify` green (migration guard + pgTAP suite)
- [ ] The pgTAP transition-matrix sweep reports zero invalid transitions accepted
- [ ] The approved-view purity sweep reports zero pending/archived rows leaked
