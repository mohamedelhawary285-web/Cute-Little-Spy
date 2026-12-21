# Implementation Plan: Unified Comparison, Executive Dashboard and Snapshots

**Branch**: `010-comparison-and-dashboard` | **Date**: 2026-12-09 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/010-comparison-and-dashboard/spec.md`

**Phase**: P3 — Intelligence and release · work packages **P3.1** and the comparison/dashboard half
of **P3.5** · **Gate 3 is R1** (Thu 4 Feb 2027)

## Summary

Spec `010` builds the first **read-only** slice of the product: the unified market comparison
(traceability row 17) and the executive dashboard (row 18), together with the `analysis_snapshots`
machinery that makes them fast and the invalidation that keeps them honest. Nothing here creates a
market dimension, a review state or a role — every figure is an aggregate over the `v_approved_*`
views that spec `005` delivers, computed for one tenant, one view and one filter set.

Technical approach, in the order the work has to happen:

1. **Database first.** A new forward-only migration set adds `tenants.timezone` (R9), three enum
   types (`app.analysis_view_kind`, `app.analysis_period_granularity`, `app.analysis_dimension`),
   the `analysis_snapshots` and `analysis_snapshot_deps` tables with four-policy RLS and a
   **narrowed** select policy that excludes Field Supervisors (R7, FR-022), the aggregation
   functions as `security invoker` SQL over `v_approved_*` with an explicit `tenant_id` argument
   (R3), the invalidation function and the per-dimension approval triggers that call it (R4), and
   two `pg_cron` entries for the backstop sweep and the retention delete (R10). pgTAP is written
   first and failing.
2. **Worker.** One `compute_analysis` consumer on `q_analysis`, idempotent by
   `(job_type, payload_hash)` where the payload is `(tenant_id, view_kind, filter_hash)` (R13). It
   calls the same aggregation functions the API calls — one implementation, two callers (R5).

   **The job payload carries the filter set, not only its hash.** `filter_hash` is a sha256 digest
   and cannot be reversed, so on a cold hand-off (FR-030, where the inline attempt timed out and no
   snapshot exists yet) a worker holding only the hash could not reconstruct the period, the
   competitors or the granularity, and so could not compute anything. The message carries
   `(tenant_id, view_kind, filters)` — the canonical filter set verbatim, exactly as
   `analysis_snapshots.filters` stores it — and the hash is **derived** from it for the idempotence
   key. The canonical form is byte-stable by construction (`data-model.md` §6), so the derived key
   is stable too.

   **The idempotence key collapses only *pending* work.** `backend.md` §5 states the key without
   scoping it by lifetime. Leaving it unscoped breaks this job three separate ways, so the scope is
   explicit: a payload hash matches an existing job only while that job is **`pending`**.

   - *Not once it has succeeded.* The same filter set is recomputed every time its data changes — a
     snapshot read daily under one filter set has one payload hash for its whole life. If a
     succeeded job reserved the key, the second and every later approval would enqueue nothing.
   - *Not while it is running.* `app.analysis_compute` re-enqueues **itself** when `stale_gen` moved
     under it (`data-model.md` §7), and that successor carries the same key as the running job. A
     rule covering running work would collapse the successor into its own predecessor and discard
     precisely the approval the mechanism exists to catch.
   - *Not once it is dead-lettered.* A dead-lettered job keeps its failure record and its error on
     the `jobs` row (FR-028), but it must not reserve the key: the next approval is new work and a
     later attempt may well succeed where the exhausted one did not.

   In all three cases the fallback is the five-minute backstop, which misses FR-027's and SC-006's
   60-second target by two orders of magnitude. Two approvals separated by a successful
   recomputation MUST produce two successful recomputations; an approval during a running
   recomputation MUST produce a further one after it.
3. **API.** `GET /analysis/comparison` and `GET /analysis/dashboard/executive`, both behind
   `require_role(['owner','admin','analyst','viewer'])`, serving a fresh snapshot where one exists
   and otherwise computing inline under `set local statement_timeout = '5s'`, handing off to the
   worker and returning the "computing" state past that bound (R6, FR-030).
4. **Frontend.** `/[locale]/app` (dashboard) and `/[locale]/app/comparison`, desktop-first, in both
   locales, both directions and both themes, charting with Recharts (R11).

Two Phase 0 findings are recorded rather than designed around: **R14**, where the confirmed KPI 8
contradicted FR-018 and the Viewer rule — resolved by making item 8 a route to the review queue
carrying no count, so no principle exemption is claimed; and **R15**, FR-037 mapping to a test rather
than to an implementation task. Both are in Complexity Tracking.

## Technical Context

**Language/Version**: SQL / PL/pgSQL on Postgres 17 for every aggregate and every policy; Python
3.15 (falling back to 3.14 if a dependency lacks 3.15 wheels) for the API and worker; TypeScript
`strict` (**≥ 5.1**) on **Next.js 16.5.x / React 19.3** for the two screens (**D54**, **D55**, ADR
`../../docs/decisions/0012-nextjs-16-active-lts.md`, constitution **1.5.0**; **D2 superseded**).
Because `apps/web` does not yet exist, the two screens are written **once**, against 16 — not
written against 14 and migrated. The 16-specific obligations that shape their code are in
`../../docs/architecture/frontend.md` §2a and in **T001a**: async-only request APIs, `proxy.ts`
rather than `middleware.ts`, and an explicit `default.js` for every parallel route slot.

**Primary Dependencies**: Supabase Postgres 17 with `pgmq` (the `q_analysis` queue) and `pg_cron`
(the sweep and the retention delete); FastAPI, Pydantic v2, asyncpg; **Recharts** (R11), **next-intl
4.17.x** (v3 does not support Next.js 16), **Tailwind v4** with CSS-first `@theme` and shadcn/ui on
the frontend; pgTAP for the schema, RLS and invalidation proofs. Frontend versions are pinned
exactly and re-asserted through the `overrides` setting in `pnpm-workspace.yaml`, with automated patch-only bumps (**D55**);
**Charting: Recharts here is an approved exception to the architecture default (C13, resolved).**
`architecture/frontend.md` §1 names **Apache ECharts** as the architecture default; this plan
specifies **Recharts** under **R11**, chosen partly because SVG text inherits `dir`, which matters
for Arabic. The product owner approved **option (c) of C13 on 11 Dec**: Recharts stands as an
explicit, recorded **spec-010-local exception**, ECharts remains the architecture default, and the
heavier decision is deferred to the first spec needing what ECharts offers and Recharts does not.
**T039 is unblocked.**

Two limits travel with the exception: it is **local to spec 010** — a second spec wanting Recharts
reopens C13 rather than widening it by precedent (spec 015 did; the product owner extended the
exception to it on 21 Dec, **D58**, ADR 0015) — and the RTL and theme wrappers are written
**per library**, so do not build an abstraction spanning both. `recharts@3.11.3` declares
`react@^19.0.0`, confirmed against `react@19.3.1` under **A24**; it also needs `react-is` at the
matching major.

**Recharts' own peer range against `react@19.3` is confirmed from its package metadata before the
lockfile is written**, which is action **A24** applied to this spec's one frontend addition.

**Storage**: Supabase Postgres (`eu-central-1`). Two new tables plus one column on `tenants`. No
Storage bucket, no new infrastructure.

**Migration slot** (T001, recorded 2026-12-10): spec `004` ends at `0022_market_data_store_images`,
so this spec's set begins at **`0023`** -- `0023_analysis_tenant_timezone`, `0024_analysis_enums`,
`0025_analysis_snapshots`, `0026_analysis_snapshot_deps`, with the aggregation and invalidation
functions and the `pg_cron` entries to follow in `0027`+. `npm run db:check` (now `pnpm run`) reports OK (not exit 2)
with the set in place.

**Testing**: pgTAP for RLS, the narrowed reader set, the four-policy convention, `tenant_id`
immutability, precise invalidation and the approved-only guarantee — authored by Claude Code and
never delegated (Principle IX). pytest for the two endpoints, the inline-bound behaviour, the
cross-tenant sweep and the role matrix. Vitest for the chart and KPI components. Playwright for both
screens in `en` and `ar`. k6 for SC-001, SC-002, SC-003 and SC-013 at the 20-competitor /
50,000-record volume.

**Target Platform**: Linux containers on Bunny Magic Containers (Frankfurt) for `api`, `worker` and
`web`; Supabase managed Postgres (`eu-central-1`); Bunny CDN in front of `web`.

**Project Type**: Web application — the first spec in this project that spans all three deployables.

**Performance Goals**: Dashboard readable in under 2 s and a six-company comparison in under 2 s at
20 competitors / 50,000 approved records (SC-001, SC-002); 95% of repeat readings under 1 s
(SC-003); a first-time question within 5 s or else the "computing" state, with no request held
longer (SC-013, FR-030); an approval reflected within 60 s (SC-006). The architecture's standing
analysis target of p95 < 800 ms and dashboard LCP < 2.5 s (`frontend.md` §Performance) both apply.

**Constraints**: Tenant isolation is non-negotiable and a snapshot is an aggregate, which makes a
leak wholesale rather than per-row (Principle I). **Only approved data may feed a figure**
(Principle V) — with the single exemption R14 names. Migrations are forward-only; `0005` is on
`origin/main` and is not edited (Principle VIII). Both screens must be correct in Arabic and in both
themes (Principle IV, D47). No new infrastructure (Principle VII). The research-project filter may
only narrow and no access decision may consult project membership (D25).

**Scale/Scope**: 2 new tables · 1 new column on an existing table · 3 new enum types · ~6
aggregation functions · 1 invalidation function · ~8 per-dimension approval triggers · 2 `pg_cron`
entries · 1 worker consumer · 2 endpoints · 2 screens · 9 KPIs.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design — result below is the
post-design re-evaluation.*

**Re-stated against constitution 1.5.0 on 2026-12-11** (**D54**, ADR 0012). The frontend baseline
moved from Next.js 14.2.35 / React 18 to 16.5.x / React 19.3. **No gate below changes outcome**, and
the reason is worth stating rather than leaving to be inferred: every verdict in this table rests on
the database and the API — `tenant_id NOT NULL`, the four-policy convention, the narrowed reader set
in the RLS policy itself, `require_role`, approved-only reads through `v_approved_*` — none of which
is expressed in framework code. **The three independent authorization layers are unchanged by the
framework version**: Next.js server-side checks, the FastAPI `require_role` dependency, and Postgres
RLS. `proxy.ts` inherits `middleware.ts`'s constraint **verbatim and nothing more** — it refreshes
the session and routes locales, it is **not** an authorization boundary, and every protected page
re-checks role and scope server-side before rendering. One property of 16 marginally helps: `proxy`
always runs on the Node.js runtime and cannot be configured onto Edge, which suits `@supabase/ssr`
and retires an Edge-runtime constraint the session layer would otherwise have carried. Running on
Node does not make it trusted. Principle **IV**'s verdict likewise stands on logical CSS properties
and per-locale resources, which 16 does not touch.

| Principle | How this feature complies | Verdict |
|---|---|---|
| **I. Tenant Isolation (NON-NEGOTIABLE)** | Both new tables carry `tenant_id NOT NULL`, `UNIQUE (tenant_id, id)`, the `app.tg_tenant_id_immutable()` trigger and exactly four policies named `<table>_select\|insert\|update\|delete`, each `TO authenticated`, satisfying `020_rls_coverage`. The select policy is **narrower** than elsewhere — four named roles, not `app.is_member` (R7) — and insert/update/delete are deny policies with no client grant, so a snapshot is written only by the worker and the inline-compute path. Every aggregation function takes `tenant_id` explicitly, which is the isolation on the service-role path where RLS does not filter (R3). A pgTAP file proves A-cannot-see-B for snapshots, deps and every aggregate function. | PASS |
| **II. Spec-Driven Development** | Spec written, clarified (5 questions answered by the product owner), then this plan; `/speckit-tasks` and `/speckit-analyze` follow. Phase 0 recorded fifteen decisions with alternatives. | PASS |
| **III. Test-First Quality Gates** | pgTAP for RLS, the narrowed reader set, invalidation precision and approved-only is written and failing before any DDL. pytest for both endpoints precedes the routers. k6 scenarios for SC-001/002/003/013 exist before the aggregates are tuned. | PASS |
| **IV. Bilingual and RTL by Default** | FR-034–FR-036: every string from a translation file, CSS logical properties, axis and column order following the reading direction, locale-aware number/currency/date helpers. Recharts was chosen partly because SVG text inherits `dir` and the font stack (R11). Playwright runs both screens in `en` and `ar`; visual regression covers dark × light × LTR × RTL. | PASS |
| **V. Data Provenance and Human-in-the-Loop AI** | FR-018: figures read `v_approved_*` only, and the pgTAP suite seeds a record in every non-approved state plus an archived-company record and asserts none contributes. FR-019/FR-020 honour both approved-edit policies. **No exemption is claimed**: FR-016a prohibits any non-approved count anywhere on either screen, and KPI item 8 is a route to spec `005`'s review queue carrying no figure (R14, corrected after `/speckit-analyze`). No LLM call is made by this spec — the AI views of FB-006 are R2. | PASS |
| **VI. Security and Privacy by Design** | Three authorization layers all present and none assuming another: Next.js server-side, the FastAPI `require_role` dependency, and the RLS policy itself — which is why the role narrowing lives in the policy and not only in Python (R7). **Unchanged by D54**: the layers are the same three, in the same order, with the same non-reliance on `proxy.ts` that 1.4.0 required of `middleware.ts` — constitution 1.5.0 already anticipated the rename. Identity on the Next.js layer is verified with `getClaims()`/`getUser()`, **never `getSession()`**, which does not verify. Being on a **supported** major is itself the security improvement here: 14.x receives no patches, and this spec self-hosts behind Bunny CDN where `next start` is the production path (**R1 closed**). No secret, credential or token is introduced. Residency unchanged. FR-021 bars a suspended tenant. | PASS |
| **VII. Simplicity** | One snapshot table rather than six (R1); Postgres is the queue and the scheduler, both already provisioned (R10); the smallest adequate chart library, with the heavier decision deferred to the specs that need it (R11); no new deployable, no new service. | PASS |
| **VIII. Observable and Recoverable** | Forward-only migrations only — `tenants.timezone` arrives in a new file and `0005` is untouched (R9). Every recomputation is a job with a visible status and its error surfaced on the figure (FR-028). `computed_ms` is stored, so a slow aggregate is measurable rather than anecdotal. | PASS |
| **IX. Accountable AI-Assisted Implementation** | Migrations, RLS policies, the aggregation and invalidation functions and the **whole pgTAP suite** are authored by Claude Code and never delegated. Endpoint bodies behind this contract go to Qwen Code; the two screens to GLM-5.3 from the approved design — **whose brief must carry the Next.js 16 idioms** (async request APIs, `proxy.ts`, `default.js` per parallel slot, logical CSS properties unchanged), or the delegated diffs fail review on the framework rather than on the feature (**D54**); test bodies, fixtures and translations to Nemotron. Every delegated diff passes `/sparc:reviewer`, then Claude Code against this spec, then CI (D45). | PASS |
| **X. Scope and Approval Integrity** | Scope is the R1 half of FB-006 and nothing more: rows 17 and 18. Rows 19 and 21 and the D15-deferred views stay out, and `/analysis/positioning-map` and `/gaps` stay `draft`. The ten-competitor ceiling, the period granularity, the 5-second bound, the 60-second freshness target and the KPI set are all product-owner-confirmed decisions, recorded in the spec's Clarifications. | PASS |

**Result**: No violations. Two items are recorded in Complexity Tracking — one principle *exemption*
that needs a spec amendment to be stated cleanly (R14), and one requirement-ownership note (R15).
Neither dilutes a MUST: R14's resolution keeps approved-only intact for every market figure and
*adds* a role restriction rather than relaxing one.

## Project Structure

### Documentation (this feature)

```text
specs/010-comparison-and-dashboard/
├── plan.md              # This file (/speckit-plan)
├── research.md          # Phase 0 output — 15 decisions, incl. two reported spec defects
├── data-model.md        # Phase 1 output
├── quickstart.md        # Phase 1 output
├── contracts/           # Phase 1 output (sql-interface.md, http-api.md, ui-contract.md, README.md)
├── checklists/
│   └── requirements.md  # Spec-quality checklist (from /speckit-specify, updated by /speckit-clarify)
└── tasks.md             # Phase 2 output (/speckit-tasks — NOT created here)
```

### Source Code (repository root)

```text
supabase/
├── migrations/          # P3.1, forward-only, after the market-data and review sets:
│                        #   tenants.timezone → analysis enums → analysis_snapshots
│                        #   → analysis_snapshot_deps → aggregation functions
│                        #   → invalidation function + per-dimension triggers → pg_cron entries
└── tests/               # pgTAP: 200_analysis_snapshots (RLS, four policies, narrowed reader set,
                         #   tenant_id immutability), 201_analysis_invalidation (precision,
                         #   idempotence), 202_analysis_approved_only (every non-approved state
                         #   plus archived company contributes nothing)

