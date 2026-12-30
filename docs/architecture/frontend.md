# Frontend Architecture

**Version:** 1.2 · **Date:** 2026-12-11 · Next.js **16.5.x** (pinned exactly), React **19.3**,
TypeScript strict (≥ 5.1). Decisions: **D54**, **D55**, D10, **D47** — D2 superseded.
Designs come from Claude Design; no coding assistant invents visual design.

**v1.2 (11 Dec)** moves the baseline from Next.js 14.2.35 to **16.5.x** (**D54**, ADR 0012,
constitution 1.5.0). The rewritten parts are §1 (stack), §2 (`proxy.ts`, async request APIs),
the new §2a (framework rules that are not optional), and §7 (an explicit performance budget and
WCAG 2.2). Nothing about data flow, authorization layering, i18n, RTL, theming or the route map
changes: this is a framework baseline change, not an architecture change. `apps/web` was still
unscaffolded on that date, so none of it describes a migration.

**v1.1 (2 Dec)** adds §3a (theme: dark default, light supported — **D47**, a requirement that no
earlier revision of any document recorded) and §3b (responsive scope, which makes the Field
Supervisor surface explicitly phone-first). Both extend the test matrix in §7.

## 1. Stack

Tailwind CSS **v4** · shadcn/ui (Radix) · next-intl **v4.17.x** · TanStack Query and Table ·
react-hook-form + zod (schemas generated from OpenAPI) · Apache ECharts · MapLibre GL ·
`@supabase/ssr` for the cookie session.

**Charting: ECharts is the default; specs 010 and 015 are recorded exceptions (C13, resolved 11 Dec; reopened and closed 21 Dec, D58).**
Apache ECharts remains this document's default, and §3 and §3a build on it — RTL axis inversion in
shared wrappers, theme-aware palettes from the token build. **`specs/010-comparison-and-dashboard`
ships Recharts under its own R11**, an explicit, spec-local exception approved by the product owner
as option (c) of **C13**: Recharts was chosen there partly because SVG text inherits `dir`, which
matters for Arabic. The heavier decision — whether ECharts becomes the single library — is deferred
to the first spec that needs what ECharts offers and Recharts does not.

**Spec 015 (R2 scope) also ships Recharts**, approved by the product owner on 21 Dec as **D58**
(ADR 0015) after its research R3 reopened C13; it reuses spec 010's Recharts RTL and theme handling.
No shipped spec uses ECharts yet — ADR 0015 records that gap for the next reopening.

Two consequences, so the exception stays an exception: a **further** spec wanting Recharts reopens
the question rather than quietly widening it, and the RTL and theme wrappers in §3/§3a are written **per
library**, not once and shared. Do not build an abstraction over both.

Versions are pinned **exactly** and re-asserted through the `overrides` setting in `pnpm-workspace.yaml`, with automated patch-only
bumps (**D55**). The exact peer ranges of next-intl, `@supabase/ssr` and the two TanStack packages
are confirmed against `next@16.5` / `react@19.3` before the lockfile is written (**A24**).

Three things Next.js 16 offers are **off**, each reversible on its own evidence and none of them to
be switched on as incidental work (**D54**):

- **`cacheComponents` / `"use cache"`** — off. Every surface here is tenant-scoped and
  RLS-governed, so caching a server render is a tenant-isolation question before it is a
  performance one. Turning it on requires a decision and isolation tests first, and its
  interaction with next-intl is not yet clean.
- **React Compiler** — off, although support is stable in 16. v1.1 recorded "no React Compiler" as
  a *constraint of Next.js 14*; that constraint is gone, and this is now a choice. Memoize by hand
  until the INP budget in §7 says otherwise.
- **Every `experimental.*` flag** — not used. Active LTS minors remove them
  (`experimental.viewTransition` in 16.3.0, `appNewScrollHandler` in 16.4.0, `lockDistDir` in
  16.5.0), and depending on one imports that churn (**R20**).

Build and deploy: Turbopack is the default bundler for `dev` and `build`. `output: 'standalone'`
in Docker supports every feature we use with **no deployment adapter**; the Build Adapters API
(16.2+) targets serverless platforms and is not used. The standalone trace does **not** include
`public/` or `.next/static` — both are copied in at image build and served from Bunny CDN.

## 2. Data access and authorization

- Server components call the API through `packages/api-client` with the user's access token and
  the active `X-Tenant-Id`. The browser **never** queries Postgres directly (D10); Supabase JS in
  the browser is used only for the auth session.
