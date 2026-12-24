# Data Model — Review Lifecycle and Approved Views

**Feature**: `005-review-lifecycle` · **Date**: 2026-12-09 · **Plan**: [plan.md](./plan.md)

This document states the entities this feature creates or extends, the rules each carries, the
lifecycle matrix it implements, and the mapping from every functional requirement to the thing that
enforces it. It is the contract the migrations must satisfy; verbatim DDL belongs to the migrations.

---

## 1. House rules

The nine house rules of spec `001` `data-model.md` §1 apply unchanged to every table this feature
creates. Both new tables are tenant-owned — none joins the untenanted allow-list — so all nine
apply: `tenant_id NOT NULL REFERENCES tenants(id) ON DELETE CASCADE`, `UNIQUE (tenant_id, id)`,
tenant-matched composite references, the `tenant_id` immutability trigger, RLS with exactly four
policies `TO authenticated`, explicit grants, leading `(tenant_id, …)` indexes, the `updated_at`
trigger, and a pgTAP file per table in the same pull request.

## 2. Tenant settings additions (T004, migration `0028`)

| Column | Type | Rule |
|---|---|---|
| `tenants.auto_approve_enabled` | `boolean NOT NULL default false` | FR-011: off for every tenant until an Owner enables it; the change is audited |
| `tenants.ai_confidence_threshold` | `numeric(3,2) NULL` | The floor an AI record's confidence must meet when auto-approval is on; nullable — unset means "no auto-approval even when enabled" |
| `tenants.auto_approve_dimensions` | `text[] NOT NULL default '{}'` | The dimensions the tenant opts into; empty means none |

Also in `0023`: `companies.archived_at timestamptz NULL` — null means the company is live; a
timestamp means archived. Archiving is not an un-approval (spec.md edge case): approved rows on an
archived company keep their state and simply stop appearing in the approved views (§5). The column
is withheld from every client write grant; archiving is an Admin/Owner API action (spec `010`'s
company routes exercise it; the column and its audit live here).

## 3. `record_reviews` (T005, migration `0029`)

The review trail: one row per accepted transition (FR-007).

| Column | Type | Rule |
|---|---|---|
| `id` | `uuid PK default gen_random_uuid()` | |
| `tenant_id` | `uuid NOT NULL REFERENCES tenants(id) ON DELETE CASCADE` | House rule 1 |
| `entity_type` | `text NOT NULL` | The dimension's table name (`companies`, `prices`, …) — the same closed vocabulary the audit trail's `entity_type` uses |
| `entity_id` | `uuid NOT NULL` | The record. No foreign key: entries span twelve tables; the (type, id) pair is the pointer, as on the audit trail |
| `actor_id` | `uuid NULL REFERENCES auth.users(id) ON DELETE RESTRICT` | Null only for a system-attributed auto-approval (FR-011) |
| `actor_type` | `app.actor_type NOT NULL default 'user'` | `'system'` for auto-approvals — identical in shape to a human entry |
| `from_state` | `app.review_state NULL` | Null for the very first entry of a record created directly at `submitted` |
| `to_state` | `app.review_state NOT NULL` | |
| `reason` | `text NULL` | The rejection reason or correction note where the lifecycle requires one |
| `created_at` | `timestamptz NOT NULL default now()` | |

- Index: `(tenant_id, entity_type, entity_id)` — the per-record trail read; `(tenant_id, to_state)`
  for the queue's state filter.
- **Clients hold no write path**: insert/update/delete policies all deny, and no write grant exists
  — the transition function (security definer) is the only writer, exactly as on `audit_log`
  (spec `001` migration 9). Read: Owner, Admin, Analyst.
- Submit derivation (research R1): the submitter of a record is the `actor_id` of its earliest
  `to_state = 'submitted'` entry.

## 4. `record_history` (T005, migration `0029`)

The version log for approved-record edits (FR-009) and the last-editor source for the
self-approval ban (research R1). Since migration `0062` (spec `015` T123) a trigger also writes a
version, with the reason `Draft edit`, when a user edits a record that is not approved.

| Column | Type | Rule |
|---|---|---|
| `id`, `tenant_id`, `entity_type`, `entity_id`, `created_at` | as `record_reviews` | House rules 1–2, 7–8 |
| `version_no` | `integer NOT NULL` | 1-based per (tenant, type, id); the `reopen_review` edit writes the next version as the record's new state |
| `before` | `jsonb NOT NULL` | The row's client-writable columns before the edit (`to_jsonb` of the old row) |
| `after` | `jsonb NOT NULL` | The same columns after — under `reopen_review` this is the pending new version; under `allow_with_audit` the applied one |
| `editor_id` | `uuid NULL REFERENCES auth.users(id) ON DELETE RESTRICT` | |
| `reason` | `text NULL` — nullable since migration `0047` | Mandatory under `allow_with_audit` (FR-009) and for an approved deletion (FR-010, audited rather than versioned); under `reopen_review` an optional note is accepted, and an omitted note is a null — the same representation `record_reviews.reason` uses. `0029` shipped the column as `NOT NULL` on the assumption every version requires a reason; `data-model.md` line 71's own "optional" rule and the NOT NULL could not both hold, and the review of 2026-12-12 settled it for the null |

