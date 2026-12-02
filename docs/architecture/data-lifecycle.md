# Data Review and Approval Lifecycle

**Version:** 1.0 · **Date:** 2026-12-02 · Decisions: D14 (revised), D27. ADR 0005.
Replaces the previous behaviour where mapped spreadsheet rows were written as `approved`.

## 1. States

```
          ┌──────────────── correction_requested ────────────┐
          │                        ▲                         ▼
draft ─► submitted ─► under_review ┴──────────────────► resubmitted
                           │                                 │
                           ├──────────► approved ◄───────────┤
                           └──────────► rejected ◄───────────┘
```

Every record of every reviewable dimension starts at `draft` or `submitted`, whatever its source.
There is no path that writes `approved` directly.

| Source | Enters at | Why |
|---|---|---|
| Manual entry by Analyst or Admin | `submitted` | Still reviewed by a second person |
| Spreadsheet import (CSV/XLSX, mapped) | `submitted` | **Changed in v2.2.** Mapping errors are silent and systematic; a wrong column mapping can corrupt thousands of rows |
| AI extraction from PDF or image | `submitted` with `confidence` | Model output is never authoritative |
| Field Supervisor observation | `submitted` on submit; `draft` while being filled in | Supervisor cannot approve own work |
| Promotion of an approved observation into `prices`/`promotions` | `approved`, inherited | The observation itself was already reviewed |

## 2. Who may do what

| Transition | Allowed roles | Extra conditions |
|---|---|---|
| `draft → submitted` | creator (any role that can create) | — |
| `submitted → under_review` | Analyst, Company Admin, Company Owner | claims the item |
| `under_review → approved` | Analyst, Company Admin, Company Owner | **not** the submitter or last editor; in scope for field-sourced records |
| `under_review → rejected` | Analyst, Company Admin, Company Owner | reason required; same self-approval ban |
| `under_review → correction_requested` | Analyst, Company Admin, Company Owner, Field Supervisor (in scope) | note required |
| `correction_requested → resubmitted` | original submitter, or any Analyst/Admin | — |
| `resubmitted → approved / rejected` | as above | same self-approval ban, evaluated against the **resubmitter** |
| any → `draft` | nobody | records never return to draft once submitted |

Field Supervisors appear in this table only to **request** corrections. They never approve.

## 3. Rules enforced in the database

`app.transition_record(entity_type, entity_id, to_state, reason)` is the only write path for
`review_state`. A direct `UPDATE` of the column is rejected by a `BEFORE UPDATE` trigger.

1. The transition must exist in the table above, or the call fails with `invalid_transition`.
2. The actor's role must allow it, read from `memberships` at call time.
3. **No self-approval:** approving or rejecting fails when `actor_id` equals `submitted_by` or the
   most recent editor in `record_history`. Returns `self_approval_forbidden` (HTTP 409).
4. For records whose provenance is a field submission, the actor must be in assigned scope for the
   store, unless the actor is Admin or Owner.
5. Every call writes one `record_reviews` row and one `audit_log` entry, inside the same
   transaction as the state change.
6. No record can be edited while in `submitted`, `under_review` or `resubmitted` except by the
   transition function itself; submitted field observations can never be edited or deleted by
   their submitter.

## 4. Edits to approved records

Changing an approved record is the most dangerous edit in the system, because dashboards and AI
answers already depend on it. Governed per tenant by `tenants.approved_edit_policy`:

- **`reopen_review` (default).** The edit is written as a new version, the record returns to
  `under_review`, and it leaves the approved views until re-approved. Dashboards therefore drop
  the record until review completes, which is visible and intentional.
- **`allow_with_audit`.** The edit applies immediately; `record_history` and `audit_log` capture
  before and after, the editor, and a mandatory reason. Available only to Admin and Owner, and
  surfaced in the tenant audit log as a distinct action type.

Deleting an approved record always requires Admin or Owner and is audited with a reason.

## 5. Optional auto-approval

`tenants.auto_approve_enabled` is **false by default** and may only be changed by a Company Owner,
with the change audited. When enabled:

- it applies **only** to AI-extracted records at or above `ai_confidence_threshold`, and only for
  dimensions the tenant lists;
- it **never** applies to field submissions, spreadsheet imports or manual entries;
- each auto-approval writes a `record_reviews` row with `actor_type = 'system'`, so the audit
  trail is identical in shape to a human approval;
- the review queue shows an "auto-approved" filter so a reviewer can audit after the fact.

Turning it on is a tenant configuration decision, not a product default, and the setting is listed
in the tenant settings screen with that wording.

## 6. What reaches dashboards and AI

Only `review_state = 'approved'`, read through the `v_approved_*` views. This applies equally to
the executive dashboard, unified market comparison, reports, exports, AI insights and AI chat
retrieval. A reviewer previewing the queue sees pending data in the queue screen only, never
mixed into an official view.

## 7. Required tests

- Each source writes its records at the expected state; no code path produces `approved` on insert.
- Every invalid transition in the matrix is rejected (table-driven pgTAP).
- Self-approval blocked for Owner, Admin and Analyst, on both first submission and resubmission.
- Field Supervisor cannot approve anything, in or out of scope.
- Field Supervisor cannot update or delete an observation after submitting it.
- Approved-record edit under each policy: `reopen_review` removes it from `v_approved_*` until
  re-approval; `allow_with_audit` keeps it and writes the audit rows.
- Auto-approve off by default; when on, a field submission is still queued for review.
- Dashboard, comparison, report, export and AI retrieval queries return no non-approved row
  (asserted by querying each with a seeded pending record present).
