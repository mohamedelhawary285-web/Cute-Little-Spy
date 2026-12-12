# Contracts — Unified Comparison, Executive Dashboard and Snapshots (spec 010)

Three interface contracts bound this feature. They are the stable surface the implementation and its
tests are written against.

| Contract | Covers |
|---|---|
| [`sql-interface.md`](./sql-interface.md) | The database interface: the three enum types, the two tables and their four-policy RLS with the **narrowed** reader set, the aggregation and invalidation functions, the per-dimension approval triggers, the `pg_cron` entries, and the `tenants.timezone` addition. Authored by Claude Code (Principle IX); never delegated |
| [`http-api.md`](./http-api.md) | The HTTP surface: two read operations, their filter parameters, the fresh / stale / computing response states, the problem slugs, and the minimum role. Router bodies may be delegated to Qwen Code behind this contract and the schema |
| [`ui-contract.md`](./ui-contract.md) | The screen surface: the two routes, the nine KPI tiles and their role gating, the feature-matrix cell states, the empty states, and the bilingual / bidirectional / dual-theme obligations. Screens may be delegated to GLM-5.3 from the approved design |

**Stability rule (constitution Development Workflow):** a new endpoint is tagged `draft` until its
tables and RLS exist. `api-contracts.md` currently marks every `GET /analysis/*` route `S`, but
`analysis_snapshots` does not exist until this spec's migrations land, so both operations are treated
as **`draft` until those migrations and their pgTAP are green**, then promoted to `stable` in the
same pull request that freezes them. This is the correction `api-contracts.md` v1.1 already applied
to `/fx-rates` and `/platform/*`; that document needs the same fix for `/analysis/*`, which is a P3
entry-checklist item and not this spec's to make.

**Upstream ownership — referenced, not defined here:**

| Belongs to | What |
|---|---|
| Spec `004` | `companies`, `products`, `features` (per-product; there is no `product_features` table), `prices`, `market_share`, `locations`, `fx_rates`, and the dimension-read path a drill-through uses — `GET /{dimension}` filtered by `?company_id=` (C15) |
| Spec `005` | the `v_approved_*` views, `v_prices_base_currency`, the review transition machine, and the two approved-edit policies |
| Spec `009` | `research_projects`, and the composite foreign key it adds to `analysis_snapshots.project_id` |
| Spec `012` | exports and reports, including FR-037's positive audit half |

**Downstream — deliberately out of scope:** the R2 analytical views (price-positioning detail,
market share, trends, locations map), the D15-deferred positioning map and gap list, and
`analysis_insights` with `/insights/*`. `GET /analysis/positioning-map` and `GET /analysis/gaps`
stay `draft` and unimplemented.

**No non-approved figure anywhere.** KPI 8 was confirmed as "records awaiting review" and corrected
the same day: it is a **route to** spec `005`'s review queue, carrying no count, shown only to Owner,
Admin and Analyst — so a Viewer's dashboard is complete at **eight** items. Constitution Principle V
allows only approved records to feed a dashboard, and this spec therefore claims **no exemption** from
it. See the spec's post-analyze correction in its Clarifications and
[`../research.md`](../research.md) R14.
