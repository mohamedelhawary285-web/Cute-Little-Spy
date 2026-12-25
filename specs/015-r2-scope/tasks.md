# Tasks: R2 Scope — Products, Branches and Campaigns

**Input**: Design documents from `/specs/015-r2-scope/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: Required by Constitution III. Write each test task first and see it fail.

**Format**: `[ID] [P?] [Story?] Description`. `[P]` means different files and no dependency on an unfinished task. Migration tasks are never `[P]`: their numbers are ordered.

**Scope**: US12, US13, US2 and US14. Rewritten on 2026-12-24 after the product owner removed sales (D68, ADR 0018).

**Task numbers**: Kept tasks keep their number and new ones start at T089. A retired number is never reused; see [Retired tasks](#retired-tasks).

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
- `code-clean`: installs a tool and refactors the whole repository. *(Used once, on 2026-12-24, at the product owner's request and only on what this feature changed: T125.)*
- `senior-ai-data-engineer`: this scope has no AI work. `product-manager`: the spec is finished.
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

> **Note, 2026-12-24**: T001 to T020, T080 and T088 stay ticked as a record of what was done. Where their text mentions sales or revenue, D68 replaces it. T089 removes what is left in the code, and T002's D65 and D67 are superseded.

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

## Phase 3: Scope change

**Purpose**: Remove what is left of sales, and get the two approvals that block the screens.

**Who does what**

| Tasks | Written by | Role |
|---|---|---|
| T089 tests, T090, T091, T092 | Claude Code | None |
| T089 code | Implementer model | `senior-database-engineer`, `senior-api-engineer`, then `reviewer` |
| T093 | Product owner | — |
| T094 | Implementer model | `senior-frontend-developer` |

- [x] T091 Revert the sales and company-revenue work with a new commit, and rebuild the local database — **Ticked 2026-12-24 on evidence:** commit `7b9b4a3` reverts `07e8c3f`; the tree equals `88758e1`; `pnpm run db:verify` passes with 61 migrations, 64 files and 1,045 tests; `sales_estimates` no longer exists and `revenue` has its spec `004` columns only.
- [x] T092 Record the scope change: D68, D69 and D70, actions A35 and A36, `docs/decisions/0018-r2-scope-products-branches-campaigns.md`, and every document that promised a sales screen — **Ticked 2026-12-24 on evidence:** the records are in `docs/open-items.md` §1 and §3, ADR 0018 exists, and `docs/roadmap.md`, `docs/project-plan.md`, `docs/traceability.md` and `docs/architecture/` point to it. D70 is **Proposed**, not accepted.
- [x] T122 Hide the parked `revenue` table: remove the five `/revenue` operations, take `revenue` out of the review routes and the queue, and mark it parked in the documents (A35) — **Ticked 2026-12-24 on evidence:** `apps/api/tests/unit/test_revenue_not_exposed.py` failed before the change and passes after; `apps/api/tests/integration/test_revenue_parked.py` shows a pending row reaches `v_review_queue` but not `GET /reviews/queue`, and `/revenue` answers 404 for four roles. API suite 1,496 passed and 4 skipped, after the cross-tenant sweep count went from 82 to 77; worker 24, web 39. RLS on `public.revenue` is on, with 4 policies
- [x] T089 Remove the leftovers of sales and of the parked views from Phase 2. Edit in place, because `0058` to `0061` were never pushed: in `supabase/migrations/0058_r2_enum_values.sql` drop `app.figure_basis`, the six view-kind values and the three dimension values; in `0060_period_labels.sql` drop the trigger on `revenue`; in `0061_market_share_segment.sql` drop the parked views from `app.analysis_compute` and delete the whole replacement of `app.analysis_dep_pairs`, because without them it equals the one in `0027`. Correct the comments in the three files that name sales, the parked views or `revenue`. Remove `sales_detail_required` from `apps/api/src/api/problems.py` and `apps/api/tests/unit/test_sqlstate_mapping.py`. **Tests are written (Claude Code, 2026-12-24) and must not be changed:** `supabase/tests/505_period_labels.sql` (19), `supabase/tests/510_market_share_segment.sql` (25) and `test_no_problem_is_about_sales`. Seven checks fail until this task is done: 505 tests 8 and 9, 510 tests 15, 16, 17 and 19, and the unit test. Done when `git grep -i "sales_\|figure_basis"` finds nothing in `supabase`, `apps` or `packages`, and all three test suites pass. Do not reset the database while another suite is running, and do not push — **Ticked 2026-12-24 on evidence:** written by Claude Code at the product owner's request ("do all the work"). The seven checks failed before the change and pass after; `git grep` finds no `sales_` or `figure_basis` in `supabase`, `apps` or `packages`. `pnpm run db:verify` passes with 61 migrations, 64 files and 1,050 tests; API 1,495 passed and 4 skipped; worker 24
- [x] T090 Run `/speckit-analyze` on the rewritten documents and clear every CRITICAL and HIGH finding before T095 — **Ticked 2026-12-24 on evidence:** no CRITICAL finding. Two HIGH and five smaller findings, all fixed here: two migrations claimed `0062`, so later ones moved up by one; no task removed picture files when a branch or product is deleted (T108, T111); two test files shared number 530; the history trigger was missing from the guards of a new reviewable table; two problem slugs, the campaigns on the product page and SC-016 had no task
- [x] T093 Product owner approves the design canvas "Competitor pages design": palette, type, dashboard, phone, Arabic, logo use and the pages of US12, US13 and US2. **Blocks every screen task** — **Ticked 2026-12-24 on evidence:** approved by the product owner in Open Sans, canvas version `1798110558-5ccd`, on condition that the look stays easy to change (FR-076)
- [x] T094 Put the D69 palette and the font stacks of `contracts/ui-contract.md` §4 in `apps/web/design/tokens.json` for both themes and run `pnpm gen:tokens`. Build the still logo as a server component in `apps/web/src/components/brand/logo.tsx`, per `contracts/ui-contract.md` §5, and put it in the app header; Vitest test first in `apps/web/src/components/brand/__tests__/logo.test.tsx` (name, hidden eyes, reserved size, no client script). Re-run `apps/web/e2e/analysis-a11y.spec.ts` and update the visual baselines. For FR-076: add the text sizes and weights to the tokens, load fonts in one module, and extend `apps/web/eslint.config.mjs` to refuse a colour, font or size written in any string, `style` or template literal, not only in `className`. Write a Vitest test first that reads `tokens.json` and checks the contrast pairs of `contracts/ui-contract.md` §4 in both themes — **Ticked 2026-12-24 on evidence:** written by Claude Code at the product owner's request. Tests written first and seen to fail. Web 101 unit tests, lint, types and production build pass; Playwright 48 passed and 8 skipped (they need a live API), including accessibility in both languages and themes. Commit `b3a4a15`. The signed-in pages had no header, so `apps/web/app/[locale]/app/layout.tsx` is new

**Checkpoint**: No sales code is left, and the design is approved.

---

## Phase 4: User Story 12 — Products and prices (P1) 🎯 MVP

**Goal**: See every product of a competitor with its current price, how it changed, and its history.

**Independent Test**: Two approved prices show as one current price with the right change, and both are in the history.

**Who does what**

| Tasks | Written by | Role |
|---|---|---|
| T095 pgTAP, role and tenant tests in T096 and T097 | Claude Code | `senior-database-engineer`, `senior-qa-automation-engineer` |
| T096, T097, tests in T100 and T101 | Implementer model (the rest) | `senior-qa-automation-engineer` |
| T098 migration | Implementer model | `senior-database-engineer`, then `reviewer` |
| T099 | Implementer model | `senior-api-engineer`, `senior-backend-developer` |
| T100–T102 | Implementer model | `senior-ui-ux-designer` check, then `senior-frontend-developer` |

### Tests

- [x] T095 [P] [US12] pgTAP in `supabase/tests/520_price_steps.sql`: current and previous price, two prices with one start date, a future price, a lost approval, two currencies, a previous price of 0, approved-only for every state, archived company excluded, isolation — **Ticked 2026-12-24 on evidence:** 43 checks; they fail without `0063` and pass with it. `pnpm run db:verify`: 66 files, 1,123 tests.
- [x] T096 [P] [US12] Integration tests in `apps/api/tests/integration/test_product_prices.py`: role matrix, V21–V24, `awaiting_review` hidden from Viewers and Field Supervisors, filters and paging without gaps, `total`, ids from another tenant — **Ticked 2026-12-24 on evidence:** 18 of 19 tests failed before T099, 19 pass after it.
- [x] T097 [P] [US12] Playwright tests in both languages in `apps/web/e2e/products.spec.ts` for US12 scenarios 1–6, with fixtures in `apps/web/e2e/mock-api.mjs`, including adding a price from the product list in one form without leaving the page (SC-016) — **Ticked 2026-12-24 on evidence:** 12 tests, each in both languages. The whole browser suite passes: 88, with the 10 live tests skipped there. `pnpm e2e:live` passes 10 against the real API and database, including a new `live-products.spec.ts`; two checks in `live-dashboard.spec.ts`, out of date since `592246e`, were corrected.

### Implementation

- [x] T098 [US12] Create `supabase/migrations/0063_price_steps.sql` with `app.price_source_kind`, `data-model.md` `Price.source_kind`, `app.tenant_today` and `v_approved_price_steps` — **Ticked 2026-12-24 on evidence:** see T095.
- [x] T099 [US12] Add `source_kind` to prices in `packages/py-core/src/py_core/domain/market_data.py` and `apps/api/src/api/schemas/market_data.py`; add `GET /product-prices` and `GET /products/{id}/price-history` in `apps/api/src/api/routers/products.py`; register it in `apps/api/src/api/main.py`; regenerate the contract and client. Once this story's API and database tests pass, mark its new operations `stable` in the route decorator and `contracts/stable.txt`, regenerate the contract, and add a `contracts/CHANGELOG.md` entry. No screen calls them before this — **Ticked 2026-12-24 on evidence:** both operations are `stable`; API suite 1,526 passed and 4 skipped, worker 24 passed. The step that sends a record for review keeps its `draft` contract status, as decided in specs 007 and 008.
- [x] T100 [US12] Build the company header with switcher and tabs in `apps/web/src/components/records/company-header.tsx`, used by `apps/web/app/[locale]/app/competitors/[id]/layout.tsx`; Vitest test first in `apps/web/src/components/records/__tests__/company-header.test.tsx` — **Ticked 2026-12-24 on evidence:** tests written first, 6 pass. The side rail of the approved design had no task and was built here in `apps/web/src/components/shell/app-nav.tsx`. Its theme link waits for the stored theme preference.
- [x] T101 [P] [US12] Build the product form in `apps/web/src/components/records/product-form.tsx` and the price form in `price-form.tsx` in the same folder; Vitest tests first in `apps/web/src/components/records/__tests__/product-forms.test.tsx` — **Ticked 2026-12-24 on evidence:** tests written first, 9 pass.
- [x] T102 [US12] Build the product list in `apps/web/app/[locale]/app/competitors/[id]/products/page.tsx` and the product page with the step chart in `products/[productId]/page.tsx`, with strings in both message files — **Ticked 2026-12-24 on evidence:** looked at in both languages, both themes and at phone width. Pictures and campaigns join the product page with US13 and US2.

**Checkpoint**: V21–V24 work. US12 can be shown on its own.

---

## Phase 5: User Story 13 — Branches and pictures (P1)

**Goal**: See where competitors' branches are and what they look like.

**Independent Test**: Of two branches, the one with coordinates is on the map, both are in the list, and three pictures open.

**Who does what**

| Tasks | Written by | Role |
|---|---|---|
| T103 | Product owner | — |
| T104, T105 pgTAP, role and tenant tests in T108 and T109 | Claude Code | `senior-database-engineer`, `senior-qa-automation-engineer` |
| T106 library and storage key, T049 | Claude Code | `senior-devops-security-engineer`, `senior-system-architect` |
| T107, T110 migrations | Implementer model | `system-design`, `senior-database-engineer`, then `reviewer` |
| T108, T109, tests in T112–T114 | Implementer model (the rest) | `senior-qa-automation-engineer` |
| T111 | Implementer model (routes), then Claude Code (upload and signed addresses) | `senior-backend-developer` |
| T050–T052 | Implementer model, then Claude Code (`package.json`, lockfile, `infrastructure.md`, `next.config.mjs`) | `senior-frontend-developer`, `senior-devops-security-engineer` |
| T112–T114 | Implementer model | `senior-ui-ux-designer` check, then `senior-frontend-developer` |

**Take most care with T110 and T111**: they decide who can open a picture. Run the built-in `/security-review` on both.

### Decisions

- [x] T103 Product owner accepts or changes D70 (private `market-images` bucket, upload through our API, 10 MB limit). **Blocks T106, T110, the upload part of T111, and T113** — **Ticked 2026-12-24 on evidence:** accepted by the product owner with one exception, recorded in `docs/open-items.md` D70 and ADR 0018: field-operation photos keep their GPS
- [x] T049 [US13] Write the decision record for the self-hosted map file in `docs/decisions/0016-self-hosted-map-tiles.md`: Frankfurt location, area covered, update schedule, attribution and cost. The product owner approves it before T051 — **Ticked 2026-12-24 on evidence:** the product owner accepted ADR 0016 on 24 December 2026.

### Tests

- [x] T104 [P] [US13] pgTAP in `supabase/tests/530_branch_pictures.sql`: exactly one of branch and product, exactly one of address and stored file, description required for a stored file, rows that exist stay valid, distances against hand-computed values, branches without coordinates, isolation, suspended tenant refused — **Ticked 2026-12-24 on evidence:** 56 checks in `530_branch_pictures.sql`. `pnpm run db:verify`: 68 files, 1,199 tests.
- [x] T105 [P] [US13] pgTAP in `supabase/tests/535_picture_storage.sql`: no direct write or delete, a member reads only files whose row they can read, a Viewer is refused an unapproved picture, another tenant is refused (V29) — **Ticked 2026-12-24 on evidence:** 20 checks in `535_picture_storage.sql`, in the same run.
- [x] T108 [P] [US13] Integration tests in `apps/api/tests/integration/test_branches_pictures.py`: role matrix, V25, V27, V28, V29, a failed row leaves no file, deleting a picture removes its file, deleting a branch or product removes the files of its pictures, ids from another tenant — **Ticked 2026-12-24 on evidence:** `test_branches_pictures.py` runs against the real local storage service; the upload is also in `test_role_matrix.py` and `test_cross_tenant_sweep.py`.
- [x] T109 [P] [US13] Playwright tests in both languages in `apps/web/e2e/branches.spec.ts` for US13 scenarios 1–5, and that no request leaves our origins (V26) — **Ticked 2026-12-24 on evidence:** 26 runs of `branches.spec.ts`, both languages. Scenario 5 (another tenant's picture) is held by `535_picture_storage.sql` and T108, because storage decides it. `live-branches.spec.ts` adds a branch and a picture through the real API and storage, and checks that the location data is gone and that only the signed address opens the file.

### Backend

- [x] T106 [US13] Choose the image library from the package registry, add it to `apps/api/pyproject.toml` and the lockfile, and document the storage key for each environment in `docs/architecture/infrastructure.md` and the bucket in `docs/architecture/security.md` §5. The cleaning step is for `market-images` only; do not add it to `process_image` or `field-photos` — **Ticked 2026-12-24 on evidence:** `pillow` 13.0.0 and `python-multipart` 0.0.37 in `apps/api/pyproject.toml` and `uv.lock`; the key for each environment in `infrastructure.md` §4 and the bucket in `security.md` §5. Only `picture_files.py` cleans pictures; `field-photos` is untouched.
- [x] T107 [US13] Create `supabase/migrations/0064_branch_pictures.sql` with `data-model.md` `Picture.product_id`, `data-model.md` `Picture.location_id`, `data-model.md` `Picture.storage_path`, `data-model.md` `Picture.url`, `data-model.md` `Picture.taken_on` and `data-model.md` `Picture.alt_text`, the new `v_approved_store_images`, and `app.branch_distances` — **Ticked 2026-12-24 on evidence:** `0064_branch_pictures.sql`, which also adds `app.add_stored_picture` and stops the deletion of a company or region from destroying a reviewed picture. Its path check ties each file to its own tenant and row.
- [x] T110 [US13] Create `supabase/migrations/0065_picture_storage.sql` with the bucket and policies of `contracts/sql-interface.md` §4 — **Ticked 2026-12-24 on evidence:** `0065_picture_storage.sql`: one read policy, no write policy. Security review on 2026-12-24, done by hand because `/security-review` needs `origin/HEAD`, which this worktree does not have: no finding.
- [x] T111 [US13] Add `GET /branches` in `apps/api/src/api/routers/branches.py` and `POST /store-images/upload` in `apps/api/src/api/routers/pictures.py`; add `location_id`, `taken_on` and `src` to `/store-images`; remove the stored files when a picture, branch or product is deleted (`data-model.md` §4); map the new slugs of `contracts/http-api.md` §6 in `apps/api/src/api/problems.py`; regenerate the contract and client. Once this story's API and database tests pass, mark its new operations `stable` in the route decorator and `contracts/stable.txt`, regenerate the contract, and add a `contracts/CHANGELOG.md` entry. No screen calls them before this — **Ticked 2026-12-24 on evidence:** both routes are `stable`, with the contract, changelog and client regenerated and no drift. Security review as in T110. It found one fault outside these routes: the allowed addresses were fixed when the web app was built, so a deployed image would have blocked every picture. Fixed in T052.

### Map and screens

- [x] T050 [US13] Prove the four packages of research R11 work together: a throwaway page with a small PMTiles file, Arabic labels, both themes and a production build. Record the result in `specs/015-r2-scope/research.md` R11, then pin exact versions in `apps/web/package.json` — **Ticked 2026-12-24 on evidence:** `maplibre-gl` 6.23.1 and `pmtiles` 4.5.0 pinned; the other two packages are not needed (research R11). Proved in a production build, both languages and themes.
- [x] T051 [US13] Add `scripts/build_map_tiles.mjs` to extract the area and check its size and checksum, add the fonts, icons and Arabic plugin to `apps/web/public/map/` with their licences, and document the upload and the `NEXT_PUBLIC_MAP_TILES_URL` value for each environment in `docs/architecture/infrastructure.md`. The upload itself needs the product owner's approval — **Ticked 2026-12-25 on evidence:** the file is at `https://maps.littlecutespy.app/branches.pmtiles` (Bunny Storage zone `lccs-maps`, Frankfurt). A full download has the SHA-256 of ADR 0016; range requests, CORS and `OPTIONS` pass for the four app addresses; the branches page drew its streets in English and Arabic from it. No fonts, icons or Arabic plugin are needed (research R11). Each deployed environment still has to set `NEXT_PUBLIC_MAP_TILES_URL`.
- [x] T052 [US13] Build the map in `apps/web/src/components/map/branch-map.tsx` and `apps/web/src/components/map/map-style.ts`: shapes, clusters, numbered markers, click to place a branch, token-based light and dark styles, inline-end controls, reduced motion, attribution. Allow only our own tile origin in `apps/web/next.config.mjs`, read from `NEXT_PUBLIC_MAP_TILES_URL`; Vitest tests first in `apps/web/src/components/map/__tests__/branch-map.test.tsx` — **Ticked 2026-12-24 on evidence:** the map and its tests. The allowed addresses are read when the server runs, in `src/lib/public-addresses.ts` and `proxy.ts` instead of `next.config.mjs`: a build made without them and started with them sent the right policy.
- [x] T112 [P] [US13] Build the branch form in `apps/web/src/components/records/branch-form.tsx`, with the map to set the location; Vitest tests first in `apps/web/src/components/records/__tests__/branch-form.test.tsx` — **Ticked 2026-12-24 on evidence:** `branch-form.tsx` with `branch-form.test.tsx`.
- [x] T113 [US13] Build the picture gallery and upload in `apps/web/src/components/records/picture-gallery.tsx` and `picture-upload.tsx` in the same folder, used on the branch and product pages; Vitest tests first in `apps/web/src/components/records/__tests__/pictures.test.tsx` — **Ticked 2026-12-24 on evidence:** `picture-gallery.tsx`, `picture-upload.tsx` and `app/api/pictures/route.ts`, which streams a picture to the API because a server action takes 1 MB at most.
- [x] T114 [US13] Build `apps/web/app/[locale]/app/competitors/[id]/branches/page.tsx` with the map, the numbered list, distances and the count not on the map, loading the map only on this route, with strings in both message files — **Ticked 2026-12-24 on evidence:** the branches page, with reference pictures in both languages and themes. Web gates: 167 unit tests, 122 browser tests, 12 live tests.

