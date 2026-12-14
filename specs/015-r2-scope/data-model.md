# Data Model: R2 Scope — MVP Completion

**Spec**: [spec.md](./spec.md) · **Research**: [research.md](./research.md) · **Date**: 2026-12-14

R2 is mostly **surface over R1 data**. This file lists only what R2 adds or changes, and names the
R1 objects it depends on. Every new tenant table follows the house rules spec 001 and spec 004
established: `tenant_id uuid NOT NULL`, `UNIQUE (tenant_id, id)`, composite foreign keys including
`tenant_id`, the `app.tg_tenant_id_immutable()` trigger, and exactly four policies named
`<table>_select|insert|update|delete`, each `TO authenticated`, so that `020_rls_coverage` passes.

Migration numbers are **not fixed here**. R2 migrations follow the R1 sets of specs `002`–`014`,
which are not yet on disk; each slice takes the next free slot when it starts (`db:check` enforces
order). Within a slice, the order is the one given below.

## 1. Objects R2 depends on (delivered in R1)

| Object | From | Used by |
|---|---|---|
| `v_approved_*` views (all dimensions) | spec 005 | every analytical view, gaps, insights, overlap |
| `analysis_snapshots`, `analysis_snapshot_deps`, `app.analysis_compute`, `app.analysis_dep_pairs`, invalidation triggers | spec 010 | S2, S3 |
| `sales_estimates`, `campaigns`, `promotions` (+ `v_approved_*`) | spec 004 follow-up / 006 | S5 |
| tenant-wide feature dictionary (action **A26**) | P2.3 | S3 feature gaps (research R5) |
| `research_projects`, `project_companies`, `project_members`, `project_id` on 7 tables | spec 009 | S6 |
| `reports`, `exports`, the print route, the worker PDF render | spec 012 | S7 |
| `record_history`, `record_reviews` | specs 004, 005 (**on disk**) | S8 |
| `POST /members/transfer-ownership` (FR-029, task T073) | spec 001 | S8 |
| `usage_monthly`, `ai_usage`, `ai_provider_config`, `/platform/ai-config` | specs 007, 013 | S8, S9 |
| evaluation harness and the product owner's samples (A1) | P2.6 / spec 007 | S9 |
| `report_schedules` (empty) | spec 012 | S10, conditional |

If any of these has not landed when its slice starts, that is a prerequisite task in the slice,
not a redesign.

## 2. Enum additions (S2; one migration file, ahead of everything that uses them)

| Type | Added values | Why |
|---|---|---|
| `app.analysis_view_kind` | `price_positioning`, `share_trends`, `locations_map`, `positioning_map`, `gaps`, `promotion_overlap` | one snapshot kind per R2 view (R2) |
| `app.analysis_period_granularity` | `custom` | custom ranges, R2 views only (R4) |
| `app.analysis_dimension` | `revenue`, `headcount`, `review`, `sales_estimate`, `campaign`, `promotion` | dependency pairs for the new views' invalidation |

`ALTER TYPE … ADD VALUE` is not transactional with its use, so this is a file of its own (R2).

## 3. Canonical filter set (extends spec 010 `data-model.md` §6)

```json
{
  "granularity": "month | quarter | year | custom",
  "period_start": "YYYY-MM-DD",
  "period_end":   "YYYY-MM-DD",
  "competitor_ids": ["uuid", "..."],
  "region_id": "uuid | null",
  "category": "text | null",
  "project_id": "uuid | null",
  "view_options": { }
}
```

- `period_end` is **present only** when `granularity = custom`, and must satisfy
  `period_end >= period_start`. Otherwise it is absent, so existing hashes are byte-identical and no
  spec 010 snapshot is orphaned.
- `view_options` holds per-view parameters. These are the positioning map's two axis metric keys
  (§6), the trend metrics, and the price-positioning grouping (`product` or `category`). Keys are
  sorted and absent keys omitted, keeping the canonical form byte-stable.
- The comparison and executive views **reject** `custom` (spec 010 FR-002a is unchanged).

## 4. New aggregation functions (S2, S3, S5)

All are `security invoker`, `stable`, take `tenant_id` explicitly (spec 010 R3), read only
`v_approved_*` and exclude archived companies. Signatures are in
[contracts/sql-interface.md](./contracts/sql-interface.md).