- **`proxy.ts`** (Next.js 16's rename of `middleware.ts`) refreshes the session and routes locales.
  It is **not** an authorization boundary. Every protected page re-checks role and scope
  server-side before rendering. `proxy` always runs on the **Node.js** runtime and cannot be put on
  Edge — which suits `@supabase/ssr`'s need for Node APIs, and changes nothing about its standing:
  running on Node does not make it trusted.
- The session refresh must write the refreshed cookies onto the **returned** response. A proxy that
  constructs a fresh `NextResponse` without carrying them over silently signs users out; this is
  the single most common way to get this file wrong.
- Identity is verified with `getClaims()` or `getUser()`. **Never `getSession()`** — it does not
  verify, and this is an authorization path.
- Role and scope come from `GET /me` plus the active tenant's membership, fetched server-side per
  request. Nothing is read from the JWT payload in the client.
- Hiding a control is presentation only. Every hidden action is also refused by the API, and the
  tests assert the API refusal rather than the absence of a button.

## 2a. Framework rules that are not optional

These are Next.js 16 removals and failure modes, not style preferences. A diff that breaks one of
them does not build, or builds and misbehaves — so they are review items on every frontend change
(**D54**).

- **Request APIs are async, and only async.** `cookies()`, `headers()`, `draftMode()`, `params` and
  `searchParams` must be awaited; synchronous access was *removed* in 16. The same applies to
  `params` and `id` in `opengraph-image`, `twitter-image`, `icon`, `apple-icon` and `sitemap`. Run
  `next typegen` and use the generated `PageProps`, `LayoutProps` and `RouteContext` rather than
  hand-written prop types.
- **Every parallel route slot needs an explicit `default.js`.** Builds fail without it.
- **`revalidateTag(tag, 'max')`** — the single-argument form is deprecated and raises a TypeScript
  error. `cacheLife` and `cacheTag` are stable and carry no `unstable_` prefix. `updateTag()` and
  `refresh()` are available in Server Actions.
- **No runtime config.** `serverRuntimeConfig` and `publicRuntimeConfig` are removed. Server values
  come from environment variables, client values must carry `NEXT_PUBLIC_`, and a value that must
  be read per request uses `connection()`. This matches the secrets rule in the constitution
  anyway: nothing secret reaches the client bundle.
- **`next/image` defaults are tighter, and we sit behind a CDN.** `qualities` now permits `[75]`
  only and an unsupported `q` returns **400**; `minimumCacheTTL` is 4 hours rather than 60 seconds;
  `maximumRedirects` is 3; local-IP optimization is blocked; a local `src` carrying a query string
  needs `images.localPatterns`. Use `images.remotePatterns` — `images.domains` is deprecated — and
  keep Bunny CDN's cache behaviour consistent with `minimumCacheTTL` rather than fighting it.
- **Linting is ours now.** `next lint` is removed and `next build` no longer lints, so CI runs
  ESLint explicitly (`design/p0-monorepo-and-ci.md` §7). `eslint-config-next@16` needs ESLint 9+.
- **Smooth scrolling is opt-in.** Next.js no longer overrides `scroll-behavior`; add
  `data-scroll-behavior="smooth"` on `<html>` if it is wanted.
- Unchanged by any of this: **logical CSS properties only** (§3), tokens only (§3a), and the
  browser never queries Postgres (§2, D10).

## 3. Internationalisation and RTL

- `/[locale]` segment with `en` and `ar`; `dir` set on `<html>`; Latin (Open Sans) and
  Arabic (Noto Sans Arabic) faces from the design system, from spec 015 T094.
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
| `/[locale]` | no page: goes to `/enter`, or to `/sign-in` | public |
| `/[locale]/sign-in`, `/forgot-password`, `/auth/confirm`, `/reset-password`, `/invite/accept` | signing in, email links, joining a team (spec 002) | public |
| `/[locale]/enter`, `/choose-tenant`, `/no-tenant`, `/suspended` | the team a person starts in, and what to do without one (spec 002) | signed in |
| `/[locale]/app/my-area` | the regions a Field Supervisor covers (spec 002) | Field Supervisor only |
| `/[locale]/app` | dashboard: where our prices stand, each competitor, what changed, and an editor's work list (spec 015) | Viewer; a Field Supervisor is refused |
| `/[locale]/app/comparison` | unified market comparison | Viewer |
| `/[locale]/app/analysis/[view]` | price positioning, share and trends, locations map | Viewer |
| `/[locale]/app/company` | our company profile | Viewer R, Analyst U |
| `/[locale]/app/competitors` | tracked competitors: find one, add one | Viewer R, Analyst C |
| `/[locale]/app/competitors/price-changes` | the price changes of a month | Viewer; a Field Supervisor is refused |
| `/[locale]/app/competitors/[id]/products`, `/products/[productId]`, `/branches`, `/campaigns` | company tabs (spec 015; no sales tab, D68) | Viewer; a Field Supervisor is refused `/campaigns` |
| `/[locale]/app/field`, `/field/visits/[id]`, `/field/visits/new` | **NEW** store visits and observations, scoped | Field Supervisor |
| `/[locale]/app/field/corrections` | **NEW** correction requests | Field Supervisor, Analyst |
| `/[locale]/app/projects`, `/projects/[id]` | **NEW** research projects list and workspace | Viewer R, Analyst C U |
| `/[locale]/app/uploads`, `/uploads/[id]`, `/uploads/[id]/mapping` | upload centre, status, column mapper | Analyst (Field Supervisor: scoped create) |
| `/[locale]/app/review` | review queue with side-by-side source viewer | Analyst |
| `/[locale]/app/assistant`, `/assistant/[conversationId]` | **NEW** AI Assistant chat with citations and history | Viewer, Analyst |
| `/[locale]/app/insights` | AI insights (SWOT, recommendations), editable | Analyst |
| `/[locale]/app/reports`, `/reports/[id]`, `/exports` | saved reports, exports list | Viewer |
| `/[locale]/app/admin/members`, `/regions`, `/assignments` | who is in the team, its regions, who covers them (spec 002) | Analyst R, Admin C U D; ownership transfer: Owner |
| `/[locale]/app/admin/invitations` | invitations and their state (spec 002) | Admin |
| `/[locale]/app/admin/audit`, `/audit/download` | the activity log, and the same entries as a file (spec 002) | Admin R |
| `/[locale]/app/admin/settings` | tenant settings; no spec owns it yet | Admin |
| `/[locale]/platform/tenants`, `/users`, `/usage`, `/jobs`, `/ai-config` | platform administration | Platform Super Admin |
| `/[locale]/print/report/[exportId]` | print-only layout rendered to PDF by the worker | internal |

`Link` in `src/i18n/navigation.ts` does not prefetch. Every page is built for its reader on each
visit, so a prefetch saves nothing and asks the API once for every link in view.

## 5. Navigation

The sidebar is built from the caller's role, so a Field Supervisor sees a short, task-shaped app
rather than a disabled version of the analyst app:

| Role | Sidebar |
|---|---|
| Field Supervisor | My area, Field (my visits, new visit, corrections), Assistant, my uploads |
| Viewer | Dashboard, Comparison, Analysis, Competitors, Our Company, Projects, Reports, Assistant |
| Analyst | Viewer's items + Uploads, Review, Insights, and in Administration: Members, Regions, Assignments |
| Company Admin / Owner | Analyst's items + the rest of Administration: Invitations, Activity log |
| Platform Super Admin | a separate `/platform` shell, visually distinct from any tenant |

A role that may not read an administration page gets the app's "not found" page (404), and so does the
download. "My area" says instead that it is only for Field Supervisors.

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
| Role-based E2E | one journey per role, asserting that forbidden routes answer 404 and the API refuses (`e2e-prod/roles.spec.ts`, `test_role_matrix.py`) |
| axe-core | **WCAG 2.2 AA**, zero serious violations, **run against both themes** — contrast that passes on dark can fail on light |
| Lighthouse CI | the §7a budget below, as hard thresholds; sign-in to dashboard < 3 s |

## 7a. Performance and accessibility budget

No revision before v1.2 recorded a budget, which left "fast" unfalsifiable. These are the
thresholds CI asserts:

| Metric | Threshold | Why it is the one that matters here |
|---|---|---|
| **LCP** | ≤ **2.5 s** | Was already the dashboard target; now applies to every key screen |
| **INP** | ≤ **200 ms** | The metric that penalises over-hydration, and the one a server-first App Router design should win. It replaced FID and is measured across the whole session, so a heavy table or chart cannot hide behind a fast first interaction |
| **CLS** | < **0.1** | Skeleton states (§6) must reserve the space the loaded content takes |

**WCAG 2.2 AA** is the accessibility baseline, up from 2.1 AA. The addition that bites hardest is
the **24 × 24 CSS pixel minimum target size**, which lands directly on the phone-first Field
Supervisor surface in §3b — it is a design-token and spacing question, so it belongs in the
Claude Design review, not only in the axe run.

Still open, deliberately: **Content Security Policy.** No reliable current guidance on nonce-based
CSP under Turbopack was found when this version was written, and none is invented here. It needs
its own investigation before P0 ships, and must not be recorded as settled until then.
