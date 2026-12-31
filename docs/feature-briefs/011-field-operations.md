# FB-011 — Field Operations and Store Visits

**Added:** plan v2.2 (2026-12-02) · Release tier: **R1** · ADR 0002, 0005

## Specify input

Give field staff a way to record what they see in stores, and give analysts a way to review it.

A **Field Supervisor** is assigned to one or more regions, individual stores, or a mix. They see
only the stores in their assignment — not the rest of the tenant's data.

A **store visit** records: the store, the competitor (or our company) it belongs to, the date and
time, the purpose, and free notes. Within a visit the supervisor records **observations**, each of
one kind: a price seen on a shelf, a promotion running, a product present or missing, a shelf or
display condition, staffing, or something else. An observation can carry photos taken at the
store; a photo's GPS coordinates are read automatically where present, and the supervisor can
otherwise confirm the store on a map.

While a visit is being filled in it is a draft the supervisor can change freely. Once submitted,
the supervisor can no longer edit or delete it: it goes to the review queue. An Analyst, Company
Admin or Company Owner reviews each observation and approves it, rejects it with a reason, or
requests a correction with a note. A correction comes back to the supervisor, who fixes it and
resubmits. Nobody can approve a submission they made themselves.

When an observation carrying a price or a promotion is approved, it becomes a price or promotion
record for that competitor, marked as observed in the field and linked back to the observation and
its photos.

A supervisor can also **request a correction** on existing data in their area — for example a
branch listed as open that has closed — without being able to change it directly.

User stories:
- P1: As a Field Supervisor, I see only my assigned stores and start a visit at one of them.
- P1: As a Field Supervisor, I record prices, promotions and photos during a visit and submit it.
- P1: As a Field Supervisor, I cannot edit or delete what I have submitted, and I cannot approve
  anything.
- P1: As an Analyst, I review a submitted visit observation by observation, with the photos beside
  the values, and approve, reject or request a correction.
- P1: As a Field Supervisor, I receive a correction request, fix the observation and resubmit.
- P2: As a Field Supervisor, I request a correction on data in my area that I cannot edit.
- P2: As an Analyst, I see an approved price observation appear in the competitor's pricing with
  its source photo.
- P3: As a Company Admin, I assign and unassign supervisors to regions and stores, and the change
  takes effect immediately.

Success criteria: a visit with five observations and photos can be recorded in under five minutes
on a tablet; a supervisor outside their assignment can reach nothing, verified at the API, not just
the interface.

## Plan notes

- Tables `field_visits`, `observations`, `correction_requests`; `regions` and `user_assignments`
  from FB-001/ADR 0002; `observations.payload` is jsonb validated per kind.
- Photos in a dedicated private `field-photos` bucket, path `{tenant_id}/{visit_id}/…`, policies
  requiring membership **and** assignment scope.
- Review states and transitions per `docs/architecture/data-lifecycle.md`; promotion of approved
  observations into `prices` / `promotions` with `method = 'observed'`.
- Offline capture is **not** in scope for R1; the form warns before navigation loses a draft.

## Carried obligations from specs 004/005/010

Obligations this brief's spec (`008-field-operations`) inherits from earlier specs. Each is one
item with its source; none is a requirement to implement in this brief.

- **From ADR 0020:** region scope for market data is built (`0074`). Spec `008` adds visits and
  observations under the same rules, the Field Supervisor's screens, and reading the note of a
  correction request on one's own record.

- **FR-006's in-scope Field Supervisor correction through `app.in_assigned_scope`** (pgTAP `todo` at `supabase/tests/430_self_approval_scope.sql:117`; `test_a_field_supervisor_correction_request_is_refused_today` in `apps/api/tests/integration/test_review_roles.py` pins today's 404).
- **Re-run spec 005 quickstart V2**, which closes the rest of T028 (`specs/005-review-lifecycle/quickstart.md:14-21`; spec 005 T028, `specs/005-review-lifecycle/tasks.md`).
- **This is the other reason spec 005's review routes stay `draft`** (spec 005 T030, `specs/005-review-lifecycle/tasks.md`).