**Checkpoint**: V25–V29 work.

---

## Phase 6: User Story 2 — Campaigns and promotions (P1)

**Goal**: Track what competitors promote, where and when.

**Independent Test**: A period filter returns exactly the campaigns and promotions whose dates overlap it.

**Who does what**

| Tasks | Written by | Role |
|---|---|---|
| T033 pgTAP, role and tenant tests in T034 and T035 | Claude Code | `system-design`, `senior-database-engineer`, `senior-qa-automation-engineer` |
| T034, T035, tests in T037 and T039 | Implementer model (the rest) | `senior-qa-automation-engineer` |
| T036 migration | Implementer model | `system-design`, `senior-database-engineer`, then `reviewer` |
| T037, T038 | Implementer model | `senior-api-engineer`, `senior-backend-developer` |
| T039, T040 | Implementer model | `senior-ui-ux-designer` check, then `senior-frontend-developer` |

- [x] T033 [P] [US2] pgTAP in `supabase/tests/537_campaigns_promotions.sql`: every constraint of `data-model.md` §5 and §6, cross-company references refused, referenced product or campaign not deletable, tenant deletion still works, Field Supervisor sees no rows, registration points — **Ticked 2026-12-24 on evidence:** `supabase/tests/537_campaigns_promotions.sql`, 83 tests; it failed before the migration existed. `db:verify`: 69 files, 1,282 tests, pass.
- [x] T034 [P] [US2] Integration tests in `apps/api/tests/integration/test_campaign_records.py`: role matrix including Field Supervisor 403 (V30), overlap filter including open-ended dates, `channel` and `status` filters, V5, V6 — **Ticked 2026-12-24 on evidence:** `test_campaign_records.py`, 40 tests, and the role matrix and tenant sweep cover the ten new operations. Whole API suite: 1,747 passed, 4 skipped.
- [x] T035 [P] [US2] Playwright tests in both languages in `apps/web/e2e/campaigns.spec.ts` for US2 scenarios 1–4, including a refused Field Supervisor — **Ticked 2026-12-24 on evidence:** `campaigns.spec.ts`, 10 tests in each language, scenarios 1–4, FR-071 and V30. `live-campaigns.spec.ts` also saves both forms through the real API and database.
- [x] T036 [US2] Create `supabase/migrations/0066_campaigns_promotions.sql` with full review registration and, for campaigns, `data-model.md` `Campaign.company_id`, `data-model.md` `Campaign.name`, `data-model.md` `Campaign.channel`, `data-model.md` `Campaign.objective`, `data-model.md` `Campaign.starts_on`, `data-model.md` `Campaign.ends_on`, `data-model.md` `Campaign.spend_estimate`, `data-model.md` `Campaign.currency` and `data-model.md` `Campaign.description`; for promotions, `data-model.md` `Promotion.company_id`, `data-model.md` `Promotion.campaign_id`, `data-model.md` `Promotion.product_id`, `data-model.md` `Promotion.region_id`, `data-model.md` `Promotion.location_id`, `data-model.md` `Promotion.title`, `data-model.md` `Promotion.mechanic`, `data-model.md` `Promotion.value`, `data-model.md` `Promotion.value_kind`, `data-model.md` `Promotion.currency`, `data-model.md` `Promotion.starts_on` and `data-model.md` `Promotion.ends_on` — **Ticked 2026-12-24 on evidence:** `0066_campaigns_promotions.sql` with every named field, both approved views, RLS without the Field Supervisor and the review registration; applied from empty by `db:verify`.
- [x] T037 [US2] Map `date_range_invalid` and `company_mismatch` in `apps/api/src/api/problems.py` if T111 has not. Register `campaigns` and `promotions`, with the overlap, `channel` and `status` filters, in `packages/py-core/src/py_core/domain/market_data.py`, `packages/py-core/src/py_core/domain/reviews.py`, `packages/py-core/src/py_core/repositories/market_data.py` and `apps/api/src/api/schemas/market_data.py`; unit tests first in `apps/api/tests/unit/test_market_data_core.py` — **Ticked 2026-12-24 on evidence:** both dimensions, the overlap, `channel` and `status` filters, and unit tests. `P0022` is now mapped too: `GET /prices` answered 500 for a date that does not begin a period.
- [x] T038 [US2] Regenerate `contracts/openapi.foundation.json` and the client, and add an entry to `contracts/CHANGELOG.md`. Once this story's API and database tests pass, mark its new operations `stable` in the route decorator and `contracts/stable.txt`, regenerate the contract, and add a `contracts/CHANGELOG.md` entry. No screen calls them before this — **Ticked 2026-12-24 on evidence:** the ten operations are `stable`; contract, client and changelog regenerated, and a second `gen:client` changes nothing.
- [x] T039 [P] [US2] Build the forms in `apps/web/src/components/records/campaign-form.tsx` and `apps/web/src/components/records/promotion-form.tsx`, with Vitest tests in `apps/web/src/components/records/__tests__/campaign-forms.test.tsx` — **Ticked 2026-12-24 on evidence:** `campaign-form.tsx`, `promotion-form.tsx` and `campaign-forms.test.tsx`, 8 tests.
- [x] T040 [US2] Build the timeline, table and filters in `apps/web/app/[locale]/app/competitors/[id]/campaigns/page.tsx`, and list the campaigns that overlap a product's prices on the product page of T102, with strings in both message files — **Ticked 2026-12-24 on evidence:** time line, table and filters on the campaigns page; `product-campaigns.tsx` on the product page; strings in both files. Accessibility and pictures checked in both themes and languages.