- Same write posture as `record_reviews`: definer-only writes, read Owner/Admin/Analyst.
- Index: `(tenant_id, entity_type, entity_id, version_no)`.

## 5. Approved views (T012, migration `0031`)

One view per reviewable dimension — `companies`, `products`, `features`, `prices`, `revenue`,
`market_share`, `reviews`, `messaging`, `headcount`, `locations`, `store_images` — named
`v_approved_<table>`, each selecting the base table's rows where:

1. `review_state = 'approved'` (FR-012), and
2. the **owning company is not archived** (`archived_at is null`), resolved per research R4:
   - `companies`: its own flag;
   - `products`, `features`, `prices`, `revenue`, `reviews`, `messaging`, `store_images`: the
     product's company;
   - `headcount`: the company;
   - `market_share`: the subject's chain — the subject company's flag for company-subject rows, the
     subject product's company for product-subject rows; region-subject rows carry no company and
     filter on state alone;
   - `locations`: the region has no company — state filter alone.

`fx_rates` gets **no** approved view: it is tenant-maintained operational config, exempt from the
review gate by spec `004` §4.12 — its rows are consumed regardless of `review_state`. The views are
`security_invoker` (they run inside the caller's RLS session; isolation comes from the base tables'
policies, never from the view). Views are read-only surfaces (`SELECT` grant to `authenticated`
only).

### `v_prices_base_currency` (same migration)

Over `v_approved_prices` joined to `fx_rates` on the tenant, the price's currency and the
**open-ended** rate lookup: the row with the greatest `valid_from` ≤ the price's `effective_from`
(research R5). Columns: the approved price's own columns plus `rate` and `base_amount`
(`amount * rate`). A price with **no** rate effective at its date is **excluded** — it is counted,
not converted, by spec `010`'s unconvertible-prices figure. No source record ever carries a
pre-converted column (spec `004` FR-005).

## 6. The transition function and the row locks (T008, migration `0030`)

