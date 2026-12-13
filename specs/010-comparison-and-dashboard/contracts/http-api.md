# HTTP API — Unified Comparison, Executive Dashboard and Snapshots (spec 010)

Two read operations. Both require `Authorization: Bearer <jwt>` and `X-Tenant-Id`, like every tenant
route. Router bodies may be delegated behind this contract and the schema; the contract itself is not.

## 1. Operations

| Method & path | Purpose | Min role | Stability |
|---|---|---|---|
| `GET /analysis/comparison` | Unified market comparison: feature matrix, price min/avg/max and index, share, presence | Viewer | **D** → `S` when this spec's migrations and pgTAP are green |
| `GET /analysis/dashboard/executive` | The KPI set for the executive view | Viewer | **D** → `S` on the same condition |

**"Min role: Viewer" excludes the Field Supervisor.** Roles are never compared ordinally in this
project. The permitted set is exactly `owner`, `admin`, `analyst`, `viewer`, enforced by
`require_role` **and** by the RLS select policy (FR-022). A Field Supervisor receives `403`
`role_not_permitted` and no aggregate, count or filter set in the body.

`GET /analysis/positioning-map` and `GET /analysis/gaps` remain **`draft` and unimplemented** (D15).
`GET /analysis/price-positioning`, `/market-share`, `/trends` and `/locations` are **R2** and are not
implemented here.

## 2. Query parameters — identical on both operations

| Parameter | Type | Required | Notes |
|---|---|---|---|
| `competitor_ids` | repeated uuid | comparison: ≥ 1 · dashboard: optional | **At most 10** (FR-012). Our company is implicit and must not be passed |
| `granularity` | `month \| quarter \| year` | yes | FR-002a. No other value is accepted |
| `period_start` | date | yes | Must be the **first day** of the named period in the tenant's timezone, else `analysis_period_invalid` |
| `region_id` | uuid | no | Includes descendant regions via `app.region_descendants` (FR-009, FR-033 scenario 5) |
| `product_category_id` | uuid | no | |
| `project_id` | uuid | no | Narrows only (D25, FR-033). Never widens, and no access decision consults project membership |

The server canonicalizes these into the filter set of `data-model.md` §6 and digests it. Two
requests differing only in competitor order, or in duplicate competitor ids, **must** resolve to the
same snapshot — a test asserts it.

A `project_id` whose project does not contain a requested competitor narrows the comparison set to
the intersection; it never adds a company and never errors for the exclusion.

## 3. Response states

Both operations return `200` in all three states. The state is explicit in the body; it is never
inferred from a missing field, and a `stale` or `computing` response is never an error.

```jsonc
{
  "state": "fresh | stale | computing",
  "computed_at": "2027-01-24T09:15:00Z",   // null only when state=computing with no prior figure
  "stale_since": "2027-01-24T09:40:12Z",   // present when state=stale
  "filters": { /* the canonical filter set that produced these figures (FR-002) */ },
  "figures": { /* view-specific; see §4 and §5 */ },
  "record_counts": { /* approved-record count behind each figure (FR-010) */ },
  "unconvertible_prices": 0,               // FR-006 — never silently dropped
  "compute_error": null                    // string when a recomputation exhausted its attempts (FR-028)
}
```

| State | Means | Body carries |
|---|---|---|
| `fresh` | No consumed record has changed since `computed_at` | Final figures |
| `stale` | A consumed record changed; recomputation is under way | **The last computed figures**, their original `computed_at`, and `stale_since`. Never blank, never an error (FR-026) |
| `computing` | A question with no prior figure that exceeded the 5-second inline bound | `figures: null`, `computed_at: null`. The client renders the computing state, not an empty dashboard (FR-030) |

**`compute_error` does not change the state.** A failed recomputation stays `stale` and keeps serving
its last values, with the error alongside (FR-028). The figure never disappears because the job that
would refresh it failed.

## 4. `GET /analysis/comparison` figures

```jsonc
"figures": {
  "companies": [ { "company_id": "...", "is_own": true, "name": "...", "archived": false } ],
  "features": [ {
      "feature_id": "...",
      "cells": { "<company_id>": "holds | does_not_hold | not_known" },
      "own_position": "leads | lags | level"
  } ],
  "prices": { "<company_id>": {
      "min": 0, "avg": 0, "max": 0, "currency": "SAR",
      "index": 100, "records": 0, "unconvertible": 0
  } },
  "market_share": { "<company_id>": { "share_pct": 0, "segment": "...", "approved": true } },
  "presence": { "<company_id>": { "locations": 0, "region_id": "...", "includes_descendants": true } }
}
```

Contract rules:

1. `cells` carries **three** values and `not_known` is distinct from `does_not_hold` (FR-003). A
   missing key is not permitted — every company in the comparison set appears in every feature's
   `cells`.
2. All money is in the tenant's base currency, converted at the rate applicable to each record's own
   effective date (FR-006, D5). `index` is against the comparison set's average, 100 = average.
3. `market_share.approved` is `false` only when no share is approved for that company and period; the
   client then shows no share rather than inferring one (FR-008). `share_pct` is absent, not zero.
