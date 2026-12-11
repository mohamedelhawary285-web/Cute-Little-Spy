# 0012 — Next.js 16 Active LTS, adopted before `apps/web` exists

**Status:** **Accepted** · **Date:** 2026-12-11 · **Decisions:** D54, D55 · **Supersedes D2**
**In force from 2026-12-11**: the product owner's instruction of that date — *"my decision is,
changes to Next.js 16"* — taken after a written research brief on the Next.js support policy, the
unpatched 14.x advisories and the 16.x breaking-change surface. Constitution **1.5.0** is the
document that states the constraint; this ADR is the record required by Governance.

D2 is **superseded, not revised**: its subject (which Next.js major the project builds on) is
decided differently, and its compensating-control regime is replaced rather than relaxed. D2's ID
stays reserved and is never reassigned.

## Context

D2 pinned Next.js **14.2.35** exactly, with React 18 and Node 22, on 30 November 2026. It was a
deliberate choice to avoid churn from a major that was then new, and it carried an explicit price:
Next.js 14 is outside Vercel's support policy and receives no security patches. The constitution
accepted that price and attached an **upgrade trigger** — upgrade to the current supported major
when (a) a CVE affecting 14.x is published with no backport, (b) a required dependency drops 14.x,
or (c) the first phase after launch begins — plus three mandatory compensating controls:
authorization never relies on `middleware.ts`, RLS is enforced on every query, and dependency
advisories are reviewed weekly. Risk **R1** recorded the exposure.

Three things have changed since.

**The trigger has fired.** Condition (a) is met, repeatedly. Vercel's published policy lists 16.x as
**Active LTS** (initial release 21 Oct 2025), 15.x as **Maintenance LTS** with security releases
extended to **31 Jan 2027**, and **14.x as unsupported**. Advisories through 2026 — a Server
Components denial of service, a Server Function CPU-exhaustion denial of service, and an
unauthenticated SSRF reported against self-hosted `next start` — are documented as having no
planned patch for 13.x/14.x, and the nine fixes in the July 2026 release were not backported.
Staying on 14 is therefore no longer the conservative reading of the constitution; it is a standing
violation of the clause the constitution itself wrote.

**The compensating controls do not cover the actual exposure.** D2's controls are aimed at
authorization bypass. RLS on every query and a non-authoritative `middleware.ts` are genuine
mitigations against a routing or session flaw, and they remain in force for their own reasons. They
do nothing about a denial of service in the React Server Components runtime, and nothing about an
SSRF in the server process itself — which matters here specifically because this project
**self-hosts** (Docker images on Bunny Magic Containers behind Bunny CDN), so `next start` is the
production path rather than a vendor-managed platform. The weekly advisory review produced
awareness without a remedy, because for 14.x no remedy is published.

**The cost of the change is currently zero.** `apps/web` **does not exist**. Only `apps/api` and
`apps/worker` are scaffolded; `specs/010-comparison-and-dashboard/tasks.md` T001a, which creates the
frontend workspace, is still unchecked. There is no component, no route, no `middleware.ts` and no
lockfile entry to migrate. This is not an upgrade of a built frontend — it is a choice of what to
scaffold, and it is the last moment at which that choice is free. Every screen written against 14
would have to be rewritten: synchronous `params`, `cookies()` and `searchParams` are **removed** in
16, `middleware.ts` is renamed to `proxy.ts`, parallel route slots require explicit `default.js`,
and next-intl v3 does not cover 16. Spec 010 is about to write two such screens.

A fourth consideration is that the constitution already anticipated this shape. Principle VI's
authorization clause reads "the same applies to `proxy.ts` after the Next.js 16 upgrade" — the
upgrade was planned, and the only question D2 left open was when.

## Decision

**D54. The project builds on Next.js 16, the Active LTS line, scaffolded directly.** There is no
interim 14 scaffold and no separate upgrade spec: the upgrade spec D2 contemplated is discharged by
this ADR, because there is nothing to upgrade. The frontend stack is pinned as follows, exact
versions in the lockfile, re-asserted through the `overrides` setting in `pnpm-workspace.yaml` so no transitive bump can move them:

| Package | Pin | Why this and not otherwise |
|---|---|---|
| `next` | **16.5.x** exact | Active LTS; the only line receiving features, fixes and security patches |
| `react`, `react-dom` | **19.3** exact | React 18 support in 16 is deprecated and React 19 is required by Next.js 17; starting on 18 buys a second forced migration |
| `next-intl` | **4.17.x** | v3 does not support Next.js 16. The `[locale]` segment, `dir` on `<html>` and the EN/AR scope of D2 are unchanged |
| `tailwindcss` | **v4** | CSS-first `@theme` configuration is the correct home for the D47 dark/light token sets, which already emit as custom properties under `:root` and `[data-theme="light"]` |
| Node.js | **22 LTS** | Unchanged from D2. Next.js 16 requires ≥ 20.9; 22 satisfies it. Node 24 is a separate, lower-stakes decision and is not taken here |
| TypeScript | ≥ **5.1**, `strict` | Unchanged in substance; 5.1 is Next.js 16's floor |

