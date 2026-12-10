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
- [ ] T002 [P] Extend `apps/api/src/api/problems.py` with `invalid_transition` (P0011→409) and
      `self_approval_forbidden` (P0012→409) — the two slugs spec `001` §4 reserved. (Qwen Code)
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
> **T011's `app.edit_approved_record`** (data-model §6 / contract §5), which `transition_record`
> currently refuses with P0011 and a message naming it. The whole API layer (T002, T016-T031)
> is untouched.

- [ ] T004 [P] [US1] pgTAP (write first, FAIL) `supabase/tests/400_review_settings.sql`:
      `tenants.auto_approve_enabled` defaults false, `auto_approve_dimensions` defaults empty,
      `ai_confidence_threshold` nullable with the 0–1 CHECK; `companies.archived_at` null by
      default and **withheld from every client write grant**; an Owner-path setting write works
      through the definer helper only. (Claude Code)
- [x] T005 Migration `0023_review_tenant_settings.sql`: the three tenant settings + the
      `companies.archived_at` flag per `data-model.md` §2, with grants withholding both from
      clients. (Claude Code)
- [ ] T006 [P] [US1] pgTAP (write first, FAIL) `supabase/tests/410_review_tables.sql`: both new
      tables' columns, the nine house rules, four policies with writes denied outright and reads
      for Owner/Admin/Analyst, the `entity_type` CHECK, and **no client write grant**. (Claude Code)
- [x] T007 Migration `0024_review_tables.sql`: `record_reviews` and `record_history` per
      `data-model.md` §3–§4. (Claude Code)
- [x] T008 [P] [US1] pgTAP (write first, FAIL) `supabase/tests/420_transition_matrix.sql`:
      **table-driven over the §7 matrix** — every legal pair succeeds with its review + audit
      entries in the same transaction, every illegal pair raises `P0011`, a return to `draft` is
      always illegal, unknown and cross-tenant ids are indistinguishable from `not_found`.
      (Claude Code)
- [ ] T009 [P] [US1] pgTAP (write first, FAIL) `supabase/tests/430_self_approval_scope.sql`: the
      self-approval ban for Owner, Admin and Analyst on first submission **and** after
      resubmission (ban vs the resubmitter); a Field Supervisor in scope can request a correction
      but can never approve, in or out of scope; a submitted field observation cannot be edited or
      deleted by its submitter; a direct client `review_state` update is refused by the immutability
      trigger; in-review rows cannot be edited or deleted by any client path. (Claude Code)
- [x] T010 Migration `0025_review_transition.sql`: `app.transition_record(...)` (§3 of
      `contracts/sql-interface.md`), `app.edit_approved_record(...)` (§5), `app.try_auto_approve(...)`
      (FR-011's mechanism: no-op unless the tenant enabled it, the record is `ai`, its confidence is
      at or above the tenant threshold and its dimension is listed; approves with a system-attributed
      entry) — and, **in the same migration**, the drop of spec `004`'s draft-only guard from every
      reviewable dimension plus the attach of `tg_review_state_immutable` and
      `tg_reviewed_row_lock` per dimension (research R2: no window where the column is client-
      writable). (Claude Code)
- [x] T011 [P] [US2] pgTAP (write first, FAIL) `supabase/tests/440_approved_views.sql`: the purity
      sweep (US11-style) — one record per dimension in every pending state plus an approved record
      on an archived company; every approved view returns exactly the approved, non-archived set;
      archived resolution per research R4's chains; **immediate visibility**: under `reopen_review`
      the record leaves the view in the same transaction as the edit, and returns only on
      re-approval by another person; conversion dates per R5 (a mid-period rate change yields
      different conversions per record date; unconvertible prices are absent, never zeroed).
      (Claude Code)
- [x] T012 Migration `0026_review_views.sql`: the eleven approved views + `v_prices_base_currency`
      per `data-model.md` §5. (Claude Code)
- [x] T013 [P] [US5] pgTAP (write first, FAIL) `supabase/tests/450_queue_view.sql`: the queue view
      exposes exactly the pending population across the eleven dimensions with provenance and
      confidence, contains no approved row, and is readable by the queue's role set. (Claude Code)
- [x] T014 Migration `0027_review_queue_view.sql`: `v_review_queue` per `contracts/sql-interface.md`
      §7. (Claude Code)
- [ ] T015 [P] [US4] pgTAP (write first, FAIL) `supabase/tests/460_auto_approval.sql`: off by
      default (a high-confidence AI record waits); Owner-enabled (via the settings write path) → an
      AI record above the threshold on a listed dimension is approved with `actor_type = 'system'`;
      a field observation and a manual entry are never auto-approved; a non-listed dimension is
      never auto-approved; the enabling is audited. (Claude Code)

**Checkpoint**: the lifecycle exists and is proven at the data layer; `pnpm db:reset` applies clean
and the pgTAP suite is green.

---

