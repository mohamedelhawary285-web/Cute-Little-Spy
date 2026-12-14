# HTTP API — 015 R2 Scope

Roles: **O** Owner · **A** Admin · **An** Analyst · **FS** Field Supervisor · **V** Viewer ·
**PSA** Platform Super Admin. "Analysis roles" means O, A, An and V; **FS is refused with 403**
(FR-009, research R16). All tenant routes require `X-Tenant-Id`, validated against `memberships`.

## Shared analysis query parameters (S2)

`granularity` (`month|quarter|year|custom`) · `period_start` · `period_end` (required iff
`custom`) · `competitor_ids` (repeatable, ≤ 10, as spec 010) · `region_id` · `category` ·
`project_id`. They are canonicalised into the filter set of `data-model.md` §3.

**Response envelope** (shared with spec 010): `{ data, as_of, state: "fresh"|"recomputing"|"computing", sources_href }`.
`computing` means no snapshot exists yet and the inline five-second bound was exceeded, so the
client polls the same URL. `sources_href` is the drill-through to the records (FR-006).

Added error: `422 invalid_period` for an empty range, or an end before the start (spec Edge Cases).

## S2 — Analytical dashboards

| Method & path | Purpose | Roles | Stab. |
|---|---|---|---|
| `GET /analysis/price-positioning?group_by=product\|category` | min, avg, max, price index (FR-012) | analysis | D→S |
| `GET /analysis/market-share` | share by segment × period (FR-013) | analysis | D→S |
| `GET /analysis/trends?metric=revenue\|headcount\|rating\|price` (repeatable) | trend series (FR-013) | analysis | D→S |
| `GET /analysis/locations` | clustered branch points + `nearest_competitor_m` for our branches (FR-014) | analysis | D→S |
| `GET /analysis/locations/cluster/{cluster_id}` | members of one cluster | analysis | D→S |

`api-contracts.md` already lists these four paths as `S`. They are treated as **draft until this
slice's functions and pgTAP are green**, which is the correction spec 010 applied to its own routes.

## S3 — Positioning map and gaps

| Method & path | Purpose | Roles | Stab. |
|---|---|---|---|
| `GET /analysis/positioning-map?x=<metric>&y=<metric>` | points and not-plotted list (FR-018, FR-019) | analysis | D→S |
| `GET /analysis/gaps?type=feature\|segment\|price_band\|region` (optional, repeatable) | ranked gaps with rank basis (FR-020, FR-021) | analysis | D→S |

Added errors: `422 same_axis` when `x = y`, and `422 unknown_metric`.

## S4 — AI insights

| Method & path | Purpose | Roles | Stab. |
|---|---|---|---|
| `POST /insights/swot` · `POST /insights/recommendations` | body: filter set + optional `supersedes_id`; returns `202` with the insight in `queued` | O A An | D→S |
| `GET /insights?kind=&project_id=` | latest version per lineage | O A An **V** | D→S |
| `GET /insights/{id}` | content (edited if present, else AI), `is_ai_generated: true`, `is_human_edited`, `prompt_version`, items with citations, and a per-item `stale_source` flag (FR-026) | O A An **V** | D→S |
| `GET /insights/{id}/versions` | lineage, newest first | O A An V | D→S |
| `PATCH /insights/{id}` | body: `edited_content` (same keys as the AI content) | O A An | D→S |
| `POST /insights/{id}/retry` | re-queue a `failed` insight | O A An | D→S |

Added errors:
- `409 ai_external_disabled`, `409 ai_cap_reached`, `409 ai_purpose_disabled` (FR-027). The
  message names the reason. There is never a silent downgrade.
- `409 insight_not_ready` on PATCH before `ready`.
- `422 edit_keys_mismatch` when the edit adds or drops item keys, which would orphan citations.

**Change to `api-contracts.md`**: reading an insight goes from min role Analyst to **Viewer**
(Clarifications, 2026-12-14). This is an integration-owner edit, made in S4's PR.

## S5 — Sales, revenue, campaigns, promotions

No new route for the tabs. They use the R1 dimension routes `/revenue`, `/sales-estimates`,
`/campaigns`, `/promotions` and `/messaging` with `?company_id=` (research R10).