`app.transition_record(p_entity_type text, p_entity_id uuid, p_to_state app.review_state,
p_reason text default null) → uuid` (the new review entry's id) — **SECURITY DEFINER**,
`set search_path = ''` (research R3). Order of validation, each refusing in the same transaction:

1. **Known entity**: the (type, id) pair must resolve to one row in a reviewable dimension table —
   else `not_found` semantics (a cross-tenant id is indistinguishable from an absent one).
2. **Legal transition** per §7's matrix — else `P0011 invalid_transition` (409).
3. **Role** per §7, read from memberships at call time (current role, not the role at submission) —
   else `forbidden` 403; Field-Supervisor correction requests additionally require assigned scope
   (research R1 / `app.in_assigned_scope`), else `out_of_scope` 403 (FR-006).
4. **No self-approval**: on `approved`/`rejected`, the actor must be neither the submitter (R1) nor
   the most recent editor — on resubmission the ban evaluates against the resubmitter — else
   `P0012 self_approval_forbidden` (409) (FR-005).
5. **Write**: update the record's `review_state`, insert the `record_reviews` row, write the audit
   entry through `audit.write` with a registry action per transition (`review.claimed`,
   `review.approved`, `review.rejected`, `review.correction_requested`, `review.resubmitted`,
   `review.submitted`) — all in the caller's transaction (FR-007).

**The immutability trigger** `app.tg_review_state_immutable()` (BEFORE UPDATE OF `review_state`, per
dimension): a `review_state` change from a plain client session is refused with 42501 — only a
security-definer context may move the column (spec `004`'s draft-only guard is dropped in the same
migration; research R2). **The discriminator corrected, 2026-12-12.** This section originally named
`current_user <> session_user` as the test for "am I inside a definer function". **That test fails
open and is not what shipped.** Supabase's request path issues `set role authenticated` on a
connection owned by a different authenticator role, so an ordinary client session *already* has
`current_user <> session_user` — the guard would have treated every client write as a definer
write. The shipped discriminator is a privilege test instead:
`pg_catalog.has_column_privilege(current_user, p_relid, 'review_state', 'UPDATE')`. No client role
holds that column privilege and none can grant itself one, while the definer function runs as its
owner, which does. See `supabase/migrations/0030_review_transition.sql:9-46`, which records the
same reasoning at the point of implementation.

**The in-review row lock** `app.tg_reviewed_row_lock()` (BEFORE UPDATE OR DELETE, per dimension): a
row in `submitted`, `under_review` or `resubmitted` cannot be edited or deleted from a client
session at all (FR-008 — the submitted field observation included, whatever its submitter asks).
The same definer-boundary discriminator lets the transition function move the state.

**The discriminator strengthened, 2026-12-12 (migration 0047, spec 005 T039).** The privilege test
above was proven *necessary but not sufficient*: a referential action executes as the referencing
table's owner, so inside a client-initiated cascade `current_user` holds the privilege and the
discriminator as shipped waved the delete through — measured on PG 17.12 (0046's finding).
`app.review_writer_context` is now the privilege **AND** a transaction-local intent marker: a row
in `review_write_marks`, a table no client role can write, inserted by `app.begin_review_write()`
— which every controlled function calls at entry — keyed by `(backend pid, transaction id)` so no
other transaction can ever match it. A custom GUC was measured first and rejected: PG 17 accepts
`revoke set on parameter` for a custom name but does not enforce it, so a client could `set_config`
the marker a GUC would be. A direct migration-role session (`current_user = session_user`, the
role holding BYPASSRLS — measured: not `rolsuper`) keeps the exemption the nine pgTAP fixture
files rely on; no application context can reach it, because `session_user` is fixed by the
connection and `set role` cannot climb to the owner. The parent-side child lock keeps a distinct
rule — privilege WITHOUT intent — so the system cascade (a tenant wipe) still passes.

**`allow_with_audit` / `reopen_review` application** (T011): editing an approved row is the existing
spec `004` `PATCH` path extended — the service reads `tenants.approved_edit_policy` (a spec `001`
tenant setting) and applies §7's two behaviours through the version log; the definer service
function `app.edit_approved_record(entity_type, entity_id, changes jsonb, reason text) → uuid`
enforces the policy, the Admin/Owner role for `allow_with_audit`, the mandatory reason there, and
writes the `record_history` row (FR-009). Approved deletion (FR-010) is the existing `DELETE` route
extended with the mandatory reason and the audit entry naming it.

## 7. The lifecycle matrix (the contract T008 implements and T009 proves)

| From \ To | draft | submitted | under_review | correction_requested | resubmitted | approved | rejected |
|---|---|---|---|---|---|---|---|
| `draft` | — | ✓ creator | ✗ | ✗ | ✗ | ✗ | ✗ |
| `submitted` | ✗ never | — | ✓ Analyst/Admin/Owner | ✗ | ✗ | ✗ | ✗ |
| `under_review` | ✗ | ✗ | — | ✓ Analyst/Admin/Owner, in-scope Field Supervisor (note required) | ✗ | ✓ Analyst/Admin/Owner, not submitter/last editor | ✓ same, reason required |
| `correction_requested` | ✗ | ✗ | ✗ | — | ✓ original submitter, or any Analyst/Admin | ✗ | ✗ |
| `resubmitted` | ✗ | ✗ | ✗ | ✗ | — | ✓ as under_review, ban vs the **resubmitter** | ✓ same |
| `approved` | ✗ | ✗ | ✓ via `reopen_review` edit (version written) | ✗ | ✗ | — | ✗ |
| `rejected` | ✗ terminal | ✗ | ✗ | ✗ | ✗ | ✗ | — |

Reason/note requirements: rejection requires a reason; a correction request requires a note;
`allow_with_audit` requires a reason (FR-009). Source: `data-lifecycle.md` §1–§4; spec.md FR-001–FR-009.

## 8. Requirement → enforcer map

| Requirement | Enforced by |
|---|---|
| FR-001 one lifecycle, source entry states | §7 matrix + insert defaults (`draft` in spec `004`, `submitted` set by the creating service through `transition_record`) |
| FR-002 transition function is the only writer | `tg_review_state_immutable` per dimension + the withheld `review_state` grant |
| FR-003 invalid transitions refused | `transition_record` step 2 (`P0011` → `invalid_transition` 409) |
| FR-004 role matrix | `transition_record` step 3, read at call time |
| FR-005 no self-approval | `transition_record` step 4 (`P0012` → `self_approval_forbidden` 409), submitter/last editor derived per R1 |
| FR-006 field-sourced scope | `transition_record` step 3 + `app.in_assigned_scope` |
| FR-007 entry + audit per transition | `transition_record` step 5 (SC-003) |
| FR-008 in-review lock | `tg_reviewed_row_lock` per dimension |
| FR-009 approved-edit policies | `app.edit_approved_record` + `record_history` + the approved views' immediate visibility change |
| FR-010 approved deletion | route-level Admin/Owner + mandatory reason + the per-table audit trigger |
| FR-011 auto-approval | tenant settings (§2) + the enqueue path attributing `actor_type = 'system'` |
| FR-012 approved-view purity | §5 views (SC-002) |
| FR-013 conversion at the record's own date | `v_prices_base_currency` (R5) |
| FR-014 queue read surface | the queue view (T016) + the route's role gate |
| FR-015 bulk approval | R6 — a loop over `transition_record` |

## 9. Deliberately not here

The review screen (a later feature; the queue's read surface is here); the promotion of approved
observations into `prices`/`promotions` (spec `008` — its entry state is reserved in §7's matrix as
an insert default, not a transition); `bulk approve by mapping spot-check` UI; reports and exports
(spec `014`).
