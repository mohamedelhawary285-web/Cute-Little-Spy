# UI Contract: R2 Scope

All text comes from `apps/web/messages/{en,ar}.json`. Colours come from design tokens. Layout uses logical properties. Pages are server components that read through `createApiClient`, as `comparison/page.tsx` does.

## 1. Routes

| Route (under `/[locale]/app`) | Story | Who |
|---|---|---|
| `/competitors/[id]/sales` | US1 | Analysis readers |
| `/competitors/[id]/campaigns` | US2 | Analysis readers |
| `/analysis/price-positioning`, `/analysis/market-share`, `/analysis/trends`, `/analysis/map` | US3 | Analysis readers |
| `/analysis/positioning` | US6 | Analysis readers |
| `/analysis/gaps` | US7 | Analysis readers |
| `/records/[dimension]/[id]/history` | US9 | Owner, Admin, Analyst |
| `/admin/ownership` | US9 | Owner |

`[id]` accepts our own company as well as a competitor. The analysis routes share a layout with tabs that keep the current filters, and the landing page links to it, so any view is at most three interactions away (SC-010).

The history route works for every reviewable dimension. Only the sales and campaigns pages link to it now, because products, prices and the other record types have no page yet. A spec that adds one must link to its history.

## 2. Every analysis view

1. Filters, active filters and the snapshot banner reuse the spec `010` components. The category control lists `GET /product-categories`.
2. Each figure shows its record count and links to its records.
3. A "Show as table" control gives the same values. It works by keyboard and is the default for screen readers.
4. Missing data names what is missing and the action that supplies it.
5. A Field Supervisor who opens the URL sees the standard refusal.
6. With no competitor chosen, the view shows our own figures and says what is needed to compare.
7. A figure in conflict shows "Conflict" and links to its records.
8. When a category is chosen, headcount and branch figures say that they are not filtered by it.

## 3. Per screen

| Screen | Must show |
|---|---|
| Sales | Separate groups for reported, estimated and observed, no combined total; original and base amounts; count not converted |
| Campaigns | Dates, "no known end" for open-ended items, links to product and campaign |
| Price positioning | Range from minimum to maximum with the average marked; index beside it |
| Market share | Unknown part in a neutral pattern labelled "Unknown"; conflicts linked to the records |
| Trends | 12 periods by default, up to 36; broken lines at missing periods; one measure at a time; revenue split by basis |
| Map | Our branches and competitors' differ in shape as well as colour; clusters; density toggle; distances in a table; count of branches without coordinates; map attribution |
| Positioning | Two axis pickers; the measure chosen on one axis is disabled on the other; companies not plotted are listed with the missing measure; estimated revenue is labelled |
| Gaps | Two lists, "Confirmed gaps" and "Needs research"; the price-band rule in words; unknown competitors named |
| History | Old and new values side by side; note of when draft edits began to be recorded |
| Ownership | Names the recipient, states that you will become an Admin, needs explicit confirmation |

## 4. Direction, theme and motion

- In Arabic, category axes and legends run right to left and time axes put the newest period on the left. Reuse the approach in `price-index-chart.tsx`.
- Map controls sit at the inline end. Arabic map labels are shaped correctly.
- The map has a light and a dark style built from tokens.
- Map movement respects the reduced-motion setting through `use-reduced-motion.ts`.
- The map loads only on its own route.