**Checkpoint**: V5 and V6 work.

---

## Phase 7: User Story 14 — Dashboard and competitor list (P2)

**Goal**: See the market at a glance, and what needs work.

**Independent Test**: Each figure equals the number of records it opens.

**Who does what**

| Tasks | Written by | Role |
|---|---|---|
| T115 pgTAP, role and tenant tests in T116 and T117 | Claude Code | `senior-database-engineer`, `senior-qa-automation-engineer` |
| T116, T117 | Implementer model (the rest) | `senior-qa-automation-engineer` |
| T118 migration | Implementer model | `senior-database-engineer`, then `reviewer` |
| T119 | Implementer model | `senior-api-engineer`, `senior-backend-developer` |
| T120, T121 | Implementer model | `senior-ui-ux-designer` check, then `senior-frontend-developer` |

- [x] T115 [P] [US14] pgTAP in `supabase/tests/540_market_summary.sql`: every rule of `data-model.md` §8 against hand-computed values, today in the tenant's timezone, approved-only for every state, archived competitor excluded, suspended tenant refused — **Ticked 2026-12-24 on evidence:** `supabase/tests/540_market_summary.sql`, 49 tests; it failed before the migration existed. `db:verify`: 70 files, 1,331 tests, pass.
- [x] T116 [P] [US14] Integration tests in `apps/api/tests/integration/test_market_summary.py`: role matrix including Field Supervisor 403 (V30), `work` absent for a Viewer, every figure equal to its list's `total` (V31), V32, ids from another tenant — **Ticked 2026-12-24 on evidence:** `test_market_summary.py`, 11 tests, plus the role matrix and tenant sweep for both new operations. Whole API suite: 1,770 passed, 4 skipped; three of them passed only on a rerun, after the local database connection dropped (WinError 64).
- [x] T117 [P] [US14] Playwright tests in both languages in `apps/web/e2e/dashboard-market.spec.ts` for US14 scenarios 1–4, and every company page reached in three interactions or fewer (SC-010) — **Ticked 2026-12-24 on evidence:** `dashboard-market.spec.ts`, 11 tests in each language: scenarios 1–4, V30, V31, SC-010, the phone and the adding of a competitor. Browser suite: 170 passed, 14 skipped. `live-dashboard.spec.ts` compares the product and branch figures with their lists on the real API and database; its data has no price change.
- [x] T118 [US14] Create `supabase/migrations/0067_market_summary.sql` with `app.market_summary` — **Ticked 2026-12-24 on evidence:** `0067_market_summary.sql`: the summary, `app.market_work`, the view of price changes and the indexes they need. 0.75 s with 50,000 records.
- [x] T119 [US14] Add `GET /market-summary` in `apps/api/src/api/routers/market_summary.py` with its model in `apps/api/src/api/schemas/market_summary.py`; register it in `apps/api/src/api/main.py`; regenerate the contract and client. Once this story's API and database tests pass, mark its new operations `stable` in the route decorator and `contracts/stable.txt`, regenerate the contract, and add a `contracts/CHANGELOG.md` entry. No screen calls them before this — **Ticked 2026-12-24 on evidence:** both operations are `stable`; contract, client and changelog regenerated, and a second `gen:client` changed nothing. `GET /price-changes` was added so that the price changes figure can be opened (V31).
- [x] T120 [US14] Build the competitor list in `apps/web/app/[locale]/app/competitors/page.tsx`, with strings in both message files — **Ticked 2026-12-24 on evidence** (now in `competitors/(list)/`, T124)**:** the page has the table, a search, "Add competitor" and, for editors, those not approved yet. Strings in both files.
- [x] T121 [US14] Rebuild the dashboard in `apps/web/app/[locale]/app/page.tsx` to the approved design, without chart animation. Measure LCP on a production build and record it in `quickstart.md` — **Ticked 2026-12-24 on evidence:** built to the approved design, no animation. LCP on a production build: 0.79 s mobile, 0.22 s desktop, no layout shift (`quickstart.md`). The count of records awaiting review was settled as D71.