| Method & path | Purpose | Roles | Stab. |
|---|---|---|---|
| `GET /analysis/promotion-overlap?from=&to=&group_by=product\|category` | approved promotions active in range (FR-031) | analysis | D→S |

## S6 — Research project workspace

| Method & path | Purpose | Roles | Stab. |
|---|---|---|---|
| `GET /projects/{id}/contents` | attached items **visible to the caller**, grouped by kind; counts = rows returned (R11) | all six tenant roles incl. FS (scope-filtered) | D→S |
| `GET /projects/{id}/members` · `POST` · `DELETE /{user_id}` | body `{user_id, project_role}` (FR-033) | O A (write), all (read) | D→S |
| `POST /projects/{id}/archive` · `POST /projects/{id}/restore` | FR-035 | O A An | archive S (R1), restore **new** D→S |

Added error: `422 not_a_member`. A project member must be a current tenant member.

## S7 — Report builder

| Method & path | Purpose | Roles | Stab. |
|---|---|---|---|
| `GET /reports/sections` | the closed section registry with its options schema (R12) | O A An V | D→S |
| `POST /reports` · `PATCH /reports/{id}` · `DELETE /reports/{id}` | `kind: "custom"`, `params.sections` ordered (FR-036) | O A An | S (R1) — body widened |
| `POST /exports` with `{report_id, format: "pdf", locale}` | regenerate from current approved data (FR-037) | O A An **V** | S (R1) |

Added errors: `422 unknown_section` and `422 empty_sections`.

## S8 — Record history, ownership transfer, monthly usage

| Method & path | Purpose | Roles | Stab. |
|---|---|---|---|
| `GET /{dimension}/{id}/history` | timeline of data changes and review transitions with field diffs (FR-040) | O A An | D→S |
| `POST /members/transfer-ownership` | spec 001 FR-029; UI only in R2 | O | S (R1) |
| `GET /usage/monthly?from=YYYY-MM&to=YYYY-MM` | per month: uploads, storage, records, exports, AI tokens and cost by purpose × provider (FR-042) | O A | **new** D→S |

Added error on transfer: `409 ownership_changed`, when a concurrent transfer won the lock (research
R15).

## S9 — AI tuning and usage detail (platform)

All are under `/platform/*`, need a `platform_admins` row, use the service role, and write one
`platform_audit_log` row per call. Tenant `PATCH /ai/config` is **unchanged** (FR-046).

| Method & path | Purpose | Stab. |
|---|---|---|
| `GET /platform/ai-usage?month=&tenant_id=&purpose=&provider=` | tokens, cost, latency p50/p95, failure rate, fallback rate (FR-043) | D→S |
| `GET /platform/ai-config/versions` · `GET /platform/ai-config/versions/{id}` | version history | D→S |
| `POST /platform/ai-config/versions` | create a `proposed` version from a full config body | D→S |
| `POST /platform/ai-config/versions/{id}/trial` | enqueue `ai_eval_trial` per purpose; `202` | D→S |
| `GET /platform/ai-config/versions/{id}/trials` | score, cost, latency vs the active version | D→S |
| `POST /platform/ai-config/versions/{id}/apply` | make active; takes effect without a deploy (FR-045) | D→S |
| `POST /platform/ai-config/versions/{id}/revert` | apply a copy of version `{id}` | D→S |

**Retry (Principle VIII)**: a failed trial is retried by POSTing `/trial` again for the same
version. The screen shows the error and a Retry button that does this. Trial cost is recorded in
`ai_eval_runs.cost_usd` only, never in `ai_usage` (research R18).

Added errors: `409 not_proposed` on applying a non-proposed version, and
`422 provider_not_configured` when the config names a provider with no credential set.

## S10 — Scheduled reports (only if A11 = R2)

| Method & path | Purpose | Roles | Stab. |
|---|---|---|---|
| `GET /report-schedules` · `POST` · `PATCH /{id}` · `DELETE /{id}` | body `{report_id, recurrence, recipient_user_ids[]}` (FR-048) | O A An | not in OpenAPI unless A11 = R2 |

Added error: `422 recipient_not_member`.
