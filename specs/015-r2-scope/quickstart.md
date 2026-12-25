# Quickstart and Validation: R2 Scope

Run from the repository root with Docker running. Contracts: [http-api](./contracts/http-api.md), [sql-interface](./contracts/sql-interface.md), [ui-contract](./contracts/ui-contract.md).

## Setup

```bash
pnpm install                # also installs the Supabase CLI
pnpm run db:start
pnpm run db:verify          # guard, reset, api_user, pgTAP
```

`db:reset` on its own drops `api_user`; follow it with `pnpm run db:provision`.

## Gates

```bash
pnpm run db:verify
uv run pytest apps/api
uv run pytest apps/worker
pnpm lint && pnpm typecheck && pnpm test && pnpm e2e
pnpm gen:client             # must leave no diff in packages/api-client
```

## Scenarios

V1, V2, V5 and V6 keep their earlier numbers. V3, V4 and V7 to V20 are retired.

| # | Do this | Expect |
|---|---|---|
| V1 | Create products with categories "Snacks", "snacks " and "SNACKS" | One category, named "Snacks" |
| V2 | Filter the comparison by that category | Prices from other categories no longer count |
| V5 | Approve a promotion from 20 January to 10 February; filter January, then February | Listed in both |
| V6 | Save a promotion that ends before it starts | 422 naming both dates |
| V21 | Approve SAR 39.00, then SAR 44.00, for one product | Current SAR 44.00, up 5.00, 12.8% |
| V22 | Add a third price and do not approve it | The current price does not change; editors see "Awaiting review", a Viewer does not |
| V23 | Approve a price in another currency | Both shown, no change calculated |
| V24 | Add a price that starts next month | In the history, not current |
| V25 | Open branches with one lacking coordinates | It is in the list and counted as not on the map |
| V26 | With the network panel open, move the map | Requests go only to our own origins |
| V27 | Upload a text file renamed to `.jpg`, and an 11 MB picture | 415 and 413; no file is stored |
| V28 | Upload a photo with GPS data, then download it | No GPS data |
| V29 | Open a picture's address as a member of another tenant, and an unapproved one as a Viewer | Refused both times |
| V30 | Open campaigns and the dashboard as a Field Supervisor | Refused both times |
| V31 | Open each dashboard figure | The list has the number of records the figure states |
| V32 | Archive a competitor | It leaves every list, count and map |
| V33 | Once spec `002` has built the sign-in page: move the mouse; then turn on reduced motion; then hide the tab | The eyes follow; then stay still; then stop |
| V34 | Repeat the screens in Arabic and in the light theme | Correct direction, no clipped text |

## Results of 24 and 25 December 2026

Every gate passed on the local stack:

| Gate | Result |
|---|---|
| Database (`db:verify`) | 70 files, 1,335 tests passed; 67 migrations, forward only |
| API | 1,774 passed, 4 skipped (they wait for spec `009`) |
| Worker | 24 passed |
| Lint, types, formatting, client drift | Clean |
| Web unit tests | 205 passed |
| Browser, both languages (`pnpm e2e`) | 178 passed, 14 skipped |
| Browser against the real API (`pnpm e2e:live`) | 14 passed |
| Production build with a real sign-in (`pnpm e2e:prod`) | Sign-in 3 passed, page times 1 passed, LCP 1 passed |

In a first run beside the API suites, two pictures of the branches page timed out while the map was drawing. They passed when the browser suite ran alone.

Each scenario is covered by a test that ran in those gates:

| # | Result | Test |
|---|---|---|
| V1 | Pass | `500_product_categories.sql` |
| V2 | Pass | `510_market_share_segment.sql` |
| V5, V6 | Pass | `test_campaign_records.py` |
| V21–V24 | Pass | `520_price_steps.sql`, `test_product_prices.py` |
| V25, V27–V29 | Pass | `test_branches_pictures.py`, `535_picture_storage.sql`, `branches.spec.ts` |
| V26 | Pass | `branches.spec.ts` with a small test map. The real map file was opened from its public address in both languages on 25 December 2026 (T051) |
| V30 | Pass | `campaigns.spec.ts`, `dashboard-market.spec.ts`, `test_role_matrix.py` |
| V31 | Pass | `test_market_summary.py`, `dashboard-market.spec.ts`, `live-dashboard.spec.ts` |
| V32 | Pass | `540_market_summary.sql`, `test_market_summary.py` |
| **V33** | **Not run** | It waits for the sign-in page of spec `002` |
| V34 | Pass | `analysis-visual.spec.ts` and `analysis-a11y.spec.ts`, in both languages and themes |

## Performance

`pnpm run db:seed:scale` loads one customer with 20 competitors and 59,453 approved records, and refreshes the statistics the database plans with: 420 products, 26,040 prices, 3,150 branches, 3,990 pictures, 504 campaigns and 1,512 offers. Then run each of these on its own:

```bash
# The pages in a browser: production build, real sign-in
E2E_PROD_EMAIL=staging-owner@staging.example pnpm e2e:prod e2e-prod/pages.spec.ts
# Largest content of the dashboard
E2E_PROD_EMAIL=staging-owner@staging.example pnpm e2e:prod:lcp
# The API calls of each page, two readers at once (needs the live API and the worker)
k6 run -e HANDOFF_PATH=<handoff.json> scripts/load/analysis.js
```

`pnpm run db:verify` removes that customer again.

Measured on 24 December 2026, on the development computer. **SC-001 is met.**

| Page | In the browser, median of 5 | Slowest of 5 | API calls only, 95th percentile | Target |
|---|---|---|---|---|
| Dashboard | 0.66 s | 1.10 s | 0.38 s | 2 s |
| Competitors | 0.57 s | 0.61 s | 0.35 s | 2 s |
| Price changes | 0.72 s | 0.75 s | 0.47 s | 2 s |
| Products | 1.28 s | 1.52 s | 1.43 s | 2 s |
| Product | 1.47 s | 1.96 s | 0.68 s | 2 s |
| Branches | 1.13 s | 1.14 s | 1.00 s | 2 s |
| Campaigns | 0.75 s | 0.90 s | 0.81 s | 2 s |

| Dashboard | Result | Target |
|---|---|---|
| LCP, mobile (simulated slow 4G, 4x slower CPU), median of 3 | 1.04 s | 2.5 s |
| LCP, desktop | 0.30 s | 2.5 s |
| Layout shift, both | 0.000 | 0.1 |

The first measurement missed the target. What changed:

| Found | Fixed |
|---|---|
| `app.market_summary` took 2.3 s and `app.branch_distances` 2.0 s: the access check ran on every row, and the planner has no statistics under it | One role check for the whole summary (0.15 s); our branches are read once (0.05 s). The answers are the same |
| The dashboard waited for a price index that nobody had asked for yet | It waits one second at most, then shows its figures; the index follows without a reload |
| About 25 page visits used up the limit of 600 API requests a minute, because each link in view was fetched ahead | Links no longer fetch ahead |
