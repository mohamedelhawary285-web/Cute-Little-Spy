# UI Contract — 015 R2 Scope

Every route is under `/[locale]` (`en`, `ar`). Every page checks role and scope **server-side**
before rendering. `proxy.ts` only refreshes the session and routes locales (Principle VI).

## Obligations that apply to every screen below

1. **Strings** come from `en` and `ar` translation files only (FR-002).
2. **Layout** uses logical properties only. Charts mirror axis order and legends in RTL, and maps
   place controls by logical side and load the RTL text plugin (research R22).
3. **Numbers, currency and dates** use locale helpers. Currency is the tenant's base currency.
4. **Both themes** (dark default, light) come from tokens, with no hard-coded colour (FR-003).
5. **The four shared states** come from the P1 shell: loading, empty (naming the data needed,
   FR-017), error (with retry), and suspended tenant (423).
6. **Snapshot states**: a figure shows `as of` and a "recomputing" marker when stale. `computing`
   shows a progress state and polls (spec 010 behaviour).
7. **Drill-through**: every figure links to its records (FR-006).
8. **AI labelling**: every AI-generated block carries the AI-generated label and, if edited, the
   human-edited label. This includes reports (FR-024).

## Routes

| Route | Screen | Roles | Slice |
|---|---|---|---|
| `/app/analysis/price-positioning` | price positioning detail | O A An V | S2 |
| `/app/analysis/share-trends` | market share + trend charts | O A An V | S2 |
| `/app/analysis/locations` | branch map: clusters, density toggle, nearest-competitor distance, unmapped list. **Density** is a heat map weighted by approved branch count, togglable per company group (ours, competitors, all) | O A An V | S2 |
| `/app/analysis/positioning-map` | two-axis scatter, axis pickers, not-plotted list | O A An V | S3 |
| `/app/analysis/gaps` | ranked gap list with type filter and rank basis | O A An V | S3 |
| `/app/insights` · `/app/insights/[id]` | list; detail with items, citations, stale-source flags, version history; edit mode for O A An | O A An V (read) | S4 |
| `/app/competitors/[id]?tab=sales` · `/app/company?tab=sales` | reported vs estimated, as separate labelled series | O A An V; FS read in scope per R1 rules | S5 |
| `/app/competitors/[id]?tab=campaigns` · `/app/company?tab=campaigns` | campaigns, promotions, messaging by period | as above | S5 |
| `/app/analysis/promotions` | promotion overlap for a date range | O A An V | S5 |
| `/app/projects/[id]` | workspace: grouped attached items, members panel (O A write), archive/restore | all; FS scope-filtered | S6 |
| `/app/reports/new` · `/app/reports/[id]/edit` | builder: section picker, ordering, filters, project, language | O A An | S7 |
| `/app/reports/[id]` | definition view + regenerate | O A An V | S7 |
| `/app/[dimension]/[id]/history` (panel on record detail) | timeline | O A An | S8 |
| `/app/admin/members` → transfer ownership dialog | confirm with the recipient's name typed | O | S8 |
| `/app/admin/usage` | monthly usage, AI by purpose × provider | O A | S8 |
| `/platform/ai-usage` | usage detail per tenant × purpose × provider | PSA | S9 |
| `/platform/ai-config/versions` · `/[id]` | edit proposed, run trial, compare, apply, revert | PSA | S9 |
| `/app/reports/[id]/schedule` | **only if A11 = R2** | O A An | S10 |

**Navigation**: `/app/analysis/*` and `/app/insights` are **absent** from a Field Supervisor's
navigation, and the server returns 403 if they are requested directly. Hiding the links is not the
control.

## Shared filter bar (S2)

One filter bar shared by every `/app/analysis/*` view: competitors (≤ 10), period (month, quarter,
year, or **custom** start and end), region, category and project. Its state lives in the URL query,
so a filtered view is shareable and the back button works. Changing a filter applies to every view
(FR-015).

## Charting and maps

The chart library is **pending C13** (research R3; Recharts is recommended project-wide). The map
uses MapLibre GL (R22). The RTL and theme wrappers are written once for the chosen library.

## Acceptance coverage

Each route has a Playwright journey in `en` and `ar`, and visual regression for dark × light ×
LTR × RTL. axe-core must report zero serious findings in both themes (SC-008).
