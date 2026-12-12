# UI Contract — Unified Comparison and Executive Dashboard (spec 010)

The screen surface. Screens may be delegated to GLM-5.3 from the approved design; this contract and
the design tokens are the boundary. Both screens are **desktop-first, readable on a tablet** —
`frontend.md` §Breakpoints: "Charts are not usefully legible at phone width."

**Prerequisite.** `apps/web` and `packages/api-client` are P0.1 scaffold deliverables and are **not
yet in the repository** (`pnpm-workspace.yaml` globs both and says so). These two screens cannot be
built before that scaffold exists; the database, API and worker halves of this spec have no such
dependency.

## 1. Routes

| Route | Screen | Permitted roles |
|---|---|---|
| `/[locale]/app` | Executive dashboard — the application's landing view (FR-014) | Owner, Admin, Analyst, Viewer |
| `/[locale]/app/comparison` | Unified market comparison | Owner, Admin, Analyst, Viewer |

A Field Supervisor reaching either route is refused server-side, in the Next.js server component as
well as by the API (FR-022, Principle VI — three layers, none assuming another). Role-driven
navigation must not render the links for them, but **hiding the link is not the enforcement**.

## 2. The filter bar

One control set, shared by both screens, applying to every figure at once (FR-002).

| Control | Behaviour |
|---|---|
| Competitors | Multi-select from the tenant's non-archived companies. **Hard ceiling of ten** — the eleventh selection is refused in the control with the maximum named, so the user never submits a request that will 422 (FR-012) |
| Period | Granularity toggle (`month` / `quarter` / `year`) plus a period picker that can only land on a whole period. **No date-range input** (FR-002a) |
| Region | Single-select from the region tree; selecting a parent includes its descendants, and the control says so |
| Product category | Single-select |
| Research project | Optional. Selecting one **narrows** the competitor list to the project's companies and says that it narrowed. It never adds a company (D25, FR-033) |

The bar states the active filter set in words above the figures — not only as control values — so a
screenshot of the screen carries its own provenance (FR-002).

## 3. Response states on screen

The three states of `http-api.md` §3 map to three renderings. None of them is a blank panel and none
is an error page.

| State | Rendering |
|---|---|
| `fresh` | Figures, with "as of &lt;time&gt;" |
| `stale` | **The same figures**, the same "as of &lt;time&gt;", plus a visible recomputing indicator. Figures are not dimmed into illegibility and are not replaced by skeletons — they are still the best known values (FR-026) |
| `computing` | Skeletons plus "working this out for the first time". Only ever shown when there is no prior figure (FR-030) |
| `stale` + `compute_error` | Figures, the recomputing indicator replaced by a failure notice carrying the error, and a retry affordance (FR-028) |

## 4. Feature matrix

Rows are features, columns are companies, our company first and visually distinguished (FR-003).

| Cell value | Rendering requirement |
|---|---|
| `holds` | Positive mark |
| `does_not_hold` | Negative mark |
| `not_known` | **Visually distinct from `does_not_hold`** — this is a correctness requirement, not a styling preference (FR-003, US9 scenario 2). Colour alone must not carry the distinction, for both the axe-core gate and the two themes |

Each row marks whether our company `leads`, `lags` or is `level` (FR-004). At ten competitors the
matrix is eleven columns; it may scroll horizontally, with the feature column and our company's
column pinned in the reading direction.

## 5. KPI tiles

Nine tiles for Owner, Admin and Analyst; **eight** for a Viewer.

| # | Tile | Viewer sees it |
|---|---|---|
| 1 | Competitors tracked | Yes |
| 2 | Approved records added in the period | Yes |
| 3 | Our price index vs market | Yes |
| 4 | Features where we lead | Yes |
| 5 | Features where we lag | Yes |
| 6 | Our share in the largest segment | Yes |
| 7 | Our locations vs competitors' total | Yes |
| 8 | **Review queue** — a way through, **not a number** | **No** |
| 9 | Data freshness | Yes |

Tile 8 is a navigation affordance: it links to spec `005`'s review queue and **displays no count**.
A count of records awaiting review is a count of non-approved records, which Principle V bars from a
dashboard (FR-016a). Rendering `review_queue.count` is a constitution violation even though the field
is present in the response — it is `null` by contract.

When the API omits tile 8 for a Viewer, the grid **reflows to eight** — no gap, no placeholder, no
"not available to you" tile. A Viewer's dashboard is complete at eight.

Every tile carries its period and the dashboard's "as of" time, and every tile is activatable,
opening the comparison or record list it was computed from with the same filter set applied
(FR-015).

`value: null` renders the **named empty state**, never `0` and never `—` alone: "no approved price in
this period — approve a price list to see your index" (FR-013, SC-010). `0` renders as zero.

## 6. Drill-through

Any figure opens the approved records behind it (FR-011). The list is fetched as the caller, so a
drill-through can never show a record the user could not open directly. Each figure also displays
its approved-record count from `record_counts`.

**The count identity holds at two levels (SC-004, amended under C16).** `record_counts` is a
**comparison-set total**; a drill-through is **per-company**. So the figure a user activates compares
against that company's **own** count — `prices[<company_id>].records`,
`presence[<company_id>].locations` — and **that** is the number the drill-through's row count must
equal. The set-wide `record_counts` value must in turn equal the **sum** of those per-company counts.
A mismatch at either level is a defect, not a rounding artefact. Comparing a per-company row count
against the set-wide total is **not** the criterion and will not hold for any multi-company
comparison.

Where `unconvertible_prices` is non-zero, the price figures carry a note naming the count, so money
is never silently dropped (FR-006).

## 7. Bilingual, bidirectional, both themes

| Obligation | Requirement |
|---|---|
| Strings | Every user-facing string from a translation file, EN and AR. No hard-coded text, including chart labels, axis titles, tooltips and empty-state copy (Principle IV, FR-034) |
| Direction | CSS logical properties only (`ms-*`, `me-*`, `start`, `end`). Axis order, table column order and comparison column order follow the reading direction (FR-036) |
| Numbers | Amounts, currencies, percentages and dates through the locale-aware helpers — never string concatenation (FR-034) |
| Themes | Dark by default, light supported, **every** colour from the design tokens. No hard-coded colour anywhere, charts included (D47, FR-035) |
| Charts | Recharts (research R11). SVG text inherits `dir` and the font stack; series colours come from CSS custom properties so one chart definition serves both themes. The project's `dataviz` conventions govern palette, marks, legend and axis treatment and are to be read **before** the first chart is written |

## 8. Test obligations

| Layer | Asserts |
|---|---|
| Vitest | KPI tile renders `null` as its named empty state and `0` as zero · the matrix renders three distinct cell states without relying on colour alone · the competitor control refuses an eleventh selection · the grid reflows to eight tiles when tile 8 is absent |
| Playwright | Both screens, both locales — every US9 and US10 acceptance scenario · the Field Supervisor refusal · the stale rendering keeps its figures · the computing rendering appears only with no prior figure |
| Visual regression | dark × light × LTR × RTL on both screens: no clipped, overlapping or untranslated label (SC-008) |
| axe-core | WCAG 2.1 AA, zero serious, on **both** themes — the Gate 3 obligation this spec must already be ready for |
| Lighthouse | Dashboard LCP < 2.5 s (`frontend.md` §Performance) |
