# Frontend Architecture

**Version:** 1.1 · **Date:** 2026-12-02 · Next.js 14.2.35 (pinned), React 18, TypeScript strict.
Decisions: D2, D10, **D47**. Designs come from Claude Design; no coding assistant invents visual
design.

**v1.1 (2 Dec)** adds §3a (theme: dark default, light supported — **D47**, a requirement that no
earlier revision of any document recorded) and §3b (responsive scope, which makes the Field
Supervisor surface explicitly phone-first). Both extend the test matrix in §7.

## 1. Stack

Tailwind CSS · shadcn/ui (Radix) · next-intl v3 · TanStack Query and Table · react-hook-form + zod
(schemas generated from OpenAPI) · Apache ECharts · MapLibre GL · `@supabase/ssr` for the cookie
session. No React Compiler (a Next.js 16 feature); memoize by hand where profiling shows a need.

## 2. Data access and authorization

- Server components call the API through `packages/api-client` with the user's access token and
  the active `X-Tenant-Id`. The browser **never** queries Postgres directly (D10); Supabase JS in
  the browser is used only for the auth session.
- `middleware.ts` refreshes the session and routes locales. It is **not** an authorization
  boundary. Every protected page re-checks role and scope server-side before rendering.
- Role and scope come from `GET /me` plus the active tenant's membership, fetched server-side per
  request. Nothing is read from the JWT payload in the client.
- Hiding a control is presentation only. Every hidden action is also refused by the API, and the
  tests assert the API refusal rather than the absence of a button.

## 3. Internationalisation and RTL

- `/[locale]` segment with `en` and `ar`; `dir` set on `<html>`; Arabic (IBM Plex Sans Arabic) and
  Latin faces from the design system.
- CSS **logical properties only** (`ms-*`, `me-*`, `start`, `end`). A physical `left`/`right` in a
  component is a review failure.
- Numbers, currencies and dates go through locale-aware helpers; Arabic-Indic digits follow the
  design system's choice, applied in one place.
- Charts, maps, tables, the PDF print route and all emails render correctly in both directions.
  ECharts axis inversion and MapLibre control placement are handled in shared wrappers, not per
  screen.

## 3a. Theme: dark by default, light supported (D47)

- **Dark mode is the default theme.** Light mode is fully supported, not a degraded fallback.
- Both themes come from the **design tokens** (action A8, extended by **A21**, confirmed
  2026-12-02): one token set per
  theme, emitted as CSS custom properties under `:root` and a `[data-theme="light"]` selector, in
  the same build that emits the RTL overrides. A component never branches on the theme, and a raw
  hex value in a component is a lint failure in both themes alike.
- The preference is persisted per user on `profiles` and applied **server-side** on first render, so
  there is no flash of the wrong theme. `prefers-color-scheme` is read only when the user has
  expressed no preference.
- **Theme × direction is a four-way matrix, not two separate concerns.** Visual regression covers
  dark-LTR, dark-RTL, light-LTR and light-RTL for key screens, and axe-core contrast checks run
  against **both** themes — a palette that passes WCAG AA on dark can fail it on light.
- Charts, maps, the PDF print route and emails need explicit treatment: ECharts and MapLibre take
  theme-aware palettes from the token build, while the **print route and all email stay light**
  regardless of the user's theme, because neither paper nor an email client is a place to render a
  dark surface.

## 3b. Responsive scope

The product is a desktop web application with one genuinely mobile surface. Breakpoints are
specified once by Claude Design and reused.

| Surface | Target | Note |
|---|---|---|
| **Field Supervisor screens** (`/app/field*`: my visits, new visit, observation capture, photo upload, corrections) | **phone first, then tablet, then desktop** | These are used standing in a store, one-handed, on a phone. Tap targets, the camera/photo path, the map picker and the observation form must all work at a phone width in **both** languages and **both** themes |
| Analyst and Admin screens | desktop first, usable on tablet | Dense tables, the column mapper and the review queue's side-by-side source viewer assume width |
| Platform shell | desktop only | Operator tooling |
| Dashboards and comparison | desktop first, readable on tablet | Charts are not usefully legible at phone width |

