# 0018 — R2 tracks products, branches and campaigns; no sales

**Status:** D68, D69 and D70 **Accepted** by the product owner · **Date:** 2026-12-24 · **Decisions:** D68, D69, D70
**Supersedes:** D65, D67, the sales-estimates part of D66, and the R2 list in `docs/roadmap.md` §2
**Spec:** `015-r2-scope`, rewritten the same day

The product owner, on seeing the first design: *"I don't want sales pages or sales data collection. I want only pages to track the competitors' products and their prices, branches' locations and pictures, and marketing campaigns."*

## Context

Spec 015 planned eleven stories and started with sales and revenue. Its database, API and contract were built and committed locally as `07e8c3f`, before any screen design was approved. The design review then showed that sales was not wanted.

## Decision

**D68 — scope.** R2 builds four things: products and prices, branches with locations and pictures, campaigns and promotions, and a dashboard that summarises them. No page, form, import or figure uses sales or revenue. The other analysis, history, report, project and AI stories of spec 015 are parked. Bringing one back needs a new decision.

**D69 — look.** Screens use only FCF9F5, 5C505D, D8CBCB and 2B2B2B, in a dark theme (default, D47) and a light one. The logo is still in the app header and dashboard. Its eyes may follow the mouse only on the sign-in page, and that motion stops for reduced motion, a hidden tab and when off screen. The logo keeps its own ink, 01282D, which is outside the four colours. The product owner approved the finished design on 24 December 2026, set in Open Sans, and asked that it stay easy to change. So colours, fonts, sizes, spacing and corners come only from `apps/web/design/tokens.json` (spec 015, FR-076). Changing a value there is not a new design; changing the layout of a page is.

**D70 — picture storage.** Pictures of branches and products go in a private Supabase Storage bucket, `market-images`. They are uploaded through our API and limited to 10 MB. Only JPEG, PNG and WebP are allowed, checked by the file's first bytes and not by its name. Paths start with the tenant id, row-level security on `storage.objects` enforces it, and a picture opens only through a short-lived signed address. EXIF data, GPS included, is removed. Today `store_images` holds only a typed web address and cannot name a branch.

**Exception — field-operation photos.** The removal applies to `market-images` only. Field-operation photos are a separate rule: they go in `field-photos` and **keep** their GPS, because nearest-store matching (P2.5) reads it. Their privacy has its own decision (A37). Changing this needs the product owner.

## What was removed and what stays

| Item | State |
|---|---|
| Migrations `0062` (company revenue) and `0063` (sales estimates) | **Removed** by the revert commit `7b9b4a3`. They were never pushed or applied to a hosted project, so the forward-only rule is kept |
| Table `sales_estimates`; columns `revenue.company_id` and `revenue.basis` | **Removed.** The local database was rebuilt without them |
| Sales API, contract entries and tests | **Removed** by the same commit |
| Small leftovers in `0058` to `0061` and `problems.py` | Removed by T089, before the first push |
| Table `revenue` (spec `004`, on `main`) | **Parked**, unused, with its row-level security, until after R2 (A35) |
| `/revenue`, five stable operations | **Removed** from the API, the contract and the review queue (T122) |
| Market share by category (D62) | **Kept.** The comparison of spec `010` uses it |

## Alternatives considered

| Option | Why not |
|---|---|
| Keep the sales tables and hide the screens | Unused tables still need policies, tests and review, and invite the work back |
| Remove the commit from history | The product owner asked for a revert. History shows what was built and why it went |
| Open a new spec number | The finished foundation belongs to spec 015, and its evidence would be split |
| Keep the analysis views as well | The product owner asked for "only" the three areas |

## Consequences

- The first story shipped is products and prices, which already has tables and an API.
- Work done on Phase 3 is discarded. From now on no story starts its database work before its design is approved.
- One approval gap that the parked history story would have closed is now action A36.
- `implementation-plan.md` and finished specs keep their wording. Where they name sales, this record wins.
