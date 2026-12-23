# HTTP API Contract: R2 Scope

Every route needs `Authorization` and `X-Tenant-Id`. Errors are problem+json (spec `001` §4). New operations start as `draft` and become `stable` under the rule in `contracts/README.md`.

"Analysis readers" means Owner, Admin, Analyst and Viewer. A Field Supervisor gets `403 role_not_permitted`.

## 1. Records (US1, US2)

| Operation | Roles |
|---|---|
| `GET /sales-estimates`, `/campaigns`, `/promotions` and `GET /{…}/{id}` | Analysis readers; a Viewer sees approved rows only. Field Supervisors are refused until their assigned areas can be enforced |
| `POST`, `PATCH`, `DELETE` on the same | Owner, Admin, Analyst |

They follow the shared record routes in `routers/records.py`: created as `draft`, cursor paging, `reason` for approved rows.

**Filters**

| List | Filters |
|---|---|
| `/sales-estimates` | `company_id`, `product_id`, `location_id`, `basis`, `granularity` + `period_start` |
| `/campaigns` | `company_id`, `granularity` + `period_start` (overlap) |
| `/promotions` | `company_id`, `campaign_id`, `product_id`, `granularity` + `period_start` (overlap) |

**Changes to existing records** (all additive)

| Dimension | Change |
|---|---|
| `revenue` | `company_id`, `basis`; `product_id` optional; one of `company_id` and `product_id` required |
| `market-share` | `category` in requests (text, resolved to a category); `category_id` and `category` in responses |
| `reviews` | `reviewed_on` |
| `products` | `category_id` in responses, read-only |

## 2. Categories

`GET /product-categories` returns `{items: [{id, name}], next_cursor}` for every member. Viewers see categories used by an approved product or an approved market share record. The list returns only categories used by at least one product or market share record the caller can read. Unused categories stay stored but hidden.

## 3. Drill-through lists

To let every figure open its records, these lists accept `approved_only=true`:

