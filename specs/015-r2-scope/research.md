# Research: R2 Scope — MVP Completion

**Spec**: [spec.md](./spec.md) · **Plan**: [plan.md](./plan.md) · **Date**: 2026-12-14

Each entry: **Decision**, **Rationale**, **Alternatives considered**. Entries R1–R22 resolve every
unknown in the plan's Technical Context. Three of them depend on a product-owner action outside
this spec (R3 chart library, R5 feature dictionary, R14 scheduled reports). Each says what proceeds
without that action and what is blocked by it.

---

## R1 — One umbrella plan, ten slices that become the Gate 3 child specs

- **Decision**: This plan designs R2 as ten slices, **S1–S10**, one per user story. At Gate 3 each
  slice becomes a child spec, numbered from the next free number. The child spec copies the slice's
  FRs, its entries in this research file, and its rows in `data-model.md` and `contracts/`. Shared
  machinery (the analysis view kinds in R2, the custom period in R4, the role narrowing in R16) is
  owned by **S2**. Slices S3, S4 and S7 depend on S2.
- **Rationale**: `implementation-plan.md` §7 fixes the split at Gate 3. Designing the shared parts
  once, now, prevents three child specs each inventing their own snapshot extension.
- **Alternatives**: Split now into ten specs. Rejected because the R1 specs most slices depend on
  (`006`–`009`, `011`–`014`) are not written yet, so their contracts cannot be cited. One
  monolithic spec through implementation was also rejected: it is 48 FRs, and the plan says to
  split.

## R2 — Analytical views extend spec 010's snapshot machinery; no second mechanism

- **Decision**: Add **six** values to `app.analysis_view_kind`, all in one migration owned by S2:
  `price_positioning`, `share_trends` and `locations_map` (used by S2), `positioning_map` and
  `gaps` (S3), and `promotion_overlap` (S5). Each gets one `security invoker` aggregation
  function over `v_approved_*` with an explicit `tenant_id` argument, the same shape as
  `app.analysis_comparison`. Each new function is registered in `app.analysis_compute`, which
  spec 010 built and which already handles freshness, inline-then-hand-off and dead-lettering. The
  invalidation triggers and dependency pairs (`app.analysis_dep_pairs`) gain the new kinds'
  dimensions: `revenue`, `headcount`, `reviews` (for ratings) and `market_share`.
- **Rationale**: Spec 010 already proved the hard parts for exactly this workload: precise
  invalidation, the 60-second freshness target, the 2-second load at 20 competitors and 50,000
  records, and approved-only reads. Principle VII rules out a parallel cache.
- **Alternatives**: Live queries with no snapshot. Rejected because trend charts over many periods
  miss SC-002 at scale. Materialized views were also rejected: they refresh whole, not per tenant
  and filter set, and RLS does not apply to them.
- **Note**: `ALTER TYPE … ADD VALUE` cannot be used in the transaction that adds it. The enum
  migration is therefore its own file, ahead of the functions that reference the new values. This
  is the same constraint spec 010 met with `0024`.

## R3 — Chart library: reopen C13 rather than add a second library

- **Decision**: R2 needs charts (positioning, share, trend lines, scatter). C13 made Recharts a
  **spec-010-local** exception and says *"a second spec wanting Recharts reopens C13 rather than
  widening it by precedent"*. This plan therefore **reopens C13**, with the recommendation that
  **Recharts becomes the project charting library** and `architecture/frontend.md` §1 changes from
  ECharts to Recharts. The reasons are below. **Until the product owner answers, S2–S4 frontend
  chart tasks are blocked.** Their database, API and worker tasks are not.
- **Rationale**: Two chart libraries means two RTL wrappers and two theme wrappers, and C13
  explicitly forbids an abstraction over both. Recharts' SVG text inherits `dir` and the Arabic
  font stack, already proven in spec 010. The scatter chart S3 needs and the line and area charts
  S2 needs are both in Recharts' core.
- **Alternatives**: Use ECharts for R2 and keep Recharts in 010. Rejected: two libraries in one
  product. Migrating 010 to ECharts was also rejected, because it means rework of shipped,
  RTL-verified screens for no user gain.
- **Resolution (2026-12-21, D58, ADR 0015)**: the product owner approved **Recharts for spec 015**,
  as a second recorded exception on spec 010's terms, and closed C13. The project-wide part of this
  recommendation was **not** adopted: `architecture/frontend.md` §1 keeps ECharts as the default.
  The ⛔C13 tasks are unblocked.