| Function | View kind | Output, one row per … |
|---|---|---|
| `app.analysis_price_positioning` | `price_positioning` | company × product or category: min, avg, max (base currency), price index vs market avg, excluded-unconvertible count |
| `app.analysis_share_trends` | `share_trends` | segment × period (share) and company × metric × period (revenue, headcount, rating, price) |
| `app.analysis_locations_map` | `locations_map` | location: company, coordinates, region, and for our branches `nearest_competitor_m` (KNN, R21) |
| `app.analysis_positioning_map` | `positioning_map` | company: x, y, or `not_plotted_reason` |
| `app.analysis_gaps` | `gaps` | gap: type, subject, competitors present and absent, our presence, rank inputs, rank (R5) |
| `app.analysis_promotion_overlap` | `promotion_overlap` | promotion active in range, grouped by product or category |

## 5. New tables

### 5.1 `analysis_insights` (S4)

Created by this spec: traceability row 21 is R2 and no R1 migration creates it.

| Column | Type | Rule |
|---|---|---|
| `id` | uuid PK | |
| `tenant_id` | uuid NOT NULL | immutable; `UNIQUE (tenant_id, id)` |
| `kind` | `app.insight_kind` (`swot`, `recommendations`) | new enum |
| `project_id` | uuid NULL | composite FK to `research_projects (tenant_id, id)`; narrows only |
| `filters` | jsonb NOT NULL | canonical filter set (§3) the fact pack was built from |
| `fact_pack` | jsonb NOT NULL | the aggregates sent to the model (R6); immutable |
| `fact_pack_trimmed` | text[] NOT NULL default `'{}'` | sections dropped to fit the budget (spec Edge Cases) |
| `status` | `app.insight_status` (`queued`, `generating`, `ready`, `failed`) | Principle VIII |
| `error` | text NULL | shown with a retry action when `failed` |
| `job_id` | uuid NULL | the `ai_insight` job |
| `ai_content` | jsonb NULL | set once when `ready`; **immutable thereafter** (trigger) |
| `prompt_version` | text NULL | required when `ready` (FR-024) |
| `edited_content` | jsonb NULL | human edit; the row is human-edited iff not null |
| `edited_by`, `edited_at` | uuid, timestamptz NULL | set together with `edited_content` |
| `supersedes_id` | uuid NULL | composite FK to the previous version (R7) |
| `created_by`, `created_at` | uuid, timestamptz NOT NULL | |

**Content shape** (`ai_content` and `edited_content`): for `swot`, the four sections
`strengths`, `weaknesses`, `opportunities`, `threats`, each a list of `{key, text}`. For
`recommendations`, `{summary, moves: [{key, text}]}` with **3–5 moves**, enforced by the output
schema and a check constraint. `key` is stable across an edit, so citations stay attached.

**Policies (R9)**: select for Owner, Admin, Analyst and Viewer, named explicitly. Insert and
update for Owner, Admin and Analyst. Update may touch only `edited_*`, enforced by trigger. The
worker sets `status`, `ai_content`, `prompt_version` and `error` through a
`security definer` function, `app.insight_complete`, which is the only path to `ai_content`.
Delete is a deny policy.

### 5.2 `analysis_insight_citations` (S4)

| Column | Type | Rule |
|---|---|---|
| `tenant_id`, `insight_id` | uuid NOT NULL | composite FK to `analysis_insights (tenant_id, id)` |
| `item_key` | text NOT NULL | the `key` of the cited item |
| `entity_type` | `app.analysis_dimension` | |
| `entity_id` | uuid NOT NULL | must be in the insight's `fact_pack` (checked by `app.insight_complete`) |
| PK | `(tenant_id, insight_id, item_key, entity_type, entity_id)` | |

The policies match `analysis_insights`. Every item in a `ready` insight has at least one citation
(FR-023), checked in `app.insight_complete`. **Staleness is computed, not stored** (R8).

### 5.3 `ai_config_versions` (S9; platform table, no `tenant_id`)

| Column | Type | Rule |
|---|---|---|
| `id` | uuid PK | |
| `config` | jsonb NOT NULL | full snapshot: per purpose, the ordered chain of `{provider, model, enabled, max_tokens, temperature, timeout_ms}` plus ceilings |
| `status` | `proposed` / `active` / `retired` | at most one `active` (partial unique index) |
| `based_on_id` | uuid NULL | the version it was edited from, or the reverted-to version |
| `created_by`, `created_at`, `applied_at` | | |

**Access**: like `platform_admins`, there is no grant to `authenticated`, RLS is enabled, and all
four policies deny. It is reached only by `/platform/*` through the service role, and every call
writes `platform_audit_log`. The apply step and the rewrite of `ai_provider_config` run in one
function, `app.ai_config_apply(version_id)` (research R18).