**Checkpoint**: V30–V32 work.

---

## Phase 8: Polish and cross-cutting

**Who does what**

| Tasks | Written by | Role |
|---|---|---|
| T069 | Implementer model (scripts), then Claude Code (timings, slow queries) | `senior-qa-automation-engineer`, `senior-database-engineer` |
| T070, T072, T074, T075 | Claude Code | — |
| T123 | Claude Code (tests first, then the migration) | `senior-database-engineer` check |
| T071, T073 | Implementer model | `senior-qa-automation-engineer`, `senior-api-engineer` |
| T076, T077 | Not assigned until unblocked | — |

- [x] T123 Stop the last editor of a pending record from approving it (A36, Constitution X), as designed in `research.md` R13. **Must be done before the customer pilot; needs nothing from the other stories.** First pgTAP in `supabase/tests/560_draft_edit_history.sql`: a draft edit writes one version, an approved edit still writes exactly one, version numbers stay in sequence, the last editor cannot approve, and no client can change history. Then a new migration with the next free number. Fix any existing test that approves as the last editor by using a second reviewer, never by weakening the assertion — **Ticked 2026-12-24 on evidence:** `supabase/migrations/0062_draft_edit_history.sql`. Without it, the test "the last editor cannot approve the record" fails; with it all 30 pass. `pnpm run db:verify` passes with 62 migrations, 65 files and 1,080 tests; API 1,495 passed and 4 skipped; worker 24. No existing test needed a change
- [x] T069 Add campaigns, promotions and pictures to `scripts/seed_scale.py` and the new routes to `scripts/load/analysis.js`; record the timings against SC-001 in `specs/015-r2-scope/quickstart.md` — **Ticked 2026-12-24 on evidence:** the seed gives 59,453 records with 504 campaigns, 1,512 offers and 3,150 stored branch pictures; the load script calls what each page calls. SC-001 met: every page under 2 s, times in `quickstart.md`. Measuring found three faults, all fixed: the access check on every row (`0064`, `0067`), a dashboard that waited for the price index, and links that fetched ahead until the API refused.
- [x] T070 [P] Extend `apps/api/tests/test_cross_tenant_sweep.py` and `apps/api/tests/test_role_matrix.py` to every new route (SC-004, SC-005) — **Ticked 2026-12-24 on evidence:** both suites build their list from the live route table and fail for an operation they do not know. All 17 new operations are in them (93 swept in all); 432 and 487 tests in their groups passed.
- [x] T071 [P] Add the new screens to `apps/web/e2e/analysis-a11y.spec.ts` and `apps/web/e2e/analysis-visual.spec.ts` in both languages and themes (SC-011, FR-074) — **Ticked 2026-12-24 on evidence:** all eight pages are in both files, in both languages and themes; price changes was the last one missing from the visual tests. No serious accessibility fault.
- [x] T072 [P] Update the data model, routes and screens in `docs/architecture/database.md`, `docs/architecture/api-contracts.md`, `docs/architecture/frontend.md` and `docs/traceability.md` — **Ticked 2026-12-24 on evidence:** all four files, and `multi-tenancy.md`, which did not list `promotions`.
- [x] T073 Check that every new operation is in `contracts/stable.txt` and that no screen calls a `draft` one — **Ticked 2026-12-24 on evidence:** checked by script. All 17 are stable. One screen action uses a `draft` operation: `POST /reviews/{dimension}/{id}/transition`, to send a record for review. That is a recorded decision (`contracts/CHANGELOG.md`, T099): its two open points belong to specs `007` and `008`.
- [x] T074 Run every gate and scenario in `specs/015-r2-scope/quickstart.md` and record the results there — **Ticked 2026-12-24 on evidence:** every gate passed and every scenario but V33, which waits for spec `002`. Results in `quickstart.md`.
- [x] T075 Run `/speckit-converge` against `specs/015-r2-scope/tasks.md` and resolve what it finds — **Ticked 2026-12-24 on evidence:** 30 requirements, 8 success criteria, 19 acceptance scenarios, 9 edge cases and the constitution checked. One gap, T124, now closed. What stays open was known: T051 (upload), T076 and T077 (blocked), V33.