## R4 — Custom date ranges are a fourth granularity, not a separate filter

- **Decision**: Add `'custom'` to `app.analysis_period_granularity`. When the granularity is
  `custom`, the canonical filter set carries `period_end`. `app.analysis_period_bounds` resolves
  `[period_start, period_end + 1 day)` in the tenant's timezone. Validation rejects an empty range
  or one where the end is before the start (spec Edge Cases). Custom-range snapshots use the same
  retention rule as the others. The comparison and executive views (spec 010 FR-002a) **keep
  rejecting** `custom`: the R2 views accept it, the R1 views do not.
- **Rationale**: This reuses the existing filter hash, period resolution and invalidation unchanged.
  A filter set is a filter set.
- **Alternatives**: Allowing custom ranges on the R1 views. Rejected because spec 010 kept periods
  fixed so stored figures would be reused often enough to meet its success criteria, and that
  rationale still holds. A rolling-window type was also rejected; nobody asked for it (YAGNI).

## R5 — Gap computation: one SQL function, four gap types, deterministic bands

- **Decision**: `app.analysis_gaps(tenant_id, filters)` returns one row per candidate gap. A row is
  a gap when **at most one tracked, non-archived competitor has approved presence** (Clarifications,
  2026-12-14). It ranks by `competitors_absent desc`, then `our_presence asc` (open opportunities
  first), then subject name. That last key is only a deterministic tiebreak.
  - **Feature**: one candidate per entry in the **tenant-wide feature dictionary** (P2.3, action
    **A26**). Presence means the company has an approved product carrying that dictionary feature.
  - **Segment**: one candidate per distinct `market_share.segment`. Presence means an approved
    share row above zero in the period.
  - **Price band**: one candidate per band. Each category's approved base-currency price range
    (min to max) is cut into **five equal-width bands**. Presence means an approved price inside the
    band.
  - **Region**: one candidate per region at the filter's region level. Presence means an approved
    location in that region or its sub-regions.
- **Rationale**: The rule is deterministic, so SC-003's hand-computed expectation is possible. Each
  gap row also carries the inputs to its rank, which is FR-021's "basis of rank".
- **Alternatives**: Quantile bands. Rejected because with few prices the quantile edges move
  whenever one price is approved, so the gap list would churn. Using per-product feature names
  instead of the dictionary was also rejected: spelling variants would show as false gaps.
- **Dependency**: The feature-gap type needs the A26 dictionary. If P2.3 has not delivered it when
  S3 starts, S3 ships the other three gap types and the feature type follows. That is a scope
  note, not a silent drop.

## R6 — Insight generation: the API builds the fact pack as the caller, the worker only calls the model

- **Decision**: `POST /insights/swot` and `POST /insights/recommendations` run inside the caller's
  RLS session. Each assembles a **fact pack** from the approved aggregates (the S2 view functions
  plus the spec 010 comparison), records it on the insight row, and enqueues an `ai_insight` job.
  The worker calls the provider adapter with purpose **`insight`** and validates the structured
  output: every cited `(entity_type, entity_id)` **must be in the fact pack**. An output citing
  anything else fails schema validation. Per `ai.md` §2 it is retried once on the same model, then
  failed with a visible error. It never falls through to another provider.
- **Rationale**: Principle V requires AI retrieval to run as the calling user. The worker holds the
  service role. Building the pack in the caller's session means the model can only see, and only
  cite, what the caller can open. Validating citations against the pack means a hallucinated id
  never reaches the user (SC-004).
- **Alternatives**: Letting the worker query with the service role and filter by the caller's role.
  Rejected because it re-implements RLS in Python, which Principle VI forbids. Generating
  synchronously in the API was also rejected: a generation of tens of seconds holds a request
  open, and Principle VIII wants a job with a visible status.
