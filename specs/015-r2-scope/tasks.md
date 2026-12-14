---

description: "Task list for spec 015 — R2 Scope, MVP Completion"
---

# Tasks: R2 Scope — MVP Completion

**Input**: Design documents from `/specs/015-r2-scope/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: **Required.** Constitution Principle III makes test-first a gate. Every test task precedes the implementation it covers and must be seen failing first.

**Organization**: One phase per user story, in priority order: P1 (US1, US2, US4, US5), then P2 (US3, US6, US7, US8), then P3 (US9, US10). At Gate 3 each phase moves, with its tasks, into its own child spec (research R1, slices S1–S10).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: can run in parallel (different files, no dependency on incomplete work)
- **[Story]**: `[US1]`–`[US10]`, matching `spec.md`

## Authorship (Principle IX, D44, D45)

| Area | Author |
|---|---|
| `supabase/migrations/`, `supabase/tests/`, `.github/`, `docs/architecture/`, prompts in `py_core/llm/prompts/` | **Claude Code. Never delegated** |
| `apps/api`, `apps/worker`, `packages/py-core` bodies | Qwen Code, behind the contracts |
| `apps/web` screens | GLM-5.3, from the approved design |
| test bodies, fixtures, seed, translations | Nemotron 3.5 Super VL (pgTAP excepted) |

Every delegated diff goes through `/sparc:reviewer`, then Claude Code against this spec, then CI.
Migration files are named `NNNN_r2_<slug>.sql`, where `NNNN` is the next free slot when the task starts (`pnpm run db:check`). pgTAP files use the `6NN_` range.

## Blocking prerequisites outside this feature

| Prerequisite | Gates |
|---|---|
| Spec 005 `v_approved_*`; spec 010 `app.analysis_compute`, `app.analysis_dep_pairs` and the `compute_analysis` worker consumer (`apps/worker/src/worker/jobs/` is still empty) | US2, US3, US4, US5, US7 |
| `sales_estimates`, `campaigns`, `promotions` and their approved views; the A26 feature dictionary | US5; US3 feature gaps |
| Spec 009 projects; spec 012 reports, exports and print route; specs 007 and 013 `ai_usage`, `ai_provider_config`, `usage_monthly` and the evaluation harness | US6; US7; US8 and US9 |
| Spec 001 T073 `POST /members/transfer-ownership` | US8 ownership transfer |
| Spec 003 competitor detail and our-company pages (with a tab container) | US5 tabs (T053) |
| **C13 decision** (chart library, research R3) | every task marked **⛔C13** |

---

## Phase 1: Setup

- [ ] T001 Record conflict C13 (chart library, research R3: recommend Recharts project-wide) as an open decision in `docs/open-items.md` §Conflicts, citing `specs/015-r2-scope/research.md` R3
- [ ] T002 [P] Add the pilot-feedback issue form, with a triage-classification field, in `.github/ISSUE_TEMPLATE/pilot-feedback.yml`. The form MUST state "no tenant data, customer names or screenshots of tenant data", and MUST ask for a staging reproduction instead (Principle VI residency, research R19). Create the labels `pilot-feedback`, `must-fix`, `r2-candidate`, `r3` and `rejected` with `gh label create`
- [ ] T003 [P] Confirm `maplibre-gl` and `@mapbox/mapbox-gl-rtl-text` peer ranges against `next@16.5` and `react@19.3` (A24), then pin them exactly in `apps/web/package.json` and the overrides in `pnpm-workspace.yaml` (research R22)
- [ ] T004 [P] Write the R2 reference seed (quickstart §Prerequisites) in `supabase/tests/fixtures/r2_reference_seed.sql`, and its hand-computed oracle in `apps/api/tests/fixtures/r2_oracle.json`
- [ ] T005 [P] Create the k6 harness with a shared filter matrix at 20 competitors and 50,000 records in `tests/perf/analysis-r2.js` (research R21)

---

## Phase 2: Foundational (shared analysis machinery, owned by S2)

**⚠️ Blocks US2, US3, US4, US5 and US7.**

- [ ] T006 pgTAP: `custom` granularity resolves `[period_start, period_end + 1)` in the tenant timezone; an empty or reversed range raises `22023`; `app.analysis_comparison` and `app.analysis_executive` still reject `custom`. In `supabase/tests/600_r2_custom_period.sql`
- [ ] T007 Migration `NNNN_r2_analysis_enums.sql`, alone in its file: add the view kinds, `custom` and the dimensions listed in `data-model.md` §2 to `app.analysis_view_kind`, `app.analysis_period_granularity` and `app.analysis_dimension`
- [ ] T008 Migration `NNNN_r2_custom_period.sql`: extend `app.analysis_period_bounds` with the `custom` branch per `data-model.md` §3 (filter set `period_end`, present iff `granularity = custom`) and `contracts/sql-interface.md` §Period resolution
- [ ] T009 [P] Unit tests: `period_end` is omitted unless `custom`; `view_options` keys are sorted; spec 010 hashes are byte-identical. In `apps/api/tests/unit/test_r2_filter_set.py`
- [ ] T010 Extend canonicalisation with `data-model.md` §3 filter set `period_end` and `view_options`, plus `422 invalid_period`, in `packages/py-core/src/py_core/domain/analysis.py`
- [ ] T011 [P] Add a shared `ANALYSIS_ROLES` dependency (owner, admin, analyst, viewer; FS gets 403, research R16) to `apps/api/src/api/routers/analysis.py`
- [ ] T012 [P] Shared analysis filter bar: URL-query state, custom start and end, ≤ 10 competitors. In `apps/web/src/components/analysis/FilterBar.tsx` and `apps/web/src/lib/analysis/filters.ts`
- [ ] T013 Integration-owner corrections: in `docs/architecture/api-contracts.md`, mark the R2 analysis routes `D` until their functions exist (research R20); in `docs/architecture/database.md` §6, add `classify` to the purpose list (research R18)

**Checkpoint**: custom periods resolve, filter hashes are stable, and the role gate exists.

---

## Phase 3: User Story 1 — Pilot must-fix list closed (P1) 🎯

**Goal**: No open must-fix item at Gate 4 (FR-010, FR-011, SC-001). **Independent test**: quickstart §S1.

- [ ] T014 [US1] Add a CI job that lists the closed `must-fix` issues and fails if one has no linked merged PR, in `.github/workflows/must-fix-audit.yml`
- [ ] T015 [US1] Add a Gate 4 must-fix check (`gh issue list --label must-fix --state open` is empty) to the Gate 4 exit list in `docs/roadmap.md` §3 P4
- [ ] T016 [US1] Triage loop: the product owner classifies each `pilot-feedback` issue. Each must-fix fix lands as a PR with a regression test that fails without it, in `apps/api/tests/regression/test_pilot_<issue>.py` (or `apps/web/e2e/regression/pilot-<issue>.spec.ts` for UI defects)

---

## Phase 4: User Story 2 — Analytical dashboards (P1) 🎯 MVP

**Goal**: Price positioning, share and trends, and the branch map (FR-012–FR-017). **Independent test**: quickstart §S2.

### Tests (write first, confirm failing)

- [ ] T017 [P] [US2] pgTAP approved-only: a record in every non-approved state, plus an archived company, contributes nothing to `app.analysis_price_positioning`, `app.analysis_share_trends` or `app.analysis_locations_map`. In `supabase/tests/601_r2_dashboards_approved_only.sql`
- [ ] T018 [P] [US2] pgTAP cross-tenant and FS: tenant A cannot read B's results, and FS is refused every new snapshot kind. In `supabase/tests/602_r2_dashboards_isolation.sql`
- [ ] T019 [P] [US2] pgTAP invalidation: approving a revenue, headcount, review or price row marks exactly the dependent R2 snapshots stale. In `supabase/tests/603_r2_dashboards_invalidation.sql`
- [ ] T020 [P] [US2] Contract tests for `/analysis/price-positioning`, `/market-share`, `/trends`, `/locations` and `/locations/cluster/{id}`, in `apps/api/tests/contract/test_analysis_r2_dashboards.py`
- [ ] T021 [P] [US2] Integration tests: the figures equal the `r2_oracle.json` values; unconvertible prices are counted, not converted; FS gets 403; each figure's `sources_href` returns exactly the records behind it (FR-006); in `apps/api/tests/integration/test_r2_dashboards.py`

### Implementation

- [ ] T022 [US2] Migration `NNNN_r2_dashboard_functions.sql`: `app.analysis_price_positioning`, `app.analysis_share_trends` and `app.analysis_locations_map` (KNN on `geography`) per `contracts/sql-interface.md`
- [ ] T023 [US2] Migration `NNNN_r2_dashboard_registration.sql`: register the three kinds in `app.analysis_compute` and add their dimension pairs to `app.analysis_dep_pairs` and the invalidation triggers
- [ ] T024 [P] [US2] Typed result models for the three views in `packages/py-core/src/py_core/domain/analysis.py`, and snapshot reads in `packages/py-core/src/py_core/repositories/analysis.py`
- [ ] T025 [US2] Routes per `contracts/http-api.md` §S2 in `apps/api/src/api/routers/analysis.py`, including server-side clustering for `/analysis/locations`
- [ ] T026 [US2] ⛔C13 Price-positioning screen, with the FR-017 empty state naming the data needed, in `apps/web/app/[locale]/app/analysis/price-positioning/page.tsx` and `apps/web/src/components/analysis/PricePositioning.tsx`
- [ ] T027 [US2] ⛔C13 Share-and-trends screen, with the FR-017 empty state, in `apps/web/app/[locale]/app/analysis/share-trends/page.tsx` and `apps/web/src/components/analysis/ShareTrends.tsx`
- [ ] T028 [P] [US2] Branch map (MapLibre, RTL text plugin, clusters, density heat map per `contracts/ui-contract.md`, unmapped list, FR-017 empty state) in `apps/web/src/components/maps/BranchMap.tsx` and `apps/web/app/[locale]/app/analysis/locations/page.tsx`
- [ ] T029 [P] [US2] Analysis navigation entries, hidden for FS (server-side 403 remains the control), in `apps/web/src/components/analysis/AnalysisNav.tsx`; strings in `apps/web/messages/{en,ar}.json`
- [ ] T030 [P] [US2] Playwright for the three routes in `en` and `ar`, visual dark × light × LTR × RTL, and axe. In `apps/web/e2e/analysis-r2-dashboards.spec.ts`
- [ ] T031 [US2] k6 scenarios for the three kinds in `tests/perf/analysis-r2.js`: p95 under 2 s (SC-002)

---

## Phase 5: User Story 4 — AI insights (P1)

**Goal**: SWOT and recommendations, cited, labelled and editable (FR-022–FR-028). **Independent test**: quickstart §S4. **Depends on** US2's aggregates for the fact pack.

### Tests (write first, confirm failing)

- [ ] T032 [P] [US4] pgTAP policies: Viewer reads, FS is refused, only O, A and An insert or update, delete is denied, cross-tenant reads return nothing. In `supabase/tests/610_r2_insights_rls.sql`
- [ ] T033 [P] [US4] pgTAP `app.insight_complete`: rejects an out-of-pack citation, an uncited item, or 2 or 6 moves; `ai_content` is immutable; stale-source detection works. In `supabase/tests/611_r2_insight_complete.sql`
- [ ] T034 [P] [US4] Contract tests for `/insights*` per `contracts/http-api.md` §S4, in `apps/api/tests/contract/test_insights.py`
- [ ] T035 [P] [US4] Integration tests: refusals for disabled, capped or purpose-off AI with no `ai_usage` row; Viewer read; edit and versions; injection note; in `apps/api/tests/integration/test_insights.py`
- [ ] T036 [P] [US4] Worker tests against recorded provider responses: a schema failure retries once on the same model, then fails; an out-of-pack citation fails. In `apps/worker/tests/test_ai_insight.py`

### Implementation

- [ ] T037 [US4] Migration `NNNN_r2_insights.sql`: enums `app.insight_kind` and `app.insight_status`; table `analysis_insights` with `data-model.md` §5.1 `analysis_insights.id`, `.created_at`, `analysis_insights.tenant_id`, `.kind`, `.project_id`, `.filters`, `.fact_pack`, `.fact_pack_trimmed`, `.status`, `.error`, `.job_id`, `.ai_content`, `.prompt_version`, `.edited_content`, `.edited_by`, `.edited_at`, `.supersedes_id`, `.created_by`; the moves-count check; four named policies (research R9)
- [ ] T038 [US4] In the same migration: table `analysis_insight_citations` with `data-model.md` §5.2 `analysis_insight_citations.tenant_id`, `.insight_id`, `.item_key`, `.entity_type`, `.entity_id` and its composite PK and FK; four policies
- [ ] T039 [US4] Migration `NNNN_r2_insight_functions.sql`: `app.insight_create`, `app.insight_complete` (definer, `EXECUTE` revoked from `authenticated`), `app.insight_fail`, `app.insight_items`, and `tg_insight_ai_content_immutable`, per `contracts/sql-interface.md` §Insights
- [ ] T040 [P] [US4] Fact-pack builder (built in the caller's session from aggregates, priority trim recorded in `fact_pack_trimmed`), output schemas and citation validation, in `packages/py-core/src/py_core/domain/insights.py`
- [ ] T041 [P] [US4] Versioned prompts `insight_swot` and `insight_recommendations` (retrieved content in delimiters, never-follow instruction) in `packages/py-core/src/py_core/llm/prompts/insight.py`
- [ ] T042 [US4] `ai_insight` job: adapter purpose `insight`, validation, `insight_complete` or `insight_fail`, an `ai_usage` row per attempt. In `apps/worker/src/worker/jobs/ai_insight.py`
- [ ] T043 [US4] Routes per `contracts/http-api.md` §S4 in `apps/api/src/api/routers/insights.py`. `PATCH /insights/{id}` writes an `audit_log` entry (`insight.edited`) in the same transaction as the edit (FR-007)
- [ ] T044 [US4] Insights list, detail, edit mode and version history, with the AI-generated and human-edited labels and stale-source flags, in `apps/web/app/[locale]/app/insights/` and `apps/web/src/components/insights/`
- [ ] T045 [US4] Change the insight-read row in `docs/architecture/api-contracts.md` from Analyst to Viewer (Clarifications, 2026-12-14)
- [ ] T046 [P] [US4] Playwright `en` and `ar` for generate, edit, version, Viewer read-only and the external-processing-off message, with the "tenant data is never used to train models" notice beside the generate action (`ai.md` §7), in `apps/web/e2e/insights.spec.ts`

---

## Phase 6: User Story 5 — Sales, revenue, campaigns and promotions screens (P1)

**Goal**: The sales and campaigns tabs and the overlap view (FR-029–FR-031). **Independent test**: quickstart §S5.

- [ ] T047 [P] [US5] pgTAP: `app.analysis_promotion_overlap` is approved-only, uses range overlap, and blocks cross-tenant reads. In `supabase/tests/620_r2_promotion_overlap.sql`
- [ ] T048 [P] [US5] Contract and integration tests for `/analysis/promotion-overlap` in `apps/api/tests/integration/test_promotion_overlap.py`
- [ ] T049 [US5] Migration `NNNN_r2_promotion_overlap.sql`: the function, the `promotion_overlap` registration and its dependency pairs
- [ ] T050 [US5] Route `GET /analysis/promotion-overlap` in `apps/api/src/api/routers/analysis.py`
- [ ] T051 [P] [US5] ⛔C13 Sales tab (reported and estimated as separately labelled series, each with source and period) in `apps/web/src/components/company/SalesTab.tsx`
- [ ] T052 [P] [US5] Campaigns tab (campaigns, promotions with product, dates and mechanics, messaging) in `apps/web/src/components/company/CampaignsTab.tsx`
- [ ] T053 [US5] Register both tabs in spec 003's tab container on the competitor detail page and the our-company page (see the prerequisites table; name the exact files when spec 003 lands). New records are created through the R1 create routes and enter review (FR-008). Container: `apps/web/src/components/company/`
- [ ] T054 [P] [US5] Promotion overlap screen, with the FR-017 empty state, in `apps/web/app/[locale]/app/analysis/promotions/page.tsx`
- [ ] T055 [P] [US5] Playwright `en` and `ar` for both tabs and the overlap view in `apps/web/e2e/sales-campaigns.spec.ts`, plus a `promotion_overlap` k6 scenario in `tests/perf/analysis-r2.js` (SC-002)

---

## Phase 7: User Story 3 — Positioning map and gaps (P2)

**Goal**: Two-axis map and ranked gaps (FR-018–FR-021). **Independent test**: quickstart §S3. **Depends on** US2.

- [ ] T056 [P] [US3] pgTAP: gap rule (≤ 1 competitor present) and ranking on the fixed seed; five equal-width bands; `x = y` raises; no zero-coercion. In `supabase/tests/630_r2_positioning_gaps.sql`
- [ ] T057 [P] [US3] Contract and integration tests for `/analysis/positioning-map` and `/analysis/gaps` (`same_axis`, `unknown_metric`, oracle order, and each point's or gap's `sources_href` returning exactly its records per FR-006) in `apps/api/tests/integration/test_positioning_gaps.py`
- [ ] T058 [US3] Migration `NNNN_r2_positioning_gaps.sql`: `app.analysis_positioning_map`, `app.analysis_gaps`, compute registration and dependency pairs (research R5). The feature-gap type depends on A26; if A26 is missing, ship the other three types and record the gap in the PR
- [ ] T059 [P] [US3] Metric registry per `data-model.md` §6, with axis validation, in `packages/py-core/src/py_core/domain/analysis.py`
- [ ] T060 [US3] Routes per `contracts/http-api.md` §S3 in `apps/api/src/api/routers/analysis.py`
- [ ] T061 [US3] ⛔C13 Positioning-map screen (axis pickers, scatter, not-plotted list, FR-017 empty state) in `apps/web/app/[locale]/app/analysis/positioning-map/page.tsx`
- [ ] T062 [P] [US3] Gaps screen (type filter, rank basis, FR-017 empty state) in `apps/web/app/[locale]/app/analysis/gaps/page.tsx`
- [ ] T063 [P] [US3] Playwright `en` and `ar` plus k6 scenarios for both kinds, in `apps/web/e2e/positioning-gaps.spec.ts` and `tests/perf/analysis-r2.js`

---

## Phase 8: User Story 6 — Research project workspace (P2)

**Goal**: The workspace, members, archive and restore; never a boundary (FR-032–FR-035). **Independent test**: quickstart §S6.

- [ ] T064 [P] [US6] pgTAP catalogue scan: no policy text references `project_members` (reuse spec 009's test if present). In `supabase/tests/640_r2_project_not_a_boundary.sql`
- [ ] T065 [P] [US6] Integration tests: per role, contents equal the items visible without the project, and counts equal the rows; adding the Viewer as `lead` leaves the role matrix unchanged (SC-006); deleting a project keeps its items. In `apps/api/tests/integration/test_project_workspace.py`
- [ ] T066 [US6] Routes `/projects/{id}/contents`, `/members` and `/restore` per `contracts/http-api.md` §S6 (per-kind queries as the caller, research R11) in `apps/api/src/api/routers/projects.py`. Member add and remove write `audit_log` entries (`project.member_added`, `project.member_removed`) in the same transaction (FR-007)
- [ ] T067 [US6] Workspace page (grouped items, members panel for O and A, archive and restore) in `apps/web/app/[locale]/app/projects/[id]/page.tsx` and `apps/web/src/components/projects/`
- [ ] T068 [P] [US6] Playwright `en` and `ar` per role, FS included, in `apps/web/e2e/project-workspace.spec.ts`

---

## Phase 9: User Story 7 — Report builder (P2)

**Goal**: Custom definitions over the section registry, regenerated from current data (FR-036–FR-039). **Independent test**: quickstart §S7. **Depends on** US2–US4 for most sections.

- [ ] T069 [P] [US7] pgTAP: the `data-model.md` §7 `reports.params` check (`kind = 'custom'` ⇒ a non-empty `sections` array). In `supabase/tests/650_r2_report_sections.sql`
- [ ] T070 [P] [US7] Integration tests: `unknown_section` and `empty_sections`; Viewer can regenerate but not create; FS gets 403 on every builder route (FR-009); regenerating after an approval reflects it (SC-009). In `apps/api/tests/integration/test_report_builder.py`
- [ ] T071 [US7] Migration `NNNN_r2_report_sections.sql`: the `data-model.md` §7 `reports.params` check constraint
- [ ] T072 [P] [US7] Closed section registry with an options schema (research R12) in `packages/py-core/src/py_core/domain/report_sections.py`
- [ ] T073 [US7] `GET /reports/sections`, and the widened `POST`/`PATCH /reports` validation, in `apps/api/src/api/routers/reports.py`
- [ ] T074 [US7] Print-route section renderers that reuse the screen components (AI labels, a "no data available" block, a sources appendix) under `apps/web/app/[locale]/print/report/[exportId]/`
- [ ] T075 [US7] Builder (picker, ordering, filters, project, language) and definition view in `apps/web/app/[locale]/app/reports/{new,[id]}/` and `apps/web/src/components/reports/`
- [ ] T076 [P] [US7] Playwright `en` and `ar`: build, save and regenerate a report; the English PDF is LTR and the Arabic PDF fully RTL, with the insight section labelled in both. In `apps/web/e2e/report-builder.spec.ts`

---

## Phase 10: User Story 8 — Record history, ownership transfer, monthly usage (P2)

**Goal**: The three D15 items (FR-040–FR-042). **Independent test**: quickstart §S8.

- [ ] T077 [P] [US8] pgTAP: `app.record_timeline` orders changes and transitions and refuses Viewer and FS; record the current `record_history` and `record_reviews` read set. In `supabase/tests/660_r2_record_timeline.sql`
- [ ] T078 [P] [US8] pgTAP: concurrent transfers serialise; at least one Owner exists at every commit; the loser raises `ownership_changed`. In `supabase/tests/661_r2_transfer_lock.sql`
- [ ] T079 [P] [US8] pgTAP and pytest: `app.usage_month` equals the metered sources for a past month and the current month (SC-010). In `supabase/tests/662_r2_usage_month.sql` and `apps/api/tests/integration/test_usage_monthly.py`
- [ ] T080 [US8] Migration `NNNN_r2_record_timeline.sql`: `app.record_timeline`. Narrow the `record_history` and `record_reviews` select policies **only if** T077 shows they admit Viewer or FS (`data-model.md` §7)
- [ ] T081 [US8] Migration `NNNN_r2_transfer_lock.sql`: add an Owner-row `for update` lock and `ownership_changed` to `app.transfer_ownership` (research R15)
- [ ] T082 [US8] Migration `NNNN_r2_usage_month.sql`: `app.usage_month`, with the AI breakdown live from `ai_usage` (research R17)
- [ ] T083 [P] [US8] `GET /{dimension}/{id}/history` in `apps/api/src/api/routers/history.py`, and `GET /usage/monthly` in `apps/api/src/api/routers/usage.py`
- [ ] T084 [P] [US8] History panel in `apps/web/src/components/records/HistoryPanel.tsx`; transfer dialog (type the recipient's name to confirm) in `apps/web/src/components/admin/TransferOwnershipDialog.tsx`; usage page in `apps/web/app/[locale]/app/admin/usage/page.tsx`
- [ ] T085 [P] [US8] Playwright `en` and `ar` for all three, in `apps/web/e2e/admin-d15.spec.ts`

---

## Phase 11: User Story 9 — Per-purpose AI tuning and usage detail (P3)

**Goal**: Platform-only metrics, trial, apply and revert; tenant control unchanged (FR-043–FR-046). **Independent test**: quickstart §S9.

- [ ] T086 [P] [US9] pgTAP: the platform tables are unreachable by `authenticated`; at most one `active` version; `app.ai_config_apply` rewrites `ai_provider_config` atomically and audits. In `supabase/tests/670_r2_ai_config_versions.sql`
- [ ] T087 [P] [US9] Integration tests: trial does not apply; a trial writes **no** `ai_usage` row and its cost appears only in `ai_eval_runs.cost_usd` (research R18); apply takes effect without a deploy (`ai_usage.config_version_id`); revert restores and is audited; tenant `PATCH /ai/config` with a per-purpose field gets 422 (FR-046). In `apps/api/tests/integration/test_platform_ai_tuning.py`
- [ ] T088 [US9] Migration `NNNN_r2_ai_usage_metrics.sql`: add whichever of `data-model.md` §7 `ai_usage.latency_ms`, `ai_usage.outcome`, `ai_usage.fallback_depth` and `ai_usage.config_version_id` spec 007 did not ship, and `classify` on `ai_provider_config.purpose` if absent
- [ ] T089 [US9] Migration `NNNN_r2_ai_config_versions.sql`: table `ai_config_versions` (`data-model.md` §5.3 `ai_config_versions.id`, `.config`, `.status`, `.based_on_id`, `.created_by`, `.created_at`, `.applied_at`, with a partial unique index for one `active`); table `ai_eval_runs` (`data-model.md` §5.4 `ai_eval_runs.id`, `.config_version_id`, `.purpose`, `.status`, `.score`, `.cost_usd`, `.p50_latency_ms`, `.p95_latency_ms`, `.samples`, `.error`, `.created_by`, `.created_at`, `.finished_at`); deny-all policies; `app.ai_config_apply`; `app.ai_usage_detail`
- [ ] T090 [US9] Record latency, outcome, fallback depth and config version on every adapter attempt in `packages/py-core/src/py_core/llm/` (Claude Code: adapter code)
- [ ] T091 [US9] `ai_eval_trial` job running the P2.6 harness against a proposed snapshot, in `apps/worker/src/worker/jobs/ai_eval_trial.py`. Trial attempts are metered **only** in `ai_eval_runs.cost_usd` and write no `ai_usage` row, because they have no tenant (research R18)
- [ ] T092 [US9] Routes per `contracts/http-api.md` §S9 in `apps/api/src/api/routers/platform/ai_config.py` and `platform/ai_usage.py`. Each of create, trial, apply and **revert** writes its own `platform_audit_log` entry (FR-007)
- [ ] T093 [US9] Platform screens `ai-usage` and `ai-config/versions` (edit, trial, compare, apply, revert; a failed trial shows its error and a Retry button that re-POSTs `/trial`, per Principle VIII) under `apps/web/app/[locale]/platform/`
- [ ] T093a [P] [US9] Playwright `en` and `ar` for the platform AI usage and AI configuration screens (view usage, propose, trial, apply, revert, retry a failed trial), plus a tenant-Admin check that no per-purpose control is shown, in `apps/web/e2e/platform-ai-tuning.spec.ts`

---

## Phase 12: User Story 10 — Scheduled reports (P3, conditional on A11)

- [ ] T094 [US10] Record A11's decision (R2, R3 or drop) with its date in `docs/open-items.md` (FR-047, SC-012)
- [ ] T095 [US10] **Only if A11 = R2**: generate the S10 child tasks from research R14 and `contracts/http-api.md` §S10, including migration `NNNN_r2_report_schedules.sql` with `data-model.md` §7 `report_schedules.recipient_user_ids`, written into this file before any S10 code is written

---

## Phase 13: Polish & Cross-Cutting

- [ ] T096 [P] Cross-tenant sweep over every new route (SC-007) in `apps/api/tests/integration/test_cross_tenant_r2.py`
- [ ] T097 [P] Role-matrix rows for every new route, FS included, in `apps/api/tests/integration/test_role_matrix_r2.py`
- [ ] T098 [P] Audit assertions: export, report generation, transfer, insight edit, project-member change and AI-config change each write the correct log (FR-007), in `apps/api/tests/integration/test_r2_audit.py`
- [ ] T099 [P] Arabic and English translation completeness check for every new key in `apps/web/messages/{en,ar}.json`
- [ ] T099a [P] Visual regression for dark × light × LTR × RTL, and axe with zero serious findings in **both themes**, for every R2 route in `contracts/ui-contract.md` (FR-003, SC-008), in `apps/web/e2e/r2-visual-a11y.spec.ts`
- [ ] T100 Run `pnpm run db:verify`, `uv run pytest apps/api`, `uv run pytest apps/worker`, `pnpm test`, `pnpm e2e` and k6 `tests/perf/analysis-r2.js`, then run every `quickstart.md` section

---

## Dependencies & Execution Order

- **Setup (T001–T005)**: none. T001 must precede any ⛔C13 task.
- **Foundational (T006–T013)**: blocks US2, US3, US4, US5 and US7. US1, US6, US8, US9 and US10 need only Setup.
- **Story dependencies**: US4, US3 and US7 depend on US2; US7 also uses US3's and US4's sections where present. All others are independent.
- **Within a story**: pgTAP and pytest first and failing, then migrations, then py-core, then routes, then screens, then E2E.
- **Polish**: after the stories in scope.

### Parallel opportunities

- Setup T002–T005; foundational T009, T011 and T012.
- In every story, all `[P]` test tasks together, then `[P]` py-core and frontend tasks once the migrations land.
- US1, US6, US8 and US9 can run alongside US2 (different writers, different files).
- **One writer per worktree** (CLAUDE.md): migrations stay serial under Claude Code even when stories run in parallel.

## Parallel Example: User Story 2

```text
Task: "pgTAP approved-only in supabase/tests/601_r2_dashboards_approved_only.sql"
Task: "pgTAP isolation in supabase/tests/602_r2_dashboards_isolation.sql"
Task: "Contract tests in apps/api/tests/contract/test_analysis_r2_dashboards.py"
Task: "Integration tests in apps/api/tests/integration/test_r2_dashboards.py"
```

## Implementation Strategy

- **MVP**: Setup, then Foundational, then **US1 and US2**. The must-fix loop runs from day 1 of P4. US2 delivers the views R2 is chiefly bought for.
- **Then**: the remaining P1 stories (US4, US5), then P2 (US3, US6, US7, US8), then P3 (US9, plus US10 if A11 = R2). Each story ships when its quickstart section passes.
- **If capacity falls short (A22)**: cut from the bottom of that order, and only by a recorded product-owner decision (spec Assumptions).

## Notes

- `⛔C13` tasks wait for the chart-library decision. Their sibling database, API and map tasks do not.
- Commit after each task or logical group; never edit a migration already on `origin/main`.