apps/api/src/api/
├── routers/
│   └── analysis.py      # GET /analysis/comparison, GET /analysis/dashboard/executive
└── deps/                # reuses active_tenant / require_role from spec 001 (P1.2)

apps/worker/src/worker/
└── jobs/
    └── compute_analysis.py   # q_analysis consumer; calls the same aggregation functions

packages/py-core/src/py_core/
├── domain/
│   └── analysis.py      # filter-set canonicalization + digest (R2), view kinds, KPI registry
└── repositories/
    └── analysis.py      # snapshot read/write and the inline-compute call, tenant-scoped

apps/web/                # NOTE: not yet scaffolded — see Complexity Tracking
├── app/[locale]/app/page.tsx            # executive dashboard
├── app/[locale]/app/comparison/page.tsx # unified comparison
└── components/analysis/                 # KPI tile, feature matrix, price-index chart, filter bar

contracts/               # OpenAPI: both analysis operations; see the stability note below
```

**Structure Decision**: Reuses the monorepo layout spec `001` established. The database work lands
in `supabase/migrations/` and `supabase/tests/` (Claude Code, never delegated); the aggregate-serving
surface in `apps/api` and `packages/py-core`; the precomputation in `apps/worker`, which gains its
first job consumer in this spec; the two screens in `apps/web`. No new top-level directory.

**Contract stability note**: `api-contracts.md` marks every `GET /analysis/*` route `S`
(frozen), but `analysis_snapshots` does not exist until this spec's migrations land — and the
constitution's Development Workflow permits `stable` only "once its tables and RLS exist". Both
operations are therefore treated as **`draft` until this spec's migrations and their pgTAP are
green**, then promoted to `stable` in the same pull request that freezes them. This is the same
correction `api-contracts.md` v1.1 applied to `/fx-rates` and `/platform/*`; that document needs the
same fix for `/analysis/*`, which is a P3 entry-checklist item and not this spec's to make.

## Complexity Tracking

> No Constitution Check violations. Four items are recorded for traceability: one principle
> exemption, one requirement-ownership note, one deliberate departure from a house rule, and one
> upstream dependency that is not yet in the repository.

| Item | Why needed | Handling / simpler alternative rejected because |
|---|---|---|
| **KPI item 8 is a route, not a count** (R14, corrected after `/speckit-analyze`) | The product owner confirmed the nine-item set, and a review-queue size cannot be computed from approved data — Principle V is a MUST and may not be narrowed by a design note | Item 8 links to spec `005`'s review queue and carries **no count**; `review_queue.count` is `null` by contract. New **FR-016a** prohibits any non-approved count anywhere on either screen, so **no principle exemption is claimed**. Item 8 is shown to Owner, Admin and Analyst only; a Viewer's dashboard is complete at **eight** items. The earlier "workflow count exemption" was withdrawn as reinterpretation of a MUST |
| **FR-037 maps to a test, not to an implementation task** (R15) | FR-037 audits exports (spec `012`) and drill-through disclosures (spec `004`'s dimension-read path); neither writer belongs to this spec | This spec implements only the **negative** half — an ordinary figure read writes no audit row — as a pytest assertion. Recorded so `/speckit-tasks` does not generate an audit-writer task and `/speckit-analyze` does not read FR-037 as uncovered |
| **`analysis_snapshots_select` departs from spec `004`'s house rule 5** (R7) | `app.is_member(tenant_id)` is true for a Field Supervisor, who must not receive a tenant-wide aggregate (FR-022) | The policy names the four permitted roles explicitly, keeping all three authorization layers in agreement. Enforcing the narrowing only in FastAPI was rejected: the database would then serve the row to any valid session for that tenant, which Principle VI forbids |
| **`apps/web` and `packages/api-client` do not exist in the repository** | They are P0.1 scaffold deliverables (`pnpm-workspace.yaml` globs both and says so); specs `002` and `003` are their first consumers, and neither has been written | This spec's frontend tasks **depend on that scaffold existing**. If `010` is implemented before `002`/`003`, the scaffold is a prerequisite task, not part of this feature. The database, API and worker halves have no such dependency and can proceed independently — which is also how the spec's user stories are sliced |

**Upstream specs this plan assumes.** Specs `005` (the `v_approved_*` views, the transition machine
and the two approved-edit policies) and `009` (`research_projects`) are **not yet written**;
`specs/` holds `001`, `004` and `010`. This plan treats both as contracts-to-be and depends only on
what their traceability rows already commit them to deliver — the same pattern spec `004` used for
`uploads` arriving later in spec `006`. Concretely: the aggregation functions read `v_approved_*` by
name, and `analysis_snapshots.project_id` is created nullable with **no** foreign key, which spec
`009`'s migration adds forward-only.
