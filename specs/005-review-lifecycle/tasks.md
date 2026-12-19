---
description: "Task list for 005-review-lifecycle"
---

# Tasks: Review Lifecycle and Approved Views

**Input**: Design documents from `/specs/005-review-lifecycle/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md),
[data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: **Required.** Constitution Principle III: every pgTAP/pytest task below is written and
**failing** before the task that makes it pass.

**Authorship (Principle IX)**. Migrations, the security-definer functions and the whole pgTAP suite
are **Claude Code**, never delegated. Review route/repo bodies behind these contracts go to
**Qwen Code**; pytest bodies to **Nemotron 3.5 Super VL**. Single-writer execution note: in this
session one writer executes all layers sequentially.

**Foundation dependency.** Spec `004`'s market-data set (`0015`–`0022`) MUST be applied first.
This spec's migrations are forward-only **`0023`–`0027`** (recorded in plan.md Technical Context).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: different files, no dependency on an incomplete task
- **[Story]**: US1–US5 per `spec.md`

---

## Phase 1: Setup

- [x] T001 Verify prerequisites: spec `004`'s migrations apply, `npm run db:check` reports OK with
      the next free slots `0023`–`0027` (already recorded in plan.md Technical Context), and the
      pgTAP suite is green before any change. (Claude Code)
- [x] T002 [P] Extend `apps/api/src/api/problems.py` with `invalid_transition` (P0011→409) and
      `self_approval_forbidden` (P0012→409) — the two slugs spec `001` §4 reserved. (Qwen Code) — **done, verified on disk 2026-12-12:
      both live at `problems.py:48-49`**
- [x] T003 [P] Extend the audit-action registry `packages/py-core/src/py_core/domain/audit_actions.py`
      with the review actions of `contracts/sql-interface.md` §8 (`review.submitted`, `review.claimed`,
      `review.approved`, `review.rejected`, `review.correction_requested`, `review.resubmitted`,
      `review.reopened`, `review.approved_edited`, `review.deleted_approved`, `review.auto_approved`,
      `review.bulk_approved`). (Qwen Code)

---

## Phase 2: Foundational (blocking prerequisites)

**⚠️ CRITICAL**: no story work begins until this phase is green. Every pgTAP task is written and
confirmed failing before its migration.

> **Database layer status, 2026-12-10.** The schema, the transition machine, the approved views,
> the queue view and the approved-only narrowing are implemented and green (`db:verify`: 32 files,
> 510 tests). Still open in the DB layer: the three pgTAP files below that were not written
> (`400_review_settings`, `410_review_tables`, `430_self_approval_scope`, `460_auto_approval` --
> the self-approval ban IS proved, inside `420_transition_matrix`, but not as its own file), and
> **`app.edit_approved_record`** (data-model §6 / contract §5), which `transition_record`
> currently refuses with P0011 and a message naming it. **Attributed to T011 here in error — it is
> T010's deliverable** (corrected 2026-12-12); `app.try_auto_approve` is T010's too and is likewise
> absent. Both are now tracked as **T035**. The API layer is untouched except **T002, which is
> done** (`problems.py:48-49`): T016-T031 remain.
>
> **Re-verified on disk 2026-12-12**, not taken from this note: `app.transition_record` is defined
> (`0030`, re-created in `0041`); `app.edit_approved_record` and `app.try_auto_approve` have **zero**
> definitions anywhere in `supabase/migrations/`.

- [x] T004 [P] [US1] pgTAP (write first, FAIL) `supabase/tests/400_review_settings.sql`:
      `tenants.auto_approve_enabled` defaults false, `auto_approve_dimensions` defaults empty,
      `ai_confidence_threshold` nullable with the 0–1 CHECK; `companies.archived_at` null by
      default and **withheld from every client write grant**; an Owner-path setting write works
      through the definer helper only. (Claude Code) — **Ticked 2026-12-14 on evidence:** `supabase/tests/400_review_settings.sql` (20). **Found a defect**: the auto-approval settings were client-writable by Admins with no audit row (FR-011); fixed by `0051_auto_approval_owner_path.sql` (`app.set_auto_approval`, Owner only, audited; dimension CHECK). Failed 13/20 before. `ai_confidence_threshold` keeps spec 001's NOT NULL default 0.90 (0028 header)
- [x] T005 Migration `0028_review_tenant_settings.sql`: the three tenant settings + the
      `companies.archived_at` flag per `data-model.md` §2, with grants withholding both from
      clients. (Claude Code)
- [x] T006 [P] [US1] pgTAP (write first, FAIL) `supabase/tests/410_review_tables.sql`: both new
      tables' columns, the nine house rules, four policies with writes denied outright and reads
      for Owner/Admin/Analyst, the `entity_type` CHECK, and **no client write grant**. (Claude Code) — **Ticked 2026-12-14 on evidence:** `supabase/tests/410_review_tables.sql` (24): columns, domain CHECK, RLS, four policies with writes denied, tenant_id immutability, indexes, no client write grant, read by Analyst and not by Viewer/Field Supervisor
- [x] T007 Migration `0029_review_tables.sql`: `record_reviews` and `record_history` per
      `data-model.md` §3–§4. (Claude Code)
- [x] T008 [P] [US1] pgTAP (write first, FAIL) `supabase/tests/420_transition_matrix.sql`:
      **table-driven over the §7 matrix** — every legal pair succeeds with its review + audit
      entries in the same transaction, every illegal pair raises `P0011`, a return to `draft` is
      always illegal, unknown and cross-tenant ids are indistinguishable from `not_found`.
      (Claude Code)
- [x] T009 [P] [US1] pgTAP (write first, FAIL) `supabase/tests/430_self_approval_scope.sql`: the
      self-approval ban for Owner, Admin and Analyst on first submission **and** after
      resubmission (ban vs the resubmitter); a Field Supervisor in scope can request a correction
      but can never approve, in or out of scope; a submitted field observation cannot be edited or
      deleted by its submitter; a direct client `review_state` update is refused by the immutability
      trigger; in-review rows cannot be edited or deleted by any client path. (Claude Code) — **Ticked 2026-12-14 on evidence:** `supabase/tests/430_self_approval_scope.sql` (19): ban for Owner/Admin/Analyst on first submission and after resubmission (against the resubmitter), Field Supervisor never approves or rejects, in-review rows frozen. The in-scope Field Supervisor correction (FR-006) is a pgTAP `todo` until spec 008
- [x] T010 Migration `0030_review_transition.sql`: `app.transition_record(...)` (§3 of
      `contracts/sql-interface.md`), `app.edit_approved_record(...)` (§5), `app.try_auto_approve(...)`
      (FR-011's mechanism: no-op unless the tenant enabled it, the record is `ai`, its confidence is
      at or above the tenant threshold and its dimension is listed; approves with a system-attributed
      entry) — and, **in the same migration**, the drop of spec `004`'s draft-only guard from every
      reviewable dimension plus the attach of `tg_review_state_immutable` and
      `tg_reviewed_row_lock` per dimension (research R2: no window where the column is client-
      writable). (Claude Code) — **DONE 2026-12-12, across three migrations rather than one.**
      All three named functions now exist on disk and in the database:
      `app.transition_record` (`0030:90`, re-created at `0041:95` and `0047:246`),
      `app.edit_approved_record` (`0047:499`) and `app.try_auto_approve` (`0047:876`), plus
      `app.delete_approved_record` (`0047:730`), which §5 implies and the task text does not name.
      **The "in the same migration" clause cannot be satisfied and should not be read as a
      deliverable:** forward-only means `0030` could not grow the two missing functions once it
      shipped, so T035 delivered them in `0047` — which is the correct discharge of this task's
      substance, not a deviation from it. Verified by definition lookup and by
      `pg_proc`, not by the tracker. **The note below is the state BEFORE T035 and is kept for the
      record.**
      ~~**PARTIAL. Delivers `app.transition_record` only; the other two do NOT
      exist on disk**~~ (`edit_approved_record` appears only as a comment and an error string at
      `0030_review_transition.sql:164,169`; `try_auto_approve` has no definition anywhere in the
      repo). **T022, US3 and US4 are blocked on them.** Tracked as T035 below. The tick was
      removed rather than kept with a caveat: two of the three named functions are absent, so a
      reader scanning the checkboxes would otherwise believe the approved-edit path exists
- [x] T011 [P] [US2] pgTAP (write first, FAIL) `supabase/tests/440_approved_views.sql`: the purity
      sweep (US11-style) — one record per dimension in every pending state plus an approved record
      on an archived company; every approved view returns exactly the approved, non-archived set;
      archived resolution per research R4's chains; **immediate visibility**: under `reopen_review`
      the record leaves the view in the same transaction as the edit, and returns only on
      re-approval by another person; conversion dates per R5 (a mid-period rate change yields
      different conversions per record date; unconvertible prices are absent, never zeroed).
      (Claude Code)
- [x] T012 Migration `0031_review_views.sql`: the eleven approved views + `v_prices_base_currency`
      per `data-model.md` §5. (Claude Code)
- [x] T013 [P] [US5] pgTAP (write first, FAIL) `supabase/tests/450_queue_view.sql`: the queue view
      exposes exactly the pending population across the eleven dimensions with provenance and
      confidence, contains no approved row, and is readable by the queue's role set. (Claude Code)
- [x] T014 Migration `0033_review_queue_view.sql`: `v_review_queue` per `contracts/sql-interface.md`
      §7. (Claude Code)
- [x] T015 [P] [US4] pgTAP (write first, FAIL) `supabase/tests/460_auto_approval.sql`: off by
      default (a high-confidence AI record waits); Owner-enabled (via the settings write path) → an
      AI record above the threshold on a listed dimension is approved with `actor_type = 'system'`;
      a field observation and a manual entry are never auto-approved; a non-listed dimension is
      never auto-approved; the enabling is audited. (Claude Code) — **Ticked 2026-12-14 on evidence:** `supabase/tests/460_auto_approval.sql` (18): off by default, Owner enables via `app.set_auto_approval` (audited), eligible AI record approved with `actor_type = 'system'` and `review.auto_approved`; below threshold, unlisted dimension, manual, mapped and draft refused. AI rows built by disabling `tg_method_manual_only` inside the test transaction (no AI row can exist until spec 007); field observations have no row type until spec 008

**Checkpoint**: the lifecycle exists and is proven at the data layer; `pnpm db:reset` applies clean
and the pgTAP suite is green.

---

## Phase 3: User Story 1 — A reviewer approves through the one lifecycle (Priority: P1)

### Tests (write first, confirm failing)

- [x] T016 [P] [US1] pytest `apps/api/tests/contract/test_review_transition.py`: the transition
      route's three outcomes per `contracts/http-api.md` — success shape, refused-with-slug,
      not-found indistinctness. (Nemotron) — **Ticked 2026-12-16 on evidence:** written FIRST and
      confirmed failing (103 failed / 13 passed across the six new files before the routes
      existed). Success shape asserted; the matrix swept table-driven (42 illegal pairs →
      `invalid_transition` 409, reasons supplied so the route's own 422 never masks the pair);
      the self-approval ban (first submission, and against the resubmitter); the reason rules as
      the route's 422; unknown/review-exempt dimension → 404; unknown vs cross-tenant id
      byte-identical (same `X-Request-Id`, full bytes compared)
- [x] T017 [P] [US1] pytest `apps/api/tests/integration/test_review_roles.py`: role refusals per the
      §7 matrix over the route, including the Field-Supervisor correction-only path. (Nemotron) —
      **Ticked 2026-12-16 on evidence:** every cell probed through the route (submit = the four
      write roles; claim/approve/reject/correction = the reviewers; resubmit = the original
      submitter or a reviewer; the Viewer refused by the DATABASE on every legal arm, same
      `forbidden` 403 the route gate would have answered); the Field-Supervisor
      correction request pinned to TODAY's `forbidden` 403 with the spec-008 hand-off recorded in
      the test's docstring; the current-role edge case (a demoted approver) proven; the
      current-role edge case in the OTHER direction proven too (the CodeRabbit #4 trace): a
      submitter demoted to Viewer mid-correction-loop KEEPS the matrix's role-agnostic
      resubmission arm, because the route admits every member role and the SQL allows the
      original submitter — their resubmitted record is then closed to them by the ban, as it is
      to any resubmitter. The route's own gate admits all five roles — the database decides per
      arm, which is the only shape under which the matrix's submitter arm is reachable at all

### Implementation

- [x] T018 [US1] `packages/py-core/src/py_core/domain/reviews.py`: the lifecycle matrix and the
      two approved-edit policies as value objects; the submitter/last-editor derivation per
      research R1. (Qwen Code) — **Ticked 2026-12-16 on evidence:** `LEGAL_TRANSITIONS` (§7),
      `REASON_REQUIRED`, `REVIEWABLE_DIMENSIONS` (slug → entity_type, `fx-rates` excluded),
      `TRANSITION_ROLES`, `ApprovedEditPolicy`, `BULKABLE_STATES`. NOT a second enforcer: the
      database owns the matrix; the module holds the vocabulary the route validates against and
      the tests hold to the pgTAP reference. The R1 derivation is documented, not re-implemented
      (the transition function reads the trail)
- [x] T019 [US1] `packages/py-core/src/py_core/repositories/reviews.py`: the transition and
      queue repositories over `app.transition_record` / `v_review_queue`. (Qwen Code) —
      **Ticked 2026-12-16 on evidence:** `transition` (with a tenant-scoped RLS pre-read so an
      other-tenant id answers the byte-identical 404, never the function's 42501 — see the
      hand-off note on `transition_record`'s check order), `queue` (filters + keyset, oldest
      first), `bulk_candidates`. The SQLSTATE→exception translation at the call site:
      P0002→`RecordNotFound` (NOT the global map's `invitation_invalid`), P0011→
      `InvalidTransition`, P0012→`SelfApprovalForbidden`, P0013→`ReviewValidationFailed`,
      42501 propagates (→ `forbidden`)
- [x] T020 [US1] `apps/api/src/api/routers/reviews.py`: `POST /reviews/{dimension}/{id}/transition`
      with the problem mapping of `contracts/http-api.md`; register the router. (Qwen Code) —
      **Ticked 2026-12-16 on evidence:** route admits EVERY member role (the matrix's
      resubmission arm names the ORIGINAL SUBMITTER with no role qualifier, so a demoted
      submitter keeps it; every other arm refuses a Viewer in the SQL) and lets the database
      decide per arm; refuses the reason rules itself as
      422 before any SQL; unknown dimension 404. Registered in `main.py` before the dimension
      routers so the literal `/reviews/queue` wins over `/reviews/{id}`. `@contract("draft")`,
      not in `stable.txt`

---

## Phase 4: User Story 2 — Only approved data reaches a figure (Priority: P1)

The database half of this story is T011/T012; the API half is consumed by spec `010` (no routes of
its own here beyond the shared GETs). Nothing to build beyond T012 — the story's pytest proof lands
with spec `010`'s aggregates. **No task**; the checkpoint records the dependency hand-off.

---

## Phase 5: User Story 3 — The two approved-edit policies (Priority: P1)

### Tests (write first, confirm failing)

- [x] T021 [P] [US3] pytest `apps/api/tests/integration/test_approved_edit_policies.py`: both
      policies over `PATCH`, the Analyst refusal under `allow_with_audit`, the mandatory reason,
      and the immediate view visibility change (asserted through the approved views).
      (Nemotron) — **the file exists but does NOT cover this task (verified 2026-12-12).**
      `apps/api/tests/integration/test_approved_edit_policies.py` holds exactly one test,
      `test_review_state_cannot_be_flipped_by_client_role`, which exercises the immutability
      trigger — T009's subject, not this one. **A second test is still needed** for the two
      approved-edit policies over `PATCH`, the Analyst refusal under `allow_with_audit`, the
      mandatory reason, and the view-visibility change. It cannot be written until
      `app.edit_approved_record` exists (T035) — **Ticked 2026-12-16 on evidence:** seven tests
      ADDED beside the original one (kept unchanged, its docstring folded into its body):
      `reopen_review` writes the version and leaves the approved surface at once (asserted
      through `GET /prices/{price_id}`, restored only by another person's re-approval; the
      re-opener is refused their own re-approval — the 0047 regression); `allow_with_audit`
      keeps the record contributing with before/after/editor/reason captured; the Analyst
      refusal 403; the mandatory reason 422 (blank included); the approved deletion gate
      (Analyst 403, missing reason 422, Owner with a reason 204 + `review.deleted_approved`);
      and a draft row keeping the spec-004 paths untouched

### Implementation

- [x] T022 [US3] Extend the spec `004` `PATCH`/`DELETE` dimension routes: approved targets route
      through `app.edit_approved_record` (policy applied, reason mandatory) and approved deletions
      require Owner/Admin with a mandatory reason — per `contracts/http-api.md`. (Qwen Code) —
      **Ticked 2026-12-16 on evidence:** `MarketDataService.update/delete` read the row's current
      state and branch: `approved` → `app.edit_approved_record` / `app.delete_approved_record`
      (the tenant's policy decides; a state that moved concurrently answers the contract's
      `invalid_transition` 409), anything else → the spec-004 path unchanged; `fx-rates` (no
      review column) keeps its header path. `records.py` plumbs the optional request-only
      `reason` (update models of the reviewable dimensions) and the optional `DELETE` body
      `{reason}` via `read_patch(..., allow_empty=True)`; P0013 maps to `validation_failed`
      naming `reason`, P0011 to `invalid_transition`, 42501 propagates to `forbidden` (the
      Analyst-under-`allow_with_audit` and the approved-deletion gates). The OpenAPI document
      publishes both bodies and the new declared refusals

---

## Phase 6: User Story 4 — Auto-approval as a tenant decision (Priority: P2)

The database half is T015 (`app.try_auto_approve`); the settings half is the API:

- [x] T023 [P] [US4] pytest `apps/api/tests/integration/test_auto_approval_settings.py`: Owner-only
      settings change (audited), Admin refused, defaults untouched on a fresh tenant.
      (Nemotron) — **Ticked 2026-12-16 on evidence:** fresh-tenant defaults (off, 0.90, empty
      list) asserted against the database; the Owner's change audited as exactly one
      `tenant.auto_approval_changed` row with the sorted, de-duplicated list stored; an Admin
      naming any of the three refused 403 with nothing changed; an Admin naming none keeps
      working; the Viewer refused by the route's unchanged gate; the threshold bounds and the
      dimension vocabulary 422 (including `fx-rates` as not reviewable); one field alone leaves
      the others unchanged (the function's null-means-unchanged semantics); a no-op change
      writes no audit row
- [x] T024 [US4] Extend `PATCH /tenant` with the three auto-approval fields (Owner-only, audited as
      their own action) per `contracts/http-api.md`. (Qwen Code) — **Ticked 2026-12-16 on
      evidence:** the three fields left `TENANT_READ_ONLY` (whose comment pointed here) and
      joined `TenantPatch`; the route refuses a non-Owner naming any of them with
      `forbidden` 403 (noted like every role refusal), validates the threshold to [0,1] and
      the dimensions against the reviewable set (API slugs translated to the entity types the
      function validates), and writes ONLY through `app.set_auto_approval` — absent fields as
      NULL, which is the function's own "leave unchanged". The read model is unchanged (the
      spec extends PATCH only). The spec-001 read-only test's vocabulary was corrected in the
      same change (`test_tenant_settings.py`: `status`/`slug` only)

---

## Phase 7: User Story 5 — The queue and bulk approval (Priority: P2)

### Tests (write first, confirm failing)

- [x] T025 [P] [US5] pytest `apps/api/tests/contract/test_review_queue.py`: the queue route's role
      gate (Viewer/Field-Supervisor refused), filters, and the normalised item shape.
      (Nemotron) — **Ticked 2026-12-16 on evidence:** the role gate both ways (three reviewers
      read it; Viewer and Field Supervisor refused); the item shape asserted field-for-field —
      normalised queue columns under the API's dimension slugs, confidence as a fixed-point
      string, timestamps ISO-Z, the born-submitted LEFT-join case (null submitter columns) and
      the transition-seeded case (the real submitter); the four filters plus the
      unknown-value 422s (including `fx-rates` as not reviewable); approved rows never
      queued; the shared `{items, next_cursor}` paging with no row twice; tenant-B never
      appears. **Path correction, 2026-12-16:** the queue is `GET /reviews/queue`, not the
      contract table's `GET /reviews` — that path is spec 004's frozen `reviews` DIMENSION;
      the correction is recorded in `contracts/http-api.md`, `quickstart.md`,
      `contracts/CHANGELOG.md` and the test's docstring
- [x] T026 [P] [US5] pytest `apps/api/tests/integration/test_bulk_approval.py`: ten AI records above
      a floor approved with per-record entries; the field observation untouched. (Nemotron) —
      **Ticked 2026-12-16 on evidence:** ten AI records above the floor approved — the
      born-submitted six walked the full lifecycle (claim + approval, two entries, two audit
      rows each), the already-claimed four approved directly; the manual record and the
      below-floor record untouched (field observations have no row type until spec 008 —
      the manual row is today's stand-in, documented in the test); only reviewers may bulk;
      unknown and review-exempt dimensions 404; the floor bounds 422. **The partial-failure
      decision, pinned:** fail-all — the analyst's own submission poisons the request, the
      whole thing answers `self_approval_forbidden` 409, and NOTHING is approved (rollback
      proven through the stranger's record too). Skip-and-count would bury the refusal.
      **The 460 window** (`tg_prices_method_manual_only` is BEFORE INSERT OR UPDATE — an AI
      row cannot move at all until spec 006 drops it): the disable/re-enable bracket is
      documented and always restored in a `finally`

### Implementation

- [x] T027 [US5] `GET /reviews` and `POST /reviews/bulk-approve` in the reviews router: bulk approval
      loops over `app.transition_record` per record (research R6 — never a separate bulk writer).
      (Qwen Code) — **Ticked 2026-12-16 on evidence:** `GET /reviews/queue` (**path corrected**
      — see the T025 note) reading `v_review_queue` under RLS with the four filters and the
      shared cursor shape, oldest first; `POST /reviews/bulk-approve` selecting the candidates
      (AI, at or above the floor, pending and decidable) and calling
      `app.transition_record` PER RECORD in the request transaction — a submitted candidate
      is claimed first (the full lifecycle, FR-015); fail-all on any refusal, the count always
      the truth. Both `@contract("draft")`; the sweep and the role matrix learned the three
      new routes (probe entries + `EXPECTED_OPERATIONS` 78 → 81)

---

## Phase 9: Approved-only read visibility (inherited from spec 004)

> Spec `004` deliberately left its base-table `select` policies as `app.is_member(tenant_id)` --
> tenant isolation only, no state filtering -- because the lifecycle that defines the states lives
> here. `roles-and-permissions.md` §2 rule 3 is binding and currently unenforced in the database, so
> closing it is this spec's deliverable. Recorded in `004` `contracts/sql-interface.md` §4/§7 and
> `004` `plan.md` Complexity Tracking. **Field Supervisor region/store scope is NOT in this phase**
> -- it is spec `008`'s, and `app.in_assigned_scope` must not be touched before then.

- [x] T032 [P] Extend `supabase/tests/280_market_data_isolation.sql`: a Viewer reads an **approved**
      row and does **not** read a `draft`, `submitted` or `rejected` one, on every dimension table.
      This **replaces** the current assertion at `280:138`, which asserts a Viewer reading a draft
      and encodes today's gap as expected behaviour -- it must flip in the same change that narrows
      the policy, not before, or the suite goes red between the two. Confirm failing first
- [x] T033 **Shipped as `supabase/migrations/0032_review_approved_only_reads.sql`.** Narrow `<table>_select` on `companies`, `products`, `prices` and `signals` in a **new**
      forward-only migration (`0016`-`0019` are not edited): a non-writer sees approved rows only,
      writers (`owner`, `admin`, `analyst`) keep full visibility so the queue and the transition
      function still work. Reviewers preview pending data through the queue surface, never by a
      widened base-table read (`spec.md` assumption 1) — **task-text gap, flagged 2026-12-12, no
      code change:** this task says "a non-writer sees approved rows only", but the shipped
      predicate in `0032` narrows only `viewer`
      (`not app.has_role(..., array['viewer']) or review_state = 'approved'`). `field_supervisor`
      is a non-writer and is NOT narrowed. The code followed the binding rule —
      `roles-and-permissions.md` §2 rule 3 names *Viewers* — and the choice is deliberate and
      test-marked at `supabase/tests/470_approved_only_reads.sql:70`, which records that spec `008`
      should change it "on purpose, not by accident". **The task text is the thing that is wrong
      here, not the migration.** Consequence to keep in view: a Field Supervisor can read pending
      rows, and therefore `v_review_queue` directly, since the view is `security_invoker` and
      carries no role gate of its own
- [x] T034 Re-run `npm run db:verify` and confirm `280`, `310` and the `v_approved_*` tests are all
      green together -- the views are `security_invoker`, so narrowing the base policy narrows the
      views too, and any view test that assumed a wider base read must be reconciled here

---

## Phase 10: The controlled approved-record mutation path (opened 2026-12-12)

> **Why this phase exists.** Spec `005` assumed every change to an approved record would go through
> a definer function that applies the tenant's policy, demands a reason and writes an audit entry.
> That function was never built (T010 shipped one of its three), so there is no controlled path at
> all — and because `app.tg_reviewed_row_lock()` guards only `submitted` / `under_review` /
> `resubmitted`, an **approved** row is left unguarded in both directions. Verified empirically
> 2026-12-12: an Analyst deleted an approved `companies` row through an ordinary client session
> (`DELETE 1`), with no Owner/Admin check, no reason and no audit entry. The row lock is the
> *guard*; this phase is the *path*. Both are needed — a lock with no controlled path means
> approved records simply cannot be corrected, which FR-009 and FR-010 require.

- [x] T035 [US3] [US4] **DONE 2026-12-12 — `0047_approved_edit_path.sql` + `491_approved_edit_path.sql` (T036).**
      Build the controlled approved-record mutation path in a **new forward-only**
      migration: `app.edit_approved_record(...)` per `contracts/sql-interface.md` §5 and
      `app.try_auto_approve(...)` per FR-011. `app.edit_approved_record` applies the tenant policy
      (`approved_edit_policy`) and **gates approved deletion to Owner/Admin**. **The reason is
      mandatory for an `allow_with_audit` edit and for an approved deletion, and OPTIONAL for a
      `reopen_review` edit** — `data-model.md` line 71 permits the note to be omitted there, and
      `record_history.reason` being `NOT NULL` is the open question below, not a licence to demand
      one. `app.try_auto_approve` is a **separate** concern: it is system auto-approval of an
      eligible AI record, not an approved-record edit, so the approved-edit policy and the reason
      requirement do not apply to it — what it owes is the eligibility checks (tenant enabled,
      method `ai`, confidence at or above the threshold, dimension listed) and a system-attributed
      entry. Both write the audit actions already registered in
      `packages/py-core/src/py_core/domain/audit_actions.py` — `review.deleted_approved`,
      `review.approved_edited`, `review.auto_approved`. pgTAP first and confirmed failing.
      **Blocks T021, T022, US3 and US4**; the approved-row delete lock is the sibling guard and is
      tracked separately. **The three open questions, settled in the migration as recorded there:
      (1) `record_history.reason` became NULLABLE — an omitted `reopen_review` note is a null, the
      same representation `record_reviews.reason` uses; a sentinel string would make "no note" and
      "an empty note" indistinguishable, and the NOT NULL was 0029's implementation artifact, not
      the requirement. (2) `app.try_auto_approve` is granted to `service_role` ONLY: its caller is
      spec 007's AI ingest path, which does not exist yet — and neither does the row it consumes,
      because `tg_method_manual_only` (0015) refuses any non-manual method outright while
      `uploads` does not exist, with no definer exemption, measured on 491's own first fixture. So
      the function's refusal branches are proven and its eligible branch is unreachable until the
      same spec that owes the caller lands — that is the recorded answer, not a gap. (3) The
      self-approval check could not name the editor of a pending edit because no writer of
      `record_history` existed — `transition_record`'s derivation has read `record_history.
      editor_id` since 0030 and found it forever empty. `edit_approved_record` writes it, the
      derivation is live, and 491 proves the regression: the EDITOR of a reopened record cannot
      approve it (P0012). Also shipped in the same migration: `app.delete_approved_record` (the
      FR-010 half the task's gate names — Owner/Admin, reason mandatory, audited, and a parent
      with protected cascade children is refused with the child named), and a system approval now
      writes `review.auto_approved` instead of `review.approved` on the transition path.**
- [x] T037 [US3] **The guard, shipped 2026-12-12 as forward-only migration
      `supabase/migrations/0045_approved_row_lock.sql`.** Add `approved` to
      `app.tg_reviewed_row_lock()`, which guarded only `submitted` / `under_review` /
      `resubmitted` and so left an approved row open to any client session holding the dimension's
      DELETE policy — `analyst` among them. Reuses `app.review_writer_context`, the same
      discriminator as the in-review branch, so T035's `app.edit_approved_record` will pass it
      unchanged once written, exactly as `app.transition_record` already does. Proven by
      `supabase/tests/480_approved_row_lock.sql` (9 assertions): **withholding the migration fails
      5 of 9** (1–5), and the four that pass either way are the ones that prove it did not widen —
      a draft row still deletable, an in-review row still frozen, a writer context still able to
      mutate, and the lock attached to all eleven dimensions. The original hand probe that returned
      `DELETE 1` now raises 42501. **Consequence, deliberate and wider than deletion:** a client
      session may no longer update *any* column of an approved row, `notes` included — annotating
      an approved record is itself an approved edit. That broke the control probe of
      `apps/api/tests/integration/test_approved_edit_policies.py`, which updated `notes` on the
      seed's approved `Competitor A`; the probe was repointed at a draft row (its assertions
      untouched, and it passes with or without the migration, so nothing is masked). **This makes
      T035 blocking rather than merely desirable:** until the controlled path exists, an approved
      record cannot be corrected at all.
- [x] T038 [US3] **FIXED — `0046_cascade_parent_guard.sql` + `490_cascade_parent_guard.sql`.**
      The reviewed-row lock did not hold against an `ON DELETE CASCADE`:
      PostgreSQL executes a referential action as the **referencing table's owner**, so inside a
      cascaded delete `current_user` is the table owner, `app.review_writer_context()` returns
      **true** and `app.tg_reviewed_row_lock()` waves the row through. Measured on PG 17.12 with a
      probe trigger: an Analyst deleted a **draft** company and the cascade destroyed its
      **approved** `market_share` child (`approved_child_left = 0`), with no Owner/Admin gate, no
      reason and no audit entry. **It predated `0045`** — the same probe with a **`submitted`**
      child, a state `0030` has guarded since spec 005 landed, was destroyed too; `0045` inherited
      a porous guard, and `480` test 6 could not catch it because its draft row has no children.
      **Fix: guard the parent** — option (a) of the two recorded here, chosen for being additive.
      A `BEFORE DELETE` trigger `app.tg_reviewed_child_lock()` refuses a client-session delete of a
      parent when any cascade child is `submitted`, `under_review`, `resubmitted` or `approved`.
      The parent is the only place the bypass can be opened, and at that point the cascade has not
      begun, so `current_user` is still the client and the existing discriminator works. The
      privilege is checked against the **child**, both because the child is what would be destroyed
      and because `regions` carries no `review_state`, so asking about the parent would raise
      `undefined_column`. The parent/child pairs are **derived from the FK catalog at migration
      time**, not hand-listed: 12 cascade FKs across `companies`, `products` and `regions`, every
      one `(tenant_id, X) -> (tenant_id, id)`, and all 12 child columns already indexed so the
      guard costs an index probe. `490` assertion 10 fails if a later cascade FK arrives unguarded.
      Verified both directions: **6 of 10 failed** before the migration (1-5 and 10), **10 of 10**
      after, and the original hand probe now raises `42501` instead of returning `DELETE 1`.
      Assertions 6-8 are the load-bearing ones — a guard that simply refused every parent delete
      would satisfy 1-5 and make the product unusable, so a draft-only parent, a childless parent
      and a **rejected** child must all stay deletable. `010_grants.sql` assertion 6 caught the one
      defect in the first cut: `create function` grants EXECUTE to PUBLIC, and `0045` had not
      needed a revoke because `create or replace` preserves grants.
- [x] T039 [US3] **DONE 2026-12-12, in `0047` alongside T035 as planned.** Option (b), closing
      the class rather than this instance. Require the privilege **and** a transaction-local
      intent marker that only the controlled path sets, so any context holding the privilege
      incidentally — a cascade today, some future definer function tomorrow — is refused for
      lacking it. `0046` contains the known instance; this made the discriminator unforgeable.
      The dependants are reconciled, not broken: the marker is a row in `review_write_marks`
      (four deny policies, no grant to any client role) keyed by `(backend pid, transaction id)`,
      so no other transaction can ever match it — a custom GUC was measured and REJECTED first,
      because PG 17 accepts `revoke set on parameter` for a custom name but does not enforce it
      and a client can `set_config` it (491 assertions 3-5 hold that line: the forged GUC buys
      nothing, and the forged-GUC cascade is still refused). The nine pgTAP files that seed review
      states through a direct operator UPDATE keep working through the measured exemption — the
      migration role holds BYPASSRLS and NOT `rolsuper`, and a direct session of it satisfies
      `current_user = session_user`, which no application context can reach; `420`'s and `300`'s
      client refusals and `480`'s writer-context assertion pass unchanged, and
      `test_approved_edit_policies.py`'s owner assertion passed unchanged too — its docstring now
      names the conjuncts. `transition_record` sets the marker at entry
      (create-or-replace, 0041's body preserved), and `tg_reviewed_child_lock` keeps a distinct
      rule — privilege WITHOUT intent — so the tenant wipe still cascades (491 assertion 53).
      One measured surprise recorded in the migration: DEFERRED CONSTRAINT TRIGGERS DO NOT
      FIRE on this stack (an AFTER INSERT DEFERRABLE INITIALLY DEFERRED trigger left its row in
      place across commit, via asyncpg AND psycopg, on a scratch table with nothing else
      attached), so the mark is swept opportunistically by the next controlled call and the
      reader ignores rows older than a day, rather than cleaned at commit.
- [x] T036 [P] [US3] [US4] **DONE 2026-12-12 — `supabase/tests/491_approved_edit_path.sql`,
      53 assertions, all passing against the built schema.** pgTAP for T035: both policies
      (reopen moves the record out of every approved view in the same transaction; allow_with_audit
      keeps it contributing and captures the reason), the Owner/Admin delete gate, the mandatory
      reason (P0013 on both paths), the audit entry per action (`review.reopened`,
      `review.approved_edited`, `review.deleted_approved`), the self-approval ban naming the
      editor of a PENDING edit (P0012 — T035's open question 3), the change-set validation
      (protected columns, unknown columns, empty sets), the GUC-forge regression (T039), the
      grants (no client for the marker setter or the auto-approve trigger), the client lock on a
      third dimension (locations — the regions-FK shape), and the tenant-wipe cascade still
      passing. The per-dimension sweep of T036's last clause is covered structurally rather than
      by eleven fixture blocks: the lock is ONE trigger function attached to all eleven dimensions
      (`480` assertion 9 holds the attachments), `491` adds functional proof on three dimensions
      spanning the two FK shapes (companies, market_share, locations), and `480` holds the
      functional refusal on companies and market_share — the guard is the shared function, so the
      attachments are the per-dimension fact.

---

## Phase 8: Polish

- [ ] T028 [P] Walk `quickstart.md` V1–V7 against a fresh `pnpm db:reset` and record the results
      — **BLOCKED on specs 007/008:** V2's in-scope Field-Supervisor correction arm needs spec
      008's `app.in_assigned_scope`, and V6's eligible auto-approval needs spec 007's AI ingest
      caller and its first real AI row; the carried-obligation entries are in
      `docs/feature-briefs/011-field-operations.md` and
      `docs/feature-briefs/005-ai-extraction-review.md`. **Walked 2026-12-16 against the stack `pnpm db:verify` had just reset and seeded**
      (a scripted session through the ROUTES, in-process app, a tenant built for the walk),
      **left UNTICKED because two scenarios are PARTIAL, per the CodeRabbit #12 review: a
      recorded hand-off is not an unchanged quickstart scenario.** Per scenario:
      **V1 PASS** — draft → submitted → under_review → approved, three transitions, three
      review entries, three audit rows; **V2 PARTIAL** — the self-approval ban (first
      submission), the draft approval refusal, the terminal rejected record, AND the full
      reviewer correction loop (correction requested, the original submitter resubmits, the
      resubmitter's own approval refused) all ran; the scenario's IN-SCOPE FIELD-SUPERVISOR
      correction arm did NOT — it is refused today because `app.in_assigned_scope` is spec
      008's (pinned by `test_review_roles.py`, which records the same hand-off); **V3 PASS** —
      the queue holds pending only, the approved surface approved only; **V4 PASS** — two
      approved USD prices either side of a 2026-12-01 rate change convert at 3.75 (November)
      and 4.00 (December); **V5 PASS** — reopen leaves the approved surface at once and
      returns on another person's re-approval; `allow_with_audit` keeps it contributing,
      refuses the Analyst, demands the reason; **V6 PARTIAL** — off by default, the Admin
      refused, the Owner's enabling audited — but the scenario's ELIGIBLE auto-approval (the
      next AI record above the threshold approved automatically) did NOT run:
      `app.try_auto_approve`'s caller and its AI row do not exist until spec 007's ingest
      path (T035's recorded answer); **V7 PASS** — ten AI records bulk-approved with
      per-record entries, the manual record untouched, the Viewer refused the queue.
      What ran stays green as named tests in the six pytest files; the walk script itself
      was throwaway and is not committed. T028 closes when spec 008 lands the in-scope
      correction arm and spec 007 lands the eligible approval, both with their own walk
      re-run
- [x] T029 Run `npm run db:check` and `pnpm db:verify`; confirm the full pgTAP suite is green
      including the transition-matrix sweep's zero-invalid result — **Ticked 2026-12-14 on
      evidence:** `scripts/check_migrations.py --base origin/main` OK (48 migrations,
      forward-only); CI on `main` @ `17647ee` green (`supabase db reset` + pgTAP from empty); local
      `pnpm db:test` 43 files / 679 tests PASS, `420_transition_matrix.sql` included
      — **Re-verified 2026-12-16 on this branch:** migration guard OK (55, forward-only);
      `pnpm db:verify` green end to end — 61 pgTAP files / 977 tests PASS, `420` included
- [x] T030 Mark the review routes `draft` in the OpenAPI document and record in
      `contracts/CHANGELOG.md` why they are not stable yet — **Ticked 2026-12-16 on evidence:**
      all three routes `@contract("draft")`, absent from `stable.txt` (the contract test holds
      the stable set); `contracts/CHANGELOG.md` entry dated 2026-12-15 records WHY: promotion
      is a separate deliberate review, and two behaviours are pinned to interim database
      facts — the Field-Supervisor correction (spec 008's `app.in_assigned_scope`) and the
      method guard's hold on AI rows (spec 006 drops `tg_method_manual_only`). The snapshot
      (`openapi.foundation.json`) and the generated client (91 operations, 69 schemas)
      regenerated in the same change; the CHANGELOG also records the `/reviews/queue` path
      correction and the extended `PATCH`/`DELETE` bodies
- [x] T031 Run `/speckit-analyze` and resolve every CRITICAL — **Ticked 2026-12-16 on evidence:**
      the analyze pass over spec/plan/tasks/data-model found ONE implementation-blocking
      CRITICAL — the contract's `GET /reviews` collides with spec 004's frozen `reviews`
      DIMENSION (two handlers cannot serve one path; the frozen route stays) — RESOLVED
      in-wave: the queue moved to `/reviews/queue`, with the correction recorded in the
      contract table, quickstart, CHANGELOG and the tests, and the router registered before
      the dimension item route. The remaining findings are recorded hand-offs, not
      blockers: quickstart V2's in-scope-correction sentence describes spec 008's end state
      (the walk records today's refusal); the Field-Supervisor `out_of_scope` vs `forbidden`
      question is 008's; and `transition_record`'s check order lets a cross-tenant id answer
      42501 before the API's pre-read shields it (0047 already fixed `edit_approved_record`
      and `delete_approved_record` the same way — the next migration should mirror it;
      the Security reviewer owns migrations). No FR/SC is uncovered: FR-001..FR-015 and
      SC-001..SC-006 all map to green tasks

---

## Dependencies & execution order

- **Phase 2** blocks everything: T004→T005, T006→T007, T008+T009→T010, T011→T012, T013→T014,
  T015's function lands in T010 (the test may be written before but passes only after T010).
- The migration tasks **serialize** (one owner): T005 → T007 → T010 → T012 → T014.
- Phases 3–7 need Phase 2; within each story tests are written and failing first.
- US2 has no implementation task — its API consumption is spec `010`'s; the checkpoint records the
  hand-off.

## Parallel opportunities

- T002 and T003 with T001 (Setup)
- Every pgTAP task within Phase 2 (different files), each before its migration
- T016/T017, T021, T023, T025/T026 within their stories
