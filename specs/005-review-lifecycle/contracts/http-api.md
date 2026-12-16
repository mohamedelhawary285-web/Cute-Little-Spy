# HTTP API — Review Lifecycle (spec 005)

Every route goes web → api → Postgres through the shared pipeline from spec `001`
(`current_user` → `active_tenant` → `require_role`). Bodies are `application/json`; errors are
RFC 9457 `application/problem+json` using the slug catalogue in `apps/api/src/api/problems.py`.
`X-Tenant-Id` is required on every route below.

**Minimum role** per route is stated per row. `X-Tenant-Id` switching rules carry over from
spec `001` (`tenant_not_member` 403, identical for a tenant that does not exist).

**Stability**: all routes start `draft` and become `stable` only after this spec's migrations +
pgTAP land. They extend — never re-freeze — the spec `001` OpenAPI.

## Routes

| Method & path | Purpose | Min role | Notes |
|---|---|---|---|
| `POST /reviews/{dimension}/{id}/transition` | Move one record's review state | per §7 matrix | Body `{to_state, reason?}`; reason required for rejection and for correction requests (the note). Responses: the record's new state. Errors per §"Problem responses" |
| `GET /reviews/queue` | The review queue | Analyst | Normalised pending records across the eleven dimensions; query filters `state`, `dimension`, `confidence_min`, `method`. **Viewer and Field Supervisor are refused** (`forbidden` 403) — Field Supervisors request corrections through the transition route, they do not read the whole queue. **Path correction, 2026-12-15 (T025/T027):** this row originally said `GET /reviews`, but that path is spec 004's `reviews` DIMENSION — the product-review records list, already frozen in the published OpenAPI document and the generated client. Two handlers cannot serve one path and the frozen route stays, so the queue lives at `/reviews/queue`; the pytest files (`tests/contract/test_review_queue.py`) and the sweep record the same correction |
| `POST /reviews/bulk-approve` | Bulk approval by confidence | Analyst | Body `{dimension, confidence_min}`. Approves AI records above the floor through the single-record transition per record (never a separate writer); returns the count. Field submissions are never included |
| `PATCH /{dimension}/{id}` | Edit a record — **extended** by the approved-edit policies | Owner/Admin/Analyst | When the target record is `approved`, the edit is routed through `app.edit_approved_record` and follows `tenants.approved_edit_policy` (§"Approved-record edit" below). Pending records keep spec `004`'s behaviour (and the in-review lock refuses them) |
| `DELETE /{dimension}/{id}` | Delete a record — **extended** for approved rows | Owner/Admin | Body `{reason}` — **mandatory when the record is `approved`** (FR-010), whatever the policy; the deletion audit entry carries it |
| `PATCH /tenant` | Tenant settings — extended | Owner | `auto_approve_enabled`, `ai_confidence_threshold`, `auto_approve_dimensions` are Owner-only fields; enabling/disabling auto-approval is audited as its own action (FR-011). Admin `PATCH /tenant` keeps its existing non-review fields |

## Approved-record edit (the two policies)

| Policy | Who | Effect |
|---|---|---|
| `reopen_review` (default) | Owner/Admin/Analyst | The edit is written as a new version (`record_history`), the record returns to `under_review`, and it leaves every approved view **immediately** — `200` returns the new state |
| `allow_with_audit` | Owner/Admin only | Body MUST carry `reason`; the edit applies immediately, the record stays in every approved view, and the version history + audit entries capture before, after, editor and reason |

Error cases: `forbidden` 403 (Analyst under `allow_with_audit`), `validation_failed` 422 (missing
reason), `not_found` 404 (unknown or other-tenant id, byte-identical), `invalid_transition` 409
(the record moved state concurrently — e.g. it was reopened by someone else in the same instant).

## Problem responses for this spec's routes

| Slug | HTTP | When |
|---|---|---|
| `invalid_transition` | 409 | the requested move is not in the lifecycle matrix (incl. any return to `draft`) |
| `self_approval_forbidden` | 409 | the actor is the submitter, the last editor or (post-correction) the resubmitter |
| `forbidden` | 403 | the actor's role does not allow the transition, the queue, bulk approval or the setting |
| `out_of_scope` | 403 | an in-scope-only Field Supervisor acts on a record outside their assigned scope |
| `not_found` | 404 | unknown id — **and any id belonging to another tenant**, byte-identical |
| `validation_failed` | 422 | missing rejection reason / correction note / `allow_with_audit` reason / malformed body |
| `tenant_suspended` | 423 | membership exists, tenant suspended (carried over) |

These extend the spec `001` §4 catalogue (which reserved both new slugs) and the spec `004`
additions; `problems.py` is updated in the same change.

## What the contract tests assert

Every route carries `x-contract-status`; the review routes stay `draft` until their tables and RLS
exist. The transition route's three outcomes (approved / refused-with-slug / not-found-indistinct)
are asserted table-driven over the matrix, matching the pgTAP proofs.