| List | Added filters |
|---|---|
| `/prices` | `category_id`, `uncategorised=true`, `product_id`, `in_force_on` (a date: each product's latest price in force then), `convertible=true`, `limit`, `cursor` |
| `/locations` | `has_coordinates` (true or false), `limit`, `cursor` |
| `/revenue` | `category_id` (by the record's product), `basis`, `level` (`company` or `product`), `convertible=true`, `granularity` + `period_start` |
| `/market-share` | `category_id`, `overall=true`, `granularity` + `period_start` |
| `/headcount` | `latest=true` (the newest `as_of` in the period; ties go to the newest record), `granularity` + `period_start` |
| `/reviews` | `category_id`, `granularity` + `period_start` (by `reviewed_on`) |
| `/products` | `category_id` |
| `/features` | `category_id`, `name` |

With `approved_only=true` the response adds `total`, the full matching count. `/prices` and `/locations` always return `total`.

`convertible=true` keeps only records with a usable exchange rate. Figures in base currency put it in their `drill`, so the two counts agree.

## 4. Analysis views (US3, US6, US7)

The branch map has three names: the view kind is `branch_map`, the API path is `/analysis/locations`, and the page is `/analysis/map`.

| Operation | View |
|---|---|
| `GET /analysis/price-positioning` | `price_positioning` |
| `GET /analysis/market-share` | `market_share` |
| `GET /analysis/trends` | `trends` |
| `GET /analysis/locations` | `branch_map` |
| `GET /analysis/positioning-map` | `positioning_map` |
| `GET /analysis/gaps` | `gaps` |

Query parameters, states, envelope, caching and refusals are those of spec `010` `contracts/http-api.md` §2, §3, §6 and §7, with these differences:

- `product_category_id` now filters, on these views and on the two existing ones. An id not in the tenant is `404 not_found`.
- `/analysis/gaps` ignores `competitor_ids`; it always covers every tracked competitor. The other five accept none, up to the spec `010` limit of ten. With none, they show our company only and every index is `null`.
- For `trends`, `period_start` is the last period shown.
- `project_id` is not accepted until spec `009` exists (T081).

Every figure object carries `records` (count) and `drill` (`{path, query}`), which opens exactly those records.

**Rules**

- **Price groups:** by category, or by product when `product_category_id` is set. Products with no category form one group whose `id` is `null`.
- **Share in `trends` and `positioning-map`:** the segment share when `product_category_id` is set, otherwise the overall share.
- **Revenue in `trends` and `positioning-map`:** when `product_category_id` is set, only product rows in that category count. A company-level row has no category and is never used.
- **Figures without a category:** headcount, branch counts and the branch map ignore `product_category_id`. The screen says so when a category is chosen.
- **Conflicts in `trends` and `positioning-map`:** a share or revenue figure with conflicting records has `value: null` and `conflict: true`. Its `drill` opens those records.
- **Conflicts in `market-share`:** `conflict` is set on the segment, or on `overall`, and `unknown_pct` is `null`. For `duplicate`, `share_pct` is `null` for each company with more than one record. For `over_100`, every `share_pct` stays as recorded and is not rescaled. If both apply, `conflict` is `duplicate`.
- **Gap items:** `drill` opens the evidence for every company: features with that name, products in the category, prices in force in the category, or branches in the region.

### Figures

```jsonc
// price-positioning
{ "groups": [ { "kind": "category|product", "id": "…", "name": "…",
    "companies": { "<company_id>": { "min": 0, "avg": 0, "max": 0, "index": 100, "records": 0, "drill": {} } } } ],
  "currency": "SAR", "unconvertible": 0 }

// market-share
{ "segments": [ { "category_id": "…", "name": "…",
    "companies": { "<company_id>": { "share_pct": 0, "records": 1, "drill": {} } },
    "unknown_pct": 0, "conflict": null } ],
  "overall": { "companies": {}, "unknown_pct": 0, "conflict": null },
  "unplaced_periods": 0 }
// conflict: null | "duplicate" | "over_100"

// trends — 36 periods, oldest first; a missing value is null, never 0
{ "periods": ["2024-01"],
  "series": { "<company_id>": {
      "price": [], "share": [], "headcount": [], "rating": [],
      "revenue": { "reported": [], "estimated": [], "observed": [] } } },
  "undated_reviews": 0, "unplaced_periods": 0, "unconvertible": 0 }
// each point: { "value": 0, "records": 0, "drill": {}, "from_products": false, "conflict": false } | null

// locations
{ "branches": [ { "id": "…", "company_id": "…", "name": "…", "region_id": "…", "lat": 0, "lng": 0 } ],
  "nearest": { "<own_branch_id>": { "branch_id": "…", "company_id": "…", "metres": 0 } },
  "companies": { "<company_id>": { "records": 0, "drill": {}, "unplaced": 0, "unplaced_drill": {} } } }

// positioning-map
{ "companies": { "<company_id>": {
      "price_index": {}, "feature_coverage": {}, "average_rating": {}, "branch_count": {},
      "market_share": {}, "headcount": {}, "revenue": { "basis": "reported|estimated" } } } }
// each measure: { "value": 0, "records": 0, "drill": {}, "conflict": false } | null

// gaps
{ "confirmed": [ { "kind": "feature|segment|price_band|region", "id": "…", "name": "…",
      "band": "budget|mid|premium", "absent": 0, "present": ["…"], "own_present": false, "records": 0, "drill": {} } ],
  "needs_research": [ { "…": "as above", "unknown": ["<company_id>"] } ],
  "price_band_rule": { "budget_below_pct": 80, "premium_above_pct": 120 },
  "categories_without_bands": [ { "id": "…", "name": "…" } ], "tracked": 0 }
```

### Executive dashboard

`own_share_largest_segment` returns the segment's name in `segment`. When it falls back to the overall share, `segment` is `null` and `overall` is `true`.

## 5. History and ownership (US9)

| Operation | Roles |
|---|---|
| `GET /{dimension}/{id}/history` for every reviewable dimension, companies included | Owner, Admin, Analyst |
| `POST /members/transfer-ownership` (exists, unchanged) | Owner |

```jsonc
{ "items": [ { "at": "…", "kind": "edit|review", "actor": { "id": "…", "name": "…" },
    "version_no": 2, "changes": { "amount": { "before": 10, "after": 12 } },
    "from_state": "submitted", "to_state": "approved", "reason": "…" } ],
  "next_cursor": null, "draft_edits_since": "…" }
```

Newest first. `actor` is `null` for the system. Names are read from profiles at request time, so an erased person shows as erased. `draft_edits_since` is when draft edits started being recorded. A record in another tenant is `404`.

## 6. New problem slugs

| Slug | Status | When |
|---|---|---|
| `period_label_invalid` | 422 | `period` is not a period label |
| `date_range_invalid` | 422 | `ends_on` is before `starts_on`; names both fields |
| `company_mismatch` | 422 | A product, branch or campaign belongs to another company |
| `sales_detail_required` | 422 | A sales estimate names no product, branch or units |
| `category_requires_company` | 422 | A segment share has a subject other than a company |