Three capabilities that Next.js 16 makes available are **deliberately not adopted at scaffold
time**, each reversible later on its own evidence:

- **Cache Components** (`cacheComponents: true`, the `"use cache"` directive). Off. Vercel's own
  upgrade guide states this "is not a rename-only change" and surfaces build errors for uncached
  data outside `<Suspense>`. More importantly, every surface in this product is tenant-scoped and
  RLS-governed, so caching a server render is a **tenant-isolation** question before it is a
  performance one. Adopting it requires its own decision, preceded by isolation tests. Its
  interaction with next-intl is also not yet clean.
- **React Compiler.** Off, though its support is now stable. `architecture/frontend.md` previously
  recorded "no React Compiler" as a *constraint of Next.js 14*; that constraint is gone and the
  choice is now ours. It stays off until INP measurements justify the longer compile.
- **Anything under `experimental.*`.** Not used. Active LTS minors move: `experimental.viewTransition`
  was removed in 16.3.0, `experimental.appNewScrollHandler` in 16.4.0 and `experimental.lockDistDir`
  in 16.5.0. Building on an experimental flag imports that churn.

**Recording the three as "off" is only half the obligation; the other half is gating the switch.**
All three are enabled in one file, `next.config.*`, which sits inside the frontend layer that
ADR 0011 assigns to a delegated implementer — so this decision made that file load-bearing without
changing its name or its location, and nothing in the governance layer registered a change at all.
Two enforcement points are therefore added rather than left to prose: `next.config.*` moves under
integration-owner-only in `ai-dev-workflow.md` §5, and **CI fails if the resolved config enables
`cacheComponents`, `reactCompiler` or any `experimental.*` key**, alongside the existing assertion
on the resolved `next` version. An ownership rule is enforced by review, and review is exactly what
misses a one-line config change; for `cacheComponents`, whose consequences here are
tenant-isolation rather than performance, "a reviewer should have caught it" is not the standard.
The general rule this project takes from it: an *off pending its own decision* clause creates two
duties — record the prohibition, and verify that whatever actually gates the switch enforces it,
whether that is a file-ownership table, CI, a lint rule or a schema default.

**`proxy.ts` inherits `middleware.ts`'s constraint verbatim, and nothing more.** It refreshes the
Supabase session and routes locales. It is **not** an authorization boundary, and every protected
page re-checks role and scope server-side before rendering. The three independent authorization
layers — Next.js server-side, the FastAPI `require_role` dependency, Postgres RLS — are unchanged
by this decision. One property of 16 helps here: `proxy` always runs on the Node.js runtime and
cannot be configured onto Edge, which suits `@supabase/ssr`'s need for Node APIs and removes an
Edge-runtime constraint the session layer would otherwise have carried.

**D55. Exact pinning is retained, and paired with automated patch uptake.** D2's exact pins exist to
stop silent drift, and that reason is undiminished — the pins stay exact. But an exact pin on a
*supported* line blocks the security patches that are now the point of being on it. So the pin is
paired with an automated patch-only dependency bump (Renovate or Dependabot) that opens a pull
request per patch release and auto-merges on a green gate. This **replaces** D2's "weekly advisory
review", which was a workaround for being unpatchable: reviewing advisories you cannot act on is
not a control. Minor and major bumps remain manual and reviewed.

## Consequences

- **R1 closes.** "Next.js 14 receives no security patches; a new CVE in 14.x will have no official
  fix" is resolved rather than mitigated. Its High rating and its compensating-control regime are
  retired. RLS on every query and the non-authoritative proxy survive R1's closure on their own
  merits, as Principle I and Principle VI requirements.
- **R8 closes too**, and it was not on the first list drawn up for this ADR. "Frontend ecosystem
  moving past 14.x — pin every frontend dependency to a 14-compatible version" had the same premise
  as R1: being *stranded behind* the ecosystem. On 16.5 Active LTS the premise inverts, and what is
  left of it is forward-looking rather than defensive, so its residue points at **A24**.