4. `presence.locations` is a **count**. There is no geometry in this response — the locations map is
   R2 (FR-009).
5. An archived company that was in the request appears with `archived: true` and empty figures, so the
   screen can say why rather than silently shrinking (Edge Cases).

## 5. `GET /analysis/dashboard/executive` figures

```jsonc
"figures": {
  "competitors_tracked":      { "value": 0, "period": {...} },
  "approved_records_added":   { "value": 0, "period": {...} },
  "own_price_index":          { "value": 100, "period": {...} },
  "features_leading":         { "value": 0, "period": {...} },
  "features_lagging":         { "value": 0, "period": {...} },
  "own_share_largest_segment":{ "value": null, "segment": null, "period": {...} },
  "own_vs_competitor_locations": { "own": 0, "competitors": 0, "period": {...} },
  "review_queue":             { "href": "/app/review", "count": null },  // omitted entirely for a Viewer
  "data_freshness":           { "oldest_computed_at": "...", "recomputing": false }
}
```

Contract rules:

1. Each KPI carries its period and the dashboard's `computed_at`, and each has a `link` the client
   resolves to the comparison or record list it came from, carrying the same filter set (FR-015).
2. Every KPI is derived from the **same aggregates** as the comparison, so a KPI and the comparison
   figure behind it cannot disagree (FR-017).
3. `value: null` means *no approved data for this period* and the client renders the named empty
   state. It never means zero (FR-013). `0` means genuinely zero.
4. **`review_queue` carries no count.** Its `count` field is **always `null`** and exists only so the
   shape is stable if a future release, under an amended Principle V, were permitted to populate it.
   A count of records awaiting review is a count of **non-approved** records, and Principle V allows
   only approved records to feed a dashboard (FR-016a). The pending count lives on spec `005`'s
   review queue, which this field is a route to. An implementation that populates `count` is a
   constitution violation, not a feature.
5. **`review_queue` is omitted from the response for a Viewer** — `roles-and-permissions.md` §2 rule
   3 makes non-approved work invisible to a Viewer, and the queue is not theirs to open. A Viewer's
   dashboard is complete at **eight** items; the client must not render a gap, a placeholder or a
   disabled tile for the ninth.

## 6. Problem responses

Extends spec `001` §4. Every error is problem+json.

| Condition | Slug | HTTP |
|---|---|---|
| More than ten `competitor_ids` | `comparison_too_many_competitors` | 422 |
| No `competitor_ids` on the comparison | `comparison_no_competitors` | 422 |
| `granularity` not one of the three values | `analysis_granularity_invalid` | 422 |
| `period_start` is not the first day of the named period | `analysis_period_invalid` | 422 |
| Caller is a Field Supervisor, or holds no permitted role | `role_not_permitted` | 403 |
| Caller is not a member of `X-Tenant-Id` | `not_a_member` | 403 |
| Tenant suspended | `tenant_suspended` | 423 |
| `region_id`, `product_category_id`, `project_id` or a `competitor_id` not in this tenant | `not_found` | 404 |

The 404 is deliberate for a cross-tenant id: a 403 would confirm the id exists somewhere.

## 7. Caching and conditional requests

- `Cache-Control: private, no-store`. A figure is tenant data and must not be cached by the CDN
  (Bunny sits in front of `web`, not the API, but the header is stated so nothing downstream decides
  otherwise).
- `ETag` is the snapshot's `filter_hash` plus `computed_at`; a `304` is permitted for a `fresh`
  response only. A `stale` or `computing` response is never served as `304`, because the client must
  see the marker change.
- `last_read_at` on the snapshot is updated on every served read, including a `304` — it is the
  retention sweep's only input (FR-029).

## 8. Test obligations (pytest)

| Test | Asserts |
|---|---|
| Role matrix | Owner, Admin, Analyst, Viewer succeed; **Field Supervisor 403**; non-member 403; suspended tenant 423 |
| Cross-tenant sweep | A tenant-A token with any tenant-B id returns 403/404 and discloses no figure, count or filter set |
| Competitor ceiling | 10 succeeds; 11 returns `comparison_too_many_competitors`; the response is never truncated to 10 |
| Filter canonicalization | Reordered and duplicated `competitor_ids` resolve to the same snapshot |
| Period validation | A mid-month `period_start` is refused; each granularity resolves in the tenant's timezone |
| Inline bound | A cold request that exceeds 5 s returns `state: computing` with `figures: null`; no request is held longer (SC-013) |
| Staleness | After an approval, the response is `state: stale` with the **old** `computed_at` and the old figures; after recomputation it is `fresh` with new values (FR-026, SC-006) |
| Failure | With recomputation dead-lettered, the response is still `stale`, still carries figures, and carries `compute_error` (FR-028) |
| Viewer KPI gating | A Viewer's body **omits** `review_queue`; an Analyst's includes it; and in **every** role's body `review_queue.count` is `null` and no field anywhere carries a non-approved count |
| No audit on read | A figure read writes **no** `audit_log` row (FR-037's negative half; research R15) |
| Approved-only | With a pending record in every state and an archived company seeded, every `record_counts` value equals the approved, non-archived population |
