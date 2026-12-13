# Feature Specification: Review Lifecycle and Approved Views

**Feature Branch**: `005-review-lifecycle`

**Created**: 2026-12-09

**Status**: Draft

**Input**: The review lifecycle specified by ADR 0005 and `docs/architecture/data-lifecycle.md` §1–§7:
the single review state machine for every data source, the transition function as the only writer of
`review_state`, the reviewer-facing queue read surface, the two approved-edit policies, optional
auto-approval, and the approved-only views (including base-currency conversion) that every official
figure reads. This is the P2.2 work package the implementation plan names "spec `005`"; spec `004`
created the `review_state` type, the draft-only guard and the provenance block this feature builds
on, and spec `010` consumes the approved views this feature delivers.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A reviewer approves a record through the one lifecycle (Priority: P1)

An Analyst or Admin claims a submitted record, reviews it, and approves or rejects it. Every
movement a record makes — from its first submission to its final approval or rejection — follows one
lifecycle for every data source: manual entry, mapped spreadsheet import, AI extraction and field
observation all enter review; nothing reaches an official figure without a second person (or the
tenant's explicit auto-approval policy) approving it. A person can never approve or reject their own
submission or their own last edit.

**Why this priority**: Principle V states it as a rule — only approved records may feed dashboards,
comparison, reports, exports and AI retrieval — and an approval is only trustworthy if the person
approving is never the person who entered the data. This story is the mechanism every downstream
figure stands on.

**Independent Test**: Seed one record in each pending state and one freshly submitted record; walk
every legal transition to approval and every illegal transition in the matrix; confirm each legal
one lands the record in the expected state with its review entry and audit entry written, and each
illegal one is refused with the named reason. Then have the submitter attempt their own approval and
confirm the refusal.

**Acceptance Scenarios**:

1. **Given** a submitted record and an Analyst who is not its submitter, **When** the Analyst claims
   it and approves it, **Then** the record is approved, and the review entry and audit entry for the
   approval are recorded in the same transaction.
2. **Given** the same record, **When** its submitter attempts to approve or reject it, **Then** the
   attempt is refused with the self-approval reason, and the record's state is unchanged.
3. **Given** a record in `draft` that has never been submitted, **When** anyone attempts to approve
   or reject it directly, **Then** the attempt is refused as an invalid transition.
4. **Given** a record under review with a Field Supervisor in scope, **When** the supervisor
   requests a correction with a note, **Then** the record moves to the correction state for the
   submitter to resubmit; and when the same supervisor attempts to approve it, the attempt is
   refused — Field Supervisors request corrections, they never approve.
5. **Given** a rejected record, **When** anyone attempts to return it to `draft`, **Then** the
   attempt is refused — submitted records never return to draft.

---

### User Story 2 - Only approved, on-record-date data reaches an official figure (Priority: P1)

A figure on the dashboard or the comparison is built exclusively from records that have been
approved, belong to a company that has not been archived, and — for prices — convert into the
tenant's base currency at each record's own effective date. Pending, rejected and archived records
never contribute, and a reviewer previewing pending data sees it in the review queue only, never
mixed into an official view.

**Why this priority**: This is the property that makes every number in the product trustworthy, and
it is the property downstream features explicitly consume: the comparison and executive dashboard
read approved views only.

**Independent Test**: Seed, alongside approved records, one record per dimension in each pending
state plus one approved record on an archived company; read every approved view and assert the
population equals the approved, non-archived set exactly. Seed prices in two currencies with
different effective dates and a mid-period rate change, and assert each price converts at its own
record's effective date.

**Acceptance Scenarios**:

1. **Given** a tenant with approved records and one record in each pending state, **When** the
   approved view for a dimension is read, **Then** exactly the approved, non-archived rows are
   returned — none of the pending ones, in any state.
2. **Given** an approved record on a company that is later archived, **When** the approved view is
   read, **Then** that record no longer appears.
3. **Given** two approved prices in different currencies with different effective dates and an
   exchange rate that changed mid-period, **When** the base-currency view is read, **Then** each
   price is converted at the rate effective on its own record's date, never at a single "current"
   rate.
4. **Given** a record that has just been approved, **When** the approved view is read in the same
   transaction, **Then** the record is already visible — approval and visibility are one action, not
   two.

---

### User Story 3 - Editing an approved record follows the tenant's policy (Priority: P1)

Changing an approved record is the most dangerous edit in the system because official figures
already depend on it. The tenant's chosen policy decides what happens: either the edit is written as
a new version and the record leaves the approved views until a second person re-approves it, or the
edit applies immediately with a mandatory reason and a full before-and-after audit trail. Deleting
an approved record is always an Admin or Owner action and is always audited with a reason.

**Why this priority**: The two policies are already product-owner-approved in the data-lifecycle
document, and both spec `010`'s staleness behaviour and the audit story depend on exactly this
split.

**Independent Test**: Set each policy in turn on a tenant with one approved record; edit the record
and confirm the `reopen_review` behaviour (the record leaves the approved views immediately, and
comes back only when re-approved by someone else) and the `allow_with_audit` behaviour (the record
stays in the approved views, and the version history and audit entries capture before, after,
editor and reason). Attempt the same edit as an Analyst under `allow_with_audit` and confirm the
refusal.

**Acceptance Scenarios**:

1. **Given** the `reopen_review` policy (the default), **When** an Admin edits an approved record,
   **Then** the edit is stored as a new version, the record returns to review, and it no longer
   appears in any approved view from that moment.
2. **Given** the `allow_with_audit` policy, **When** an Owner edits an approved record with a
   reason, **Then** the edit applies immediately, the record stays in the approved views, and the
   version history and audit entries capture the before and after values, the editor and the reason.
3. **Given** the `allow_with_audit` policy, **When** an Analyst (not Admin or Owner) edits an
   approved record, **Then** the edit is refused.
4. **Given** the `allow_with_audit` policy, **When** an Owner edits an approved record without
   supplying a reason, **Then** the edit is refused — the reason is mandatory under this policy.

---

### User Story 4 - Auto-approval is a tenant decision, never a product default (Priority: P2)

A Company Owner may enable automatic approval for AI-extracted records at or above the tenant's
confidence threshold, for the dimensions the tenant lists. It is off for every tenant until an
Owner turns it on, the change itself is audited, it never touches field observations, spreadsheet
imports or manual entries, and every auto-approval is recorded exactly like a human approval so a
reviewer can audit after the fact.

**Why this priority**: It removes review load that would otherwise make review the bottleneck, but
it is a trust decision per tenant — never a default — and the product works fully without it.

**Independent Test**: With auto-approval off (a fresh tenant), confirm a high-confidence AI record
waits in review. Have an Owner enable it (confirm the change is audited and that a non-Owner cannot
enable it), confirm an AI record above the threshold on a listed dimension is approved automatically
with a system-attributed review entry, and confirm a field observation and a manual entry are still
queued.

**Acceptance Scenarios**:

1. **Given** a fresh tenant, **When** any AI record is extracted above any threshold, **Then** the
   record enters review like every other — auto-approval is off by default.
2. **Given** an Owner has enabled auto-approval for listed dimensions above the threshold, **When**
   an AI record for a listed dimension lands above the threshold, **Then** it is approved
   automatically and the review entry names the system, not a person.
3. **Given** the same setting, **When** a field observation is submitted, **Then** it is queued for
   human review regardless of confidence.
4. **Given** a non-Owner attempts to enable auto-approval, **Then** the attempt is refused and
   nothing changes.

---

### User Story 5 - Reviewers work the queue in bulk, without losing provenance (Priority: P2)

An Analyst, Admin or Owner opens the review queue and sees the pending records for the tenant, can
filter to AI records by confidence, and can bulk-approve AI records above a confidence floor after
spot-checking their mapping. Bulk approval exists for AI records only — never for field
submissions — and every record approved in the bulk action carries its own review entry.

**Why this priority**: Mapped imports create review load proportional to row count; without bulk
approval the queue becomes the product's bottleneck. It is P2 because the single-record lifecycle
delivers the whole trust story on its own.

**Independent Test**: Seed ten AI records above a confidence floor and one field observation;
bulk-approve the AI records by confidence and confirm all ten carry review entries and the field
observation is untouched; confirm a Viewer cannot see the queue at all.

**Acceptance Scenarios**:

1. **Given** ten AI records above a confidence floor, **When** an Analyst bulk-approves by that
   floor, **Then** all ten are approved and each carries its own review entry and audit entry.
2. **Given** a field observation among the records, **When** the bulk action runs, **Then** the
   observation is not approved — bulk approval never applies to field submissions.
3. **Given** a Viewer, **When** they open the review queue, **Then** the queue is refused — only
   Analyst, Admin and Owner review.

---

### Edge Cases

- A record is approved, then the approver is demoted before the next transition: role checks read
  membership at call time, so the current role decides, never the role at submission.
- Two people approve the same record simultaneously: one transaction wins, the other operates on
  the post-approval state and is refused as an invalid transition — the record is approved exactly
  once.
- The submitter resubmits after a correction request: the self-approval ban is evaluated against
  the **resubmitter**, so the person who requested the correction may approve it, but the person who
  resubmitted may not.
- An approved record's owning company is archived: the record stays approved but stops appearing in
  approved views (archiving is not an un-approval).
- The tenant's base currency changes while approved prices exist: each price keeps converting at the
  rate effective on its own record date; no figure silently re-anchors.
- A record under review is deleted by nobody: in-review records cannot be edited or deleted except
  through the transition function, whatever the caller's role.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Every reviewable record MUST follow one lifecycle — draft → submitted → under_review →
  correction_requested → resubmitted → approved | rejected — regardless of its source, and MUST
  enter at the state its source dictates: manual entries, mapped imports and AI extractions at
  submitted; field observations at draft while being filled in and at submitted on submit.
- **FR-002**: The transition function MUST be the only writer of `review_state` after insert; any
  direct attempt to move the column MUST be refused, whatever the caller's role.
- **FR-003**: A transition not present in the lifecycle MUST be refused with the invalid-transition
  reason, including any attempt to return a submitted-or-later record to draft.
- **FR-004**: Each transition MUST be allowed only to the roles the lifecycle names, evaluated
  against the actor's current membership: claiming and deciding are Analyst, Admin, Owner;
  requesting corrections is also the in-scope Field Supervisor; resubmitting is the original
  submitter or any Analyst or Admin.
- **FR-005**: Approving or rejecting MUST be refused with the self-approval reason when the actor is
  the submitter or the most recent editor of the record — on first submission and again after a
  resubmission, evaluated against the resubmitter.
- **FR-006**: For a record whose provenance is a field submission, a correction request or decision
  by a Field Supervisor MUST additionally require that the supervisor is in assigned scope for the
  record's store, unless the actor is Admin or Owner.
- **FR-007**: Every accepted transition MUST write the review entry (who, when, from, to, reason)
  and the audit entry inside the same transaction as the state change — a committed state change
  never lacks its review entry, and no review entry exists without its change.
- **FR-008**: A record in any in-review state MUST be neither editable nor deletable by any client
  path except through the transition function, and a submitted field observation MUST never be
  editable or deletable by its submitter.
- **FR-009**: Editing an approved record MUST follow the tenant's approved-edit policy:
  `reopen_review` (the default) writes the edit as a new version, returns the record to review and
  removes it from every approved view from that moment; `allow_with_audit` applies the edit
  immediately and keeps it contributing, available only to Admin and Owner and only with a mandatory
  reason, with the before and after values, the editor and the reason captured in the version
  history and the audit trail.
- **FR-010**: Deleting an approved record MUST require Admin or Owner and MUST be audited with a
  mandatory reason, whatever the approved-edit policy is.
- **FR-011**: Auto-approval MUST be disabled for every tenant until a Company Owner enables it, the
  enabling itself being audited; when enabled it MUST apply only to AI-extracted records at or
  above the tenant's confidence threshold and only to the dimensions the tenant lists, MUST never
  apply to field submissions, mapped imports or manual entries, and MUST record each auto-approval
  as a review entry attributed to the system, identical in shape to a human approval.
- **FR-012**: The approved views for every dimension MUST expose exactly the records that are
  approved and whose owning company is not archived — and nothing else, in any pending or rejected
  state, from any source.
- **FR-013**: The approved price view MUST convert each price into the tenant's base currency using
  the exchange rate effective on that price's own date — the open-ended rate lookup, never a single
  current rate — and MUST expose no pre-converted column on the source record.
- **FR-014**: The review queue MUST be readable by Analyst, Admin and Owner only, MUST expose the
  tenant's pending records with their provenance and confidence, and MUST never mix its contents
  into any official figure.
- **FR-015**: Bulk approval by confidence MUST exist for AI records only, applying the full
  lifecycle to every record it approves — never to field submissions — and MUST write a review entry
  and audit entry per record exactly as a single approval would.

### Key Entities *(include if feature involves data)*

- **Review state**: the seven-state lifecycle every reviewable record carries; created by spec `004`
  as a type, given its semantics here. A record's state moves only through the transition function.
- **Review entry**: who performed a transition, when, from which state to which, and the reason or
  note where the lifecycle requires one — the review trail reviewers and auditors read.
- **Record version**: the before and after of an approved-record edit under either policy — the new
  version written by `reopen_review`, or the captured before/after of `allow_with_audit` — with the
  editor and the mandatory reason.
- **Approved view**: per dimension, the read-only population of approved, non-archived records that
  every official figure reads; the base-currency view converts approved prices at each record's own
  effective date.
- **Queue**: the reviewer-facing read surface over pending records with their provenance and
  confidence, filterable for the bulk actions.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Every invalid transition in the lifecycle matrix is refused when attempted, across
  every source — zero invalid transitions succeed in a table-driven sweep.
- **SC-002**: With one seeded record per dimension in every pending state and one approved record on
  an archived company, every approved view returns exactly the approved, non-archived population —
  zero pending or archived rows leak, in any state, from any source.
- **SC-003**: Every accepted transition leaves exactly one review entry and one audit entry, written
  in the same transaction as the change — verified per transition type across the lifecycle.
- **SC-004**: The self-approval ban holds for Owner, Admin and Analyst, on first submission and
  after resubmission — zero self-approvals succeed in the sweep.
- **SC-005**: Under `reopen_review`, an approved record edited and left un-re-approved is absent
  from every approved view immediately after the edit; under `allow_with_audit` it remains present
  with the edit fully audited — verified for both policies.
- **SC-006**: With a mid-period rate change seeded, every approved price converts at the rate
  effective on its own date — verified for prices dated on both sides of the change.

## Assumptions

- **1. The approved views expose no pending data by construction** — they filter to the approved
  state only; a reviewer previewing the queue sees pending data in the queue surface only. This is
  the wording of the data-lifecycle document §6 and is restated as FR-012 rather than reopened.
- **2. `allow_with_audit` is a per-tenant setting with `reopen_review` as the product default** —
  the default is part of the requirement (FR-009), not a deployment choice.
- **3. The lifecycle's "promotion of an approved observation" entry path (field observation →
  prices/promotions at approved) arrives with the field-operations feature (spec `008`), not here**;
  the transition function this spec delivers is the mechanism that path will use, and the entry
  state for promotions (approved, inherited) is reserved for it.
