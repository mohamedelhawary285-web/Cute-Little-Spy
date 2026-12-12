# SQL Interface — Review Lifecycle (spec 005)

The database contract the migrations MUST satisfy and the pgTAP suite MUST prove. Shapes are stated
as the interface, not as verbatim DDL; the migrations carry the exact text. Objects live in `public`
(tables/views) and reuse the `app` / `audit` helper schemas from spec `001`.

## 1. Tenant settings and archive flag (migration `0028`)

```sql
alter table public.tenants
  add column auto_approve_enabled    boolean not null default false,
  add column ai_confidence_threshold numeric(3,2) null,
  add column auto_approve_dimensions text[]   not null default '{}';
alter table public.companies
  add column archived_at timestamptz null;
```

- `auto_approve_enabled` defaults false for every existing and new tenant (FR-011).
- `archived_at` is withheld from every client write grant; `auto_approve_*` settings are writable
  only by the Owner route (grants to `authenticated` withheld; the definer service path writes
  them), readable per the tenants read policy.
- `ai_confidence_threshold` CHECK `is null or (between 0 and 1)`.

## 2. New tables (migration `0029`)

`record_reviews` and `record_history` per `data-model.md` §3–§4:

- Nine house rules (tenant-owned, four policies, immutability trigger, leading indexes).
- Four policies each, `TO authenticated`:
  - `select`: `app.has_role(tenant_id, array['owner','admin','analyst']::app.member_role[])`
  - `insert` / `update` / `delete`: `using (false)` / `with check (false)`
- Grants: `SELECT` to `authenticated`; **no write grant at all** (the transition function writes as
  definer, exactly as `audit.write` does for `audit_log` — spec `001` migration 9 posture).
- `entity_type` CHECK against the reviewable dimension names (`companies`, `products`, `features`,
  `prices`, `revenue`, `market_share`, `reviews`, `messaging`, `headcount`, `locations`,
  `store_images`).

## 3. The transition function (migration `0030`)

```sql
app.transition_record(p_entity_type text, p_entity_id uuid,
                      p_to_state app.review_state, p_reason text default null) returns uuid
```

`security definer`, `set search_path = ''`, `volatile`. Validates in order — known entity, legal
transition (§7 matrix), actor role and field scope, the no-self-approval ban — then updates the
record's `review_state`, inserts the `record_reviews` row and writes `audit.write` with the
transition's registry action, all in the caller's transaction.

SQLSTATEs raised:

| SQLSTATE | Meaning | Problem slug (HTTP) |
|---|---|---|
| `P0011` | transition not in the matrix, or a return to `draft` | `invalid_transition` 409 |
| `P0012` | actor is the submitter or the last editor (or the resubmitter, post-correction) | `self_approval_forbidden` 409 |
| `42501` | role refused / out of assigned scope / not a member | `forbidden` 403 / `out_of_scope` 403 / `tenant_not_member` 403 |

Unknown (entity_type, entity_id) raises no error distinguishable from a cross-tenant id — the
caller gets the same `not_found` outcome either way (FR-010's sibling rule, spec `001` FR-003
posture).

## 4. The two per-dimension guards (migration `0030`)

- `app.tg_review_state_immutable()` — `BEFORE UPDATE OF review_state` on every reviewable
  dimension: refuses a `review_state` change from a client session (42501). The definer path
  is the only allowed one, discriminated by
  **`has_column_privilege(current_user, p_relid, 'review_state', 'UPDATE')`** — see
  `data-model.md` §6. **Corrected 2026-12-12:** this contract previously specified
  `current_user <> session_user`, which is true for an ordinary Supabase request (`set role
  authenticated` over a different authenticator role) and so **failed open**. The implementation in
  `0030_review_transition.sql:9-46` never used it; the contract was the stale half. **The same
  migration drops spec `004`'s `app.tg_review_state_draft_only()`** from every dimension and
  reattaches nothing in its place; the two events are one transaction (research R2).
- `app.tg_reviewed_row_lock()` — `BEFORE UPDATE OR DELETE` on every reviewable dimension: a row in
  `submitted` / `under_review` / `resubmitted` cannot be edited or deleted from a client session
  (42501), whatever the caller's role (FR-008).

Both guards are attached with per-table trigger names in the house convention
(`tg_<table>_review_state_immutable`, `tg_<table>_reviewed_row_lock`).

## 5. The approved-edit function (migration `0030`) — NOT IMPLEMENTED

```sql
app.edit_approved_record(p_entity_type text, p_entity_id uuid,
                         p_changes jsonb, p_reason text) returns jsonb
```

`security definer`, `set search_path = ''`. Reads `tenants.approved_edit_policy` (a spec `001`
tenant setting):

- `reopen_review` (default): writes the next `record_history` version (`before`, `after`), applies
  the changes and moves the record to `under_review` through the same write path the transition
  function uses — the row leaves every approved view immediately (FR-009; SC-005).
- `allow_with_audit`: Admin/Owner only, `p_reason` mandatory, writes the version row with the
  captured before/after, applies the change, record stays approved and contributing.

Role failures → 42501/403; missing reason → `validation_failed` 422.

## 6. Approved views (migration `0031`)

`v_approved_<table>` for the eleven reviewable dimensions (`data-model.md` §5):
`review_state = 'approved'` **and** the owning company's `archived_at is null`, resolved per R4.
`security_invoker` — isolation comes from the base tables' RLS in the caller's session.
`SELECT` grant to `authenticated` only; no write grant (views are read-only surfaces).

`v_prices_base_currency`: over `v_approved_prices` ⋈ `fx_rates` on (tenant, currency,
`valid_from` ≤ `effective_from`, greatest `valid_from` wins). Exposes `rate` and `base_amount`
(`amount * rate`); a price with no effective rate is **excluded**, not zeroed (R5; spec `010`
counts the difference).

## 7. The queue view (migration `0033`)

`v_review_queue`: the pending population (`submitted`, `under_review`, `correction_requested`,
`resubmitted`) across the eleven reviewable dimensions, normalised to
`(tenant_id, entity_type, entity_id, state, method, confidence, source_locator, created_at,
updated_at)` plus the submitter's review entry timestamp. Read grant to `authenticated`; the
route's role gate (Analyst/Admin/Owner) sits above it (FR-014). Never read by any aggregate (R8).

## 8. Registry additions (migration `0029`'s companion)

`packages/py-core/src/py_core/domain/audit_actions.py` gains the review actions the transition
function writes: `review.submitted`, `review.claimed`, `review.approved`, `review.rejected`,
`review.correction_requested`, `review.resubmitted`, `review.reopened`, `review.approved_edited`,
`review.deleted_approved`, `review.auto_approved`, `review.bulk_approved`.

## 9. SQLSTATE → problem map additions (extends spec `004` §8)

| SQLSTATE | Raised by | Problem slug | HTTP |
|---|---|---|---|
| `P0011` | `app.transition_record` — transition not in the matrix | `invalid_transition` | 409 |
| `P0012` | `app.transition_record` — self-approval ban | `self_approval_forbidden` | 409 |

`42501` continues to resolve by its existing context rules; the queue/transition routes map role
refusals to `forbidden` and scope refusals to `out_of_scope` at the API layer.
