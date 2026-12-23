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

| # | Do this | Expect |
|---|---|---|
| V1 | Create products with categories "Snacks", "snacks " and "SNACKS" | One category, named "Snacks" |
| V2 | Filter the comparison by that category | Prices from other categories no longer count |
| V3 | Add a reported and an estimated revenue for one company and period; approve as another user | Two labelled figures, no sum |
| V4 | Save revenue with period "Q1 2027" | 422 `period_label_invalid` |
| V5 | Approve a promotion from 20 January to 10 February; filter January, then February | Listed in both |
| V6 | Save a promotion that ends before it starts | 422 naming both dates |
| V7 | Approve shares of 30% and 20% in one segment | Unknown part is 50% |
| V8 | Approve a second share for the same company, segment and period | Conflict shown, neither value chosen |
| V9 | Open trends with one empty period | A gap in the line, not a zero |
| V10 | Open the map with one branch lacking coordinates | It is counted as not placed; distances appear for the others |
| V11 | With the network panel open, move the map | Requests go only to our own origins |
| V12 | Choose revenue on an axis for a company with only an estimate | Plotted and labelled estimated |
| V13 | Four features: all competitors lack one, one holds one, two hold one, one has an unknown | Gaps 1 and 2 in that order; the third nowhere; the fourth under "Needs research" |
| V14 | Edit a submitted record, then try to approve it as the same user | Refused; the edit is in the history |
| V15 | Transfer ownership, twice at the same time | One succeeds; there is always an Owner |
| V16 | Open every analysis route as a Field Supervisor | 403 each time |
| V17 | Open each analysis view with no competitor chosen | Our own figures, no index, and a note saying what is needed |
| V18 | Approve two company-level revenues for one period and basis | Conflict shown, neither value chosen |
| V19 | As a Field Supervisor, open a sales or campaigns page | Refused |
| V20 | Repeat the screens in Arabic and in the light theme | Correct direction, no clipped text |

## Performance

Seed 20 competitors and 50,000 approved records with `pnpm run db:seed:scale`, extended for the new dimensions. Each analysis view must be readable in under 2 seconds (SC-001).
