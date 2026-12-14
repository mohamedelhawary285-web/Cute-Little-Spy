# SQL Interface — 015 R2 Scope

Every function below is authored by Claude Code and covered by pgTAP written first and failing
(Principle IX, III). These are the conventions, unless a row says otherwise:

- `security invoker`: RLS applies to the caller.
- `stable`.
- An explicit `p_tenant_id uuid` first argument, which isolates on the worker's service-role path
  (spec 010 R3).
- Reads `v_approved_*` only and excludes archived companies.
- Raises `22023` on an invalid filter set.

## Aggregations (S2, S3, S5)

| Signature | Returns | Guarantees |
|---|---|---|
| `app.analysis_price_positioning(p_tenant_id uuid, p_filters jsonb) → setof record` | `company_id, group_key, min_price, avg_price, max_price, price_index, excluded_unconvertible int` | base currency at each price's date. An unconvertible price is excluded and counted, never converted at a guessed rate |
| `app.analysis_share_trends(p_tenant_id uuid, p_filters jsonb) → setof record` | `series, company_id, segment, period_start, value` | periods cut by `app.analysis_period_bounds` in the tenant timezone, `custom` included |
| `app.analysis_locations_map(p_tenant_id uuid, p_filters jsonb) → setof record` | `location_id, company_id, is_own, lon, lat, region_id, nearest_competitor_m` | nearest uses KNN on `geography`. Locations without approved coordinates come back with null `lon`/`lat` and the client lists them as unmapped |
| `app.analysis_positioning_map(p_tenant_id uuid, p_filters jsonb) → setof record` | `company_id, x, y, not_plotted_reason` | `x ≠ y` metric keys, else `22023`. A null value is never coerced to 0 |
| `app.analysis_gaps(p_tenant_id uuid, p_filters jsonb) → setof record` | `gap_type, subject_key, subject_label, competitors_present uuid[], competitors_absent int, our_presence bool, rank int` | gap iff `cardinality(competitors_present) ≤ 1`. The order is `competitors_absent desc, our_presence asc, subject_label`. Bands are five equal-width bands per category (R5) |
| `app.analysis_promotion_overlap(p_tenant_id uuid, p_filters jsonb) → setof record` | `promotion_id, company_id, product_id, category, starts_on, ends_on, mechanic` | `daterange(starts_on, ends_on, '[]') && <filter range>` |

Each is registered in `app.analysis_compute` under its `analysis_view_kind`, and its dimensions
are added to `app.analysis_dep_pairs`. Approval and un-approval of any contributing dimension then
invalidates exactly the dependent snapshots (spec 010 FR-027 carries over).

## Period resolution (S2)

`app.analysis_period_bounds` gains the `custom` branch: `[period_start, period_end + 1)` in the
tenant timezone. `app.analysis_comparison` and `app.analysis_executive` keep raising `22023` for
`custom`.

## Insights (S4)

| Signature | Security | Guarantees |
|---|---|---|
| `app.insight_create(p_kind app.insight_kind, p_filters jsonb, p_fact_pack jsonb, p_project_id uuid, p_supersedes uuid) → uuid` | invoker | caller must be O, A or An (policy). It inserts `queued` and enqueues `ai_insight` with `(tenant_id, insight_id)` |
| `app.insight_complete(p_tenant_id uuid, p_insight_id uuid, p_content jsonb, p_prompt_version text, p_citations jsonb) → void` | **definer**, worker only (`EXECUTE` revoked from `authenticated`) | rejects unless every citation is in `fact_pack`, every item has ≥ 1 citation, and `recommendations` has 3–5 moves. It sets `ready` and writes `ai_content` once |
| `app.insight_fail(p_tenant_id uuid, p_insight_id uuid, p_error text) → void` | definer, worker only | `failed` with a user-visible error |
| `app.insight_items(p_insight_id uuid) → setof record` | invoker | `item_key, text, citations jsonb, stale_source bool`. Stale means some citation is absent from its `v_approved_*` view as read by the caller (R8) |

Trigger `tg_insight_ai_content_immutable` rejects any update of `ai_content`, `fact_pack` or
`prompt_version` once set, and any user update outside `edited_*`.

## Read models (S8, S9)

| Signature | Security | Guarantees |
|---|---|---|
| `app.record_timeline(p_record_kind text, p_entity_id uuid) → setof record` | invoker | `p_record_kind` must be in the allow-list of tables carrying `record_history`, else `22023` (research R13). Returns `at, actor_id, kind ('change'|'transition'), from_state, to_state, field, before, after`, in time order. Returns nothing for a row the caller cannot read |
| `app.usage_month(p_tenant_id uuid, p_month date) → jsonb` | invoker, O/A | the totals equal the metered sources for the month. The current month is computed live (R17) |
| `app.ai_usage_detail(p_month date) → setof record` | definer, platform only | per tenant × purpose × provider: tokens, cost, p50/p95 latency, failure rate, fallback rate |

## Platform AI configuration (S9)

| Signature | Security | Guarantees |
|---|---|---|
| `app.ai_config_apply(p_version_id uuid, p_actor uuid) → void` | definer, platform only | in one transaction: lock the active row, mark it `retired`, mark this one `active`, rewrite `ai_provider_config`, and write `platform_audit_log`. It raises `P0001 not_proposed` otherwise |

## Ownership transfer (S8; amends spec 001)

`app.transfer_ownership` (spec 001, FR-029) gets one added obligation. It takes
`select … for update` on **every Owner membership of the tenant** before checking, so concurrent
transfers serialise. A transfer that loses the lock and finds the precondition changed raises
`P0001 ownership_changed` (research R15).

## pgTAP files (numbers assigned when the slice starts, after R1's)

| Proves | Slice |
|---|---|
| each new aggregation reads approved only: a seeded record in every non-approved state and an archived company contribute nothing | S2, S3, S5 |
| cross-tenant: tenant A's call with tenant B's id returns nothing, for every new function | all |
| FS is refused by every analysis snapshot and insight policy | S2–S4 |
| gap rule and ranking on a fixed seed | S3 |
| `insight_complete` rejects an outside-pack citation, an uncited item, and 2 or 6 moves; `ai_content` is immutable | S4 |
| **no policy references `project_members`** (catalogue scan) | S6 |
| `record_timeline` refuses Viewer and FS | S8 |
| concurrent transfer leaves ≥ 1 Owner at every commit | S8 |
| platform tables are unreachable by `authenticated` | S9 |
| `020_rls_coverage` passes with the new tables | all |