## Phase 3: User Story 1 — A reviewer approves through the one lifecycle (Priority: P1)

### Tests (write first, confirm failing)

- [ ] T016 [P] [US1] pytest `apps/api/tests/contract/test_review_transition.py`: the transition
      route's three outcomes per `contracts/http-api.md` — success shape, refused-with-slug,
      not-found indistinctness. (Nemotron)
- [ ] T017 [P] [US1] pytest `apps/api/tests/integration/test_review_roles.py`: role refusals per the
      §7 matrix over the route, including the Field-Supervisor correction-only path. (Nemotron)

### Implementation

- [ ] T018 [US1] `packages/py-core/src/py_core/domain/reviews.py`: the lifecycle matrix and the
      two approved-edit policies as value objects; the submitter/last-editor derivation per
      research R1. (Qwen Code)
- [ ] T019 [US1] `packages/py-core/src/py_core/repositories/reviews.py`: the transition and
      queue repositories over `app.transition_record` / `v_review_queue`. (Qwen Code)
- [ ] T020 [US1] `apps/api/src/api/routers/reviews.py`: `POST /reviews/{dimension}/{id}/transition`
      with the problem mapping of `contracts/http-api.md`; register the router. (Qwen Code)

---

## Phase 4: User Story 2 — Only approved data reaches a figure (Priority: P1)

The database half of this story is T011/T012; the API half is consumed by spec `010` (no routes of
its own here beyond the shared GETs). Nothing to build beyond T012 — the story's pytest proof lands
with spec `010`'s aggregates. **No task**; the checkpoint records the dependency hand-off.

---

## Phase 5: User Story 3 — The two approved-edit policies (Priority: P1)

### Tests (write first, confirm failing)

- [ ] T021 [P] [US3] pytest `apps/api/tests/integration/test_approved_edit_policies.py`: both
      policies over `PATCH`, the Analyst refusal under `allow_with_audit`, the mandatory reason,
      and the immediate view visibility change (asserted through the approved views).
      (Nemotron)

### Implementation

- [ ] T022 [US3] Extend the spec `004` `PATCH`/`DELETE` dimension routes: approved targets route
      through `app.edit_approved_record` (policy applied, reason mandatory) and approved deletions
      require Owner/Admin with a mandatory reason — per `contracts/http-api.md`. (Qwen Code)

---

## Phase 6: User Story 4 — Auto-approval as a tenant decision (Priority: P2)

The database half is T015 (`app.try_auto_approve`); the settings half is the API:

- [ ] T023 [P] [US4] pytest `apps/api/tests/integration/test_auto_approval_settings.py`: Owner-only
      settings change (audited), Admin refused, defaults untouched on a fresh tenant.
      (Nemotron)
- [ ] T024 [US4] Extend `PATCH /tenant` with the three auto-approval fields (Owner-only, audited as
      their own action) per `contracts/http-api.md`. (Qwen Code)

---

## Phase 7: User Story 5 — The queue and bulk approval (Priority: P2)

### Tests (write first, confirm failing)

- [ ] T025 [P] [US5] pytest `apps/api/tests/contract/test_review_queue.py`: the queue route's role
      gate (Viewer/Field-Supervisor refused), filters, and the normalised item shape.
      (Nemotron)
- [ ] T026 [P] [US5] pytest `apps/api/tests/integration/test_bulk_approval.py`: ten AI records above
      a floor approved with per-record entries; the field observation untouched. (Nemotron)

### Implementation

- [ ] T027 [US5] `GET /reviews` and `POST /reviews/bulk-approve` in the reviews router: bulk approval
      loops over `app.transition_record` per record (research R6 — never a separate bulk writer).
      (Qwen Code)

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
- [x] T033 Narrow `<table>_select` on `companies`, `products`, `prices` and `signals` in a **new**
      forward-only migration (`0016`-`0019` are not edited): a non-writer sees approved rows only,
      writers (`owner`, `admin`, `analyst`) keep full visibility so the queue and the transition
      function still work. Reviewers preview pending data through the queue surface, never by a
      widened base-table read (`spec.md` assumption 1)
- [x] T034 Re-run `npm run db:verify` and confirm `280`, `310` and the `v_approved_*` tests are all
      green together -- the views are `security_invoker`, so narrowing the base policy narrows the
      views too, and any view test that assumed a wider base read must be reconciled here

---

## Phase 8: Polish

- [ ] T028 [P] Walk `quickstart.md` V1–V7 against a fresh `pnpm db:reset` and record the results
- [ ] T029 Run `npm run db:check` and `pnpm db:verify`; confirm the full pgTAP suite is green
      including the transition-matrix sweep's zero-invalid result
- [ ] T030 Mark the review routes `draft` in the OpenAPI document and record in
      `contracts/CHANGELOG.md` why they are not stable yet
- [ ] T031 Run `/speckit-analyze` and resolve every CRITICAL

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
