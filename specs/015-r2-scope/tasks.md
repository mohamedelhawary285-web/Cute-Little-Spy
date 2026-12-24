# Tasks: R2 Scope — MVP Completion

**Input**: Design documents from `/specs/015-r2-scope/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: Required by Constitution III. Write each test task first and see it fail.

**Authorship**: See [Roles, skills and job rules](#roles-skills-and-job-rules). Each phase then has its own **Who does what** table.

**Format**: `[ID] [P?] [Story?] Description`. `[P]` means different files and no dependency on an unfinished task. Migration tasks are never `[P]`: their numbers are ordered.

**Scope**: US1, US2, US3, US6, US7 and US9. US4, US5, US8, US10 and US11 are deferred (`plan.md`, Story Status) and have no tasks here.

---

## Roles, skills and job rules

**The implementer model writes the code. Claude Code reviews and fixes it.** The product owner decided this on 2026-12-22 and chooses the model for each task. A **role** is the agent file whose job rules the writer reads before starting.

> **T080 is done.** Constitution 2.0.0 lets the implementer model draft database and authorization code. Each such task still needs a failing test from Claude Code first.

### Who writes what

| Who | Writes |
|---|---|
| **Implementer model** (chosen per task, run in OpenCode) | Migrations, policies, API code, contracts, screens, and all other pytest, Vitest and Playwright tests |
| **Claude Code** | The pgTAP tests in `supabase/tests/**`, before the SQL exists; **every test of a role or tenant check**, in the API and on pages, before the check exists; task files; decision records; `docs/architecture/**`; package manifests, lockfiles and `next.config.mjs`; and fixes to any implementer work |

The model may run in the **cloud** (D61). It must never receive customer data, sample files, exports from a hosted database, `.env` files or secrets. Record the model used in each task file.

### Roles (`.opencode/agents/`)

| Role | Use it for | Job rules that matter most here |
|---|---|---|
| `system-design` | New tables and policies | `tenant_id` on every table; composite foreign keys; exact `numeric` money |
| `senior-database-engineer` | Migrations and aggregates | Forward-only; four policies per table; copy the newest existing pattern; never edit a test to make it pass |
| `senior-api-engineer` | Schemas and contracts | Absent and null are different; additive changes only; test the route's real output, not the model |
| `senior-backend-developer` | Routes and repositories | Follow the contract; no blocking calls; specific errors only |
| `senior-frontend-developer` | Screens, charts, map | Server components by default; design tokens only; logical CSS; both languages; Next.js 16 rules |
| `senior-ui-ux-designer` | Checking a screen before it is built | Every state defined; never colour alone; WCAG AA |
| `senior-qa-automation-engineer` | pytest, Vitest, Playwright | Isolated and repeatable; no `sleep`; cover empty, error and forbidden cases |
| `senior-system-architect` | The map decision record | At least two options, with consequences |
| `senior-devops-security-engineer` | Map file and hosting | No secrets in files; least privilege; a rollback plan |
| `reviewer` | Extra read-only pass on SQL | Row-level security and PostGIS queries |

### Skills (`.claude/skills/`)

| Skill | When |
|---|---|
| `speckit-analyze` | Once, before any code |
| `speckit-implement` | The implementer runs it in OpenCode as `/speckit.implement`, one phase at a time and only for its own tasks. Run in Claude Code, it would make Claude Code the writer |
| `browser` | During review, to look at each finished screen in English and Arabic, light and dark |
| `verification-quality` | Optional: only its `analyze diff --risk` and `analyze complexity` commands. The rest of that file describes features that do not exist |
| `speckit-converge` | Once, at the end (T075) |

### Rules for every task

1. **Task file first.** Claude Code writes `specs/015-r2-scope/tasks/<ID>.md` with the goal, files, interface and test.
2. **Tests first.** The test exists and fails before the code is written. Claude Code checks the implementer's tests before the code starts, so one model cannot repeat its own mistake in both.
   - **Role and tenant tests are Claude Code's** (constitution Principle IX): who is allowed or refused, and ids from another tenant. This covers API routes and the role refusal on each new page. When a task mixes these with other tests, Claude Code writes its part first and the implementer adds the rest.
   - The implementer never edits those tests. If one looks wrong, it reports it.
3. **The implementer never edits `supabase/tests/**`.** If a pgTAP test looks wrong, it reports it.
4. **One writer at a time** in a worktree. Run tasks one after another; Claude Code starts fixing only after the implementer has stopped.
5. **Review, then fix.** Every change passes `/sparc:reviewer`, then Claude Code checks it against the spec. Claude Code fixes what it finds and runs the tests again. Database changes also get the `reviewer` role.
6. **Database changes are read line by line**: policies, grants, `security definer` functions, and guards lost when a function is replaced.
7. **Design first.** Screens follow `contracts/ui-contract.md` and an approved Claude Design. No assistant invents visual design.
8. **Tick a task only** after Claude Code has checked the named file, function and test on disk.
9. **No commit, push or upload** without the product owner's request.

### Where a role file conflicts with this repository

The repository rule wins:

| Role file says | Do this instead |
|---|---|
| `senior-frontend-developer`: every change updates the screen before the server answers | Not for approvals or ownership transfer. Wait for the server |
| `senior-frontend-developer`: use React Query and Zustand | Neither is installed. Use the existing patterns; add no package |

### Not used for this feature

- `fullstack-dev`: works across layers, so its changes are hard to review one layer at a time.
- `code-clean`: installs a tool and refactors the whole repository.
- `senior-ai-data-engineer`: no AI work until US4 and US11 are unblocked. `product-manager`: the spec is finished.
- `.claude/agents/consensus/*` and `swarm/*`: built for distributed systems and large agent swarms. `performance-benchmarker` measures consensus protocols, not SQL.
- `.claude/agents/sparc/*` and `core/planner`: spec-kit already covers these steps.
- `tdd-london-swarm`: relies on mocks, but isolation must be tested on a real database.
- AgentDB, ReasoningBank, LoRA, vector and solver skills: unrelated to these tasks.

---

## Phase 1: Setup

**Who does what**

| Tasks | Written by | Role |
|---|---|---|
| T001–T003, T080, T088 | Claude Code | None; bookkeeping and decision records |

**Skill**: `speckit-analyze` before T004.

- [x] T001 Run `pnpm run db:check` (exit 2 is not a pass) and confirm `0058` is still the next free number; if not, renumber the Migration Sequence in `specs/015-r2-scope/plan.md` — **Ticked 2026-12-23 on evidence:** `pnpm run db:check` exits 0 ("Migration guard OK -- 57 migration(s) in supabase/migrations, forward-only against origin/main"); the highest file is `0057_postgis_schema_guard.sql`, so **0058 is still free** and `plan.md`'s Migration Sequence needs no renumbering.
- [x] T002 [P] Record the 2026-12-22 product-owner decisions (segment is a product category, price-band rule, self-hosted map, existing revenue is estimated, Field Supervisors cannot read sales estimates, campaigns or promotions) and the 2026-12-23 decision (category-filtered revenue counts only that category's product rows) with new decision IDs in `docs/open-items.md`, and update action A28 to point to this spec — **Ticked 2026-12-23 on evidence:** `docs/open-items.md` §1 now carries **D62-D67** (segment = product category; the 80/120 price bands; self-hosted PMTiles map; existing revenue is estimated; Field Supervisors cannot read sales estimates, campaigns or promotions; category-filtered revenue counts only that category's product rows) and **A28** now points to spec 015 and T012.
- [x] T003 [P] Update the old task references (T001, T026, T027, T051, T061) in `docs/decisions/0015-recharts-for-spec-015.md` to this file's chart tasks T046 and T056 — **Ticked 2026-12-23 on evidence:** `docs/decisions/0015-recharts-for-spec-015.md` now cites this file's chart tasks **T046 and T056** in both places that named the pre-replan T001/T026/T027/T051/T061.
- [x] T088 [P] Add sales estimates, campaigns and promotions to the matrix in `docs/architecture/roles-and-permissions.md`, with no access for Field Supervisors — **Ticked 2026-12-23 on evidence:** `docs/architecture/roles-and-permissions.md` §2 gains the row **Sales estimates, campaigns and promotions** -- `R C U D` for Owner/Admin/Analyst, `R` for Viewer, and **`--` for Field Supervisor** -- matching FR-003 and D66.
- [x] T080 Amend Principle IX in `.specify/memory/constitution.md`, with a version bump and a decision record in `docs/decisions/0017-implementer-drafts-database-code.md`: the implementer model may draft database and authorization code; Claude Code still writes pgTAP and reviews and fixes every change; the model may run in the cloud with limits on data. Update `docs/ai-dev-workflow.md` and actions A7, A15 and A16 in `docs/open-items.md` to match. Done 2026-12-22: PR #22, merged as `bced25b`

---

## Phase 2: Foundational (blocks every story)

**Purpose**: Categories, period labels, segment shares, and paging of the drill-through lists.

**Who does what**

| Tasks | Written by | Role |
|---|---|---|
| T004–T006 pgTAP | Claude Code | `system-design`, `senior-database-engineer` |
| T007 | Claude Code | `senior-qa-automation-engineer` |
| T008, tests in T014, T018 and T019 | Implementer model | `senior-qa-automation-engineer` |
| T009–T012 migrations | Implementer model | `system-design`, `senior-database-engineer`, then `reviewer` |
| T013, T016, T020 | Implementer model | `senior-api-engineer` |
| T014 | Implementer model | `senior-api-engineer`, `senior-backend-developer` |
| T015 | Implementer model | `senior-backend-developer` |
| T017, T018 code | Implementer model | `senior-backend-developer` |
| T019 | Implementer model | `senior-frontend-developer` |

**Skills**: `speckit-implement` to write; `browser` to review T019.

### Tests

- [x] T004 [P] pgTAP in `supabase/tests/500_product_categories.sql`: spelling variants share one category (V1), backfill, no client writes, tenant isolation, a Viewer does not see a category used only by unapproved products **Ticked 2026-12-23 on evidence:** `supabase/tests/500_product_categories.sql`, 25 assertions, PASS (`pnpm exec supabase test db`). V1 (three spellings share one category named 'Snacks'), the backfill invariant, no client writes, tenant isolation, and the Viewer approved-product rule.
- [x] T005 [P] pgTAP in `supabase/tests/505_period_labels.sql`: valid and invalid labels, unchanged old values still move through review, `app.period_label_range` results **Ticked 2026-12-23 on evidence:** `supabase/tests/505_period_labels.sql`, 18 assertions, PASS. Valid and invalid labels on market_share and revenue, a legacy label still moving through review, and `app.period_label_range`.
- [x] T006 [P] pgTAP in `supabase/tests/510_market_share_segment.sql`: category only with a company subject, overall and segment shares never mix, category filter narrows prices, features and products in the comparison, largest segment and its fallback, a Viewer sees a category used only by an approved share but not one used only by an unapproved share **Ticked 2026-12-23 on evidence:** `supabase/tests/510_market_share_segment.sql`, 21 assertions, PASS. A segment needs a company subject; overall and segment shares never mix; `product_category_id` narrows prices, features and products; largest segment, fallback and the `overall` label; a Viewer sees a category used only by an approved share.
- [x] T007 [P] Integration tests in `apps/api/tests/integration/test_product_categories.py`: list by role, unknown or foreign `product_category_id` is 404 on both existing analysis routes, a share created with `category` text resolves to the category, an unused category is not listed **Ticked 2026-12-23 on evidence:** `apps/api/tests/integration/test_product_categories.py`, 5 cases, PASS (`uv run pytest`). List by every member role, unknown and foreign category 404 on both analysis routes, a share created with `category` text resolves, an unused category is hidden.
- [x] T008 [P] Integration tests in `apps/api/tests/integration/test_drillthrough_paging.py`: `/prices` and `/locations` page without gaps or repeats, and `total` stays the full count **Ticked 2026-12-23 on evidence:** `apps/api/tests/integration/test_drillthrough_paging.py`, 5 tests, PASS. `/prices` and `/locations` page by keyset with no gap or repeat and a constant `total`; a malformed cursor is `validation_failed`.

### Implementation

- [x] T009 Create `supabase/migrations/0058_r2_enum_values.sql` with the types and values of `data-model.md` §2, except the `app.reviewable_dimension` additions **Ticked 2026-12-23 on evidence:** `supabase/migrations/0058_r2_enum_values.sql`; applied by `pnpm run db:verify` (64 files / 1045 pgTAP tests, PASS). The three enum types plus the six view-kind and three dimension values; `app.reviewable_dimension` is deliberately left to 0063/0064.
- [x] T010 Create `supabase/migrations/0059_product_categories.sql`: the table with `data-model.md` `ProductCategory.name` and `ProductCategory.match_key`, `products.category_id` per `data-model.md` `Product.category_id`, `app.category_key`, `app.tg_product_category_sync`, `app.resolve_product_category`, the backfill and the policies. For the backfill only, disable `tg_products_updated_at` and `tg_products_audit` in the same transaction, and prove that row count, `review_state` and `updated_at` do not change **Ticked 2026-12-23 on evidence:** `supabase/migrations/0059_product_categories.sql`; `pnpm run db:verify` PASS. The table, `app.category_key`, the sync trigger, `app.resolve_product_category`, the backfill (with its in-transaction proof that row count, review_state and updated_at do not change), policies and grants; `v_approved_products` recreated so the new column reaches the approved view.
- [x] T011 Create `supabase/migrations/0060_period_labels.sql`: `app.period_label_range`, `app.tg_period_label_valid`, attached to `market_share` and `revenue` per `data-model.md` `MarketShare.period` and `data-model.md` `Revenue.period` **Ticked 2026-12-23 on evidence:** `supabase/migrations/0060_period_labels.sql`; `pnpm run db:verify` PASS. `app.period_label_range`, `app.tg_period_label_valid` attached to market_share and revenue, unchanged legacy values exempt.
- [x] T012 Create `supabase/migrations/0061_market_share_segment.sql`: the column of `data-model.md` `MarketShare.category_id`, and replacements of `app.analysis_comparison` and `app.analysis_executive` per `contracts/sql-interface.md` §2. Extend the Viewer rule on `product_categories` to approved shares (`data-model.md` §3). Delete the saved `comparison` and `executive_dashboard` snapshots in the same file. Before review, prove it once on a local database that already holds such snapshots: apply `0061` with `supabase migration up` and confirm that none remain **Ticked 2026-12-23 on evidence:** `supabase/migrations/0061_market_share_segment.sql`; `pnpm run db:verify` PASS. `market_share.category_id` (composite FK + `market_share_category_subject_chk`), the Viewer rule extended to approved shares, and `app.analysis_comparison` / `app.analysis_executive` / `app.analysis_dep_pairs` / `app.analysis_compute` replaced. Proved once on a local database holding one snapshot of each kind: after `supabase migration up` applied 0061, `comparison` and `executive_dashboard` were gone and `price_positioning` survived.
- [x] T013 Map the new constraint names to the slugs of `contracts/http-api.md` §6 in `apps/api/src/api/problems.py` **Ticked 2026-12-23 on evidence:** `apps/api/src/api/problems.py` maps the five §4 slugs by constraint name (`*_period_label_chk`, `*_dates_chk`, `*_same_company_*` on 23503/23514, `sales_estimates_detail_chk`, `market_share_category_subject_chk`), with titles and en/ar details; `apps/api/tests/unit/test_sqlstate_mapping.py` 16 PASS.
- [x] T014 Add `category_id` and `category` to products and market share in `packages/py-core/src/py_core/domain/market_data.py`, `packages/py-core/src/py_core/services/market_data_service.py` and `apps/api/src/api/schemas/market_data.py`; unit tests first in `apps/api/tests/unit/test_market_data_core.py` **Ticked 2026-12-23 on evidence:** `packages/py-core/src/py_core/domain/market_data.py` (`request_only`, `server_managed`, the category columns), `.../services/market_data_service.py` (category resolution) and `apps/api/src/api/schemas/market_data.py`; unit tests in `apps/api/tests/unit/test_market_data_core.py` PASS.
- [x] T015 [P] Add `GET /product-categories` in `apps/api/src/api/routers/categories.py` and register it in `apps/api/src/api/main.py` **Ticked 2026-12-23 on evidence:** `apps/api/src/api/routers/categories.py` (`GET /product-categories`, registered in `apps/api/src/api/main.py`, `stable`), in-use filter plus cursor paging; covered by T007's tests (every member role, unused hidden).
- [x] T016 Validate `product_category_id` against the tenant in `_assert_filters_in_tenant` in `apps/api/src/api/routers/analysis.py` **Ticked 2026-12-23 on evidence:** `_assert_filters_in_tenant` in `apps/api/src/api/routers/analysis.py` now 404s an unknown or foreign `product_category_id` on both existing analysis routes; T007's two parametrized cases PASS.
- [x] T017 Add `limit`, `cursor`, `category_id` and `product_id` to `/prices`, and `limit` and `cursor` to `/locations`, in `apps/api/src/api/routers/market_data.py`; mark A30 done in `docs/open-items.md` once T008 passes **Ticked 2026-12-23 on evidence:** `apps/api/src/api/routers/market_data.py`: `/prices` gains `limit`, `cursor`, `category_id`, `product_id` (and the §3 extras), `/locations` gains `limit`, `cursor`; both always return `total` beside the page. A30 marked DONE in `docs/open-items.md`. T008 PASS.
- [x] T018 Add `approved_only`, `total` and the filters of `contracts/http-api.md` §3 to the generic lists in `packages/py-core/src/py_core/repositories/market_data.py` and `apps/api/src/api/routers/records.py`, including `in_force_on`, `convertible`, `latest`, `has_coordinates` and `uncategorised` (the `/prices` and `/locations` ones in `apps/api/src/api/routers/market_data.py`). Leave the `/revenue` filters to T028 and the `/reviews` period filter to T045, because their columns do not exist yet. Tests in `apps/api/tests/integration/test_drillthrough_counts.py` **Ticked 2026-12-23 on evidence:** `packages/py-core/src/py_core/repositories/market_data.py` (`count`, flag templates, category/name/overall/latest filters) and `apps/api/src/api/routers/records.py` (`approved_only` adds `total`); `test_drillthrough_counts.py::test_generic_lists_accept_the_r2_filters_and_add_total` PASS.
- [x] T019 Show the category control from live data in `apps/web/src/components/analysis/comparison-filters.tsx`, and the segment name on the dashboard share tile in `apps/web/app/[locale]/app/page.tsx`, with strings in `apps/web/messages/en.json` and `apps/web/messages/ar.json`; Vitest tests first in `apps/web/src/components/analysis/__tests__/comparison-filters.test.tsx`. Do T020 first, because this screen calls `GET /product-categories` **Ticked 2026-12-23 on evidence:** `apps/web/src/components/analysis/__tests__/comparison-filters.test.tsx` (category control), the live category list wired in `apps/web/app/[locale]/app/comparison/page.tsx` and `apps/web/app/[locale]/app/page.tsx`, and the dashboard share tile's segment/overall note; `ownShareOverall` in `en.json` and `ar.json`. `pnpm test` 39 PASS, `pnpm lint` and `pnpm typecheck` clean.
- [x] T020 Regenerate `contracts/openapi.foundation.json` and the client with `pnpm gen:client`, and add an entry to `contracts/CHANGELOG.md`. Once this story's API and database tests pass, mark its new operations `stable` in the route decorator and `contracts/stable.txt`, regenerate the contract, and add a `contracts/CHANGELOG.md` entry. No screen calls them before this **Ticked 2026-12-23 on evidence:** `pnpm gen:client` regenerated `contracts/openapi.foundation.json` and `packages/api-client` (92 operations, 71 schemas); a second run produced no diff (sha256 `BD138220A7C9DF9492675EF39ECB95AC321C264FB94947C61CB7482FA0B0C04A` of `packages/api-client/src/index.ts`). `GET /product-categories` is marked `stable` in the route decorator and in `contracts/stable.txt`, and `contracts/CHANGELOG.md` carries the 2026-12-23 entry. `apps/api/tests/test_contract.py` PASS, including schemathesis over every stable operation.

**Checkpoint**: `pnpm run db:verify` and `uv run pytest apps/api` pass. V1 and V2 of `quickstart.md` work.

---

## Phase 3: User Story 1 — Sales and revenue (P1) 🎯 MVP

**Goal**: Record sales and revenue as reported, estimated or observed, and read them without mixing.

**Independent Test**: One reported and one estimated figure, approved by another user, appear as two labelled, sourced figures in base currency.

**Who does what**

| Tasks | Written by | Role |
|---|---|---|
| T021, T022 pgTAP | Claude Code | `system-design`, `senior-database-engineer` |
| Role and tenant tests in T023 and T024 | Claude Code | `senior-qa-automation-engineer` |
| T023, T024, tests in T027, T030 and T031 | Implementer model (the rest) | `senior-qa-automation-engineer` |
| T025, T026 migrations | Implementer model | `system-design`, `senior-database-engineer`, then `reviewer` |
| T027 | Implementer model | `senior-api-engineer`, `senior-backend-developer` |
| T028 | Implementer model | `senior-backend-developer` |
| T029 | Implementer model | `senior-api-engineer` |
| T082 design | Claude Code (brief), then the product owner approves the Claude Design | `senior-ui-ux-designer` |
| T030–T032 | Implementer model | `senior-ui-ux-designer` check, then `senior-frontend-developer` |

**Skills**: `speckit-implement` to write; `browser` to review T030–T032.

**Take most care with T025**: it switches off triggers on approved financial rows. Prove T021 on a copy with existing rows.

### Tests

- [x] T021 [P] [US1] pgTAP in `supabase/tests/520_revenue_company_basis.sql`: company-level rows, wrong product and company pair refused, existing rows become `estimated`, backfill leaves row count, `review_state` and `updated_at` unchanged, conversion at the period's last day, archived companies excluded — **Ticked 2026-12-23 on evidence:** `supabase/tests/520_revenue_company_basis.sql`, 21 assertions, PASS (`pnpm run db:verify`: 66 files / 1103 tests). Covers a company-level row in `v_approved_revenue` (the old view dropped it), the mismatched pair's named 23514, the cross-tenant product's 23503, `basis` default `estimated`, the backfill invariant, conversion at the period's last day (2.0, not February's 3.0), exclusion of a row with no rate, and archival. The migration's own DO block proves row count, `review_state` and `updated_at` unchanged. The backfill itself was run on a scratch database holding 1,400 existing rows, 200 of them approved: no value changed and no audit row was added.
- [x] T022 [P] [US1] pgTAP in `supabase/tests/525_sales_estimates.sql`: every constraint of `data-model.md` §5, isolation, Field Supervisor sees no rows, and each registration point of `contracts/sql-interface.md` §5 — **Ticked 2026-12-23 on evidence:** `supabase/tests/525_sales_estimates.sql`, 36 assertions, PASS (`pnpm run db:verify`). All §5 columns and required ones, the detail rule, both same-company keys (named `*_same_company_*`), value/units/currency/period refusals, the guards, tenant isolation, the Field Supervisor's empty read and refused write, the domain value, the queue branch, the approved view, base-currency conversion, four policies, grants without `review_state`, and the five provenance CHECKs.
- [x] T023 [P] [US1] Integration tests in `apps/api/tests/integration/test_sales_records.py`: role matrix including Field Supervisor 403 (V19), draft on creation, self-approval refused, filters, `/revenue` filtered by company returns both company-level and product rows, `POST /revenue` without `basis` still works, V4 — **Ticked 2026-12-23 on evidence:** `apps/api/tests/integration/test_sales_records.py`, 25 tests, `uv run pytest apps/api/tests/integration/test_sales_records.py` → 25 passed. Covers the role matrix with Field Supervisor 403 on `GET /sales-estimates` and `GET /sales-estimates/{id}` (revenue stays open to every role), draft on creation with a Viewer seeing approved rows only, the self-approval refusal (`409 self_approval_forbidden`), the basis/level/convertible/period/category/product/location filters, a company filter returning both company-level and product rows, `POST /revenue` without `basis` defaulting to `estimated`, V4 `period_label_invalid` on both tables, the sales detail rule and `company_mismatch`, and base amounts with the unconvertible count.
- [ ] T024 [P] [US1] Playwright tests in both languages in `apps/web/e2e/sales.spec.ts` for US1 scenarios 1–4, with fixtures in `apps/web/e2e/mock-api.mjs`, including a refused Field Supervisor — **BLOCKED 2026-12-23**: the sales screens it drives (T030–T032) wait on the product owner's Claude Design approval; a spec against pages that do not exist would leave the e2e gate red and test nothing.

### Implementation

- [x] T025 [US1] Create `supabase/migrations/0062_revenue_company_basis.sql` with `data-model.md` `Revenue.company_id`, `data-model.md` `Revenue.product_id` and `data-model.md` `Revenue.basis`; `app.tg_revenue_company`; the new `v_approved_revenue` and `v_revenue_base_currency`. For the backfill only, disable `tg_revenue_updated_at` and `tg_revenue_audit`, in the same transaction — **Ticked 2026-12-23 on evidence:** `supabase/migrations/0062_revenue_company_basis.sql`; `pnpm run db:verify` PASS (66 files / 1103 pgTAP tests). The two columns (`company_id` required after the backfill, `basis` default `estimated`), `product_id` nullable, the composite FK to companies, the invoker trigger that fills or checks the company, the redefined `v_approved_revenue` (joins the company directly) and `v_revenue_base_currency`; the backfill disables only `tg_revenue_updated_at` and `tg_revenue_audit` and proves row count, `review_state` and `updated_at` unchanged inside the transaction.
- [x] T026 [US1] Create `supabase/migrations/0063_sales_estimates.sql` with `data-model.md` `SalesEstimate.company_id`, `data-model.md` `SalesEstimate.product_id`, `data-model.md` `SalesEstimate.location_id`, `data-model.md` `SalesEstimate.period`, `data-model.md` `SalesEstimate.value`, `data-model.md` `SalesEstimate.currency`, `data-model.md` `SalesEstimate.units` and `data-model.md` `SalesEstimate.basis`; the same-company keys on `products` and `locations`; both views; and full review registration — **Ticked 2026-12-23 on evidence:** `supabase/migrations/0063_sales_estimates.sql`; `pnpm run db:verify` PASS. The table with all §5 constraints, the `(tenant, company, id)` keys on products and locations, the extended `app.reviewable_dimension` (the tenants CHECK is re-added around it), the four guards plus the period-label trigger, the Field-Supervisor-refusing select policy, four policies and grants without `review_state`, `v_approved_sales_estimates`, `v_sales_base_currency`, the `v_review_queue` branch, and the parent guard on locations the 490 drift assertion requires.
- [x] T027 [US1] Update revenue and register `sales-estimates` in `packages/py-core/src/py_core/domain/market_data.py`, `packages/py-core/src/py_core/domain/reviews.py` and `apps/api/src/api/schemas/market_data.py`; unit tests first in `apps/api/tests/unit/test_market_data_core.py`
- [x] T028 [US1] Add base amounts and the not-converted count to the approved revenue and sales lists, and the `category_id`, `basis`, `level`, `convertible` and period filters to `/revenue`. Change its `company_id` filter to use `revenue.company_id`; today it goes through the product and would miss company-level rows. All in `packages/py-core/src/py_core/repositories/market_data.py`
- [x] T029 [US1] Regenerate `contracts/openapi.foundation.json` and the client, and add an entry to `contracts/CHANGELOG.md`. Once this story's API and database tests pass, mark its new operations `stable` in the route decorator and `contracts/stable.txt`, regenerate the contract, and add a `contracts/CHANGELOG.md` entry. No screen calls them before this
- [x] T082 [US1] Prepare the Claude Design for the company header, sales page and form per `contracts/ui-contract.md`: English and Arabic, light and dark, with empty, error, conflict and refused states. The product owner approves it before T030 starts — **Ticked 2026-12-23 on evidence:** `specs/015-r2-scope/design/T082-us1-sales-brief.md` exists and covers the three screens, both kinds of record (revenue and sales estimates), every list/form state, both languages, both themes, accessibility and the list of what the product owner approves. The Claude Design itself is NOT approved; T030–T032 stay blocked until it is.
- [ ] T030 [P] [US1] Build the add and edit form in `apps/web/src/components/records/sales-form.tsx` with a Vitest test in `apps/web/src/components/records/__tests__/sales-form.test.tsx` — **BLOCKED 2026-12-23**: no approved Claude Design exists for these screens (`docs/design/` holds only P0 documents; the brief is T082's). No assistant invents visual design.
- [ ] T031 [US1] Build the company header with switcher and tabs in `apps/web/app/[locale]/app/competitors/[id]/layout.tsx`; Vitest test first in `apps/web/src/components/records/__tests__/company-header.test.tsx` for `apps/web/src/components/records/company-header.tsx` — **BLOCKED 2026-12-23**: same design approval as T030.
- [ ] T032 [US1] Build the sales page per `contracts/ui-contract.md` §3 in `apps/web/app/[locale]/app/competitors/[id]/sales/page.tsx`, with strings in both message files — **BLOCKED 2026-12-23**: same design approval as T030.

**Checkpoint**: V3 and V4 work. US1 can be shown on its own.

---

## Phase 4: User Story 2 — Campaigns and promotions (P1)

**Goal**: Track what competitors promote, where and when.

**Independent Test**: A period filter returns exactly the campaigns and promotions whose dates overlap it.

**Who does what**

| Tasks | Written by | Role |
|---|---|---|
| T033 pgTAP | Claude Code | `system-design`, `senior-database-engineer` |
| Role and tenant tests in T034 and T035 | Claude Code | `senior-qa-automation-engineer` |
| T034, T035, tests in T037 and T039 | Implementer model (the rest) | `senior-qa-automation-engineer` |
| T036 migration | Implementer model | `system-design`, `senior-database-engineer`, then `reviewer` |
| T037 | Implementer model | `senior-api-engineer`, `senior-backend-developer` |
| T038 | Implementer model | `senior-api-engineer` |
| T083 design | Claude Code (brief), then the product owner approves the Claude Design | `senior-ui-ux-designer` |
| T039, T040 | Implementer model | `senior-ui-ux-designer` check, then `senior-frontend-developer` |

**Skills**: `speckit-implement` to write; `browser` to review T039 and T040.

### Tests

- [ ] T033 [P] [US2] pgTAP in `supabase/tests/530_campaigns_promotions.sql`: every constraint of `data-model.md` §6 and §7, cross-company references refused, referenced product or campaign not deletable, tenant deletion still works, Field Supervisor sees no rows, registration points
- [ ] T034 [P] [US2] Integration tests in `apps/api/tests/integration/test_campaign_records.py`: role matrix including Field Supervisor 403 (V19), overlap filter including open-ended dates, V5, V6
- [ ] T035 [P] [US2] Playwright tests in both languages in `apps/web/e2e/campaigns.spec.ts` for US2 scenarios 1–4, including a refused Field Supervisor

### Implementation

- [ ] T036 [US2] Create `supabase/migrations/0064_campaigns_promotions.sql` with full review registration and, for campaigns, `data-model.md` `Campaign.company_id`, `data-model.md` `Campaign.name`, `data-model.md` `Campaign.channel`, `data-model.md` `Campaign.objective`, `data-model.md` `Campaign.starts_on`, `data-model.md` `Campaign.ends_on`, `data-model.md` `Campaign.spend_estimate`, `data-model.md` `Campaign.currency` and `data-model.md` `Campaign.description`; for promotions, `data-model.md` `Promotion.company_id`, `data-model.md` `Promotion.campaign_id`, `data-model.md` `Promotion.product_id`, `data-model.md` `Promotion.region_id`, `data-model.md` `Promotion.location_id`, `data-model.md` `Promotion.title`, `data-model.md` `Promotion.mechanic`, `data-model.md` `Promotion.value`, `data-model.md` `Promotion.value_kind`, `data-model.md` `Promotion.currency`, `data-model.md` `Promotion.starts_on` and `data-model.md` `Promotion.ends_on`
- [ ] T037 [US2] Register `campaigns` and `promotions`, with the overlap filter, in `packages/py-core/src/py_core/domain/market_data.py`, `packages/py-core/src/py_core/domain/reviews.py`, `packages/py-core/src/py_core/repositories/market_data.py` and `apps/api/src/api/schemas/market_data.py`; unit tests first in `apps/api/tests/unit/test_market_data_core.py`
- [ ] T038 [US2] Regenerate `contracts/openapi.foundation.json` and the client, and add an entry to `contracts/CHANGELOG.md`. Once this story's API and database tests pass, mark its new operations `stable` in the route decorator and `contracts/stable.txt`, regenerate the contract, and add a `contracts/CHANGELOG.md` entry. No screen calls them before this
- [ ] T083 [US2] Prepare the Claude Design for the campaigns page and forms per `contracts/ui-contract.md`: English and Arabic, light and dark, with empty, error, conflict and refused states. The product owner approves it before T039 starts
- [ ] T039 [P] [US2] Build the forms in `apps/web/src/components/records/campaign-form.tsx` and `apps/web/src/components/records/promotion-form.tsx`, with Vitest tests in `apps/web/src/components/records/__tests__/campaign-forms.test.tsx`
- [ ] T040 [US2] Build the page in `apps/web/app/[locale]/app/competitors/[id]/campaigns/page.tsx`, with strings in both message files

**Checkpoint**: V5 and V6 work.

---

## Phase 5: User Story 3 — Price, share, trends and branch map (P1)

**Goal**: Four analysis views under one filter set, each figure open to its records.

**Independent Test**: Change one filter and all four views reflect it; drill-through counts match.

**Who does what**

| Tasks | Written by | Role |
|---|---|---|
| T041 pgTAP | Claude Code | `senior-database-engineer` (PostGIS distances) |
| Role and tenant tests in T042 and T043 | Claude Code | `senior-qa-automation-engineer` |
| T042, T043, tests in T046, T047 and T052, V11 check in T053 | Implementer model (the rest) | `senior-qa-automation-engineer` |
| T044 migration | Implementer model | `senior-database-engineer`, then `reviewer` |
| T045 | Implementer model | `senior-api-engineer`, `senior-backend-developer` |
| T084 design | Claude Code (brief), then the product owner approves the Claude Design | `senior-ui-ux-designer` |
| T046–T048 | Implementer model | `senior-ui-ux-designer` check, then `senior-frontend-developer` |
| T049 | Claude Code | `senior-system-architect` |
| T050 | Implementer model (test page), then Claude Code (`package.json`, lockfile) | `senior-frontend-developer` |
| T051 | Implementer model (script), then Claude Code (`infrastructure.md`) | `senior-devops-security-engineer` |
| T052 | Claude Code (`next.config.mjs`), then Implementer model (map) | `senior-devops-security-engineer`, `senior-frontend-developer` |
| T053 page | Implementer model | `senior-frontend-developer` |

**Skills**: `speckit-implement` to write; `browser` to review the charts and for Arabic labels on the map.

### Tests

- [ ] T041 [P] [US3] pgTAP in `supabase/tests/540_analysis_views_r2.sql`: figures against hand-computed values, approved-only for every state, both share conflicts, missing trend periods are null, undated reviews and unplaced periods counted, nearest branch, segment or overall share by filter, revenue conflicts (V18), category-filtered revenue uses only that category's product rows, no competitors (V17), suspended tenant refused, new triggers mark the right snapshots stale and leave others fresh, headcount and branch figures do not change with the category
- [ ] T042 [P] [US3] Integration tests in `apps/api/tests/integration/test_analysis_views_r2.py`: role matrix including Field Supervisor 403, cross-tenant ids, all three snapshot states, no competitors (V17), a review created with `reviewed_on` returns it, and every `records` value equal to the `total` its `drill` returns
- [ ] T043 [P] [US3] Playwright tests in both languages in `apps/web/e2e/analysis-views.spec.ts` for US3 scenarios 1–7, and each view is reached from the landing page in three interactions or fewer (SC-010)

### Backend

- [ ] T044 [US3] Create `supabase/migrations/0065_analysis_views_r2.sql`: `data-model.md` `Review.reviewed_on`; the price-positioning, market-share, trends and branch-map aggregates; and the new `app.analysis_dep_pairs`, `app.analysis_compute` and invalidation triggers per `contracts/sql-interface.md` §1–§3
- [ ] T045 [US3] Add the view kinds in `packages/py-core/src/py_core/repositories/analysis.py`, `reviewed_on` and its period filter in `packages/py-core/src/py_core/domain/market_data.py`, `reviewed_on` in the review request and response models in `apps/api/src/api/schemas/market_data.py`, the response models in `apps/api/src/api/schemas/analysis.py` and the four routes in `apps/api/src/api/routers/analysis.py`; then regenerate `contracts/openapi.foundation.json` and the client. Once this story's API and database tests pass, mark its new operations `stable` in the route decorator and `contracts/stable.txt`, regenerate the contract, and add a `contracts/CHANGELOG.md` entry. No screen calls them before this

### Charts

- [ ] T084 [US3] Prepare the Claude Design for the four analysis views and the map per `contracts/ui-contract.md`: English and Arabic, light and dark, with empty, error, conflict and refused states. The product owner approves it before T046 and T052 start
- [ ] T046 [P] [US3] Build `apps/web/src/components/analysis/price-range-chart.tsx`, `share-chart.tsx` and `trend-chart.tsx` in the same folder, with the direction and theme handling of `price-index-chart.tsx`, plus a shared `data-table-toggle.tsx`; Vitest tests in `apps/web/src/components/analysis/__tests__/r2-charts.test.tsx`
- [ ] T047 [US3] Build the shared tabs and filters in `apps/web/app/[locale]/app/analysis/layout.tsx`, and link to it from `apps/web/app/[locale]/app/page.tsx`; Vitest test first in `apps/web/src/components/analysis/__tests__/analysis-tabs.test.tsx` for `apps/web/src/components/analysis/analysis-tabs.tsx`
- [ ] T048 [US3] Build the pages `apps/web/app/[locale]/app/analysis/price-positioning/page.tsx`, `market-share/page.tsx` and `trends/page.tsx` in the same folder, with strings in both message files

### Map

- [ ] T049 [US3] Write the decision record for the self-hosted map file in `docs/decisions/0016-self-hosted-map-tiles.md`: Frankfurt location, area covered, update schedule, attribution and cost. The product owner approves it before T051
- [ ] T050 [US3] Prove the four packages of research R11 work together: a throwaway page with a small PMTiles file, Arabic labels, both themes and a production build. Record the result in `specs/015-r2-scope/research.md` R11, then pin exact versions in `apps/web/package.json`
- [ ] T051 [US3] Add `scripts/build_map_tiles.mjs` to extract the area and check its size and checksum, add the fonts, icons and Arabic plugin to `apps/web/public/map/` with their licences, and document the upload and the `NEXT_PUBLIC_MAP_TILES_URL` value for each environment in `docs/architecture/infrastructure.md`. The upload itself needs the product owner's approval
- [ ] T052 [US3] Build the map in `apps/web/src/components/map/branch-map.tsx` and `apps/web/src/components/map/map-style.ts`: shapes, clusters, density, token-based light and dark styles, inline-end controls, reduced motion, attribution. Allow only our own tile origin in `apps/web/next.config.mjs`, read from `NEXT_PUBLIC_MAP_TILES_URL`; Vitest tests first in `apps/web/src/components/map/__tests__/branch-map.test.tsx`
- [ ] T053 [US3] Build `apps/web/app/[locale]/app/analysis/map/page.tsx` with the distance table and the count of unplaced branches, loading the map only on this route; assert in `apps/web/e2e/analysis-views.spec.ts` that no request leaves our origins (V11)

**Checkpoint**: V7–V11 work.

---

## Phase 6: User Story 6 — Positioning map (P2)

**Goal**: Plot companies on two chosen measures.

**Independent Test**: Each plotted position equals the figure in its source view.

**Who does what**

| Tasks | Written by | Role |
|---|---|---|
| T054 pgTAP | Claude Code | `senior-database-engineer` |
| T055 | Claude Code: role and tenant tests. Then Implementer model: SQL, other tests, model and route, contract | `senior-database-engineer`, `senior-api-engineer`, `senior-qa-automation-engineer`, `senior-backend-developer` |
| T085 design | Claude Code (brief), then the product owner approves the Claude Design | `senior-ui-ux-designer` |
| Role test in T057 | Claude Code | `senior-qa-automation-engineer` |
| T056, T057 | Implementer model (the rest) | `senior-qa-automation-engineer`, `senior-frontend-developer` |

**Skills**: `speckit-implement` to write; `browser` to review T057.

- [ ] T054 [P] [US6] pgTAP in `supabase/tests/550_analysis_positioning.sql`: seven measures equal their source views, missing measures are null, reported before estimated, observed never used, segment or overall share by filter, category-filtered revenue uses only that category's product rows, conflicts give no value, headcount and branch figures do not change with the category, approved-only for every state, suspended tenant refused
- [ ] T055 [US6] Create `supabase/migrations/0066_analysis_positioning.sql` with `app.analysis_positioning_map` and its dependencies and dispatch; add the route in `apps/api/src/api/routers/analysis.py`, the model in `apps/api/src/api/schemas/analysis.py` and tests in `apps/api/tests/integration/test_analysis_positioning.py`, including every `records` value equal to its `drill` total; regenerate the contract and client. Tests cover every role and ids from another tenant. Once this story's API and database tests pass, mark its new operations `stable` in the route decorator and `contracts/stable.txt`, regenerate the contract, and add a `contracts/CHANGELOG.md` entry. No screen calls them before this
- [ ] T085 [US6] Prepare the Claude Design for the positioning map per `contracts/ui-contract.md`: English and Arabic, light and dark, with empty, error, conflict and refused states. The product owner approves it before T056 starts
- [ ] T056 [P] [US6] Build `apps/web/src/components/analysis/positioning-chart.tsx` with axis pickers that cannot choose the same measure twice; Vitest tests in `apps/web/src/components/analysis/__tests__/positioning-chart.test.tsx`
- [ ] T057 [US6] Build `apps/web/app/[locale]/app/analysis/positioning/page.tsx` with the list of companies not plotted, strings in both message files, and Playwright tests in both languages for US6 scenarios 1–4 in `apps/web/e2e/analysis-positioning.spec.ts`, including a refused Field Supervisor

**Checkpoint**: V12 works.

---

## Phase 7: User Story 9 — History and ownership (P2)

**Goal**: See who changed a record, and hand over ownership safely.

**Independent Test**: Two edits to a record appear in its history; a transfer changes both roles together.

**Who does what**

| Tasks | Written by | Role |
|---|---|---|
| T058 pgTAP | Claude Code | `senior-database-engineer` |
| T060 migration | Implementer model | `senior-database-engineer`, then `reviewer` |
| Role and tenant tests in T059 and T065 | Claude Code | `senior-qa-automation-engineer` |
| T059, tests in T064 and T065 | Implementer model (the rest) | `senior-qa-automation-engineer` |
| T061 | Claude Code (pytest and pgTAP) | `senior-qa-automation-engineer` |
| T062 | Implementer model | `senior-api-engineer`, `senior-backend-developer` |
| T086 design | Claude Code (brief), then the product owner approves the Claude Design | `senior-ui-ux-designer` |
| T063, T064 page, T065 strings | Implementer model | `senior-ui-ux-designer` check, then `senior-frontend-developer` |

**Skills**: `speckit-implement` to write; `browser` to review T063 and T064.

**Take most care with T060**: it changes who may approve a record. Run the built-in `/security-review` on it.

- [ ] T058 [P] [US9] pgTAP in `supabase/tests/560_draft_edit_history.sql`: a draft edit writes one version with the fixed reason of research R13, an approved edit still writes exactly one, version numbers stay in sequence, the last editor of a pending record cannot approve it (V14), no client can change history
- [ ] T059 [P] [US9] Integration tests in `apps/api/tests/integration/test_record_history.py`: role matrix, order, field changes, foreign record 404, erased person shown as erased
- [ ] T060 [US9] Create `supabase/migrations/0067_draft_edit_history.sql` with `app.tg_draft_edit_history` on every reviewable table
- [ ] T061 [US9] Fix any existing test that approves as the last editor of a pending record, in `apps/api/tests/integration/` and `supabase/tests/`, by using a second reviewer and never by weakening the assertion
- [ ] T062 [US9] Add `packages/py-core/src/py_core/repositories/history.py`, `apps/api/src/api/schemas/history.py` and `apps/api/src/api/routers/history.py` per `contracts/http-api.md` §5; register the router in `apps/api/src/api/main.py`; regenerate the contract and client. Once this story's API and database tests pass, mark its new operations `stable` in the route decorator and `contracts/stable.txt`, regenerate the contract, and add a `contracts/CHANGELOG.md` entry. No screen calls them before this
- [ ] T086 [US9] Prepare the Claude Design for the history and ownership pages per `contracts/ui-contract.md`: English and Arabic, light and dark, with empty, error, conflict and refused states. The product owner approves it before T063 starts
- [ ] T063 [US9] Build `apps/web/app/[locale]/app/records/[dimension]/[id]/history/page.tsx`, with links to it from the sales and campaigns pages. The route works for every reviewable dimension; other record types have no page to link from yet
- [ ] T064 [US9] Build `apps/web/app/[locale]/app/admin/ownership/page.tsx` and `apps/web/src/components/admin/ownership-form.tsx` with the confirmation step (Vitest tests first in `apps/web/src/components/admin/__tests__/ownership-form.test.tsx`), using the existing `POST /members/transfer-ownership`; extend `apps/api/tests/integration/test_ownership.py` with two simultaneous transfers (V15)
- [ ] T065 [US9] Add strings in both message files and Playwright tests in both languages for US9 scenarios 1–3 in `apps/web/e2e/accountability.spec.ts`, including a Viewer refused the history page and an Admin refused the ownership page

**Checkpoint**: V14 and V15 work. Monthly usage (scenario 4) stays blocked on spec `013`.

---

## Phase 8: User Story 7 — Gap list (P3)

**Goal**: Rank what competitors lack, and keep unknowns separate.

**Independent Test**: The four-feature case of V13.

**Who does what**

| Tasks | Written by | Role |
|---|---|---|
| T066 pgTAP | Claude Code | `senior-database-engineer` |
| T067 | Claude Code: role and tenant tests. Then Implementer model: SQL, other tests, model and route, contract | `senior-database-engineer`, `senior-api-engineer`, `senior-qa-automation-engineer`, `senior-backend-developer` |
| T087 design | Claude Code (brief), then the product owner approves the Claude Design | `senior-ui-ux-designer` |
| Role test in T068 | Claude Code | `senior-qa-automation-engineer` |
| T068 | Implementer model (the rest) | `senior-qa-automation-engineer`, `senior-frontend-developer` |

**Skills**: `speckit-implement` to write; `browser` to review T068.

- [ ] T066 [P] [US7] pgTAP in `supabase/tests/570_analysis_gaps.sql`: all four kinds and statuses of `data-model.md` §11, band edges at exactly 80% and 120%, ranking, no bands with one priced company, archived competitor excluded, a change to any competitor marks the snapshot stale, approved-only for every state, suspended tenant refused
- [ ] T067 [US7] Create `supabase/migrations/0068_analysis_gaps.sql` with `app.analysis_gaps`, tenant-wide dependencies and dispatch; add the route in `apps/api/src/api/routers/analysis.py`, the model in `apps/api/src/api/schemas/analysis.py` and tests in `apps/api/tests/integration/test_analysis_gaps.py`, including every `records` value equal to its `drill` total; regenerate the contract and client. Tests cover every role and ids from another tenant. Once this story's API and database tests pass, mark its new operations `stable` in the route decorator and `contracts/stable.txt`, regenerate the contract, and add a `contracts/CHANGELOG.md` entry. No screen calls them before this
- [ ] T087 [US7] Prepare the Claude Design for the gap list per `contracts/ui-contract.md`: English and Arabic, light and dark, with empty, error, conflict and refused states. The product owner approves it before T068 starts
- [ ] T068 [US7] Build `apps/web/app/[locale]/app/analysis/gaps/page.tsx` and `apps/web/src/components/analysis/gap-list.tsx` with both lists, the band rule and unknown competitors, strings in both message files, Vitest tests first in `apps/web/src/components/analysis/__tests__/gap-list.test.tsx`, and Playwright tests in both languages for US7 scenarios 1–5 in `apps/web/e2e/analysis-gaps.spec.ts`, including a refused Field Supervisor

**Checkpoint**: V13 works.

---

## Phase 9: Polish and cross-cutting

**Who does what**

| Tasks | Written by | Role |
|---|---|---|
| T069 | Implementer model (scripts), then Claude Code (timings, slow queries) | `senior-qa-automation-engineer`, `senior-database-engineer` |
| T070 | Claude Code | `senior-qa-automation-engineer` |
| T071 | Implementer model | `senior-qa-automation-engineer` |
| T072 | Claude Code | `system-design` |
| T073 | Implementer model | `senior-api-engineer` |
| T074 | Claude Code | `.claude/agents/testing/production-validator` as a read-only check. Use `pnpm`, not its `npm` commands |
| T075 | Claude Code | Skill `speckit-converge` |
| T076–T079, T081 | Not assigned until unblocked | — |

**Skills**: `verification-quality` (optional) before T074; `browser` for T071.

- [ ] T069 Add the new dimensions to `scripts/seed_scale.py` and the six views to `scripts/load/analysis.js`; record the timings against SC-001 in `specs/015-r2-scope/quickstart.md`
- [ ] T070 [P] Extend `apps/api/tests/test_cross_tenant_sweep.py` and `apps/api/tests/test_role_matrix.py` to every new route (SC-004, SC-005)
- [ ] T071 [P] Add the new screens to `apps/web/e2e/analysis-a11y.spec.ts` and `apps/web/e2e/analysis-visual.spec.ts` in both languages and themes (SC-011)
- [ ] T072 [P] Update the data model, routes and screens in `docs/architecture/database.md`, `docs/architecture/api-contracts.md`, `docs/architecture/frontend.md` and `docs/traceability.md`
- [ ] T073 Check that every new operation is in `contracts/stable.txt` and that no screen calls a `draft` one
- [ ] T074 Run every gate and scenario in `specs/015-r2-scope/quickstart.md` and record the results there
- [ ] T075 Run `/speckit-converge` against `specs/015-r2-scope/tasks.md` and resolve what it finds

### Blocked on other specs

- [ ] T076 Accept imported sales and campaign files (FR-012) in `packages/py-core/src/py_core/domain/market_data.py` — **blocked on spec `006`**
- [ ] T077 Add CSV and XLSX export with an audit entry to every new list and view (FR-011) in `apps/api/src/api/routers/records.py` and `apps/api/src/api/routers/analysis.py` — **blocked on spec `012`**
- [ ] T078 Email both people after an ownership transfer (FR-052) from `packages/py-core/src/py_core/services/membership_service.py` — **blocked on spec `002`**
- [ ] T079 Show monthly usage to Owners and Admins (FR-053), and the same totals per tenant, without business data, to the Platform Super Admin, in `apps/web/app/[locale]/app/admin/usage/page.tsx` — **blocked on spec `013`**
- [ ] T081 Accept the research project filter on every new view, including the message for a project with no competitors, in `apps/api/src/api/routers/analysis.py` — **blocked on spec `009`**

---

## Dependencies

```text
Setup (T080) → Foundational → US1 ──→ US3 → US6
                            → US2      └──→ US7
                            → US9 (its links use the US1 and US2 pages)
All stories → Polish
```

- **US3** needs US1's company-level revenue for the revenue trend.
- **US6** and **US7** reuse US3's figures and page layout.
- **US9**'s database and API work needs only the foundation. If it lands before US2, the `0064` migration must also attach the draft-edit trigger to its tables.
- Migrations merge in number order, whichever story finishes first.

## Parallel Examples

- **Foundational**: T004–T008 together.
- Forms may be built early, but are connected to the API only after its operations are `stable`.
- **US1**: T021–T024 together; T030 alongside T028.
- **US2**: T033–T035 together; T039 alongside T037 once the contract is agreed.
- **US3**: T041–T043 together; T046 and T049 while T044 is written.
- **US6 and US9** can run side by side after US3, in separate worktrees, with only one migration in progress at a time.

## Implementation Strategy

1. **Foundation first.** It also closes A30, which blocks production, so it is worth doing before R1.
2. **MVP: US1.** Stop, validate and show it.
3. **Then US2 and US3** to complete the P1 set.
4. **Then US6 and US9, and US7 last.** Drop from the end if time runs short.
5. **Before any code**, run `/speckit-analyze` and clear every CRITICAL finding.
