# 0005 — One review lifecycle for every data source

**Status:** **Accepted** · **Date:** 2026-12-02 · **Decisions:** D14 (superseded in part), D27
**Approved by the product owner on 2026-12-02** as part of plan v2.3 (action **A6**).

## Context

Plan v2.1 imported mapped spreadsheet rows directly as `approved`, on the reasoning that a human
had chosen the column mapping. That reasoning is wrong in the way that matters: a mapping mistake
is silent and systematic, so one wrong column can publish thousands of incorrect records, while an
AI mistake is usually local and visible. Meanwhile ADR 0001 (D14) had already established review
for AI records, and the new Field Supervisor role introduces submissions from people who must not
approve their own work.

## Decision

One lifecycle for all sources: `draft → submitted → under_review → correction_requested →
resubmitted → approved | rejected`. No insert path produces `approved`. Spreadsheet imports,
manual entries, AI extractions and field submissions all enter review.

`app.transition_record()` is the only writer of `review_state`; a trigger rejects direct updates.
It validates the transition, the actor's role, the actor's scope for field-sourced records, and
the **no-self-approval** rule (the submitter or last editor cannot approve or reject), returning
`self_approval_forbidden`. Every transition writes `record_reviews` and `audit_log` in the same
transaction.

Editing an approved record follows `tenants.approved_edit_policy`: `reopen_review` (default) sends
it back to review and out of the approved views, or `allow_with_audit` applies it immediately with
a mandatory reason, Admin or Owner only.

Auto-approval is **disabled by default**, Owner-only to enable, limited to AI records above the
tenant's confidence threshold, and never applied to field submissions, spreadsheet imports or
manual entries. Each auto-approval is logged like a human one, with `actor_type = 'system'`.

Only `review_state = 'approved'`, read through `v_approved_*`, reaches dashboards, comparison,
reports, exports and AI retrieval.

## Consequences

- Review becomes the busiest screen in the product; bulk approval by confidence exists for AI
  records but never for field submissions.
- Mapped imports now create review load proportional to row count. The mitigation is bulk
  approval per upload after spot-checking the mapping, not an exception to the rule.
- Dashboards can legitimately show fewer records than were uploaded; the partial-data state in the
  UI exists to make that visible rather than puzzling.
