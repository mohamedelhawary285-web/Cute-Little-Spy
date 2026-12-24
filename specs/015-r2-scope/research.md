# Research: R2 Scope — Products, Branches and Campaigns

**Spec**: [spec.md](./spec.md) · **Date**: 2026-12-22, revised 2026-12-24

Entry numbers are kept. R3 to R5, R7 to R9 and R12 (old form) supported parked or removed work; their text is at `88758e1`.

## R1 — A segment needs a category table (built)

`product_categories` and `products.category_id`, filled by a trigger from the free-text `products.category` on a cleaned-up key. The first spelling seen is the display name. Users keep typing a category; nobody manages a list.

## R2 — Period labels get one format (built)

`YYYY`, `YYYY-Qn` or `YYYY-MM`, checked by a trigger on `market_share`. T089 removes the same trigger from `revenue`, so that table stays as it is on `main`: parked, unused and without API routes (A35).

## R6 — Live reads, not snapshots (changed 2026-12-24)

**Decision**: The new pages and the dashboard's new figures read live data. The six snapshot views planned earlier are dropped.

**Rationale**: "Running now" and "current price" depend on today's date, so a saved snapshot is wrong the next morning. The reads are simple counts and one ordered scan per product.

**Alternatives considered**: A daily snapshot refresh adds a job and still shows old figures after an approval.

## R10 — Charts

Recharts `3.11.3`, already installed, under D58 / ADR 0015. The price history is a step chart, because a price holds until the next one. Reuse the direction and theme handling in `price-index-chart.tsx`, with animation off.

## R11 — Map

**Decision**: MapLibre GL with self-hosted vector tiles in one PMTiles file (product owner, 2026-12-22, D64). Versions read from the npm registry on 2026-12-22, proven on 2026-12-24 (T050):

| Package | Version | Licence |
|---|---|---|
| `maplibre-gl` | 6.23.1 | BSD-3-Clause |
| `pmtiles` | 4.5.0 | BSD-3-Clause |

**Two planned packages are not needed.** `@mapbox/mapbox-gl-rtl-text`: MapLibre 6 shapes Arabic itself and marks the plugin as deprecated. `@protomaps/basemaps`: its styles use many colours, and ours may use four (FR-074), so `map-style.ts` is our own short style.

**No font or icon files either.** Without a `glyphs` address the library draws letters in the browser with the fonts the page already has, so the map uses Open Sans and Noto Sans Arabic. `apps/web/public/map/` is not needed.

**Proof (T050)**: a throwaway page, since deleted, in a production build with a 2 MB extract of central Riyadh. English and Arabic labels, Arabic letters joined and in the right order, dark and light themes. Requests went to two addresses only: the app and the tile file. The library loads after the page, so other pages do not carry it.

The file is an OpenStreetMap extract for the Gulf region, served from Frankfurt by HTTP range requests. The address is `NEXT_PUBLIC_MAP_TILES_URL`, one per environment. The map shows OpenStreetMap attribution. T050 proves these versions work together before a screen depends on them; T049 records the storage location (ADR 0016).

## R12 — Nearest branch

PostGIS nearest-neighbour search on the existing `locations_geom_gix` index, in metres. The direction is now from each competitor branch to our nearest one, because the page is about the competitor.

## R13 — Last editor of a draft (built, `0062`)

Before `0062`, someone who edited a pending record could still approve it, because `app.transition_record` reads the last editor from `record_history` and draft edits were not written there. Constitution X forbids this. The fix belonged to the parked US9 and is now action **A36**, so parking the screens does not hide it.

**Design (task T123)**: a trigger writes a `record_history` version, with the fixed reason `Draft edit`, when a user edits a record that is not approved. The approved-edit functions keep writing their own version. The trigger tells them apart by the row: they act only on one that **was** approved, and a transition changes nothing but the state. It does not use `app.review_write_intent()`, as first planned, because that marker lasts to the end of the transaction and would hide a draft edit made after a review step. `app.transition_record` then sees the last editor and refuses. Edits made before the change cannot be recovered.

## R14 — Import and export

| Needed by | Missing today | Owner |
|---|---|---|
| CSV and XLSX export (FR-011) | Shared export service | Spec 012 |
| Import of price, branch and campaign files | `app.tg_method_manual_only()` refuses imported rows | Spec 006 |

## R15 — Paging the lists (built)

`GET /prices` and `GET /locations` page with a cursor and return the full `total`. This closed A30.

## R16 — Pictures attach to a branch or a product

**Finding**: `store_images` can only name a product, and it holds a typed web address. No picture is stored anywhere today.

**Decision**: Add `location_id` beside `product_id`, with exactly one set, and `storage_path` beside `url`, with exactly one set. Rows that exist stay valid.

**Alternatives considered**: A second table for branch pictures would need its own policies, review registration and routes for the same thing.

## R17 — Uploading a picture

**Decision (D70, accepted)**: A private Supabase Storage bucket, `market-images`. The file goes through our API, which checks the size, reads the content to confirm JPEG, PNG or WebP, writes a clean copy without hidden data such as GPS, and stores it. Users read it through an address that expires after 10 minutes. Field-operation photos are a separate rule: they go in `field-photos` and **keep** their GPS, because nearest-store matching (P2.5) reads it, so the cleaning step belongs to this upload route and must not become a shared step for every image.

**Rationale**: Phone photos often carry the exact place and time they were taken. Going through the API means an unchecked file is never stored.

**Alternatives considered**: Uploading straight from the browser is faster, but an unchecked file is stored first and needs a clean-up job. Waiting for spec `006` leaves R2 without branch pictures.

**Open**: The image library and its version are chosen in T106 from the package registry, not from memory.

## R18 — Logo

**Finding**: The product owner's `LCCS-logo.js` moves the eyes on every page where it is loaded.

**Decision**: A still drawing in the header, rendered on the server with no script. A separate script with the motion is loaded only on the sign-in page.

**Rationale**: The header is on every page, so a script there costs loading time everywhere. The tested copy is 8 KB compressed. Its motion rules were checked in a browser on 2026-12-24 in both directions: it stops for reduced motion, a hidden tab and off screen, and causes no layout shift.
