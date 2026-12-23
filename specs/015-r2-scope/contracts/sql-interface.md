# SQL Interface Contract: R2 Scope

All functions set `search_path = ''`, have `PUBLIC` execute revoked, and use schema-qualified names. Drafted by the implementer model; reviewed and fixed by Claude Code, which also writes the pgTAP tests.

## 1. Functions

| Function | Security | Purpose |
|---|---|---|
| `app.category_key(text) → text` | invoker, immutable | The matching key of research R1 |
| `app.tg_product_category_sync()` | definer trigger | Finds or creates the category and sets `products.category_id` |
| `app.resolve_product_category(uuid, text) → uuid` | definer | Same lookup for market share. Owner, Admin or Analyst of that tenant only |
| `app.period_label_range(text) → daterange` | invoker, immutable | Null for text that is not a label |
| `app.tg_period_label_valid()` | invoker trigger | Before insert or update of `period` |
| `app.tg_revenue_company()` | invoker trigger | Fills or checks `revenue.company_id` |
| `app.analysis_price_positioning(uuid, jsonb) → jsonb` | invoker, stable | §4 of the HTTP contract |
| `app.analysis_market_share(uuid, jsonb) → jsonb` | invoker, stable | as above |
| `app.analysis_trends(uuid, jsonb) → jsonb` | invoker, stable | as above |
| `app.analysis_branch_map(uuid, jsonb) → jsonb` | invoker, stable | as above |
| `app.analysis_positioning_map(uuid, jsonb) → jsonb` | invoker, stable | as above |
| `app.analysis_gaps(uuid, jsonb) → jsonb` | invoker, stable | as above |
| `app.tg_draft_edit_history()` | definer trigger | Research R13 |

## 2. Replaced functions

| Function | Change |
|---|---|
| `app.analysis_comparison` | Applies `product_category_id` to products, features and prices. Company share uses overall rows only |
| `app.analysis_executive` | Largest segment (data-model §10) |
| `app.analysis_dep_pairs` | Dependencies per view (§3) |
| `app.analysis_compute` | Dispatches the new views. Guard, registration order and `stale_gen` test unchanged |

Every aggregate must refuse a tenant that is not active with `P0021`, as the existing two do. The new aggregates accept an empty `competitor_ids` and then cover our company only, except `app.analysis_gaps`, which ignores `competitor_ids` and always covers every tracked competitor.

`0061` changes what `app.analysis_comparison` and `app.analysis_executive` return. It therefore deletes every saved `comparison` and `executive_dashboard` snapshot, as `0048` did, so no old figure is served as fresh. They are recomputed on the next request.

## 3. Dependencies per view

| View | Dimensions | Grain |
|---|---|---|
| `price_positioning` | company, product, price, fx_rate | per company; fx tenant-wide |
| `market_share` | company, market_share | per company |
| `trends` | company, product, price, market_share, headcount, review, revenue, fx_rate | per company; fx tenant-wide |
| `branch_map` | company, location | per company |
| `positioning_map` | all of the above plus product_feature and location | per company; fx tenant-wide |
| `gaps` | company, product, product_feature, price, location, fx_rate | all tenant-wide |
| `executive_dashboard` | adds nothing: market_share is already there | unchanged |

`app.analysis_compute` adds our own company's rows from the same table, not from a second hard-coded list.

## 4. Error codes

| SQLSTATE | Constraint or message | HTTP slug |
|---|---|---|
| `23514` | `*_period_label_chk` | `period_label_invalid` |
| `23514` | `*_dates_chk` | `date_range_invalid` |
| `23503` / `23514` | `*_same_company_*` | `company_mismatch` |
| `23514` | `sales_estimates_detail_chk` | `sales_detail_required` |
| `23514` | `market_share_category_subject_chk` | `category_requires_company` |

Triggers raise `23514` with the constraint name set, so the API's existing constraint-name mapping applies.

## 5. Registration of a new reviewable table

All of these are required, and a pgTAP test checks each: the `app.reviewable_dimension` value, the four guards, the `0032` select policy (which on `sales_estimates`, `campaigns` and `promotions` must also refuse Field Supervisors), an approved view, a `v_review_queue` branch and column grants that omit `review_state`.
