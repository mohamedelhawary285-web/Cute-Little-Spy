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
      (Nemotron) — **the file exists but does NOT cover this task (verified 2026-12-12).**
      `apps/api/tests/integration/test_approved_edit_policies.py` holds exactly one test,
      `test_review_state_cannot_be_flipped_by_client_role`, which exercises the immutability
      trigger — T009's subject, not this one. **A second test is still needed** for the two
      approved-edit policies over `PATCH`, the Analyst refusal under `allow_with_audit`, the
      mandatory reason, and the view-visibility change. It cannot be written until
      `app.edit_approved_record` exists (T035)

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
- [x] T029 Run `npm run db:check` and `pnpm db:verify`; confirm the full pgTAP suite is green
      including the transition-matrix sweep's zero-invalid result — **Ticked 2026-12-14 on
      evidence:** `scripts/check_migrations.py --base origin/main` OK (48 migrations,
      forward-only); CI on `main` @ `17647ee` green (`supabase db reset` + pgTAP from empty); local
      `pnpm db:test` 43 files / 679 tests PASS, `420_transition_matrix.sql` included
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