### Blocked on other specs

- [ ] T076 Accept imported price, branch and campaign files in `packages/py-core/src/py_core/domain/market_data.py` — **blocked on spec `006`**
- [ ] T077 Add CSV and XLSX export with an audit entry to every new list (FR-011) in `apps/api/src/api/routers/records.py` — **blocked on spec `012`**

---

## Retired tasks

Never reuse these numbers. Their text is at `88758e1`.

| Tasks | Why |
|---|---|
| T021–T032, T082 | Sales and company revenue (D68) |
| T041–T048, T053, T084 | Analysis views. The branch map continues in T049–T052 and T114 |
| T054–T057, T085 | Positioning map |
| T058–T065, T086 | History and ownership. The approval gap of research R13 continues as A36 |
| T066–T068, T087 | Gap list |
| T078, T079, T081 | Ownership emails, monthly usage, project filter |
| T083 | Replaced by T093, one approval for the whole design |

## Dependencies

```text
Foundational (done) → Scope change (T089, T090, T093, T094) → US12 → US13 → US2 → US14 → Polish
```

- **US12** builds the company header that US13 and US2 use.
- **US13**'s upload is no longer blocked: D70 was accepted (T103).
- **US2**'s database and API work needs only T089.
- **US14** needs the tables of US13 and US2.
- Migrations merge in number order, whichever story finishes first.