- **Large tenants**: The fact pack is built from **aggregates, never raw rows** (FB-006 plan
  notes). If it still exceeds the purpose's `max_tokens` budget, it is trimmed by a fixed priority
  order and the trimmed sections are listed on the insight (spec Edge Cases, "Insight request too
  large").

## R7 — Insight versions are rows; edits never overwrite the AI original

- **Decision**: Each generation creates one `analysis_insights` row with an immutable
  `ai_content`. An edit writes `edited_content`, `edited_by` and `edited_at` on that row, and the
  row is human-edited when `edited_content` is not null. Regeneration creates a **new row** whose
  `supersedes_id` points to the previous one. The list shows the latest version, with history one
  click away.
- **Rationale**: FR-025 requires both the original and the edit to survive. The spec's assumption
  requires that regeneration never destroys an edit. One row per generation gives both, with no
  separate version table.
- **Alternatives**: A separate `analysis_insight_versions` table. Rejected as more joins for the
  same information. Overwriting on regenerate was also rejected because it loses the edit.

## R8 — Citations are normalized rows so "stale source" is a join, not a scan

- **Decision**: `analysis_insight_citations` holds one row per (insight, item key, entity type,
  entity id), with a composite FK to the insight. A citation is **stale** (FR-026) when its entity
  id is absent from the matching `v_approved_*` view **as read by the caller**. The insight read
  computes this per item as a left join. Nothing is stored, so the stale flag is never out of date.
- **Rationale**: Un-approval, deletion and archiving all remove a row from `v_approved_*`, so one
  join covers all three. A stored flag would need a trigger on every dimension.
- **Alternatives**: Citations inside the content as JSON. Rejected because finding stale ones then
  means unpacking JSON per read. Storing a stale flag was also rejected: it is invalidation work,
  and drift risk, for a cheap join.

## R9 — Insight access: four roles, enforced in the policy

- **Decision**: The `analysis_insights` and `analysis_insight_citations` select policies name
  **Owner, Admin, Analyst and Viewer** explicitly (Clarifications: Viewers read). Insert and update
  require Owner, Admin or Analyst. Delete is a deny policy: insights are superseded, never deleted
  by users. This is the same narrowing spec 010 recorded as its R7 departure from house rule 5,
  for the same reason: `app.is_member` is true for a Field Supervisor (FR-009).
- **Alternatives**: `app.is_member` plus a FastAPI check. Rejected because the database would then
  serve insights to any Field Supervisor session.

## R10 — Sales, revenue, campaign and promotion screens are frontend over R1 endpoints

- **Decision**: S5 adds **no table**. The tabs read the R1 dimension endpoints `/revenue`,
  `/sales-estimates`, `/campaigns`, `/promotions` and `/messaging`, filtered by `?company_id=`. The
  only new endpoint is the **promotion overlap** view, `GET /analysis/promotion-overlap`. It is
  served by the `promotion_overlap` snapshot kind (R2), computed from `v_approved_promotions` for a
  date range, so the cross-company view is approved-only (FR-001) and is invalidated like every
  other analysis view.
  Reported versus estimated sales comes from the `method` column (`reported`, `estimated`,
  `observed`) already in `sales_estimates`, plus the separate `revenue` table, which is always
  reported.
- **Rationale**: Traceability rows 8 and 9 put the schema in R1 and only the UI in R2.
- **Alternatives**: Client-side overlap computed from the list endpoint. Rejected because those
  lists return every review state to an Analyst, which would mix pending promotions into an
  official view.

## R11 — Project workspace: per-kind queries as the caller; counts only over visible rows

- **Decision**: `GET /projects/{id}/contents` runs one query per attached kind in the caller's
  RLS session and returns the visible rows grouped by kind. Each count is the count of returned
  rows, never a separate unfiltered count, so the spec's edge case "no count that reveals it
  exists" holds by construction. A pgTAP catalogue test asserts that **no policy in the database
  references `project_members`** (D25). Spec 009 may already ship that test; if so, S6 reuses it.
- **Alternatives**: A `v_project_contents` union view. Rejected because one view over eight
  differently-policed tables makes the scope rules of each harder to prove. Precomputed counts on
  the project row were also rejected: a count over all rows leaks the existence of out-of-scope
  items.

## R12 — Report builder: a section registry over existing view components

- **Decision**: A custom report is `reports.kind = 'custom'`, with `params.sections` as an ordered
  array of `{section, options}`. `section` is one of a **closed registry**: `comparison`,
  `executive`, `price_positioning`, `share_trends`, `locations_map`, `positioning_map`, `gaps`,
  `insight_swot`, `insight_recommendations`, `field_activity`. Each section renders the same
  component as its screen on the R1 print route `/[locale]/print/report/[exportId]`. The worker's
  Playwright render (P3.3) is unchanged. An insight section renders the **latest saved version**,
  labelled AI-generated, plus human-edited where that applies (FR-024). An empty section renders
  the "no data available" block (FR-038). The sources appendix is the union of the drill-through
  record sets of each rendered section.
- **Rationale**: Each figure has one rendering, so a report can never disagree with its screen.
- **Alternatives**: Free-form layout. Rejected as YAGNI, and it would mean an RTL layout engine. A
  separate report-only aggregation was also rejected: it creates two sources of truth.

## R13 — Record history is a read model over two tables that already exist

- **Decision**: `GET /{dimension}/{id}/history` (draft in R1) becomes stable in S8. It calls
  `app.record_timeline(record_kind, entity_id)`, where `record_kind` is a table name checked
  against an allow-list of every table that carries `record_history` (all market dimensions,
  `messaging`, `store_images` and the rest). `app.analysis_dimension` is not used, because it
  covers only the analysed dimensions. The function is a `security invoker` function that merges
  `record_history` (data before and after) with `record_reviews` (transitions) in time order and
  computes field-level diffs. Access: Owner, Admin and Analyst, enforced by `require_role` **and**
  by the existing `record_history` and `record_reviews` select policies. Those policies are checked
  in pgTAP; if they admit a Viewer, S8 adds a forward-only migration to narrow them (FR-040).
- **Alternatives**: A new history table. Rejected because the data already exists and is written by
  generic triggers.

## R14 — Scheduled reports: designed only to the depth A11 needs

- **Decision**: Nothing is built unless A11 decides R2 (Clarifications). If it does: a `pg_cron`
  tick enqueues due schedules onto the reports queue. **Recipients are stored as membership user
  ids, never email addresses**, so FR-048's two guards hold by data shape: an address outside the
  tenant cannot be stored, and a removed member is filtered at send time. Mail is sent through the
  existing Resend path in each recipient's locale (Principle VI). The R1 `report_schedules.recipients`
  column is replaced forward-only.
- **Rationale**: This gives A11 a cost estimate (one cron entry, one consumer, one screen, one
  migration) without spending capacity before the decision.

## R15 — Ownership transfer UI over spec 001's existing operation

- **Decision**: S8 adds the screen and confirmation dialog only. The operation is spec 001's
  `POST /members/transfer-ownership` (FR-029: promote, then demote, in one transaction). The spec's
  edge case "ownership transfer race" adds one requirement on that function: it **locks every Owner
  membership row of the tenant** (`for update`) before checking. Two concurrent transfers then
  serialise, and the second re-checks and fails with `409 ownership_changed`. If spec 001's T073 is
  still open when S8 starts, it is a prerequisite.

## R16 — Field Supervisors are excluded at the policy and the router, in every slice

- **Decision**: Every new analysis route uses `require_role(['owner','admin','analyst','viewer'])`,
  and every new tenant table that serves analysis uses the narrowed four-role select policy (R9).
  The workspace (S6) is the one R2 surface open to Field Supervisors. It returns only in-scope
  items, because each per-kind query runs through the existing scope-aware policies.

## R17 — Monthly usage page: totals from `usage_monthly`, the AI breakdown from `ai_usage`

- **Decision**: `GET /usage/monthly?from=&to=` returns, for the caller's tenant, one row per month.
  Uploads, storage, records and exports come from `usage_monthly`, the nightly roll-up from P3.4.
  The **AI breakdown by purpose and provider is aggregated directly from `ai_usage`**, and the
  current month is always computed live. SC-010 requires exact equality with metered usage, and
  the roll-up lags by up to a day. Owner and Admin only.
- **Alternatives**: Read only `usage_monthly`. Rejected because it has no purpose or provider
  breakdown and lags behind the current month.

## R18 — AI tuning: versioned platform configuration, trials as worker jobs

- **Decision**:
  - `ai_config_versions` is a **platform table** with no `tenant_id`, so like `platform_admins` it
    sits outside Principle I's tenant scope. Each row is a full snapshot of every purpose's chain:
    provider, model, priority, limits.
  - **Applying** a configuration writes a new version, marks it active and rewrites
    `ai_provider_config` from it in one transaction, so the adapter's read path is unchanged.
  - **Reverting** applies a copy of an earlier version. Both are written to `platform_audit_log`.
  - **A trial** is an `ai_eval_trial` worker job. It runs the P2.6 evaluation harness against the
    proposed snapshot **without applying it** and stores score, cost and latency in `ai_eval_runs`.
  - All routes stay under `/platform/ai-config/*`, with the service role and per-call audit (P3.4).
- **Trial metering**: trial calls have no tenant, so they cannot write `ai_usage`, whose
  `tenant_id` is `NOT NULL` under Principle I. A nullable `tenant_id` is not an acceptable
  workaround (D37 reasoning). Trial attempts are therefore metered **only** in
  `ai_eval_runs.cost_usd`, and the platform usage screen shows trial spend as its own line beside
  tenant usage. A test asserts that a trial writes no `ai_usage` row.
- **Metrics (FR-043)** need `ai_usage.latency_ms`, `ai_usage.outcome`
  (`ok`/`error`/`timeout`/`rate_limited`/`schema_invalid`) and `ai_usage.fallback_depth`, plus the
  `config_version_id` the call was routed by. Spec 007 (P2.6) designs `ai_usage`. Any of these
  columns it does not ship is added forward-only in S9.
- **Purpose list conflict**: `architecture/database.md` §6 lists four purposes on
  `ai_provider_config` (`extract`, `summarize`, `chat`, `insight`). `architecture/ai.md` §2 lists
  five, adding `classify`. The document register lists both files as current and does not rank
  them. This plan uses **five**: `ai.md` is the document whose subject is AI routing, it is backed
  by ADR 0004, and `classify` has real callers (column-mapping suggestions in spec 006). The
  conflict is recorded for the integration owner, and `database.md` needs the correction. That file is under
  `docs/architecture/**`, whose only writer is Claude Code as integration owner (Principle IX).

## R19 — Must-fix register: GitHub issues with a label, checked mechanically at Gate 4

- **Decision**: Pilot feedback is filed as GitHub issues labelled `pilot-feedback`. Issues hold
  **descriptions and staging reproductions only, never tenant data**: the issue form says so,
  because GitHub is outside the agreed residency (Principle VI). The product
  owner's triage adds exactly one of `must-fix`, `r2-candidate`, `r3` or `rejected` (FR-010). A
  must-fix issue is closed only by a PR that links it and adds a failing-then-passing test. The
  Gate 4 check is `gh issue list --label must-fix --state open`, which must return nothing
  (FR-011, SC-001). Reclassification is a label change, with the product owner's comment as the
  recorded decision.
- **Rationale**: The register gets a history, links to the fixing PR, and a mechanical gate check,
  with no new document. CLAUDE.md forbids creating documentation unless asked.
- **Dependency**: `gh` (A14). It is already used by this repository's CI work.

## R20 — Contract stability follows the tables, as in every earlier spec

- **Decision**: Every R2 route starts `draft`. A route becomes `stable` in the PR where its tables
  and RLS are green, under the constitution's Development Workflow rule. These include the reserved
  `/analysis/positioning-map`, `/analysis/gaps`, `/insights/*`, `/projects/{id}/members`,
  `/projects/{id}/contents` and `/{dimension}/{id}/history`. Track D wires a screen only to a
  `stable` route. `api-contracts.md` needs one row changed: reading an insight goes to Viewer
  (Clarifications). That is an integration-owner edit, flagged here and made in S4's PR.

## R21 — Performance: the R2 views inherit spec 010's budget and its k6 harness

- **Decision**: The SC-002 target is p95 under 2 s for each R2 view at 20 competitors and 50,000
  approved records. The architecture's p95 under 800 ms for cached analysis reads also applies. It
  is measured by extending spec 010's k6 scenarios with one scenario per new view kind. The branch
  map ships **clustered points**, not one marker per row: at most one cluster per screen cell, with
  members fetched when a cluster opens. 50,000 records is about 1,000 to 3,000 locations, so this
  is a rendering limit, not a data limit. Nearest-competitor distance uses PostGIS KNN (`<->`) on
  `geography`, served by the `locations` GIST index.

## R22 — Maps: MapLibre GL, with the RTL text plugin and a free tile source

- **Decision**: The branch map uses MapLibre GL, which FB-003's plan notes already name for the
  location picker, so no new library is added. It loads the `mapbox-gl-rtl-text` plugin so Arabic
  labels shape correctly, and uses a free tile source with no API key. Controls sit by logical
  side. Exact package versions are confirmed against the registry before the lockfile changes
  (A24).
- **Alternatives**: Leaflet. Rejected as a second map library next to the R1 picker.
