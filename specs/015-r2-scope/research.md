# Research: R2 Scope — MVP Completion

**Spec**: [spec.md](./spec.md) · **Date**: 2026-12-22 · Findings are from the repository at `82920a1`.

## R1 — A segment needs a category table

**Decision**: Add `product_categories` and `products.category_id`. A trigger fills `category_id` from the existing free-text `products.category`, matching on a cleaned-up key (Unicode-normalised, trimmed, single-spaced, lower-cased). The first spelling seen is the display name. Users keep typing a category; nobody manages a list.

**Rationale**: `products.category` is nullable free text, so "Snacks" and "snacks " are two values. The analysis filter already takes `product_category_id` as a uuid and includes it in the snapshot hash, but no table defines it and `app.analysis_comparison` ignores it. A segment and that filter are the same thing, so one table fixes both.

**Alternatives considered**: Matching text at query time leaves the uuid filter meaningless. A tenant-managed list was declined in the clarification. Merging Arabic spelling variants automatically risks joining different words.

## R2 — Period labels get one format

**Decision**: `YYYY`, `YYYY-Qn` or `YYYY-MM`. A trigger checks inserts and changes to `period` on `market_share`, `revenue` and `sales_estimates`. Existing values that do not fit are left alone, excluded from period figures and counted as `unplaced_periods`. A figure uses only records whose label has the same granularity as the filter; months are never added up into a quarter.

**Rationale**: These are the labels `app.analysis_comparison` already matches. A trigger, unlike a CHECK, lets an old row with an unusual label still move through review.

**Alternatives considered**: Converting to a date range is a larger change to a stable contract. Rewriting old values means guessing.

## R3 — Revenue: company level and basis

**Decision**: `revenue` gains `company_id` (required, backfilled from the product), `product_id` becomes nullable, and `basis` is added as `reported`, `estimated` or `observed`. Existing rows and requests that omit `basis` become `estimated` (product owner, 2026-12-22).

For one company, period and basis, a company-level row is the figure. Without one, the figure is the sum of its product rows and says so. Two or more company-level rows are a conflict, shown and not resolved.

When a category is chosen, only product rows in that category count. A company-level row has no category, so using it would credit the whole company's revenue to one category. Without matching product rows there is no value.

**Rationale**: Today revenue must name a product, so a published company total cannot be stored. An optional `basis` keeps `POST /revenue` compatible.

**Alternatives considered**: Defaulting to `reported` would present unverified values as published.

## R4 — Sales estimates stay a separate table

**Decision**: `sales_estimates` holds branch-level or unit-level figures. It never feeds a company revenue figure.

**Rationale**: It matches `architecture/database.md` and traceability row 8. In one table, branch rows would be mistaken for parts of company revenue.

## R5 — Conversion date for a period

**Decision**: Convert at the rate in force on the period's last day. Records with no rate by then are counted as unconvertible.

**Rationale**: Revenue has a period, not a date. The rule follows D5 (the record's own date) and is stated on screen.

## R6 — Six new snapshot views, unchanged hash

**Decision**: Add `price_positioning`, `market_share`, `trends`, `branch_map`, `positioning_map` and `gaps` to `app.analysis_view_kind`. The filter hash does not change:

- `trends` always computes 36 periods; the client shows 12 by default.
- `positioning_map` always computes all seven measures; the client picks two.

**Rationale**: Migration `0024` was designed for this. Extra hash inputs would create more snapshots and need matching SQL and Python changes for no benefit. New enum values must be committed before use, so they get their own migration.

## R7 — Staleness for the new dimensions

**Decision**: Add `revenue`, `headcount` and `review` to `app.analysis_dimension` and attach the existing trigger to those tables. `gaps` depends on every tracked competitor, so its dependency rows have a null `company_id`, which `app.invalidate_analysis_snapshots` already treats as tenant-wide.

**Consequence**: A category gained by a product is covered by the `product` dimension. Dependencies for the `comparison` view do not change.

## R8 — Rating trends need a review date

**Decision**: Add a nullable `reviews.reviewed_on`. Rating trends use it. Reviews without it still count in the overall average and are reported as undated.

**Rationale**: `reviews` only has `created_at`, the entry date. Using that would draw a trend of data entry.

## R9 — Prices in the gap list

**Decision**: Use each product's latest approved price in force at the end of the period. The category average is taken over those same prices.

**Rationale**: "Is anyone in this band?" is about current presence. Spec 010's rule, prices starting within the period, would show a stable price as absent. Price positioning keeps spec 010's rule so it agrees with the comparison.

## R10 — Charts

**Decision**: Recharts `3.11.3`, already installed, under D58 / ADR 0015. Reuse the direction and theme handling in `price-index-chart.tsx`.

## R11 — Map

**Decision**: MapLibre GL (named in `architecture/frontend.md` §1) with self-hosted vector tiles in one PMTiles file (product owner, 2026-12-22). Versions read from the npm registry on 2026-12-22:

| Package | Version | Licence |
|---|---|---|
| `maplibre-gl` | 6.23.1 | BSD-3-Clause |
| `pmtiles` | 4.5.0 | BSD-3-Clause |
| `@protomaps/basemaps` | 5.7.2 | BSD-3-Clause |
| `@mapbox/mapbox-gl-rtl-text` | 1.0.0 | BSD-2-Clause |

The file is an OpenStreetMap extract for the Gulf region, served from Frankfurt by HTTP range requests. The Arabic text plugin, fonts and icons are served from `apps/web/public/map/`. The address of the map file is the `NEXT_PUBLIC_MAP_TILES_URL` setting, one per environment. The map shows OpenStreetMap attribution. Compatibility of these versions with each other and with MapLibre 6 is not yet proven; T050 proves it before any screen depends on it.

**Rationale**: No outside service learns which areas a customer views.

**Alternatives considered**: A hosted tile service was declined.

**Open**: Hosting the file adds a storage location, which Principle VII requires to have a decision record. T049 writes it.

## R12 — Nearest competitor branch

**Decision**: PostGIS nearest-neighbour search on the existing `locations_geom_gix` index, using `geography` distance in metres.

## R13 — History of drafts

**Decision**: A trigger writes a `record_history` version when a user edits a record that is not approved. The approved-edit functions keep writing their own version, and the trigger skips them through `app.review_write_intent()`. `record_history.reason` is required and a draft edit has no reason, so the trigger stores the fixed text `Draft edit`.

**Consequence that changes behaviour**: `app.transition_record` reads the last editor from `record_history`. After this change, someone who edits a pending record can no longer approve it. That is what Constitution X requires ("submitted or last edited"); today the edit is not recorded, so it is not enforced. Edits made before this change cannot be recovered, and the screen says so.

**Alternatives considered**: `audit_log` records that a draft changed but not its values. A second history table would leave the approval gap open.

## R14 — Exports, email, usage and import

| Needed by | Missing today | Owner |
|---|---|---|
| CSV and XLSX export (FR-011) | Shared export service | Spec 012 |
| Import of sales and campaign files (FR-012) | `app.tg_method_manual_only()` refuses imported rows | Spec 006 |
| Ownership emails (FR-052) | Email sending from the API | Spec 002 |
| Monthly usage (FR-053) | `usage_monthly` | Spec 013 |

**Decision**: Do not build partial versions here. Tasks that need them are marked blocked.

## R15 — Paging the drill-through lists

**Decision**: `GET /prices` and `GET /locations` gain `limit` and `cursor` using the existing `api.pagination` helpers, while `total` stays the full count. This closes A30.

**Rationale**: Both are marked `stable` and still return every row. The other dimensions already page.