- **4. The review queue's screen is a later feature's work; this spec delivers the queue's read
  surface** — spec `010`'s dashboard links to it, so the route exists by then.
- **5. Correcting a rejected record means creating a new record**; rejected is terminal in R1. The
  lifecycle's resubmission path exists only from the correction-requested state.

## Dependencies

- Spec `001` — memberships and roles (the actor-role matrix reads them at call time), the audit
  path this feature writes through, and the tenant settings this feature extends.
- Spec `004` — the `review_state` type, the draft-only guard this feature's transition function
  replaces, and the dimension tables whose `review_state` moves.
- Consumed by spec `010` — the approved views and the base-currency view are its only data sources.

## Clarifications closed before this draft

Recorded here because the product owner approved them in documents of record; none is an open
question:

1. **One lifecycle for all sources** — ADR 0005, approved 2026-12-02 (action A6).
2. **The two approved-edit policies and their default** — `data-lifecycle.md` §4.
3. **Auto-approval's boundaries** — off by default, Owner-only, AI-only, per-dimension, system-
   attributed entries — `data-lifecycle.md` §5.
4. **Imported records enter at submitted** — `data-lifecycle.md` §1 (changed in v2.2 of that
   document; mapped rows are never born approved).
5. **The five membership roles' review permissions** — `data-lifecycle.md` §2, including Field
   Supervisors' correction-only role.