- **R20 opens**, at Low–Medium: the Active LTS line keeps moving. Minors may remove experimental
  flags, and when Next.js 17 ships, 16 enters Maintenance LTS two years from its 21 Oct 2025
  release — approximately **Oct 2027**, subject to the same kind of extension 15.x received. One
  further major upgrade is therefore budgeted inside the first post-launch phase, which is
  condition (c) of the trigger D2 wrote, now serving its intended purpose.

  *On the number.* This risk was first drafted as R16, on a miscount of the register as ending at
  R15. **R16 is live** — it is the design-token deliverable risk, defined in
  `phase-0-readiness-report.md` §8 on 2 Dec and cited in `implementation-plan.md` §10.3 and in the
  product owner's signed approval record of that date. R17, R18 and R19 are likewise issued. The
  new risk therefore takes **R20**, and R16 keeps its meaning: renumbering a live ID that a signed
  approval record cites would make "R16" mean two different things depending on the document's
  date, which is exactly the phantom-version failure conflict **C7** exists to prevent. The
  constitution's rule that an ID is never reused or reassigned is written for decision IDs; it is
  applied here to risk IDs for the same reason. A separate registry defect is noted rather than
  fixed: `implementation-plan.md` §9's table runs R1–R15 then jumps to R19, because R16–R18 were
  minted in the readiness-report audit and never back-ported.
- **A24 opens**: before the lockfile is written, confirm the actual peer-dependency ranges of
  `next-intl`, `@supabase/ssr`, TanStack Query and TanStack Table against `next@16.5` and
  `react@19.3`, from each package's own metadata rather than from secondary sources. The versions
  in D54's table are the intent; the lockfile is the evidence.
- **The constitution is amended to 1.5.0.** The Technology Constraints frontend row carries the new
  stack, and the "Next.js upgrade trigger" subsection is replaced by an "Next.js upgrade cadence"
  subsection: the trigger's job is done, and what the project needs from here is a standing rule
  for staying on a supported line.
- **`architecture/frontend.md` goes to v1.2**: `proxy.ts` in place of `middleware.ts`, async request
  APIs as the only form, `default.js` for every parallel route slot, `revalidateTag(tag, 'max')`,
  the tightened `next/image` defaults as they interact with Bunny CDN, Tailwind v4 `@theme` tokens,
  and the React Compiler line reversed from a prohibition to a deferred option.
- **`design/p0-monorepo-and-ci.md` changes in two places**: P0.1c's pinning table takes the new
  versions, and CI gains an **explicit ESLint step**, because `next lint` is removed in 16 and
  `next build` no longer lints. `eslint-config-next@16` requires ESLint 9+. A CI assertion on the
  resolved `next` version is retained, with the new number.
- **Spec 010 is unblocked on the correct foundation.** T001a scaffolds Next.js 16.5 rather than
  14.2.35, and the two screens it delivers are written once. Its plan's Constitution Check is
  re-stated against 1.5.0; no gate in it changes outcome, because the three authorization layers
  and the role narrowing in the RLS policy are untouched by the framework version.
- **Delegation guidance is corrected.** `.opencode/agents/fullstack-dev.md` instructs "Next.js 14
  (App Router), React 18 … Do NOT use Next.js 15 features", which would now actively produce wrong
  code. Per ADR 0011 the frontend layer is GLM-5.3's scope, so its brief must carry the 16 idioms
  — async request APIs, `proxy.ts`, `default.js`, logical CSS properties unchanged — or the
  delegated diffs will fail review on the framework rather than on the feature.
- **No performance budget existed anywhere in the plan.** `architecture/frontend.md` §7's test
  matrix gains explicit Core Web Vitals thresholds — LCP ≤ 2.5 s, INP ≤ 200 ms, CLS < 0.1 — since
  INP is the metric that penalises over-hydration and is the one a server-first App Router design is
  supposed to win. WCAG 2.2 AA is confirmed as the accessibility baseline, including the 24 × 24 CSS
  pixel minimum target size, which bears directly on the phone-first Field Supervisor surface in
  §3b.
- **Self-hosting is unaffected.** `output: 'standalone'` with Docker supports every Next.js feature
  without an adapter; the Build Adapters API introduced in 16.2 targets serverless platforms and is
  not used. The standalone trace excludes `public/` and `.next/static`, which are served from Bunny
  CDN — already the plan's intent, now an explicit build-step requirement.
- **Content Security Policy is left open, not assumed — tracked as action A25.** The research
  behind this ADR found no reliable current guidance on nonce-based CSP under Turbopack, and none is
  invented here. Leaving it open was deliberate; leaving it *unidentified* was an oversight, because
  an open question with no ID is an untracked one and this ADR is the only place a reader arrives
  from. **A25** closes before P0 ships, scoped to the `web` deployable, and its outcome is recorded
  as a decision either way — including "no CSP in P0, with reasons".
- **`architecture/multi-tenancy.md` is part of this propagation, and the first pass missed it.**
  Its §4 layer 1 named `middleware.ts`; it is now at **v1.2** naming `proxy.ts`. The omission is
  recorded rather than quietly corrected because of what the file is: the authoritative document
  for authorization, cited by Principle VI and implemented by spec 001. The authorization substance
  was never weakened — the sentence said "never an authorization boundary" throughout — but an
  authoritative document naming a file that cannot exist is how a correct rule stops being
  followed. The propagation list for a framework rename must be built from a search for the old
  filename, not from a list of documents remembered as frontend-related.
