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

## Performance

Seed 20 competitors and 50,000 approved records with `pnpm run db:seed:scale`, extended for the new records. Measure SC-001, and LCP on a production build of the dashboard.

Measured on 24 December 2026, on the development computer:

| What | Result | Target |
|---|---|---|
| Dashboard LCP, production build, mobile (simulated slow 4G, 4x slower CPU), median of 3 | 0.79 s | 2.5 s |
| The same, desktop | 0.22 s | 2.5 s |
| Layout shift, both | 0.000 | 0.1 |
| `app.market_summary` with 50,000 approved records | 0.75 s | - |
| First page of `GET /price-changes` with 50,000 approved records, query only | 0.12 s | - |

LCP is measured with the seeded data (`pnpm e2e:prod:lcp`), the two queries with the larger data inside a transaction that was rolled back.