Playwright and visual-regression suites exercise the Field Supervisor journey at a **phone**
viewport, not only at desktop and tablet.

## 4. Route map

| Route | Screen | Min role |
|---|---|---|
| `/[locale]/sign-in`, `/forgot-password`, `/reset-password`, `/invite/accept` | auth and invitation acceptance | public |
| `/[locale]/app` | executive dashboard | Viewer |
| `/[locale]/app/comparison` | unified market comparison | Viewer |
| `/[locale]/app/analysis/[view]` | price positioning, share and trends, locations map | Viewer |
| `/[locale]/app/company` | our company profile | Viewer R, Analyst U |
| `/[locale]/app/competitors`, `/competitors/[id]` | registry, detail by dimension, map | Viewer |
| `/[locale]/app/competitors/[id]/pricing`, `/products`, `/campaigns`, `/sales` | module detail tabs | Viewer |
| `/[locale]/app/field`, `/field/visits/[id]`, `/field/visits/new` | **NEW** store visits and observations, scoped | Field Supervisor |
| `/[locale]/app/field/corrections` | **NEW** correction requests | Field Supervisor, Analyst |
| `/[locale]/app/projects`, `/projects/[id]` | **NEW** research projects list and workspace | Viewer R, Analyst C U |
| `/[locale]/app/uploads`, `/uploads/[id]`, `/uploads/[id]/mapping` | upload centre, status, column mapper | Analyst (Field Supervisor: scoped create) |
| `/[locale]/app/review` | review queue with side-by-side source viewer | Analyst |
| `/[locale]/app/assistant`, `/assistant/[conversationId]` | **NEW** AI Assistant chat with citations and history | Viewer, Analyst |
| `/[locale]/app/insights` | AI insights (SWOT, recommendations), editable | Analyst |
| `/[locale]/app/reports`, `/reports/[id]`, `/exports` | saved reports, exports list | Viewer |
| `/[locale]/app/admin/members`, `/invitations`, `/assignments`, `/regions`, `/settings`, `/audit` | tenant administration | Admin |
| `/[locale]/platform/tenants`, `/users`, `/usage`, `/jobs`, `/ai-config` | platform administration | Platform Super Admin |
| `/[locale]/print/report/[exportId]` | print-only layout rendered to PDF by the worker | internal |

## 5. Navigation

The sidebar is built from the caller's role, so a Field Supervisor sees a short, task-shaped app
rather than a disabled version of the analyst app:

| Role | Sidebar |
|---|---|
| Field Supervisor | Field (my visits, new visit, corrections), Assistant, my uploads |
| Viewer | Dashboard, Comparison, Analysis, Competitors, Our Company, Projects, Reports, Assistant |
| Analyst | Viewer's items + Uploads, Review, Insights |
| Company Admin / Owner | Analyst's items + Administration |
| Platform Super Admin | a separate `/platform` shell, visually distinct from any tenant |

A project selector appears on Projects, Uploads, Field, Assistant, Insights and Reports, and is
always optional — "No project" is a valid, first-class choice.

## 6. Shared states

Every list and panel implements four states, specified by Claude Design once and reused: loading
(skeleton), empty (what data is missing and the action that fixes it), error (message plus retry),
and partial (approved data shown, with a note that *n* records await review). The partial state is
what keeps the review lifecycle visible rather than confusing.

## 7. Testing

| Layer | Target |
|---|---|
| Vitest + Testing Library | shared components, forms, locale and currency helpers |
| Playwright | every P1 user story, run in **both `en` and `ar`** |
| Visual regression | key screens across the full matrix: **dark and light** × **LTR and RTL** × phone, tablet and desktop. Field Supervisor screens are covered at phone width |
| Theme | both themes render from tokens with no hard-coded colour; the server-rendered theme matches the stored preference with no flash; the print route and emails stay light |
| Role-based E2E | one journey per role, asserting that forbidden routes redirect and the API refuses |
| axe-core | WCAG 2.1 AA, zero serious violations, **run against both themes** — contrast that passes on dark can fail on light |
| Lighthouse CI | dashboard LCP < 2.5 s; sign-in to dashboard < 3 s |