## Implementation Strategy

1. **T089 first**, while the four local migrations can still be edited.
2. **MVP: US12.** Stop, validate and show it.
3. **Then US13 and US2** to complete the P1 set, and **US14 last**.
4. **Nothing is pushed** until the product owner approves.

## Phase 9: Convergence

- [x] T124 Give the dashboard, the competitors page and the price changes page a loading state, as the company pages have, per `contracts/ui-contract.md` §2 item 4 (partial) — **Ticked 2026-12-24 on evidence:** one `page-loading.tsx` for all six pages, and a browser test in both languages that a click answers before the figures are there. The dashboard moved to `app/(dashboard)/` and the list to `competitors/(list)/`, so that the loading state covers only that page; addresses did not change.
- [x] T125 Clean the feature's code and documents before the push, at the product owner's request, following `.opencode/agents/code-clean.md` on the files this feature changed — **Ticked 2026-12-25 on evidence:** three API files over 500 lines are now under it (`record_docs.py`, `problem_texts.py` and `price_lists.py` hold what moved), one set of role gates and list cursors instead of four, unused code and texts removed, and the plan and data model say what was built. The published API document is unchanged. It found one fault, now fixed: a made-up `cursor` with a NUL in it made `/locations` and `/product-categories` answer 500; both answer `validation_failed`.
