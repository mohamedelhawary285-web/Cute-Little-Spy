# Research: Review Lifecycle and Approved Views

**Feature**: `005-review-lifecycle` · **Date**: 2026-12-09

This feature's decisions were made before this research note existed: ADR 0005 (approved by the
product owner on 2026-12-02, action A6) and `docs/architecture/data-lifecycle.md` §1–§7 carry the
authoritative wording. This note records only what an implementer must know that those documents do
not spell out, with the source for each.

## R1 — The submitter and the last editor are derivable, not new columns

`data-lifecycle.md` §3 rule 3 keys the no-self-approval ban to `submitted_by` "or the most recent
editor in `record_history`". The dimension tables of spec `004` carry neither field. Deriving both
from the review trail avoids a forward-only widening of eleven tables:

- **Submitter** = the actor of the review entry that moved the record INTO `submitted` (its first
  entry, since records never return to draft after submission). Every reviewed record has exactly
  one such entry.
- **Last editor** = the actor of the most recent version entry for the record (an approved-record
  edit under either policy), falling back to the submitter when the record has never been edited.
  A resubmission updates the "last editor" side of the ban only through the version/entry trail —
  the ban is evaluated against the **resubmitter** (§2 of the lifecycle), i.e. the actor of the
  entry that moved the record to `resubmitted`.

Source: `data-lifecycle.md` §3 rule 3, §4; spec.md FR-005.

## R2 — The immutability trigger replaces the draft-only guard in the same migration

Spec `004` shipped `app.tg_review_state_draft_only()` as defence-in-depth ("no client may move a
row out of draft"). The lifecycle's rule is strictly stronger ("only the transition function may
move `review_state` at all"), so the old guard must be dropped the moment the new one lands —
running both is impossible (an approval would trip the draft-only guard), and a window with neither
would leave the column writable. Migration `0025` therefore performs the drop and the attach in one
transaction. Source: spec.md FR-002; spec `004` `contracts/sql-interface.md` §5.

## R3 — The transition function is SECURITY DEFINER, and why

The function must (a) read the actor's membership role and assigned scope the way the RLS helpers
do, (b) write the review entry and version rows (client roles hold no write grant on them), (c)
write through `audit.write`, and (d) update the dimension row's `review_state` — which no client
write grant allows. Definer execution with `set search_path = ''` (house pattern, spec `001`
migration 4) is the only shape that satisfies all four while `auth.uid()` still resolves the caller
for attribution. Role and scope checks inside it are therefore part of the function's contract, not
delegated to RLS. Source: `data-lifecycle.md` §3; spec `001` `contracts/sql-interface.md` §4 note.

## R4 — `v_approved_*` filters on the owning company's archive flag, via the company chain

"Owning company not archived" resolves differently per dimension: `companies` itself (own archive
flag), `products` and the dimensions hanging off products (two hops), `headcount` (company hop), and
`market_share`'s three subject variants (each subject's own company chain — a share ABOUT a
company/product/region). `regions` has no company, so the region-subject share filters on the
share's own tenant only. Source: spec.md FR-012; spec `010` glossary ("the owning company not
archived").

## R5 — `v_prices_base_currency` converts at the record's own effective date, open-ended

The rate lookup is open-ended (spec `004` §4.12): for an approved price, the effective rate is the
`fx_rates` row with the greatest `valid_from` ≤ the price's `effective_from` for that currency. A
mid-period rate change therefore yields different conversions for prices dated on either side,
correctly. Unconvertible prices (no rate at the record's date) are **excluded** from the converted
view — spec `010`'s `analysis_unconvertible_prices` counts them as the set difference between the
approved prices and this view. Source: spec.md FR-013; spec `004` data-model §4.12; spec `010`
research R8.

## R6 — Bulk approval is a loop over the single-record transition, not a separate writer

The bulk action approves N AI records above a confidence floor. It MUST reuse the transition
function per record (same role, self-approval and audit rules), never a separate bulk writer —
otherwise two code paths could approve records with different guarantees. Per-record entries are
the contract (FR-015). Source: spec.md FR-015; ADR 0005 ("bulk approval by confidence exists for AI
records").

## R7 — Auto-approval settings live on tenants, Owner-only to change

`auto_approve_enabled` (default false), `ai_confidence_threshold` (the floor an AI record's
confidence must meet) and the listed dimensions (the scope the tenant opts into) are tenant
settings; only the enabling/disabling is audited per change (the audit action names the change).
Changing the threshold or dimension list while enabled is an Owner action and audited with the same
action. Source: `data-lifecycle.md` §5; spec.md FR-011.

## R8 — The queue never mixes into official figures — structurally

The queue reads the base dimension tables (pending states included) directly under the reviewer's
session; the approved views read only approved rows. There is no view that spans both, so the
"queue screen only" rule (§6) holds by construction rather than by discipline. Source:
`data-lifecycle.md` §6; spec.md FR-014.
