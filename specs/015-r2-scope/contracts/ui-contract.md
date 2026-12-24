# UI Contract: R2 Scope

All text comes from `apps/web/messages/{en,ar}.json`. Colours come from design tokens. Layout uses logical properties. Pages are server components that read through `createApiClient`, as `comparison/page.tsx` does.

**Design**: the canvas "Competitor pages design". The product owner approved it on 24 December 2026 (T093).

## 1. Routes

| Route (under `/[locale]/app`) | Story | Who |
|---|---|---|
| `/` (dashboard) | US14 | Analysis readers |
| `/competitors` | US14 | Analysis readers |
| `/competitors/price-changes` | US14 | Analysis readers |
| `/competitors/[id]/products` | US12 | Every member |
| `/competitors/[id]/products/[productId]` | US12 | Every member |
| `/competitors/[id]/branches` | US13 | Every member |
| `/competitors/[id]/campaigns` | US2 | Analysis readers |

`[id]` accepts our own company as well. The three company pages share a header with a company switcher and tabs. A Field Supervisor does not see the Campaigns tab and gets the standard refusal at its address.

## 2. Every page

1. Missing data names what is missing and offers the action that supplies it. Never a zero.
2. A record awaiting review is labelled for editors and hidden from others. Saving a record also sends it for review. If only the sending fails, the page says the record is still a draft.
3. Every chart and map has a table or list with the same values.
4. Every state is designed: loading, empty, error, conflict and refused.
5. Up and down use a word and an arrow, not colour alone.
6. Money shows the currency code and never breaks across lines.

## 3. Per screen

| Screen | Must show |
|---|---|
| Dashboard | Four figures with the records behind them, price index by company with the average marked, latest changes, time of the data. "Needs your work" for editors only |
| Competitors | Products, latest price change, branches and running campaigns of each; search; "Add competitor"; for editors, those not approved yet |
| Price changes | The records behind the dashboard's price changes of one month |
| Products | Picture, name, category, current price, change, start date; filters; "Add price" on each row |
| Product | Price history as a step chart and a table with where each price was seen; campaigns that overlap it; pictures |
| Branches | Map and list, numbered to match; ours differ in shape; distance to our nearest; count not on the map; pictures of the chosen branch |
| Campaigns | Timeline and table; running, coming up and ended differ in shape as well as colour; "no known end"; offers |

## 4. Colour and type (D69)

Only `FCF9F5`, `5C505D`, `D8CBCB` and `2B2B2B`. Dark is the default (D47).

| Pair | Contrast | Use |
|---|---|---|
| 2B2B2B and FCF9F5 | 13.49 | Main text in both themes |
| D8CBCB on 2B2B2B | 8.98 | Secondary text, buttons and control edges, dark |
| 5C505D on FCF9F5 | 7.25 | Secondary text, buttons and control edges, light |
| 5C505D and D8CBCB | 4.83 | Text on pink |
| 5C505D on 2B2B2B | 1.86 | Dividers and surfaces only |
| D8CBCB on FCF9F5 | 1.50 | Dividers and surfaces only |

Sizes: 44, 28, 20, 16, 14 and 12 px. Latin letters and all numbers are Open Sans (product owner, 24 December 2026). Open Sans has no Arabic letters, so Arabic falls through to Noto Sans Arabic in the same font stack. Line height is 1.55 in English and 1.8 in Arabic. Weights: 400 for text, 600 for names and headings, 300 only for the dashboard sentence and large figures.

Layout, from the canvas "Competitor pages design" (approved 24 December 2026, T093):

- **One line per page**, taken from the logo's glasses: price on the dashboard and products, distance on branches, time on campaigns.
- **We are solid; competitors are outlined**, on every line, map and list.
- Navigation is a side rail that also lists the competitors, on the right in Arabic. A phone has a top bar with a menu.
- No figure tiles. The dashboard's four figures are in the last row of the competitor table.

**Changing the look later (FR-076)**

| To change | Edit | Then |
|---|---|---|
| Colour, size, weight, spacing, corner | `apps/web/design/tokens.json` | `pnpm gen:tokens`; the contrast test must pass |
| Font | The font stack in `tokens.json` and the one font-loading module | `pnpm gen:tokens`; update the visual baselines |
| Logo | `apps/web/src/components/brand/logo.tsx` | Its unit test |
| Wording | The English and Arabic message files | — |
| Page layout | The canvas first, then the page | Product owner approves |

Tokens are named by purpose (`primary`, `muted`), never by colour, so a new palette needs no renaming.

## 5. Logo (D69)

| Where | Logo |
|---|---|
| App header, every page | Still, drawn on the server with no script. On dark it sits on a cream tile, because its lines are too dark for charcoal |
| Sign-in page | The eyes follow the mouse. Its script loads only here. The page itself comes with spec `002`, which must use this rule |
| Empty and no-access pages | Still, eyes turned to one side, hidden from screen readers |
| Charts, tables, maps, errors, loading | Never |

The motion uses `requestAnimationFrame`; stops for reduced motion, a hidden tab and when off screen; and causes no layout shift. The logo has the name "LCCS" for screen readers, and the eyes are hidden from them. The logo is never mirrored in Arabic.

## 6. Direction, theme and speed

- In Arabic, category axes run right to left and time axes put the newest period on the left. Reuse `price-index-chart.tsx`.
- Map controls sit at the inline end. Arabic map labels are shaped correctly. The map loads only on the branches page and respects reduced motion.
- Dashboard charts do not animate.
- Targets on the dashboard (`frontend.md` §7a): LCP at most 2.5 s, INP at most 200 ms, CLS under 0.1.