### 5.4 `ai_eval_runs` (S9; platform table)

| Column | Type | Rule |
|---|---|---|
| `id` | uuid PK | |
| `config_version_id` | uuid NOT NULL | FK to `ai_config_versions` |
| `purpose` | `app.ai_purpose` | five values (R18: `extract`, `summarize`, `chat`, `insight`, `classify`) |
| `status` | `queued` / `running` / `done` / `failed` | |
| `score`, `cost_usd`, `p50_latency_ms`, `p95_latency_ms`, `samples` | numeric / int | |
| `error`, `created_by`, `created_at`, `finished_at` | | |

Access is the same as §5.3. The evaluation samples are the product owner's (A1) and never tenant
data.

## 6. Positioning-map metric registry (S3; code constant, not a table)

| Key | Source | Unit |
|---|---|---|
| `price_index` | `app.analysis_price_positioning` | index (market avg = 100) |
| `feature_coverage` | features held / dictionary features in filter | % |
| `avg_rating` | `v_approved_reviews` | rating scale |
| `branch_count` | `v_approved_locations` in region | count |
| `headcount` | latest approved `headcount` in period | count |
| `market_share` | approved share in the largest segment | % |

Both axes must be different registry keys (FR-018). A company with either value null is
returned with `not_plotted_reason` (FR-019).

## 7. Changes to R1 tables

| Table | Change | Slice | Condition |
|---|---|---|---|
| `ai_usage` | add `latency_ms int`, `outcome` enum, `fallback_depth smallint`, `config_version_id uuid` | S9 | only those spec 007 did not ship (R18) |
| `ai_provider_config.purpose` | ensure the enum has `classify` | S9 | if spec 007 followed `database.md`'s four-value list (R18) |
| `record_history`, `record_reviews` select policies | narrow to Owner, Admin and Analyst | S8 | only if pgTAP shows they admit Viewer or Field Supervisor (R13) |
| `reports.params` | check: `kind = 'custom'` ⇒ `params ? 'sections'`, a non-empty array | S7 | |
| `report_schedules.recipients` | replace with `recipient_user_ids uuid[]` | S10 | **only if A11 = R2** (R14) |

All changes are forward-only. Nothing on `origin/main` is edited.

## 8. Read models (functions, no storage)

| Function | Returns | Slice |
|---|---|---|
| `app.record_timeline(record_kind, entity_id)`, `record_kind` from an allow-list of history-bearing tables | data changes and transitions in time order, with field diffs | S8 |
| `app.usage_month(tenant_id, month)` | totals plus the AI breakdown by purpose × provider (live from `ai_usage`) | S8 |
| `app.ai_usage_detail(month)` | per tenant × purpose × provider: tokens, cost, latency, failure and fallback rates | S9 (platform) |

## 9. State transitions

```text
analysis_insights.status:   queued ──▶ generating ──▶ ready
                                            └──────▶ failed ──(retry)──▶ queued
ai_config_versions.status:  proposed ──apply──▶ active ──(next apply)──▶ retired
                            (revert = new proposed copy of an earlier version, then apply)
research_projects.status:   active ◀──▶ archived        (spec 009; S6 adds the UI only)
```

## 10. Requirement → design map

| FR | Where |
|---|---|
| FR-001 | every function in §4 reads `v_approved_*` only; pgTAP per kind |
| FR-005, FR-009 | four-role select policies (§5.1, §5.2) and the narrowed analysis routes |
| FR-012–FR-017 | §2, §3, §4 (S2) |
| FR-018–FR-021 | §4 `positioning_map`, `gaps`; §6 |
| FR-022–FR-028 | §5.1, §5.2; research R6–R9 |
| FR-029–FR-031 | R1 dimension endpoints; §4 `promotion_overlap` |
| FR-032–FR-035 | spec 009 tables; contents endpoint (R11); D25 catalogue test |
| FR-036–FR-039 | §7 `reports.params`; section registry (R12) |
| FR-040 | §8 `record_timeline`; §7 policy narrowing |
| FR-041 | spec 001 operation; lock order (R15) |
| FR-042 | §8 `usage_month` |
| FR-043–FR-046 | §5.3, §5.4, §7 `ai_usage`; §8 `ai_usage_detail` |
| FR-047, FR-048 | decision registry; §7 `report_schedules` (conditional) |
| FR-010, FR-011 | GitHub labels (R19); no schema |
