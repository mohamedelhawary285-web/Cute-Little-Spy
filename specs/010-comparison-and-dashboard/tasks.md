---

description: "Task list for spec 010 — Unified Comparison, Executive Dashboard and Snapshots"
---

# Tasks: Unified Comparison, Executive Dashboard and Snapshots

**Input**: Design documents from `/specs/010-comparison-and-dashboard/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md), [data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: **Required, not optional.** Constitution Principle III makes test-first a quality gate, and
`plan.md` commits to pgTAP written and failing before any DDL. Every test task in this file precedes
the implementation it covers.

**Organization**: Grouped by the spec's user stories (9–14, continuing the project-wide sequence) so
each can be implemented, tested and demonstrated independently.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependency on incomplete work)
- **[Story]**: `[US9]`–`[US14]`, matching `spec.md`
- Exact file paths in every description

## Path Conventions

Monorepo, per `plan.md` §Project Structure: `supabase/migrations/`, `supabase/tests/`,
`apps/api/src/api/`, `apps/worker/src/worker/`, `packages/py-core/src/py_core/`, `apps/web/`.

## Authorship (Principle IX, D44/D45)

| Area | Author | Never delegated |
|---|---|---|
| `supabase/migrations/`, `supabase/tests/` | **Claude Code** | Yes — migrations, RLS, security-definer functions and the whole pgTAP suite |
| `apps/api`, `apps/worker`, `packages/py-core` bodies | Qwen Code, behind these contracts | Contract and schema authored here |
| `apps/web` screens | GLM-5.3, from the approved design | — |
| Test bodies, fixtures, translations | Nemotron 3.5 Super VL | pgTAP stays with Claude Code in every phase |

Every delegated diff: `/sparc:reviewer` → Claude Code against this spec → CI.

## Blocking prerequisites outside this feature

These are **not** tasks of this spec; they gate it.

| Prerequisite | Gates | Status |
|---|---|---|
| Spec `005` implemented — `v_approved_*`, `v_prices_base_currency`, the two approved-edit policies | Every aggregate, Phase 3 onward | **Not written** |
| Spec `004` implemented — the dimension tables | Every aggregate | **Not written** |
| Spec `009` implemented — `research_projects` | US13's project scenarios only | **Not written** |
| `apps/web` + `packages/api-client` scaffold (P0.1) — **Next.js 16.5.x / React 19.3** (**D54**) | Every screen task (US9, US10, US14) | **Not in repository** |
| Action **A24** — peer ranges confirmed from package metadata against `next@16.5` / `react@19.3` | **T001a's lockfile**, and therefore every screen task | **Open** |

The database, API and worker two-thirds of this feature depend only on `004`/`005`. The screens
additionally need the web scaffold — which is why **T001a** exists in Phase 1 as an explicit gate
rather than an assumption.

That `apps/web` is **still unscaffolded** is what makes the Next.js 16 baseline free here: there is
no component, no route, no `middleware.ts` and no lockfile entry to migrate, so the two screens this
spec delivers are written once, against 16, rather than written against 14 and rewritten (ADR
`../../docs/decisions/0012-nextjs-16-active-lts.md`). Had they been built first, the rewrite would
have been structural rather than cosmetic: synchronous `params`, `cookies()` and `searchParams` are
**removed** in 16.

---

## Phase 1: Setup

**Purpose**: Establish the migration slot and the failing-test skeletons before any schema exists.

- [x] T001 Run `npm run db:check` and record the next free migration numbers for this spec's set in `specs/010-comparison-and-dashboard/plan.md` under Technical Context; confirm the guard reports OK and not "could not check" — exit 2 is not a pass
- [x] T001a Scaffold `apps/web` (**Next.js 16.5.x** exact, App Router, **React 19.3** exact, **next-intl 4.17.x**, **Tailwind v4**, shadcn/ui) and `packages/api-client`, the two P0.1 deliverables `pnpm-workspace.yaml` already globs, and confirm `pnpm install` and `pnpm test` run. **Every screen task in this file depends on this**; if specs `002`/`003` have already delivered it, verify and tick. **Precondition — action A24, before the lockfile is written**: confirm the real peer ranges of `next-intl`, `@supabase/ssr`, TanStack Query, TanStack Table and **Recharts** against `next@16.5` and `react@19.3` from each package's own metadata, not from secondary sources; D54's table is the intent and the lockfile is the evidence. **Acceptance criteria, all of them 16-specific and each one a build failure or a silent misbehaviour if missed** (**D54**, `../../docs/architecture/frontend.md` §2a): the session/locale file is **`proxy.ts`, never `middleware.ts`**, on the **Node.js runtime only**, and it is **not an authorization boundary** — it refreshes the Supabase session, writes the refreshed cookies onto the **returned** response (a fresh `NextResponse` that drops them signs users out), verifies identity with `getClaims()`/`getUser()` and **never `getSession()`**; **every request API is awaited** — `cookies()`, `headers()`, `draftMode()`, `params`, `searchParams` — with `next typegen`'s generated `PageProps`/`LayoutProps`/`RouteContext` used instead of hand-written prop types, since synchronous access was *removed*; **an explicit `default.js` for every parallel route slot**, without which the build fails; `revalidateTag(tag, 'max')` in the two-argument form, `cacheLife`/`cacheTag` with no `unstable_` prefix; **no `serverRuntimeConfig` or `publicRuntimeConfig`** (both removed — environment variables only, `NEXT_PUBLIC_` for the client, `connection()` for a per-request read); **`cacheComponents` / `"use cache"` off, React Compiler off, and no `experimental.*` flag set** (R20); and **`web-lint` runs the ESLint CLI as its own step** on a flat config with `eslint-config-next@16` / ESLint 9+, because `next lint` is removed and **`next build` no longer lints** — so the §9 physical-property RTL ban is only enforced if that step exists. Turbopack is the default bundler for `dev` and `build`; `output: 'standalone'` needs `public/` and `.next/static` copied in at image build, as the trace excludes both — **Done 2026-12-11**: `apps/web` scaffolded (Next 16.5.1, React 19.3.1, next-intl 4.17.2, Tailwind v4 CSS-first `@theme`, ESLint 10 flat config), and `packages/api-client` generated from the frozen document by `scripts/gen_api_client.mjs` — types, a typed fetch client and zod schemas, committed and idempotent. `proxy.ts` refreshes the session onto the **returned** response and verifies it with `getClaims()`, never `getSession()`; the prop types come from `next typegen`. Verified: `pnpm install --frozen-lockfile`, `pnpm lint`, `pnpm typecheck` (both packages), `pnpm test` (9), `pnpm build` (Turbopack, `/en` + `/ar` prerendered, `/healthz` dynamic), `pnpm e2e` (2, EN + AR). **A24 remains open** for the screen-level libraries (TanStack Query, TanStack Table, Recharts), which no screen has needed yet
- [x] T002 [P] Superseded by the real pgTAP suites `supabase/tests/200_analysis_snapshots.sql`, `201_analysis_invalidation.sql`, `202_analysis_approved_only.sql`, `203_analysis_reader_set.sql`, `204_analysis_filter_hash.sql` (and later 205/206/207) — the skeletons were never needed once the real tests landed.
- [x] T003 [P] Create the Python module skeletons `packages/py-core/src/py_core/domain/analysis.py` and `packages/py-core/src/py_core/repositories/analysis.py` with the public signatures from `contracts/sql-interface.md` §5 and no bodies
- [x] T004 [P] Create the test fixture directory `apps/api/tests/fixtures/analysis/` holding the canonical filter-set fixtures that T014 and T015 must agree on
- [x] T005 [P] Add the `q_analysis` consumer registration stub in `apps/worker/src/worker/jobs/__init__.py` so the worker boots with the queue declared and no handler

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: The schema, isolation and snapshot plumbing every story needs. No story work begins
until this phase is green.

**⚠️ CRITICAL**: T006–T020 block Phases 3–8.

### Schema and isolation — Claude Code, never delegated

- [x] T006 Add `tenants.timezone` in a new forward-only migration `supabase/migrations/NNNN_analysis_tenant_timezone.sql` per `data-model.md` §3 `tenants.timezone` (`text NOT NULL default 'Asia/Riyadh'`), with `app.tg_tenants_timezone_valid()` `BEFORE INSERT OR UPDATE` validating against `pg_catalog.pg_timezone_names` and raising `P0020` `tenant_timezone_invalid`; do **not** edit `0005_foundation_tenants.sql`, which is on `origin/main` **Note 2026-12-20:** the slug named here was superseded by T098 -- the trigger raises `P0020` (message `unknown timezone: %`) and the API answers it as `validation_failed` 422 with `errors: [{field: "timezone", code: "invalid"}]`; there is no `tenant_timezone_invalid` slug
- [x] T007 Extend the tenant-settings column grant to `timezone` in the same migration as T006 so an Admin may set it via `PATCH /tenant`, and confirm `app.tg_columns_immutable` is **not** extended to it
- [x] T008 [P] Create the three enum types in `supabase/migrations/NNNN_analysis_enums.sql` per `data-model.md` §2: `app.analysis_view_kind`, `app.analysis_period_granularity`, `app.analysis_dimension`
- [x] T009 Create `public.analysis_snapshots` in `supabase/migrations/NNNN_analysis_snapshots.sql` per `data-model.md` §4.1, honouring the constrained fields `analysis_snapshots.filter_hash` (CHECK `^[0-9a-f]{64}$`), `analysis_snapshots.computed_ms` (CHECK `>= 0`), `analysis_snapshots.view_kind` (enum), `analysis_snapshots.filters` (`jsonb NOT NULL` — the canonical filter set verbatim), `analysis_snapshots.payload` and `analysis_snapshots.record_counts` (both `NOT NULL`, written in one statement), `analysis_snapshots.computed_at` (`timestamptz NOT NULL default now()`), `analysis_snapshots.stale_at` (nullable — null means fresh), `analysis_snapshots.stale_gen` (`bigint NOT NULL default 0` — the lost-update guard of `data-model.md` §7) and `analysis_snapshots.project_id` (nullable, **no foreign key**: spec `009` adds it forward-only)
- [x] T010 Add the `analysis_snapshots_identity` unique constraint `(tenant_id, view_kind, filter_hash)` and the four indexes of `data-model.md` §4.1 in the same migration as T009
- [x] T011 Create `public.analysis_snapshot_deps` in `supabase/migrations/NNNN_analysis_snapshot_deps.sql` per `data-model.md` §4.2, honouring `analysis_snapshot_deps.snapshot_id` (tenant-matched composite FK to `analysis_snapshots (tenant_id, id) ON DELETE CASCADE`), `analysis_snapshot_deps.dimension` (enum) and `analysis_snapshot_deps.company_id` (nullable — null means a tenant-wide dependency), with `unique nulls not distinct (tenant_id, snapshot_id, dimension, company_id)`
- [x] T012 Apply house rules 1–8 to both new tables in the same migrations: `tenant_id NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE`, `unique (tenant_id, id)`, `app.tg_tenant_id_immutable()` `BEFORE UPDATE OF tenant_id`, `app.tg_set_updated_at()` on `analysis_snapshots`, and the leading `(tenant_id, …)` index on every access path
- [x] T013 Add the four RLS policies per table per `contracts/sql-interface.md` §4 — `select` using `app.has_role(tenant_id, array['owner','admin','analyst','viewer']::app.member_role[])` and **not** `app.is_member`; `insert` `with check (false)`, `update` and `delete` `using (false)` — plus `SELECT`-only grants to `authenticated` and no write grant at all
- [x] T014 Implement `app.analysis_filter_hash(jsonb) → text` (invoker, immutable) in `supabase/migrations/NNNN_analysis_functions.sql` per the canonicalization rules of `data-model.md` §6
- [x] T015 Implement the Python half of canonicalization in `packages/py-core/src/py_core/domain/analysis.py` per `data-model.md` §6, producing a digest identical to T014's for the T004 fixtures
- [x] T016 Implement `app.analysis_period_bounds(uuid, app.analysis_period_granularity, date) → tstzrange` (invoker, stable) in the T014 migration, resolving in `tenants.timezone` and raising `P0022` `analysis_period_invalid` for a date that is not the period's first day
> **T017/T017a/T017c, T063-T066 and T068 are DELIVERED (2026-12-10).** `0037` adds
> `app.analysis_compute`, `0038` the invalidation functions and their seven per-dimension
> triggers plus the `tenants` settings trigger, `0039` the two `pg_cron` entries. Proven by
> `201_analysis_invalidation` (14 assertions, including the interleaved-compute race) and
> `203` assertions 16-19 (T054a).
>
> **`pg_cron` schedules are GUC-driven and default to the slow values** -- hourly backstop,
> nightly retention -- so a local `db reset` does not schedule a job every five minutes
> forever. Production tightens the backstop to the contract's `*/5 * * * *` once per database:
> `alter database postgres set app.cron_backstop_schedule = '*/5 * * * *';`. The backstop is
> FR-029's safety net, not its mechanism -- the event path of `0038` marks and enqueues in the
> approving transaction, which is what meets FR-027's 60-second target.

- [x] T017 Implement `app.analysis_compute(uuid, app.analysis_view_kind, jsonb) → uuid` (**security definer**, `set search_path = ''`) in the T014 migration, dispatching to the per-view aggregate, upserting the snapshot and replacing its dependency rows **in one transaction** per `contracts/sql-interface.md` §5 rule 3, and rejecting a tenant whose `status <> 'active'`
- [x] T017a Add `app.analysis_compute`'s **caller guard** in the T014 migration, before any read or write: when `auth.uid() is not null`, require `app.has_role(p_tenant_id, array['owner','admin','analyst','viewer']::app.member_role[])` and raise `42501` otherwise, per `contracts/sql-interface.md` §5 rule 1 and `data-model.md` §7. The nested `security invoker` aggregates do **not** carry the caller's RLS inside a definer function, so `p_tenant_id` is the only isolation on this path. Mirror `audit.write` in `0009_foundation_audit.sql`
- [x] T017b Add explicit function grants in the T014 migration: `revoke all on function` … `from public` for every function this spec creates (a new function gets `PUBLIC` EXECUTE by default and `0015`'s blanket revoke does not reach it), **no** grant to any client role for the trigger-only `app.invalidate_analysis_snapshots` **and `app.invalidate_analysis_snapshots_all`** (each takes a tenant id and stales that tenant's snapshots, so an `authenticated` EXECUTE on either is a cross-tenant invalidation primitive), and `app.analysis_compute` plus `app.analysis_touch_read` to `service_role` and `authenticated` only on the strength of their in-function caller guards, per `contracts/sql-interface.md` §5 rules 1a and 7
- [x] T017c Implement `app.analysis_compute`'s **register-before-read** order in the T014 migration per `data-model.md` §7 and `contracts/sql-interface.md` §5 rules 6–7: upsert the snapshot **born stale** with an empty `payload` and insert its dependency rows from the filter set *before* running any aggregate, capturing `stale_gen`; then store the payload and clear `stale_at` only `where stale_gen = <captured>`; on `not found` store the newer payload, leave the snapshot stale and re-enqueue. Without this order a cold compute has nothing for a concurrent approval to invalidate
- [x] T017f Gate the publish on a **visible** registration in forward-only migration `0043`: clear `stale_at` only when the snapshot row already existed, committed by an earlier transaction, **and** this compute created no new dependency row for it — otherwise store the payload, stay stale and enqueue one pass. T017c's register-before-read fixed the *order* of the writes but not their *visibility*, so the window it was written to close stayed open (see the correction note below, ADR `docs/decisions/0013-cold-compute-registration-race.md`, and `supabase/tests/209_cold_compute_registration.sql`)
- [x] T017d Implement `app.analysis_dep_pairs(app.analysis_view_kind, jsonb)` in the T014 migration, returning the `(dimension, company_id)` pairs a view kind and filter set will consume, derived from the filter set alone and never from the data — which is what lets T017c write the dependency rows before reading
- [x] T017e Implement `app.analysis_touch_read(uuid, uuid)` (**definer**, same caller guard as T017a) in the T014 migration, setting `last_read_at` and no other column, per `contracts/sql-interface.md` §5 rule 7
- [x] T018 Run `supabase/tests/020_rls_coverage.sql` **unchanged** with both new tables present and confirm all seven assertions still pass — RLS enabled, exactly four policies, names matching their commands, `TO authenticated`, `tenant_id` present, the immutability trigger enabled, and no fixture tables. **Do not edit that file**: its assertion 5 is an allow-list of *untenanted* tables, and adding these two — which both carry `tenant_id` — would exempt them from the tenant-scoping assertion and weaken the gate this task exists to satisfy

### Shared API and worker plumbing

> **Status 2026-12-10 (updated).** T019 (envelope), T020 (repository) and T022/T067 (the worker) are done.
> The earlier blocker on spec `001`'s API layer is **cleared**: T027 (`api/main.py`, the app factory),
> T029 (`current_user`), T030 (`db.py`), T032 (the `contract("stable"|"draft")` machinery, the three
> tagging tests and the root `contracts/` directory with `openapi.foundation.json`, `stable.txt`,
> `not_implemented.txt`), T033 (`deps/active_tenant.py`), T035 (`deps/require_role.py`) and T036
> (`require_scope`) are built, `api_user` exists locally, and the API suite is green (54 tests,
> including the authorization pipeline). `/analysis/*` can now be tagged `draft` in
> `contracts/openapi.foundation.json` per T025.
>
> **The Python gate is TWO commands**, because the suites need different package environments --
> `worker` is not a dependency of `api`, so the worker tests are not importable from the API's
> environment. Both must run from their own package directory, or pytest takes the repo root as
> rootdir, finds no `asyncio_mode` config and sweeps up the other suite:
>
>     cd apps/api    && uv run --package api    pytest
>     cd apps/worker && uv run --package worker pytest


- [x] T019 [P] Implement the response envelope models — `state`, `computed_at`, `stale_since`, `filters`, `figures`, `record_counts`, `unconvertible_prices`, `compute_error` — in `apps/api/src/api/schemas/analysis.py` per `contracts/http-api.md` §3
- [x] T020 [P] Implement the snapshot read/write repository and the inline-compute call, including `set local statement_timeout = '5s'` and the `57014` → `state: computing` conversion, in `packages/py-core/src/py_core/repositories/analysis.py` per `research.md` R6 and `contracts/sql-interface.md` §9; update `analysis_snapshots.last_read_at` on every served read including a `304` **through `app.analysis_touch_read`** and never by a direct update — §4 grants `authenticated` `SELECT` only and denies `update`, so a direct write raises `42501` and fails the read itself (`contracts/sql-interface.md` §5 rule 7) — per `data-model.md` §4.1 `analysis_snapshots.last_read_at` (`timestamptz NOT NULL`, the retention sweep's only input)
- [x] T021 [P] Create the `apps/api/src/api/routers/analysis.py` router with `require_role(['owner','admin','analyst','viewer'])`, both routes declared and returning `501`, and register it in the app factory — **implemented directly to T036/T048's final shape (registered; the 501 stage was skipped as the very next tasks in the same pass replaced it)**
- [x] T022 [P] Implement the `compute_analysis` consumer shell in `apps/worker/src/worker/jobs/compute_analysis.py` — `q_analysis`, idempotent by `(job_type, payload_hash)` over `(tenant_id, view_kind, filter_hash)` **scoped to `pending` work only** (never a succeeded, running or dead-lettered job — `plan.md` §2 gives the three failures each would cause, among them swallowing `analysis_compute`'s own re-enqueue), 3 attempts then dead-letter — calling `app.analysis_compute` and nothing else, per `research.md` R5 and R13
- [x] T023 Write and confirm failing `supabase/tests/200_analysis_snapshots.sql`: both tables' columns and constraints, the four policies and their commands, `TO authenticated`, the immutability trigger, the identity unique constraint, the absence of any client write grant, and **A-cannot-see-B** for snapshots and deps
- [x] T024 Write and confirm failing `supabase/tests/204_analysis_filter_hash.sql`: stability under competitor reordering and duplication, an omitted key and an explicit null hashing **identically** (`data-model.md` §6 rule 3 writes a null and never omits it, so the two must not diverge), and agreement with the T004 Python fixtures
- [x] T025 Both operations are `x-contract-status: draft` in `contracts/openapi.foundation.json` (confirmed; not in `stable.txt`/`not_implemented.txt`) and `contracts/CHANGELOG.md` records why `/analysis/*` is not `stable` yet (T091 is the promotion gate)

**Checkpoint**: Schema, isolation, filter identity and snapshot plumbing exist and are proven. Stories
can now proceed in parallel.

---

## Phase 3: User Story 9 — An analyst compares our company with chosen competitors (Priority: P1) 🎯 MVP

**Goal**: A comparison screen placing our company beside up to ten chosen competitors on feature
coverage, price, share and presence, every figure stating the approved records behind it.

**Independent Test**: With one tenant holding our company and four competitors (approved products,
features, prices in two currencies, one share row, locations in two regions), select three
competitors, a period, a region and a category; confirm four columns and never the fourth
competitor, `not_known` distinct from `does_not_hold`, base-currency prices converted at each
record's own effective date, an index above 100 for an above-average competitor, presence equal to
approved locations in the region and its descendants, and every figure stating its provenance.

> **Phase 3 status, re-reconciled 2026-12-12 (second pass) against the tree, not against the ticks.**
> 18 tasks: **18 done, 0 open — Phase 3 complete 2026-12-13.** The earlier line read "12 done, 6 open" and named
> T030–T037 and T036a as "delivered and gated"; both claims were wrong and are corrected here.
> T027, T028, T038, T039 and T040 were ticked after it was written. **T036a was unticked on audit and
> re-ticked the same day:** its builder had zero callers, zero tests and no export, and emitted a
> path two binding documents disagreed about — raised as **C15**, ruled in favour of spec 004's flat
> shape, and the builder is now corrected and bound by three tests. FR-011's drill-through target is
> delivered and gated for the first time. **T029 closed 13 Dec**: its fourth item, the per-company
> row-count identity, needed a market-data read route `apps/api` did not have — that route now exists
> (`routers/market_data.py`, serving `prices` and `locations` as spec 004 T042's partial discharge) and
> the skip is gone. **A29 was resolved in the same pass**, so the suite no longer owes its green to a
> fixture: the API fetches its own JWKS at startup and accepts ES256 beside RS256. The count moved three times: T026 gained a tick it had earned, T031b lost
> one it had not — and then earned it back once the defect its new assertion exposed was fixed.
>
> **The pattern worth remembering: three ticked tasks each said "asserted in T027", and none of
> those assertions existed.** A tick that depends on another task's evidence is only as good as
> that evidence. All three have now been written, and writing them changed two verdicts and
> produced one defect:
>
> - **T031a, T032 — ticks stand, now on real evidence.** `own_position` is asserted by recomputing
>   it from the same response's `cells`; the price index by recomputing the formula *and* checking
>   the set's mean index is 100. Both pass.
> - **T031b — unticked, then fixed and re-ticked.** Writing its assertion found that the
>   guarantee held in SQL but **not over HTTP**: FastAPI serialises a declared `response_model`
>   through pydantic-core and never calls the `model_dump` override that strips the key, so the
>   body carried `share_pct: null` where FR-008 requires no key. Replaced with a
>   `model_serializer`, with the JSON-schema shape restored so the frozen contract is untouched.
>   This is the one that justifies the whole exercise: the defect was invisible to every
>   unit-level check, because `model_dump()` called directly behaved correctly.
> - **T026 ticked** — 10 assertions on disk. Its "three response states" and `figures` shape sit in
>   T027's file, which needs a seeded snapshot; recorded, not moved.
> - **T027 stays open.** The three borrowed assertions now exist, but US9's acceptance scenarios
>   1–7 are still not walked one by one, which is what the task asks for.
> - **T028's test now exists** (`test_comparison_limits.py`, both halves, verified to fail under an
>   injected `>=`). Left unticked pending review.
> - **T029's blocker was MIS-RECORDED; corrected, and three quarters of the task then landed.** The
>   earlier entry read "the frozen envelope names no drill-through field, so SC-004 has nothing
>   response-visible to compare against." That is false: the envelope returns `filters` verbatim
>   precisely so a drill-through can be reconstructed from it
>   (`apps/api/src/api/schemas/analysis.py:203-205`, `data-model.md:80` and `:543`). The target is
>   client-derived by design. Correcting the record unblocked three of T029's four items, which are
>   now written and green (`test_drillthrough_counts.py`: 3 passed, 1 skipped), each verified to fail
>   under an injected defect. The audit also exposed **C16** - SC-004 compared a per-company row
>   count against a set-wide total and was unsatisfiable as worded - ruled and closed 12 Dec, and
>   **C15**, the read-path drift, still open. One item of T029 remains, gated on the endpoint alone.
> - **T038/T039/T040 are unblocked** — T001a landed 2026-12-11 — and simply not started.
>
> No tick was added for anything absent from disk, and no assertion was weakened to make a tick
> true — where an assertion and a tick disagreed, the tick lost.

### Tests for User Story 9 (write first, confirm failing)

- [x] T026 [P] [US9] Contract test for `GET /analysis/comparison` — parameters, the three response states, and the `figures` shape of `contracts/http-api.md` §4 — in `apps/api/tests/contract/test_analysis_comparison.py` — **done (reconciled 2026-12-12):**
      the file holds 10 test functions and asserts the parameters and all eight problem slugs of
      T037. The *three response states* and the `figures` shape named here are asserted in T027's
      file instead (`test_comparison_figures.py:102-104` walks the envelope keys and pins
      `state in ("fresh","stale","computing")`), so the subject is covered but split across the two
      files. Recorded rather than moved: the assertions need a seeded snapshot, which is why they
      landed on the integration side
- [x] T027 [P] [US9] Integration test for every US9 acceptance scenario 1-7 in `apps/api/tests/integration/test_comparison_figures.py` - **done (2026-12-12).**
      Added explicit scenario tests 1-7: selected-competitors-only (4th excluded), `not_known` distinct
      from `does_not_hold`, base-currency prices converted via FX (seed rates/effective dates),
      price index > 100 for above-average competitor on same scale, presence counts filtered region +
      descendants, provenance/filter echo + approved `record_counts`/unconvertible counts, and
      no-competitor-selected refused as `comparison_no_competitors` (API mapping of the screen empty
      state). File now has 12 passing US9/scenario tests plus 2 skipped spec-009 project-membership
      cases and 1 existing archived/pending exclusion test (total: 13 passed, 2 skipped).
- [x] T028 [P] [US9] Test the ten-competitor ceiling: 10 succeeds, 11 returns `comparison_too_many_competitors` 422 and is **never** truncated, in `apps/api/tests/integration/test_comparison_limits.py` — **DONE 2026-12-12.**
      `test_comparison_limits.py` now exists (132 lines) and holds both cardinalities:
      `test_exactly_ten_competitors_succeed`, which sends ten real in-tenant ids, and
      `test_an_eleventh_competitor_is_refused_and_never_truncated`, which also asserts
      `"figures" not in r.json()` so a truncating implementation cannot pass. The positive side
      was verified to DISCRIMINATE, not merely pass: injecting `>=` for `>` at
      `routers/analysis.py:121` fails it with
      `AssertionError: exactly 10 competitors must be accepted, got 422`, and restoring `>` passes
      both. **The note below is the state BEFORE that work and is kept for the record.**
      ~~`test_comparison_limits.py` does not exist.~~ The **refusal** side lives in T026's file as
      `test_an_eleventh_competitor_is_422_and_never_truncated`, which also covers
      `comparison_no_competitors` for the empty set. The **positive** side — that 10 competitors
      succeed — is asserted nowhere, so the only two cardinalities under test are 0 and 11. An
      off-by-one that refused a legal tenth competitor would pass the whole suite. The
      implementation is in fact correct (`routers/analysis.py:121` reads
      `len(ids) > MAX_COMPETITORS`, strictly greater), so this is a coverage gap and not a live
      defect — but it is the gap that would hide the regression.
      **Written 2026-12-12, left unticked pending review.**
      `apps/api/tests/integration/test_comparison_limits.py` now exists with both halves:
      `test_exactly_ten_competitors_succeed` (using ten **real in-tenant** ids, since the ceiling is
      checked before the ids are resolved and random uuids would 404) and
      `test_an_eleventh_competitor_is_refused_and_never_truncated`, which also asserts no `figures`
      key comes back, so a silent truncation to ten would fail. **Verified to discriminate:**
      injecting `>=` for `>` fails the ten-competitor case with `assert 422 == 200` while the
      refusal case still passes. Ready to tick on review — left open as instructed
- [x] T029 [P] [US9] Test the drill-through identity per SC-004 **as amended under C16** - in `apps/api/tests/integration/test_drillthrough_counts.py` - **COMPLETE 2026-12-13: all 4 items delivered, 8 passed, 0 skipped.** Item (4), the per-company row-count half, landed with the flat market-data router (`apps/api/src/api/routers/market_data.py`, spec 004 T042 partial discharge) and is asserted per company against that company's OWN `prices[id].records` / `presence[id].locations`, never the set-wide total. **The two dimensions are asserted in SEPARATE tests on purpose** — prices scopes by period with no region predicate, locations by region (descendants included) with no period predicate, and one parameterised loop over both would hide that asymmetry behind a green run. **Discrimination was measured, not assumed:** deleting the period predicate from the router left the first version of the prices test still passing, because every approved price in the seed falls in 2026-12 — the test was company scoping wearing a period's clothes. It now also reads a month the seed has no prices in, and the locations test reads a region whose subtree holds 5 locations where only 3 sit on it directly, so plain equality and an ignored parameter both fail. Re-injecting each defect turns the respective test red.
      The previous note claimed the file "cannot be written as specified" because "the frozen
      envelope of T019 names no drill-through field", so "there is no response-visible target to
      follow", and that unblocking "needs the contract amendment T036a already asks for". **Every
      part of that is false.** The envelope carries `filters` (`contracts/http-api.md:50`) and
      `record_counts` (`:52`) in all three states; `data-model.md:80` names `filters` as "FR-011's
      drill-through input" and `:543` maps FR-011 to the dimension-read path "called as the caller;
      `filters` makes the query reconstructible"; and the envelope model states the intent in code -
      `apps/api/src/api/schemas/analysis.py:203-205`: "Returned so a screenshot carries its own
      provenance and a drill-through can reconstruct the query without reversing a digest."
      `drill_through_target(company_id, dimension, filters)` consumes only response-visible inputs
      (company ids are the figure-map keys, `dimension` is the figure name, `filters` is verbatim).
      The target is **client-derived by design**: no envelope field and no contract amendment were
      ever required, and the amendment request this note generated against a frozen contract was
      spurious.
      **(1) DONE - exhaustiveness.** `test_record_counts_covers_every_figure_the_response_carries`
      asserts `set(record_counts) == set(ComparisonFigures.model_fields)`,
      both being `companies, features, prices, market_share, presence`
      (`apps/api/src/api/schemas/analysis.py:185-190`, `0036_analysis_aggregates.sql:264-269`). It
      goes red the moment a sixth figure lands without its count, which is FR-010 and SC-004's
      structural precondition. **Verified to discriminate:** injecting a sixth field into
      `ComparisonFigures` fails it with `missing a count: {'sixth_figure'}`, where the hard-coded
      five-key loop passes unchanged. **Credit where it is due, and it was not rewritten:**
      `test_us9_scenario_6_figures_carry_provenance_and_record_counts` (`:640`) already asserts those
      five keys exist and are non-negative ints, and at `:664-668` it asserts the response echoes
      `granularity`, `period_start`, `region_id` and `competitor_ids` - which means **every input
      `drill_through_target` takes is proven response-visible by a green test on disk**, not merely
      by inference. What is new here is only the **set equality**: that test iterates a hard-coded
      `("companies", "features", "prices", "market_share", "presence")`, so a sixth figure added to
      `ComparisonFigures` without a count would pass it unchanged, as would a stray count with no
      figure behind it.
      **(2) DONE - the roll-up identity, SC-004 level 1 under C16.**
      `test_level_1_record_counts_equals_the_sum_of_its_per_company_parts`.
      `record_counts[dimension]` must equal the sum of the per-company counts the **same response**
      reports: `record_counts.prices == sum(figures.prices[*].records)`
      (`apps/api/src/api/schemas/analysis.py:95`) and
      `record_counts.presence == sum(figures.presence[*].locations)` (`:179`). **Measured 12 Dec
      against the committed seed: it HOLDS** - prices 8 == 8, presence 5 == 5 - so this is a green
      regression guard against a roll-up drifting from its own parts, not a bug report.
      **Verified to discriminate:** injecting `+ 1` into the route's `record_counts["prices"]` fails
      it with `= 9 but ... sum to 8`. The test also refuses to pass on a one-company set, where the
      two levels coincide and would prove nothing. Scoped to `prices` (`records`) and `presence`
      (`locations`): `features`, `market_share` and `companies` carry no per-company count and are
      explicitly outside SC-004 under **C16**.
      **(3) DONE - the filter round-trip.**
      `test_the_drillthrough_target_round_trips_the_responses_own_filter_set` builds a target from
      the response's **own** `filters` and asserts all five keys reach `target["params"]` unaltered.
      **Verified to discriminate:** deleting `region_id` from the builder fails it with `region_id
      dropped from the drill-through target`. `target["path"]` **is** asserted as of C15's ruling -
      `/prices`, flat, with `company_id` a parameter. It was deliberately left unasserted while the
      path was disputed; pinning it before the ruling would have frozen the wrong route into the
      suite.
      **(4) STILL BLOCKED, and it is the only reason this task is unticked** - the per-company
      drill-through identity (SC-004 level 2 under C16): one company's drill-through row count equals
      **that company's own** count, never the set-wide total. It is present in the suite as
      `test_level_2_per_company_drillthrough_identity`, **recorded as an explicit skip rather than
      omitted**, so the missing half of SC-004 is visible in CI instead of living only in this note.
      **Its one remaining gate is the route being implemented**, now that **both C16 and C15 are
      ruled**: `apps/api/src/api/routers/` holds only `analysis.py`, `health.py` and `tenant.py`, so
      there is no market-data dimension route to call. Everything else is cleared - C16 gave SC-004 a
      satisfiable two-level wording (propagated to six sites) and C15 settled the path shape (flat
      `GET /{dimension}?company_id=`, now asserted). Unskip with the route; assert rows against that
      company's **own** count, never the set-wide total. **Note what the gate is NOT:** not an envelope gap and not a contract
      amendment, which is what the original note wrongly claimed and what suppressed items (1)-(3)
      for a day.

### Implementation for User Story 9

- [x] T030 [US9] Implement `app.analysis_comparison(uuid, jsonb) → jsonb` (**security invoker**, stable) in `supabase/migrations/NNNN_analysis_comparison.sql`, reading `v_approved_*` **only**, returning the feature matrix, price min/avg/max, index, share, presence and `record_counts` together per `data-model.md` §7 and `research.md` R3
- [x] T031 [US9] Implement the three-state feature cell — `holds` / `does_not_hold` / `not_known` — inside T030, with no company absent from any feature's cells (FR-003)
- [x] T031a [US9] Implement `own_position` per feature — `leads` / `lags` / `level`, our company against the rest of the comparison set — inside T030, per `contracts/http-api.md` §4 (FR-004), and assert it in T027 — **phantom dependency discharged 2026-12-12.** The
      assertion now exists: `test_own_position_is_derived_from_the_cells_it_reports` recomputes the
      expected position from the `cells` of the same response rather than checking enum membership,
      so a figure reporting `level` everywhere would fail it. **Passes.** The tick is kept because
      the evidence now exists on disk, not because it was there before
- [x] T031b [US9] Implement the market-share figure's negative half inside T030: a company with no approved share for the period returns `approved: false` with **no `share_pct` key at all**, never `0` and never an inferred value (FR-008), asserted in T027 — **UNTICKED
      2026-12-12: delivered in SQL, NOT over HTTP.** `app.analysis_comparison` is correct — called
      directly it returns `{"approved": false}` with no `share_pct` key — and
      `MarketShareFigure.model_dump` (`apps/api/src/api/schemas/analysis.py:105-109`) pops the key
      as intended. **But FastAPI serialises a declared `response_model` through pydantic-core, which
      never calls a Python `model_dump` override, so that pop is dead code on this route** and the
      body carries `share_pct: null`. The sibling executive-dashboard route escapes this by
      declaring `response_model=None` and calling `body.model_dump(mode="json")` itself
      (`routers/analysis.py:418`, `:521`); the comparison route returns `ComparisonResponse`
      directly (`:363`, `:399`) and does not. Pinned by
      `test_a_company_with_no_approved_share_has_no_share_pct_key`, marked
      **`xfail(strict=True)`** so it turns red the moment the route is fixed and the marker must
      come off. `null` is milder than the `0` FR-008 chiefly guards against — a reader cannot
      mistake it for a measurement — but the requirement says *no key at all*, and the two routes
      disagreeing is its own defect. **FIXED 2026-12-12 — re-ticked.** Not by the dashboard
      route's pattern after all: `response_model=None` would have erased this route's `200` schema
      from `contracts/openapi.foundation.json` (the dashboard's entry is `{}` for exactly that
      reason), and `packages/api-client` is generated from that document, so the screens would lose
      the `ComparisonResponse` type. Fixed instead with a **`model_serializer`** on
      `MarketShareFigure` — the hook pydantic-core itself invokes, so it applies to the HTTP body
      and to `model_dump()` alike — plus a `__get_pydantic_json_schema__` that restores the shape
      the wrap serializer hides from **serialization**-mode schema generation, which is the mode
      FastAPI uses for responses. Also **not** `response_model_exclude_none`: every other value
      field here is `| None` precisely so a null can mean "we looked and found nothing", and
      stripping all of them would destroy that distinction. **The generated OpenAPI document is
      byte-identical to the frozen contract**, verified, so no regeneration and no client change.
      `share_pct` was already outside `required`, so omitting it was contract-valid all along.
      The `xfail` marker is gone because the behaviour is correct, not because the assertion was
      relaxed — disabling the serializer still fails it with
      `assert 'share_pct' not in {'approved': False, 'share_pct': None}`.
- [x] T032 [US9] Implement price conversion inside T030 through `v_prices_base_currency` at each record's own effective date, and the index on a scale where the comparison set's average is 100 (FR-006, FR-007, D5)
      — **phantom dependency discharged 2026-12-12.**
      `test_the_price_index_is_a_scale_whose_set_average_is_100` asserts it twice over: each
      company's index against `round(100 * avg / set_avg, 1)` recomputed from the averages in the
      same response, and the set's **mean index against 100**, which is what makes it a scale rather
      than merely self-consistent. **Passes** (the seeded set's five indices sum to exactly 500).
      Per-record-date conversion (FR-013 / R5) is deliberately **not** re-asserted here — it is
      proved at the data layer in `supabase/tests/440_approved_views.sql:104-116`, and the committed
      API seed holds no mid-period rate change to drive it. The tick is kept on that split evidence
- [x] T033 [US9] Implement `app.analysis_unconvertible_prices(uuid, jsonb) → integer` in the T030 migration as the set difference between `v_approved_prices` and `v_prices_base_currency`, per `research.md` R8
- [x] T034 [US9] Implement presence as a count over approved `locations` resolved through `app.region_descendants` inside T030 — a count, no geometry (FR-009)
- [x] T035 [US9] Register `comparison` dependency rows — `(dimension, company_id)` pairs plus the tenant-wide `fx_rate` row — from T030's inputs so `app.analysis_compute` can persist them per `data-model.md` §4.2
- [x] T036 [US9] Implement `GET /analysis/comparison` in `apps/api/src/api/routers/analysis.py`: canonicalize and digest, enforce the ten-competitor ceiling **before** hashing, then branch in this order — a **fresh** snapshot is served as is; a **stale** one (has a non-empty `payload`) is served with its existing figures and `as of` time as `state: stale` while recomputation proceeds in the background, **never** sent to inline compute, because FR-026 requires the old values to stay on screen and an inline attempt that times out would replace them with `state: computing`; only a snapshot that has never computed goes inline, and past the 5-second bound returns `state: computing`
  > **Caller-guard note (updated 2026-12-12; forward-only migration `0040`):** the original
  > `auth.uid()` guard in `app.analysis_compute` keyed on uid-null-ness, and the residual-risk
  > argument recorded here on 2026-12-10 — the route-level `current_user` 401 plus the disabled
  > PostgREST Data API (D41) — did **not** hold. The API sets no claims for a request without a
  > verifiable token, so an `authenticated` caller reached the function with a null identity and
  > the guard switched itself off on a path an end user could reach (see the T017a correction
  > note later in this file). Migration `0040` replaces it with a **role-based** guard:
  > `app.effective_role()` reads `current_setting('role')` and never `current_user`, which in a
  > `security definer` function names the definer and cannot name the caller, and
  > `app.is_trusted_execution()` admits only a role holding `rolbypassrls` or `rolsuper`.
  > **Do not reinstate an identity-presence test here: the absence of an identity is not evidence
  > of service context.**
- [x] T036a [US9] Construct the drill-through target for every comparison figure from that figure's own filter set and dimension, resolving to the market-data dimension read path called **as the caller**, in `packages/py-core/src/py_core/domain/analysis.py` (FR-011; no new endpoint - `research.md` R15) - **unticked on audit 2026-12-12, then fixed and RE-TICKED the same day once C15 was ruled.** Both audit defects are repaired and the builder is bound by tests for the first time. The history stays below, because the misdiagnosis is the part worth remembering.
      The old note read: the builder "is not yet attached to the response body because the frozen
      envelope (T019) names no drill-through field - wiring it into the body needs a contract
      amendment or an envelope field". **No amendment is needed and none ever was** - see T029:
      `data-model.md:80` names `filters` as FR-011's drill-through input and the envelope returns it
      verbatim so the client can reconstruct the target. There is nothing to attach; the target is
      client-derived. That false reason then propagated into T029 and blocked writable work.
      **The real defect - contract drift between two binding artifacts, now conflict C15 in
      `docs/open-items.md`.**
      `drill_through_target` (`packages/py-core/src/py_core/domain/analysis.py:165-190`) emits
      `"/companies/{company_id}/{dimension}"`. That surface is defined in
      `docs/architecture/api-contracts.md:47` (and `:48` for `/history`; `docs/traceability.md:23-26`
      rows 7-10 use it too), marked `S` = frozen. But
      `specs/004-market-data-model/contracts/http-api.md:19-26` - the spec this task's text cites -
      defines a **flat** `GET /{dimension}` and `GET /{dimension}/{id}`, with no per-company
      sub-resource, and a different dimension vocabulary (`features`, `market-share`, `revenue`,
      `headcount` against the architecture's `product-features`, `market-shares`, `revenues`,
      `headcounts`). `research.md:384` (R15) cited the architecture surface and attributed it to spec
      `004`; this task's text inherited the attribution and the code followed the architecture doc.
      **The registry settles the freeze, not the marker:** `contracts/stable.txt` contains NEITHER
      shape - no market-data dimension route is in the stable set - and
      `contracts/openapi.foundation.json` holds 5 paths, none of them companies. So
      `api-contracts.md:47`'s `S` is an intention the registry does not confirm (the A24 pattern),
      and correcting the path breaks no freeze. **Which shape is correct is a reconciliation
      decision between two binding documents and is not this task's to take silently.**
      **And no gate exercises any of it.** The function has zero callers, zero tests, and is
      exported from neither `py_core/__init__.py` nor `py_core/domain/__init__.py`. `grep -rn drill
      apps/api/src/` finds only the comment at `schemas/analysis.py:204`, so
      `apps/api/src/api/routers/analysis.py` - this task's other named delivery location - holds no
      drill-through code at all. Both gates (`pnpm run db:verify`, `uv run pytest apps/api`) pass
      with the defect in place.
      **Independent of C15 - the dimension vocabulary is wrong under BOTH candidate shapes.** The
      docstring (`:177-179`) directs callers to pass a figure's dimension, and the figure keys are
      `ComparisonFigures`' field names (`schemas/analysis.py:185-190`), but mapped against
      `api-contracts.md:47`: `prices` -> `prices` (ok); `presence` -> `locations` (needs translation,
      the docstring says so); `features` -> **`product-features`**, because `GET /features` was then
      listed as a tenant-wide *feature dictionary*, a different resource (that row has since been
      **withdrawn** in `api-contracts.md` v1.2 - it had no table behind it - so `features` is now
      unambiguously the dimension);
      `market_share` -> **`market-shares`** (underscore and plurality both wrong); and `companies` is
      **not a dimension in either list**, so it has no drill-through target at all. Whoever wires
      this needs an explicit figure-key -> dimension-slug map; passing the figure key through is
      wrong whichever shape C15 settles on.
      **FIXED 2026-12-12 once C15 was ruled, and this is what the tick now rests on.** **C15: the
      flat spec-004 shape wins.** `docs/architecture/api-contracts.md` is **v1.2** - the market-data
      row is now `GET /{dimension}` narrowed by `?company_id=`, carrying a v1.2 note recording what
      changed and why; `docs/traceability.md` rows 7-10 follow; and `research.md` R15's
      misattribution is corrected in place with the propagation chain recorded so it cannot
      regenerate. **The slugs went the other way from the first draft of the ruling:** the four
      plural forms (`product-features`, `market-shares`, `revenues`, `headcounts`) matched **no
      table** - the tables are `public.features`, `public.market_share`, `public.revenue`,
      `public.headcount` - so spec 004's singular vocabulary came along with its shape, and
      `api-contracts.md`'s plurals were corrected rather than propagated. Slug now equals table name
      for every spec-004 dimension.
      The builder emits `/{dimension}` with `company_id` as a parameter, and gained
      **`FIGURE_DIMENSIONS`**, an explicit figure-key -> slug map (`presence` -> `locations`,
      `market_share` -> `market-share`), plus **`DrillThroughUnavailable`** so a figure with no
      per-company count - `companies`, `features` - refuses rather than returning a plausible wrong
      path, which is what would re-create **C16**'s mismatch. **Bound by three tests** in
      `apps/api/tests/integration/test_drillthrough_counts.py` (the package still has no tests
      directory of its own): the path and filter round-trip, the slug map checked against spec 004's
      contracted dimension set, and the refusal. **Zero callers became five passing assertions.**
      **One scope correction, recorded not hidden:** this task named
      `apps/api/src/api/routers/analysis.py` as a second delivery location. Nothing belongs there -
      the target is **client-derived** from the envelope's `filters` by design
      (`schemas/analysis.py:203-205`), so attaching it to the response body was never the work. That
      location is struck from the task line above rather than left as a phantom deliverable; it is
      the same false premise that produced T029's bogus blocker.
      **Residual, and it is C15's not this task's:** spec 004 names **no** filter parameters, so
      while `company_id` is settled, mapping spec 010's `period_start` + `granularity` onto spec
      004's per-dimension date columns (`prices.effective_from`, `market_share.period`) is a
      spec-004 design pass. Carried as C15 residual 2; not invented here.
- [x] T037 [US9] Implement the problem responses of `contracts/http-api.md` §6 for this route — `comparison_too_many_competitors`, `comparison_no_competitors`, `analysis_granularity_invalid`, `analysis_period_invalid`, `role_not_permitted`, `not_a_member`, `tenant_suspended`, and `not_found` for a cross-tenant id — **all eight slugs asserted by `tests/contract/test_analysis_comparison.py`; `role_not_permitted`/`not_a_member` required translating the shared pipeline slugs at the analysis gate (`resolve_tenant` factored out of `active_tenant` behaviour-preservingly)**
- [x] T038 [US9] Implement the comparison screen at `apps/web/app/[locale]/app/comparison/page.tsx` per `contracts/ui-contract.md` §2–§4 — filter bar, feature matrix with three visually distinct cell states not relying on colour alone, price and presence figures (**DONE 2026-12-12.** The screen is a Server Component: the filter set lives in the URL, the bar edits it and the page re-renders from it, and the bar states the active set IN WORDS above the figures (FR-002). The three states render as three renderings, never error pages (§3): fresh carries "as of", stale keeps its figures with a recomputing notice (FR-026), computing skeletons the panels with the first-time notice (FR-030), and `compute_error` swaps the notice for the failure text (FR-028). Two seams are explicit rather than papered over: identity comes from `src/lib/auth/server.ts` — `getClaims()`-gated, never `getSession()` for identity — and with no session the screen renders its named signed-out state, because the sign-in flow is the app shell's to bring; the competitor options the bar offers come from the comparison response itself, because the tenant-wide company list is spec 004's read routes to serve and a dead dropdown is worse than an honest one. Recharts ships as the C13 exception with `recharts@3.11.3` + `react-is@19.3.1`; the chart's four series colours are new `chart*` tokens added at the SOURCE (`design/tokens.json`) and regenerated, so the placeholder token set stays single-sourced. The component lives under `src/components/analysis/` — the task's pre-scaffold path named `components/` at the app root, but the scaffold's `@/* → ./src/*` alias maps components under `src/`, which is also where the test runner looks.)
- [x] T039 [P] [US9] Implement the price-index chart component in `apps/web/components/analysis/price-index-chart.tsx` with Recharts, series colours from CSS custom properties, per `research.md` R11 and the project's `dataviz` conventions (**DONE 2026-12-12, at `src/components/analysis/price-index-chart.tsx` per the T038 note.** One bar per company, ours first and in `--chart-own`, competitors in `--chart-competitor`, grid and axis in `--chart-grid`, ticks in `--chart-label` — one chart definition serves both themes because every colour is a custom property (D47, FR-035). RTL: XAxis `reversed` and the YAxis orientation flip with the active direction, and SVG text inherits `dir` and the font stack, which is R11's whole rationale for Recharts. No physical CSS property anywhere — the margin carries no horizontal value at all rather than a banned `left`/`right` (the ESLint rule is right, and the figure's own padding provides the room). Every label arrives translated as a prop; the chart holds no string of its own. C13 resolved — PO 11 Dec, option (c)**: Recharts is an approved **spec-010-local exception** to the architecture's ECharts default, so this task proceeds as written. Keep the exception local — the RTL and theme wrappers are per library, not shared with ECharts — and note `recharts@3.11.3` also requires `react-is` at the matching major)
- [x] T040 [P] [US9] Vitest for the matrix cell states and the competitor control's refusal of an eleventh selection in `apps/web/components/analysis/__tests__/` (**DONE 2026-12-12, at `src/components/analysis/__tests__/` per the T038 note — 9 assertions, all green with the suite at 18.** The matrix: the three cell states are distinct on the two carriers that survive a screen reader and a colour-vision deficiency — GLYPH and WORD, with the colour class present but never the carrier — plus our-company-first ordering with the "Us" mark, the leads/lags/level row marker, and a missing cell rendering `not_known` rather than dropping out of alignment. The filter bar: the ELEVENTH selection is refused with the maximum named and the box left unchecked; the TENTH goes through (the ceiling is ten, not nine); removal still works at the ceiling; `periodStarts` offers only whole-period starts for all three granularities; and Apply navigates with the full filter set in the URL. The `@/` alias resolution the components import under is now the runner's too (`vitest.config.ts`), so application code and tests share one import story)

**Checkpoint**: The comparison works end to end and is demonstrable on its own.

---

## Phase 4: User Story 10 — An executive opens the app and reads where we stand (Priority: P1) 🎯 MVP

**Goal**: The landing dashboard carrying the nine confirmed KPIs — eight for a Viewer — each with its
period, its `as of` time and a link to the view it came from.

**Independent Test**: Open the dashboard as Owner, Admin, Analyst and Viewer; confirm nine KPIs for
the first three and **eight** for the Viewer with the grid reflowed; confirm each KPI equals the
comparison figure behind it; confirm a Field Supervisor is refused; remove every approved price and
confirm the price KPIs show a named empty state rather than `0`.

### Tests for User Story 10 (write first, confirm failing)

> **Checkbox audit, 13 Dec — the seven open boxes here are STALE, not unbuilt, and none of them blocks Phase 3.** T042, T043, T044, T046, T047, T050 and T051 are all `[US10]` under this phase; Phase 3 (US9) carries exactly one open task, **T029**. Every artifact these seven name now exists on disk: `test_executive_dashboard.py`, `test_kpi_consistency.py` and `test_kpi_role_gating.py`; the dashboard screen and the tile component; and `review_queue` / `oldest_computed_at` in `0036_analysis_aggregates.sql`. They are deliberately **left unticked**, because a file existing is not the same as a task being done — T043 needs its FR-017 consistency assertions read, T044 its Viewer-omission cases — and ticking on a sibling’s say-so is precisely how **C17** stayed invisible for a week. One path has already drifted: T051 names `apps/web/components/analysis/kpi-tile.tsx`, while the component lives at `apps/web/src/components/analysis/kpi-tile.tsx`. Close them with an assertion-level pass, not a sweep.

> **Closure, 14 Dec — four of those seven are now ticked on evidence, not on existence:** T042, T043, T044 and T050 each carry their case count and their gate result on the line below. T046, T047 and T051 remain open; the two `xfail(strict=True)` cases in T042 are the visible record of T047's two freshness defects, and they go red when T047 lands. **Update 14 Dec (Wave 0): all seven are now ticked** — T046 and T051 on evidence, and T047 by commit 1202fd7, which removed the two xfails when they XPASSed.


- [x] T041 [P] [US10] Contract test for `GET /analysis/dashboard/executive` — the nine item keys of `contracts/http-api.md` §5, their period and link fields, and `value: null` meaning *no approved data* rather than zero — in `apps/api/tests/contract/test_analysis_executive.py` — **done 2026-12-13, 8 assertions green — and it FAILED FIRST, which is the point: all 8 were red against the shipped route, because the implementation had diverged from §5 entirely (`C17`).** It asserted a `figures` wrapper the response did not have, the nine FR-016 names against a different seven, `period` as an object, `link` on every value tile, `segment` on item 6, both halves of item 7, `oldest_computed_at` on item 9, a Viewer's eight with the key **absent**, and `value` surviving as `null` (FR-013). The names are copied from the contract by hand and MUST NOT be re-derived from the code: the sibling `integration/test_executive_dashboard.py` asserted `ExecutiveResponse`'s own fields, which is exactly how it stayed green through the divergence and locked it in rather than detecting it
- [x] T042 [P] [US10] Integration test for US10 acceptance scenarios 1–5 in `apps/api/tests/integration/test_executive_dashboard.py` — **DONE 2026-12-14, 14 cases.** Scenario 1 is walked for all four reading roles (nine items for Owner/Admin/Analyst, eight for a Viewer with the ninth omitted); scenario 2 asserts every market link either carries the filter set or no query at all, never a query that would drop it; scenario 3 derives an empty period from the comparison's own `record_counts` and requires `value: null`, then proves a genuine `0` is still served as `0`; scenario 4 requires the Field Supervisor's problem document and no aggregate, tenant id or KPI name in it; scenario 5 publishes a fresh dashboard through one direct `app.analysis_compute`, marks it stale, and requires the old `computed_at`, every old figure and `recomputing: true`. Two `xfail(strict=True)` cases pin the FR-016 item 9 defects that belong to **T047** (`recomputing` is stored at compute time and `oldest_computed_at` is tenant-wide); they turn red when T047 lands, and neither weakens scenario 5's passing half. Full API suite: **153 passed, 4 skipped, 2 xfailed.**
- [x] T043 [P] [US10] Test KPI consistency (FR-017): every KPI equals the comparison figure computed from the same filter set, in `apps/api/tests/integration/test_kpi_consistency.py` — **DONE 2026-12-14, 7 cases.** Expectations are read from `/analysis/comparison`'s own response, never from the dashboard schema or `app.analysis_executive` (the C17 rule); both routes are sent the same `competitor_ids` and their canonical filter sets must be equal before any KPI is compared. Three populations — four competitors, the same four in a period with no prices, and one competitor — cover items 1–5, item 6's value and segment, item 7's two halves and the shared `unconvertible_prices`. A non-degeneracy guard pins the sets so a constant cannot pass: `features_leading` is 0 against four and positive against one, our index is not 100, the location pair has a genuine zero half, and the quiet period's index is `null`.
- [x] T044 [P] [US10] Test the Viewer gating and the no-count rule: a Viewer's body **omits** `review_queue`, an Analyst's includes it, `review_queue.count` is `null` in **every** role's body, and no field anywhere on either screen carries a count derived from non-approved records (FR-016a), in `apps/api/tests/integration/test_kpi_role_gating.py` — **DONE 2026-12-14, 6 cases.** The Viewer's body has exactly the eight market keys; Owner/Admin/Analyst get the nine, and item 8 is exactly `{count, href}` with `count: null`. The no-count rule is proved by population, not by a key search: one price, feature, share and location are seeded in each of the six non-approved states inside a rolled-back transaction and both aggregates stay byte-identical, then approving one seeded price raises the count by one so the equality is the aggregates refusing the records rather than the seed being unreachable. On the wire, every numeric leaf of both bodies is required to exist in its aggregate at the same path.

### Implementation for User Story 10

- [x] T045 [US10] Implement `app.analysis_executive(uuid, jsonb) → jsonb` (**security invoker**, stable) in `supabase/migrations/NNNN_analysis_executive.sql`, deriving all nine KPIs from the **same** aggregates as `app.analysis_comparison` so FR-017 holds structurally
- [x] T046 [US10] Implement KPI item 8 as `review_queue` — an `href` to spec `005`'s review queue with `count` **always `null`** — returned only for Owner, Admin and Analyst and **omitted** from a Viewer's body, per `contracts/http-api.md` §5 rules 4–5 and FR-016a. No aggregate in this spec may read a non-approved record for any purpose — **Ticked 2026-12-14 on evidence:** `0036_analysis_aggregates.sql:373` hard-codes `count: null` with `href` `/app/reviews`; `routers/analysis.py:516-518` drops it for a Viewer and `ExecutiveFigures`' serializer removes the key; proved by T044's 6 cases. The `/app/reviews` screen itself is spec 005's
- [x] T047 [US10] Implement the `data_freshness` KPI from the oldest `computed_at` on the screen plus the recomputing flag, per `contracts/http-api.md` §5 — **Ticked 2026-12-14 on evidence:** `_served_freshness` in `apps/api/src/api/routers/analysis.py` derives `data_freshness` from the served snapshot (commit 1202fd7); the two strict xfails in `test_executive_dashboard.py` were removed when they XPASSed, plus a dead-letter case
- [x] T048 [US10] Implement `GET /analysis/dashboard/executive` in `apps/api/src/api/routers/analysis.py`, omitting `review_queue` from a Viewer's response body — **omitted as an absent key (not null), via the route's own serialization**
- [x] T049 [US10] Implement `null` vs `0` semantics across every KPI — `null` renders the named empty state, `0` renders as zero (FR-013) — in the router and the schema — **the distinction is carried by the aggregate (0036) and preserved through the envelope (`None` never collapsed); `data_freshness` corrected to its own shape (`DataFreshnessItem`) matching the payload and contract §5**
- [x] T050 [US10] Implement the dashboard screen at `apps/web/app/[locale]/app/page.tsx` per `contracts/ui-contract.md` §5, rendering tile 8 as a **link with no number** and reflowing the grid to **eight** tiles when it is absent — no gap, no placeholder, no disabled tile (**depends on T001a**) — **DONE 2026-12-14.** The screen renders the API's own set, so Owner/Admin/Analyst get nine tiles and a Viewer eight: tile 8 appears only when `review_queue` is present, and it is a link whose copy is a hint plus a CTA, never `review_queue.count`. Because the ninth cell is simply not emitted, the CSS grid reflows; nothing renders a gap, placeholder or disabled tile. Every market tile carries its period ("Period: 2026-12") and the dashboard's `as of` time and opens the comparison with the active filter set appended; `value: null` renders the named empty state, `0` stays `0`. Bound by 7 Vitest cases in `apps/web/src/components/analysis/__tests__/dashboard-page.test.tsx` — nine vs eight tiles, no review-queue number, no placeholder, per-tile period/as-of/link, null-vs-zero, stale-keeps-figures and computing-skeletons, signed-out — with the web suite at **30 passed**, `pnpm lint`, `pnpm typecheck` and `pnpm format:check` clean.
- [x] T051 [P] [US10] Implement the KPI tile component in `apps/web/components/analysis/kpi-tile.tsx` rendering the named empty state for `null` and zero for `0`, each tile activatable to its source view with the filter set carried (**depends on T001a**) — **Ticked 2026-12-14 on evidence:** **the path drifted**: the component is at `apps/web/src/components/analysis/kpi-tile.tsx`. Null → `emptyText`, `0` → zero, `href` → `Link`; bound by `__tests__/kpi-tile.test.tsx` (3 cases) and the filter-set link case in `dashboard-page.test.tsx`
- [x] T052 [US10] **Done 2026-12-09** — the R14 correction is in `spec.md` (FR-016 item 8 is a route, new FR-016a bars every non-approved count, US10 scenario 1 and its Independent Test updated, the correction recorded in Clarifications). This task remains as the verification step: re-read FR-016, FR-016a and US10 scenario 1 against `contracts/http-api.md` §5 and confirm they agree before implementing T046

**Checkpoint**: Both P1 screens work. This is the demonstrable MVP of spec `010`.

---

## Phase 5: User Story 11 — Nothing unapproved ever reaches a figure (Priority: P1) 🎯 MVP

**Goal**: Prove, not assert, that only approved non-archived data reaches a figure, that the reader
set is narrowed, and that no tenant can see another's aggregate.

**Independent Test**: Seed one record per dimension in each of `draft`, `submitted`, `under_review`,
`correction_requested`, `resubmitted` and `rejected`, plus one approved record on an archived
company; compute every figure and assert each `record_counts` value equals the approved,
non-archived population exactly.

### Tests for User Story 11 (these tests **are** the story)

- [x] T053 [P] [US11] Write `supabase/tests/202_analysis_approved_only.sql`: with the pending-state seed and the archived-company record present, every aggregate's record count equals the approved non-archived population; no aggregate reads a base dimension table directly
- [x] T054 [P] [US11] Write `supabase/tests/203_analysis_reader_set.sql`: Owner, Admin, Analyst and Viewer can read a snapshot; a **Field Supervisor cannot**, in and out of assigned scope; a non-member cannot; `anon` cannot; a suspended tenant's member cannot
- [x] T054a [P] [US11] Extend `supabase/tests/203_analysis_reader_set.sql` with the caller-guard and function-grant assertions of `contracts/sql-interface.md` §5 rules 1 and 1a: a tenant-A member calling `app.analysis_compute` with tenant B's id is refused `42501` and leaves B with no snapshot, no dependency row and no queued job; and neither `app.invalidate_analysis_snapshots` nor `app.invalidate_analysis_snapshots_all` holds EXECUTE for `authenticated` or `anon`, and a cross-tenant `app.analysis_touch_read` call stamps nothing
- [x] T055 [P] [US11] Add the pending-state and archived-company seed to `supabase/seed.sql` under the Acme tenant, per `quickstart.md` §Seed shape — **Ticked 2026-12-14 on evidence:** `supabase/seed.sql:168-451` — Acme Archived Co with approved records, plus the five non-draft pending states for companies, products, features, prices, market_share and locations
- [x] T056 [P] [US11] Extend the generated cross-tenant sweep to both analysis routes in `apps/api/tests/integration/test_cross_tenant_sweep.py`, asserting no figure, record count or filter set is disclosed — **Ticked 2026-12-16 on evidence:** the sweep probes both `/analysis` routes with tenant-B company ids and the dashboard with a tenant-B region id; each refused case now asserts none of `figures`, `record_counts`, `filters`, `snapshot`, `state` is present, and `test_analysis_answer_carries_only_its_own_filter_set` is the positive control (an in-tenant 200 does echo a filter set, and it is tenant A's). `apps/api/tests/integration/test_cross_tenant_analysis.py` holds the name/id leak guards.
- [x] T057 [P] [US11] Test the approved-edit policies: `reopen_review` drops the record from the next computation and marks the figure stale meanwhile; `allow_with_audit` keeps it contributing — in `apps/api/tests/integration/test_approved_edit_policies.py` — **Ticked 2026-12-16 on evidence:** `test_reopen_review_drops_the_record_and_marks_the_figure_stale_meanwhile` (the edit sets `stale_at` and bumps `stale_gen`; the stale answer keeps the published figures and as-of; the next computation drops the price and `record_counts.prices` becomes 0) and `test_allow_with_audit_keeps_the_record_contributing` (records 1, average 12), beside the existing approved-surface policy tests.
- [x] T058 [P] [US11] Test that a figure read writes **no** `audit_log` row, in `apps/api/tests/integration/test_analysis_no_audit_on_read.py` (FR-037's negative half; `research.md` R15 — no audit writer is implemented by this spec) — **Ticked 2026-12-14 on evidence:** `test_analysis_reads_write_no_audit_row` reads both routes and asserts the actor's `audit_log` count is unchanged
- [x] T059 [US11] Fix whatever T053–T058 expose, then confirm all five pgTAP files and the pytest suite green — **Ticked 2026-12-16 on evidence:** `pnpm run db:verify` green (61 pgTAP files, 977 tests, the five analysis files `200`–`204` included) and `uv run pytest apps/api` 1488 passed / 4 skipped (the spec-009 skips), worker 9 passed. Two defects were exposed and fixed: the executive envelope never forwarded `compute_error` (`routers/analysis.py`, FR-028), and the feature-matrix "Us" badge was primary-on-tint at 3.96:1 (axe serious in the light theme) and is now foreground-on-tint; the worker suite's global `pgmq.a_analysis` count was scoped to its own message id.

**Checkpoint**: The product's central data-quality promise is proven for both screens.

---

## Phase 6: User Story 12 — An approval shows up in the numbers without anyone asking (Priority: P2)

**Goal**: An approval marks exactly the consuming snapshots stale in its own transaction, the figure
keeps answering while it recomputes, and the new value arrives within 60 seconds.

**Independent Test**: Compute two snapshots, one consuming competitor A and one consuming only
competitor B; approve a competitor-A price; assert A's snapshot is stale in the same transaction and
B's is untouched; assert the figure still answers with its old value and `as of`; assert
recomputation produces the new value; assert double delivery changes nothing.

### Tests for User Story 12 (write first, confirm failing)

- [x] T060 [P] [US12] Write `supabase/tests/201_analysis_invalidation.sql`: precise invalidation through `analysis_snapshot_deps`, an unrelated snapshot left fresh, 500 approvals in one transaction enqueueing **one** job while `stale_gen` reaches 500 and `stale_at` holds the earliest time, **an invalidation interleaved between a compute's read and its commit leaving the snapshot stale and re-enqueued rather than published fresh**, both approved-edit policies invalidating, an `fx_rates` change invalidating tenant-wide, a `tenants.timezone` change and a `tenants.base_currency` change each invalidating tenant-wide, and a `tenants` RI cascade **not** firing the trigger
- [x] T061 [P] [US12] Integration test for US12 acceptance scenarios 1–7, including the 60-second freshness target (SC-006) and concurrent approvals collapsing to one recomputation, in `apps/api/tests/integration/test_invalidation_lifecycle.py` — **Ticked 2026-12-16 on evidence:** five new tests map sc.1–7: an approval marks the consuming snapshot while an unrelated snapshot stays untouched, stale serves the last good figures with the old as-of, and the recompute returns new values within the 60 s bound (`time.monotonic()` from the approval); double delivery stores one aggregate; a failed recompute keeps the figures and exposes the error; two concurrent approvals leave `stale_gen + 2` and exactly one queued job that reflects both; retention deletes an unread snapshot and the next compute recreates it. The original DB-level smoke test is unchanged.
- [x] T062 [P] [US12] Test failure handling: with recomputation dead-lettered, the response is still `state: stale` **with figures** plus `compute_error`, and the job status and error are visible (FR-028, SC-011), in `apps/api/tests/integration/test_recompute_failure.py` — **Ticked 2026-12-16 on evidence:** `test_a_dead_lettered_recompute_answers_stale_with_figures_and_the_error` archives the queued job and applies the worker's own annotation SQL; both routes then answer `state: stale` with the published figures, `computed_at` and `record_counts` unchanged, plus `compute_error`; the dashboard's `data_freshness.recomputing` is false; the job is in `pgmq.a_analysis` and no longer pending. The producer half is the worker's `test_exhausted_attempts_record_the_error_on_an_EXISTING_figure`.

### Implementation for User Story 12

- [x] T063 [US12] Implement `app.invalidate_analysis_snapshots(uuid, app.analysis_dimension, uuid) → integer` (**security definer**) in `supabase/migrations/NNNN_analysis_invalidation.sql` exactly as `contracts/sql-interface.md` §6 specifies: the `for update` CTE that matches **every** consuming snapshot, bumps `stale_gen`, and keeps the earliest `stale_at` via `coalesce` — **not** `and s.stale_at is null`, which loses any approval landing mid-recompute — and `d.company_id is null` for tenant-wide dependencies
- [x] T064 [US12] Enqueue one `pgmq` message inside T063 for each snapshot whose `newly_stale` flag is true — read from the **pre-update** row in the CTE, never as `stale_at = now()`, which is the transaction timestamp and would fire once per record in a bulk approval — payload `(tenant_id, view_kind, filter_hash, filters)` — `filters` read from the snapshot row being marked, since T067's worker requires the canonical filter set and cannot reverse the digest (shipped this way in migration `0042`) — so duplicate invalidations collapse by payload hash
- [x] T064b [US12] Widen T064's enqueue test to `newly_stale or failed` in forward-only migration `0044`, and clear `compute_failed_at`/`compute_error` in the marking update so the new condition is self-limiting — a dead-lettered snapshot is stale already, so T064's gate skipped it while FR-029's backstop skips `compute_failed_at is not null` and the read path enqueues only for an absent or computing snapshot, leaving **no** recovery path at all (ADR `docs/decisions/0014-dead-letter-reenqueue.md`, `supabase/tests/320_analysis_dead_letter_reenqueue.sql`). Includes the sibling guard on the worker's dead-letter annotation, which could otherwise stamp an error onto a figure a concurrent message had already published
- [x] T064a [US12] Add the `AFTER UPDATE OF timezone, base_currency ON public.tenants` trigger in T063's migration, calling the **separate** `app.invalidate_analysis_snapshots_all(uuid)` entry point of `contracts/sql-interface.md` §7 — **not** the per-dimension function with a null `company_id`, whose matcher reads `d.company_id = p_company_id`, never true against null, so only already-tenant-wide dependency rows would match and every comparison of named competitors would stay fresh. Neither column is part of the filter set, so the `filter_hash` does not move and the snapshot would otherwise rest silently on the old timezone or base currency
- [x] T065 [US12] Add the per-dimension `AFTER INSERT OR UPDATE OR DELETE … FOR EACH ROW` triggers on every table named in `app.analysis_dimension`, firing only on the approved-boundary crossings tabulated in `contracts/sql-interface.md` §7, in `supabase/migrations/NNNN_analysis_invalidation_triggers.sql`
- [x] T066 [US12] Add the RI-cascade guard to T065's triggers using `pg_catalog.pg_trigger_depth()`, matching the mechanism `0009_foundation_audit.sql` already uses, so a `tenants` deletion does not fire them
- [x] T067 [US12] Implement the `compute_analysis` handler body in `apps/worker/src/worker/jobs/compute_analysis.py`, reading `(tenant_id, view_kind, filters)` from the message — the **canonical filter set**, not only its hash, which is a one-way digest the worker could not reverse on a cold hand-off (`plan.md` §2) — and calling `app.analysis_compute` and, on attempt exhaustion, writing `data-model.md` §4.1 `analysis_snapshots.compute_failed_at` and `analysis_snapshots.compute_error` (both nullable; set together, and neither changes `stale_at`)
- [x] T068 [US12] Add the two `pg_cron` entries of `data-model.md` §9 in `supabase/migrations/NNNN_analysis_cron.sql` — `analysis_recompute_backstop` every 5 minutes and `analysis_snapshot_retention` nightly at 30 days — both skipping tenants whose `status <> 'active'`
- [x] T069 [US12] Surface the stale and computing states in both screens per `contracts/ui-contract.md` §3: a stale figure keeps its values and `as of` with a recomputing indicator, never a skeleton; a failure replaces the indicator with the error and a retry (**depends on the web scaffold — see below**) — **Ticked 2026-12-14 on evidence:** `src/components/analysis/snapshot-state.tsx` (`fresh`/`stale`/`computing`/`stale_error` with retry) is used by both `app/[locale]/app/page.tsx` and `comparison/page.tsx`; `dashboard-page.test.tsx` covers stale-keeps-figures and computing-skeletons

> **Scaffold note**: `apps/web` and `packages/api-client` are P0.1 scaffold deliverables and are
> **not in the repository**. Every task marked "(depends on T001a)" needs them, and **T001a** in
> Phase 1 is that gate. It sits in Setup rather than here because 17 tasks across Phases 3, 4, 6, 7,
> 8 and 9 depend on it, and a prerequisite cannot live in a later phase than its dependents.

**Checkpoint**: The figures are trustworthy over time, not only at the moment they were computed.

---

## Phase 7: User Story 13 — One filter set, honestly applied (Priority: P2)

**Goal**: Every filter applies to every figure at once, a research project can only narrow, and a
project-filtered figure is never served to an unfiltered request.

**Independent Test**: Change each filter in turn and confirm every figure moves with it; attach a
project holding two of five competitors and confirm the comparison narrows to those two; add a user
to that project and confirm nothing they can read, write or approve changed; request the same
question unfiltered and confirm a different snapshot answers it.

### Tests for User Story 13 (write first, confirm failing)

- [ ] T070 [P] [US13] Integration test for US13 acceptance scenarios 1–5 in `apps/api/tests/integration/test_filter_set.py` — **BLOCKED 2026-12-14 on spec 009:** needs `research_project_companies`, which spec 009 has not delivered; the four skipped tests in `apps/api` are these cases
- [ ] T071 [P] [US13] Test FR-032's separation: a project-filtered snapshot is never served to a request without that project filter, and the two carry different `filter_hash` values, in `apps/api/tests/integration/test_project_snapshot_separation.py` — **BLOCKED 2026-12-14 on spec 009:** needs `research_project_companies`, which spec 009 has not delivered; the four skipped tests in `apps/api` are these cases
- [ ] T072 [P] [US13] Test SC-012 and D25: adding a user to a project changes **nothing** they can read, write or approve, and **no** RLS policy consults `project_members`, in `apps/api/tests/integration/test_project_is_not_a_boundary.py` — **BLOCKED 2026-12-14 on spec 009:** needs `research_project_companies`, which spec 009 has not delivered; the four skipped tests in `apps/api` are these cases

### Implementation for User Story 13

- [x] T073 [US13] Implement region-descendant resolution for every region-filtered figure through `app.region_descendants` in the aggregate functions, per US13 scenario 5 — **Ticked 2026-12-14 on evidence:** `0036_analysis_aggregates.sql:201-203` expands the region through `app.region_descendants`. Presence is the only region-filtered figure (FR-009); asserted by `test_us9_scenario_5_presence_counts_filtered_region_and_descendants`
- [ ] T074 [US13] Implement the project filter as a **narrowing** of the accepted `competitor_ids` in `apps/api/src/api/routers/analysis.py` — intersection only, never addition, and no error for an excluded competitor (FR-033, D25) — **BLOCKED 2026-12-14 on spec 009:** needs `research_project_companies`, which spec 009 has not delivered; the four skipped tests in `apps/api` are these cases
- [ ] T075 [US13] Confirm `project_id` participates in the canonical filter set of `data-model.md` §6 so the digest separates the two populations structurally, and assert no code path reads `analysis_snapshots.project_id` for lookup — **BLOCKED 2026-12-14 on spec 009:** needs `research_project_companies`, which spec 009 has not delivered; the four skipped tests in `apps/api` are these cases
- [x] T076 [US13] Implement the filter bar at `apps/web/components/analysis/filter-bar.tsx` per `contracts/ui-contract.md` §2 — the ten-competitor ceiling refused in the control, a period picker that can only land on a whole period, no date-range input, and a project selector that says when it narrowed (**depends on T001a**) — **Ticked 2026-12-14 on evidence:** **the path drifted**: built as `apps/web/src/components/analysis/comparison-filters.tsx` — `MAX_COMPETITORS` ceiling, a whole-period picker (`periodStarts`), and project-narrows copy; `__tests__/comparison-filters.test.tsx`. Backend narrowing is still T074
- [x] T077 [US13] Render the active filter set in words above the figures on both screens, so a screenshot carries its own provenance (FR-002, `contracts/ui-contract.md` §2) — **Ticked 2026-12-14 on evidence:** `src/components/analysis/active-filters.tsx`, rendered on both screens

**Checkpoint**: Two people reading the same figure are demonstrably reading the same question.

---

## Phase 8: User Story 14 — Both screens read correctly in Arabic and in the dark (Priority: P3)

**Goal**: Both screens correct in English and Arabic, both directions, both themes, with every
string translated and every colour from the tokens.

**Independent Test**: Render both screens in all four combinations of locale and theme; confirm
mirrored layout, Arabic labels from translation files, reading-direction axis and column order,
locale-formatted numbers, currencies and dates, tokenized colours, and no clipped or overlapping
label.

### Tests for User Story 14 (write first, confirm failing)

- [x] T078 [P] [US14] Playwright coverage of every US9 and US10 acceptance scenario in **both** `en` and `ar` in `apps/web/e2e/analysis.spec.ts`, including an interaction-count assertion that a three-competitor comparison is reachable from the landing view in **three interactions or fewer** (SC-009) (**depends on T001a**) — **Ticked 2026-12-16 on evidence:** US9 sc.1–7 and US10 sc.1–5 run in both locales (38 analysis Playwright cases across the three specs), and SC-009 counts three interactions (KPI tile → select-all → apply) to a comparison with at least three competitor columns. The mock now serves five companies so sc.1 can prove the unchosen fourth never appears.
- [x] T079 [P] [US14] Visual regression over dark × light × LTR × RTL on both screens in `apps/web/e2e/analysis-visual.spec.ts`, asserting no clipped, overlapping or untranslated label (SC-008) (**depends on T001a**) — **Ticked 2026-12-16 on evidence:** both screens × dark/light × en/ar (the eight snapshots) and, before each capture, three assertions: no label is clipped (overflow hidden/clip with content past the box), no two non-nested label boxes overlap, and the Arabic screen contains no English UI string and does contain Arabic. Snapshots re-generated 2026-12-16 for the widened mock.
- [x] T080 [P] [US14] axe-core on both screens in **both** themes, zero serious findings, in `apps/web/e2e/analysis-a11y.spec.ts` (**depends on T001a**) — **Ticked 2026-12-16 on evidence:** the spec loops both screens × dark/light × both locales (8 axe runs), waits for hydration and switches `data-theme` exactly as the visual suite does; zero serious/critical findings. One real finding was fixed on the way: the "Us" badge measured 3.96:1 in the light theme.

### Implementation for User Story 14

- [x] T081 [P] [US14] Add the EN and AR translation entries for every string on both screens — tile labels, axis titles, tooltips, empty-state copy, the filter bar and the stale and computing markers — in `apps/web/messages/en.json` and `apps/web/messages/ar.json` (**depends on T001a**) — **Ticked 2026-12-14 on evidence:** `messages/en.json` and `ar.json` have the same 104 leaf keys, none missing either way
- [x] T082 [US14] Convert both screens to CSS logical properties only, with no per-component RTL override, per `contracts/ui-contract.md` §7 (**depends on T001a**) — **Ticked 2026-12-14 on evidence:** no physical `ml-/mr-/pl-/pr-/left-/right-/text-left/text-right/border-l/r` class in the analysis components or either page
- [x] T083 [US14] Drive chart axis order, table column order and comparison column order from the active reading direction (FR-036) (**depends on T001a**) — **Ticked 2026-12-14 on evidence:** `price-index-chart.tsx` flips the axis with `dir` (`:26-65`); `feature-matrix.tsx` orders columns by reading direction (`:18-20`)
- [x] T084 [US14] Route every amount, currency, percentage and date through the locale-aware helpers — no string concatenation (FR-034) (**depends on T001a**) — **Ticked 2026-12-14 on evidence:** amounts and numbers through `Intl.NumberFormat(locale)` (`price-figures.tsx`, `presence-figures.tsx`) and dates through `Intl.DateTimeFormat(locale)` on both pages
- [x] T085 [US14] Replace every colour on both screens and in the chart with a design token, dark default and light supported (D47, FR-035) (**depends on T001a**) — **Ticked 2026-12-14 on evidence:** no raw palette class or hex colour in the analysis components; the chart reads `var(--chart-grid)`, `var(--chart-label)`, `var(--muted)` and `var(--foreground)`
- [x] T086 [US14] Implement the named empty states of `contracts/ui-contract.md` §5 in both locales, so no view with insufficient data shows a blank panel or a bare zero (FR-013, SC-010) (**depends on T001a**) — **Ticked 2026-12-14 on evidence:** named `empty` copy for features, prices and presence in both locales; `KpiTile` renders `emptyText` for `null`

**Checkpoint**: All six stories independently functional.

---

## Phase 9: Polish & Cross-Cutting Concerns

- [x] T087 [P] Build the k6 scenarios for SC-001, SC-002, SC-003 and SC-013 against the 20-competitor / 50,000-record seed in `scripts/load/analysis.js` — **Ticked 2026-12-19 on evidence:** `scripts/load/analysis.js` (k6), run against the staging-scale tenant through `scripts/live_api_server.py`: all four thresholds passed — dashboard p95 **331.38 ms** (SC-001 < 2 s), six-company comparison p95 **330.61 ms** (SC-002 < 2 s), repeat reads p95 **329.35 ms** (SC-003, 95% < 1 s), first-time p95 **2.09 s** / max **2.11 s** (SC-013 < 5 s). `checks` 851/851 and `http_req_failed` 0% (302 requests); the 16 cold ranks logged were 2091..2106, distinct and non-zero. Setup requires the worker to be running and refuses to start otherwise, and the first-time questions rotate distinct 5-of-20 competitor subsets over the populated Dec-2026 period. **Cold check tightened 2026-12-20 (`b6033a5`), run not repeated:** the figures above were taken while a cold answer of `computing` with `figures: null` still passed the check, so that run does not prove the 16 first-time questions returned figures. The check now requires figures on the first answer and fails `computing`. The tick stands for the scenarios as built; the SC-013 figure (first-time p95 2.09 s) is **unconfirmed until k6 runs again** under `b6033a5`. (**Correction 2026-12-20:** this note originally said k6 was not installed on this machine. That was wrong: k6 v2.4.0 was installed at `C:\Program Files\k6\`, but the shell that checked had started before it was added to PATH.) **Re-run 2026-12-20 under the stricter check: all four SCs PASS.** Commit `99cdd07`, k6 v2.4.0, local stack only (`127.0.0.1:54322`, no hosted project). Seed: `pnpm run db:reset && pnpm run db:provision && pnpm run db:seed:scale` = 54,287 approved records in the `staging-scale` tenant. API: `scripts/live_api_server.py` with `LIVE_TENANT_SLUG=staging-scale`, `LIVE_USER_EMAIL=staging-owner@staging.example`, `LIVE_COMPETITORS` = the 20 `Staging Competitor NN`; worker `uv run --package worker worker` running. Command: `k6 run --summary-trend-stats "min,med,avg,p(90),p(95),p(99),max" --summary-export summary.json -e HANDOFF_PATH=<handoff.json> -e API_BASE_URL=http://127.0.0.1:8000 scripts/load/analysis.js` (exit 0). Latency p50 / p95 / p99 / max: dashboard **325.44 / 363.13 / 523.99 / 1108.80 ms** (SC-001 < 2 s **PASS**); six-company comparison **325.45 / 370.25 / 1114.27 / 1120.21 ms** (SC-002 < 2 s **PASS**); repeat reads **324.30 / 391.58 / 1039.06 / 1105.57 ms** (SC-003, 95% < 1 s **PASS**); first-time **1646.95 / 2608.48 / 2617.84 / 2620.18 ms** (SC-013, p95 and max < 5 s **PASS**). Error rate: `http_req_failed` **0.00%** (0 of 286 requests); `checks` **821/821**, including `cold: figures present at scale volume` on all 16 cold questions (ranks 7880..7895, distinct, non-zero) -- no cold answer was `computing`.
- [x] T088 Add the staging-scale seed — 20 competitors, ~50,000 approved records — to `supabase/seed.sql` behind a flag, per `quickstart.md` §Seed shape — **Ticked 2026-12-19 on evidence:** `supabase/seeds/staging_scale.sql` applied by `scripts/seed_scale.py` through one command, `pnpm run db:seed:scale`, after reset + provision. **Mechanism deviation recorded:** the staging seed is a separate opt-in file, not a branch inside `seed.sql`, because the reset runner does not interpret psql meta-commands (`seed.sql`'s own header records that a `\set` aborted it), so a psql `\if` flag cannot exist there; the intent (off by default, one command on) is kept. Applied counts: 21 companies, 420 products, 8,400 features, 26,040 prices, 504 market_share, 3,150 locations, 4,200 revenue, 8,400 reviews, 2,100 messaging, 210 headcount, 840 store_images, 2 fx_rates = **54,287 approved records**. The 26,040 prices are one per (product, currency, DAY) across the 31 days of Dec 2026 — `select count(distinct (product_id, currency, effective_from))` equals the row count — so no same-day duplicate inflates the headline without adding aggregate work. With the flag off `pnpm run db:verify` is unchanged: 61 files / 979 tests PASS.
- [x] T089 Tune the aggregates and the four candidate indexes named in `data-model.md` §4.1 — `(tenant_id, view_kind, filter_hash)`, `(tenant_id, stale_at) where stale_at is not null`, `(tenant_id, last_read_at)`, `(tenant_id, project_id) where project_id is not null` — plus `analysis_snapshot_deps (tenant_id, dimension, company_id)`, until SC-001 (dashboard < 2 s), SC-002 (six-company comparison < 2 s), SC-003 (95% of repeat readings < 1 s) and SC-013 (first-time question < 5 s) pass; record `computed_ms` percentiles and stop there rather than tuning further — **Ticked 2026-12-19 on evidence:** measured FIRST at the 54,287-record staging seed with the T087 run as baseline: all four SCs already pass, so no index or aggregate changed and **no migration was added** (0057 is not needed; the five indexes of §4.1 already exist at `0025:57/63/65/71` and `0026:59`). `computed_ms` from `analysis_snapshots`: comparison n=18 p50 **882 ms**, p95 **1211 ms**, p99 **1411 ms**, max 1461 ms; executive_dashboard n=1 **831 ms**; all n=19 p50 846 / p95 1196 / p99 1408 ms. k6 p95: dashboard 331.38 ms, comparison 330.61 ms, repeat 329.35 ms, cold 2.09 s. **2026-12-20:** the k6 cold figure came from the run under the earlier, permissive cold check (see T087), and is unconfirmed until k6 runs again under `b6033a5`. The `computed_ms` percentiles above come straight from `analysis_snapshots`, not from that check: 18 comparison computes finished in at most 1461 ms. They are what keep this tick standing for SC-013. **Re-measured 2026-12-20 with the T087 re-run under `b6033a5` (same seed, local stack, `99cdd07`): all four SCs PASS, still no tuning, no index or migration change.** `computed_ms` from `analysis_snapshots` for the `staging-scale` tenant: comparison n=18 (the warmed set, the cold probe, the 16 cold questions) p50 **1083 ms**, p95 **2190 ms**, p99 **2198 ms**, min 763 / max **2200 ms**; executive_dashboard n=1 **915 ms**; all n=19 p50 1081 / p95 2189 / p99 2198 ms. This is slower than the 2026-12-19 run (p95 1211 ms), but still under the 5 s bound. k6 p95: dashboard 363.13 ms, comparison 370.25 ms, repeat 391.58 ms, cold 2608.48 ms; full figures in T087.
- [x] T090 [P] Confirm Lighthouse dashboard LCP < 2.5 s and sign-in-to-dashboard < 3 s, per `frontend.md` §Performance (**depends on T001a**) — **PARTIAL 2026-12-19, left unticked:** Lighthouse (`npx lighthouse`, Chromium from the Playwright cache) on the authenticated dashboard against the live staging tenant: performance **87**, **LCP 0.7 s** (< 2.5 s), **CLS 0**, TBT 510 ms, FCP 0.7 s, speed index 1.6 s. Two limits: it ran on the `next dev` server, because a production `next start` cannot sign in (the E2E bypass is refused when `NODE_ENV=production`, `apps/web/src/lib/auth/server.ts:56`), and the dev server logged cross-origin blocks for its font/HMR resources, so the LCP is indicative rather than a production one; **sign-in to dashboard < 3 s is PARTIAL**: local GoTrue signs HS256 and the API accepts RS256 only, so the real sign-in path cannot run locally. No number is estimated. **Corrected and re-measured 2026-12-20, still PARTIAL (left unticked).** The reason given above for sign-in -- local GoTrue signs HS256 and the API accepts RS256 only -- was wrong after `db36e54` (A29, 2026-12-13): local GoTrue issues **ES256** tokens whose `kid` is in the local `/auth/v1/.well-known/jwks.json`, and the API accepts ES256 and RS256 from the key set it fetches at startup from `SUPABASE_URL`. **Sign-in to dashboard: 1523 ms and 1510 ms in two runs (< 3 s PASS)**, measured by `pnpm e2e:prod` (`scripts/prod_signin_e2e.mjs`, `apps/web/e2e-prod/signin.spec.ts`) on the local stack: the API started as shipped (`uvicorn api.main:create_app --factory`, `/readyz` 200, no injected keys), `next build` + `next start` (the E2E bypass cannot run there), and a real password sign-in through `POST /auth/sign-in` for the seeded `analyst@acme.example`. The figure runs from the sign-in request to the dashboard tiles being visible; the sign-in PAGE is not built yet, so its own render is not in it. 3/3 tests pass: signed out without a session, a forged token 401, and the signed-in dashboard. **Still open:** LCP was measured on `next dev` only; a Lighthouse run against this production build is what remains. **Ticked 2026-12-21 on evidence, both halves green.** (1) **Sign-in to dashboard < 3 s: PASS, 1.5-1.7 s** -- 1523, 1510, 1538 and 1664 ms in four `pnpm e2e:prod` runs (see above). (2) **Dashboard LCP < 2.5 s: PASS on the production build, signed in** -- `pnpm e2e:prod:lcp` (`apps/web/e2e-prod/lcp.spec.ts`, `scripts/prod_signin_e2e.mjs --lcp`): the API as shipped (`/readyz` 200, startup JWKS), the analysis worker (local database only), `next build` + `next start` (no E2E bypass), a real `POST /auth/sign-in` as the seeded `staging-owner@staging.example` of the `staging-scale` tenant (54,287 approved records; `pnpm run db:seed:scale`; the tile reads `Ours: 150`, against `Ours: 2` on `acme`, so this is that tenant's data), its session installed as cookies into a Chromium that Playwright starts with a debugging port, the snapshot warmed until the stale banner cleared, and Lighthouse 13.9.1 attached to that same browser (`--disable-storage-reset`); three runs per form factor, median asserted against 2500 ms. **Mobile (Lighthouse default, simulated slow 4G + 4x CPU): LCP 688 / 689 / 690 ms, median 689 ms**, FCP equal, CLS 0.000, TBT 7-19 ms, performance score 100; **desktop preset: 183 / 189 / 186 ms, median 186 ms**, CLS 0.000, TBT 0 ms, score 100. The LCP element is the `<h1>Executive dashboard` on mobile and a KPI tile value on desktop, 155 DOM nodes, so this is the rendered signed-in dashboard, not the signed-out page (that would put 'Sign in to see your dashboard.' in the slot). The same run on the small `acme` seed gave 691 ms mobile / 182 ms desktop. **Caveats, so the number is read correctly:** it is localhost with no CDN or network latency (mobile throttling is Lighthouse's simulation, not a real link); a server-rendered page's LCP is dominated by time to first byte (about 290 ms) and does not grow with the seed's volume, which sits behind a snapshot; and the sign-in PAGE is not built, so the sign-in figure runs from the sign-in request to the tiles being visible. **Two defects in this measurement were found and fixed before the figures above were taken, and are recorded here rather than hidden:** a first run measured the dashboard in its STALE state (the `Recomputing` banner as the largest element, no worker to refresh it), so the run now starts the worker and waits for the banner to clear; and the guard meant to reject a signed-out page read an audit id Lighthouse 13 removed (`largest-contentful-paint-element`), so it returned an empty label and checked nothing -- it now reads `lcp-breakdown-insight`, and refuses an empty label, the signed-out copy, the stale banner and a DOM under 100 nodes. **Follow-up (product owner, 2026-12-21):** the tick stands with the caveats above, but the final user-facing LCP is to be **re-measured once the real sign-in page ships**, from that page through to the dashboard, with `pnpm e2e:prod:lcp` extended to start at it.
- [x] T091 Promote both operations from `draft` to `stable` in the OpenAPI document, updating `contracts/openapi.foundation.json`, `contracts/stable.txt` and `contracts/CHANGELOG.md` in the **same** pull request, now that their tables and RLS exist — **Ticked 2026-12-17 on evidence:** both `/analysis` operations are `@contract("stable")`, in `contracts/stable.txt`, with the regenerated snapshot/client and the 2026-12-17 CHANGELOG freeze entry; `test_contract.py` 7 passed. The automated US9-US14 gate is the wave-4 record (`apps/api` 1488 passed / 4 skipped and pgTAP 61 files / 977 tests, T059's tick, merged as PR #7 `ce1a295`); **T095's manual V1-V15 walk is still open and is not part of this promotion gate** -- it verifies the whole spec, not the two operations' frozen shapes.
- [x] T092 [P] Regenerate `packages/api-client` from the frozen document and confirm the client-drift guard reports no diff (**depends on T001a**) — **Ticked 2026-12-17 on evidence:** `pnpm gen:client` from the frozen document (91 operations, 69 schemas); a second run leaves no diff; the `client-drift` job is `.github/workflows/ci.yml:243`, **its run pending CI**.
- [ ] T093 [P] Regenerate the ERD and RLS matrix into `docs/database/` so both new tables and their narrowed policy appear — **BLOCKED on P0.8 (2026-12-17):** there is nothing to regenerate — the generator was designed but never built (no `scripts/gen_schema_docs.py`, no `docs/database/`; design in `docs/design/p0-monorepo-and-ci.md` §274–313, the `schema-docs-drift` CI job at :205). It is built in its own PR after wave 5a, with the CI job; this task ticks when that PR merges
- [x] T094 [P] Raise the `api-contracts.md` correction for `/analysis/*` — marked `S` while `analysis_snapshots` did not exist — as a P3 entry-checklist item in `docs/open-items.md`, the same correction v1.1 applied to `/fx-rates` and `/platform/*` — **Ticked 2026-12-17 on evidence:** `docs/open-items.md` **C20** records the `/analysis/*` `S` marking correction as a P3 entry-checklist item, citing `api-contracts.md:137-139` and the v1.1 `/fx-rates`/`/platform/*` precedent.
- [ ] T095 Run every scenario in `quickstart.md` V1–V15 and tick its Definition of Done — **Walked 2026-12-17 against a fresh `pnpm db:reset` + `pnpm db:provision`, left UNTICKED: five scenarios are PARTIAL.** Run as the scenario-mapped suites on that stack (pgTAP 61 files / 979 tests PASS incl. `200`–`204`; the analysis API set 608 passed / 4 skipped — the four spec-009 project cases; worker 9 passed; Playwright 48 passed / 8 skipped `live-dashboard`) plus a scripted session for what no named test covers. **V1 PASS** pgTAP `200`/`203`, `test_cross_tenant_analysis.py`, the generated sweep; **V2 PASS** pgTAP `203`, `test_analysis_executive_contract.py` (Field Supervisor `role_not_permitted` 403, non-member refused), and the walk: a suspended tenant's member gets 423 `tenant_suspended` on both routes, no token 401; **V3 PASS** pgTAP `202`, `test_pending_and_archived_records_do_not_contribute`, `test_no_field_of_either_aggregate_moves_when_non_approved_records_appear`; **V4 PASS** `test_us9_scenario_1`–`7` and the eight `test_drillthrough_counts.py` cases (roll-up and per-company drill-through); **V5 PASS** `test_kpi_role_gating.py`, `test_executive_dashboard.py` US10 sc.1–3, `test_kpi_consistency.py`; **V6 PASS** pgTAP `201`, `test_an_approval_marks_only_the_consuming_snapshot_and_keeps_the_last_good_figure`; **V7 PARTIAL** — a stale figure answers with the old figures and `stale_since` (US10 sc.5, the invalidation test), but 'fresh within 60 s with no manual action' is met only with the test calling `handle_once`: no worker loop consumes `q_analysis` (T097); **V8 PASS** pgTAP `201`'s 500-row bulk approval (one message), double delivery, failed recompute keeps figures + `compute_error`, concurrent approvals collapse, dead-letter; **V9 PARTIAL** — the region filter and the canonical filter set move every figure and `project_id` changes the `filter_hash`, but the project filter itself is spec 009's (four skipped tests; FB-012); **V10 PASS** `test_comparison_limits.py`; **V11 PARTIAL** — granularity and mid-period refusals and the tenant-timezone period boundary (pgTAP `204`) pass, but an invalid timezone answers 422 `validation_failed` (`errors[timezone: invalid]`), not the `tenant_timezone_invalid` the scenario names (T098); **V12 PARTIAL** — the inline bound's mechanics pass (`test_inline_compute_timeout.py`), the 5 s cold request at 20 competitors / 50,000 records needs the T088 seed (wave 5b); **V13 PASS** Playwright `analysis.spec.ts`, `analysis-a11y.spec.ts` (axe, both screens × both themes × both locales), `analysis-visual.spec.ts`; **V14 NOT RUN** — needs T087/T088/T090 (wave 5b); **V15 PASS** `test_analysis_reads_write_no_audit_row`. The walk script was throwaway and is not committed — **V11 re-scored PASS 2026-12-19:** T098 amended the scenario to the shipped answer (`validation_failed`, field `timezone`), which is what the walk observed. Still unticked for V7, V9, V12 (PARTIAL) and V14 (not run) **V7 re-walked 2026-12-19: PASS** — with `worker.main.run` running as a separate process against a fresh `db:reset` + `db:provision`, a price was created and submitted by the analyst and approved by the owner through `POST /reviews/prices/{id}/transition`; the figure was fresh with a new `computed_at` **1.82 s** after the approving response (SC-006 < 60 s), no manual `handle_once`; T095 stays unticked for V9, V12 and V14. **V12 re-walked 2026-12-19: PASS** — at the 54,287-record staging seed the first-time question ran p95 2.09 s / max 2.11 s, inside the 5 s bound; the bound's `computing` mechanics stay covered by `test_inline_compute_timeout.py` (`test_comparison_limits.py` covers the limits, not the computing state). **V14 walked 2026-12-19: PARTIAL** — the four load figures PASS (dashboard p95 331.38 ms < 2 s, six-company comparison p95 330.61 ms < 2 s, repeat reads p95 329.35 ms with 95% < 1 s, first-time p95 2.09 s < 5 s), but the Lighthouse LCP (0.7 s) is dev-server-only and sign-in-to-dashboard is not measurable locally (HS256/RS256 seam), so the V14 DoD is not fully met. **V12 re-scored 2026-12-20: PARTIAL again** — its 2.09 s came from the k6 run under the earlier cold check, which also passed a `computing` answer with no figures, so it does not show figures within 5 s; `b6033a5` fixed the check but k6 has not run again (not installed on this machine). V14's first-time figure is unconfirmed for the same reason. T095 stays unticked for V9, V12 and V14. (**Correction 2026-12-20:** "not installed on this machine" was wrong; k6 v2.4.0 was installed but not on that shell's PATH.) **V12 re-walked 2026-12-20: PASS** -- the T087 re-run under `b6033a5` (local stack, `99cdd07`, 54,287-record seed) required figures on every first answer: 16/16 cold questions returned figures, p50 1646.95 / p95 2608.48 / p99 2617.84 / max 2620.18 ms, inside the 5 s bound; the bound's `computing` mechanics stay covered by `test_inline_compute_timeout.py`. **V14 2026-12-20: still PARTIAL** -- all four load SCs PASS in that run (SC-001 dashboard p95 363.13 ms, SC-002 comparison p95 370.25 ms, SC-003 repeat p95 391.58 ms, SC-013 first-time p95 2608.48 ms; 0% errors, 821/821 checks; full evidence in T087/T089), but the Lighthouse LCP is still dev-server-only and sign-in-to-dashboard is still not measurable locally (T090). T095 stays unticked for V9 and V14. **V14 2026-12-20: still PARTIAL** -- the 'not measurable locally (HS256/RS256 seam)' reason above is out of date: sign-in to dashboard is now measured on the production build at **~1.5 s** (1523 ms and 1510 ms; T090, `pnpm e2e:prod`); V14 waits only on a production-build Lighthouse LCP. T095 stays unticked for V9 and V14. **V14 re-scored 2026-12-21: PASS.** The two parts that kept it PARTIAL are measured on the production build (T090): Lighthouse LCP **689 ms mobile / 186 ms desktop** on the 54,287-record `staging-scale` tenant (< 2.5 s) and sign-in to dashboard **1.5-1.7 s** (< 3 s), alongside the four k6 load figures of 2026-12-20 (T087). **T095 stays unticked for V9 only** (the project filter, spec 009 / FB-012).
- [ ] T096 Run `/speckit-analyze` and resolve every CRITICAL, then `/speckit-converge` until it reports no unbuilt work — **Run 2026-12-17, left UNTICKED: converge did not converge.** `/speckit-analyze`: **0 CRITICAL**; HIGH — FR-027 has no running consumer (the worker has `handle_once` but no entrypoint/loop; P0.1's `src/worker/main.py` was never built); MEDIUM — the `P0020` slug drift (API `validation_failed` vs `sql-interface.md:272` `tenant_timezone_invalid`); LOW — FR-001/005/012/014/015/018–024/031 and SC-005/SC-007 are covered by their story tasks but not cited by id; the quickstart's Prerequisites still say `apps/web` is absent. `/speckit-converge`: `tasks_appended` — Phase 10, T097–T099. Spec 009 work stays handed off in FB-012 (T070–T075), not re-appended **Re-run 2026-12-20, left UNTICKED: still not converged.** `/speckit-analyze`: **0 CRITICAL, 0 HIGH**; the 2026-12-17 HIGH (FR-027) and MEDIUM (P0020) are resolved by T097/T098; this run's MEDIUM I1 (the MVP gate's `npm run`, line ~711) and LOW I2 (T006's superseded slug) and I3 (`plan.md` §111 `npm run`) were fixed in the same wave; LOW C1 (FR-005/010/012/014/015/018–025/031 covered by story tasks but never cited by id) is deferred to a later citation pass (user decision). `/speckit-converge`: **pending work, nothing appended** -- every remaining gap is already a task: T090 (production LCP + real sign-in; HIGH), T070–T072/T074/T075 (spec 009, FB-012; HIGH), T095 (V9, V14), T093 (P0.8). Coverage 52/52 FR/SC; 0 contradicts, 0 unrequested **Update 2026-12-21:** T090 is now ticked (production-build LCP and real sign-in, `pnpm e2e:prod:lcp` / `pnpm e2e:prod`), so it leaves the remaining-work list above; T096 stays UNTICKED: T070-T072/T074/T075 (spec 009), T095's V9 and T093 (P0.8) are still unbuilt, and this is not convergence.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: no dependencies
- **Phase 2 (Foundational)**: needs Phase 1 — **blocks every story**
- **Phases 3–8 (Stories)**: all need Phase 2. US9 and US10 are independent of each other; US11 needs
  US9 **or** US10 to have an aggregate to test; US12 needs the dependency rows US9/US10 register;
  US13 and US14 layer onto whichever screens exist
- **Phase 9 (Polish)**: needs the stories in scope

### Story Dependencies

| Story | Depends on | Notes |
|---|---|---|
| **US9** (P1) | Phase 2 | Independent. The MVP on its own |
| **US10** (P1) | Phase 2; shares aggregates with US9 for FR-017 | Independent of US9 for delivery; T043 asserts their consistency once both exist |
| **US11** (P1) | At least one of US9/US10 | Proves a property of the aggregates; it needs an aggregate to prove it about |
| **US12** (P2) | US9 and/or US10 registering dependency rows (T035) | Independently testable thereafter |
| **US13** (P2) | Phase 2; project scenarios additionally need spec `009` | The non-project filters need nothing extra |
| **US14** (P3) | The screens of US9/US10 | Verification layer over them |

### Within Each Story

Tests written and failing → database functions → API → screen. Never the reverse.

### Parallel Opportunities

- **Phase 1**: T002–T005 all parallel; T001a parallel with them, and it gates every screen task
- **Phase 2**: T008 parallel with T006/T007; T019–T022 all parallel once T009–T013 land
- **Phase 3**: T026–T029 parallel; T039 and T040 parallel with T038
- **Phase 4**: T041–T044 parallel; T051 parallel with T050
- **Phase 5**: T053–T058 **all** parallel — the whole story is parallelizable
- **Phase 6**: T060–T062 parallel
- **Phase 7**: T070–T072 parallel
- **Phase 8**: T078–T081 parallel
- **Phase 9**: T087, T090, T092, T093, T094 parallel
- **Across stories**: once Phase 2 is green, US9 and US10 can run on different writers in separate
  worktrees — but `supabase/migrations/` has **one** owner (Claude Code), so their migration tasks
  serialize even when their API and screen tasks do not

### Writer isolation (CLAUDE.md, Principle IX)

Never two writers in one worktree. `supabase/**`, `contracts/**` and shared manifests have no
implementer owner — Claude Code is the integration owner there. T030/T045/T063/T065 all touch
`supabase/migrations/` and are therefore sequential regardless of their phase.

---

## Parallel Example: User Story 11

```bash
# The entire story is tests; launch all six together:
Task: "Write supabase/tests/202_analysis_approved_only.sql"
Task: "Write supabase/tests/203_analysis_reader_set.sql"
Task: "Add the pending-state and archived-company seed to supabase/seed.sql"
Task: "Extend the cross-tenant sweep to both analysis routes"
Task: "Test the two approved-edit policies"
Task: "Test that a figure read writes no audit_log row"
```

---

## Implementation Strategy

### MVP (the three P1 stories)

1. Phase 1 → Phase 2 (blocking)
2. **US9** — the comparison. Stop and validate: this alone is a demonstrable product
3. **US10** — the dashboard, sharing US9's aggregates
4. **US11** — prove approved-only and the narrowed reader set
5. **Gate**: `pnpm run db:verify`, `uv run pytest apps/api` and `uv run pytest apps/worker` green; V1–V5 of `quickstart.md` pass

US9 + US10 + US11 is the Gate 3 obligation for traceability rows 17 and 18.

### Incremental delivery

1. Setup + Foundational → schema and isolation proven
2. US9 → comparison works → demo
3. US10 → dashboard works → demo (**MVP**)
4. US11 → the data-quality promise is proven, not asserted
5. US12 → figures stay true over time
6. US13 → filters and projects behave honestly
7. US14 → Arabic, direction and themes verified
8. Phase 9 → performance, contract promotion, docs

### Deferred by design

Nothing in R2 is here: no price-positioning detail, market-share or trend charts, no locations map,
no positioning map, no gap list, no SWOT or AI recommendations, no `analysis_insights`, no
`/insights/*`, no export or report. `/analysis/positioning-map` and `/analysis/gaps` stay `draft`
and unimplemented (D15).

---

## Notes

- **Migration numbers**: T001 records the slot. Migrations `0001`–`0014` are on `origin/main` and are
  **forward-only** — never edited, renamed or deleted; a correction is a new file
- `[P]` means different files and no dependency on incomplete work
- Tests are confirmed **failing** before their implementation task begins (Principle III)
- Commit after each task or logical group; every PR links this spec and carries an updated `tasks.md`
- **The R14 correction has landed** (2026-12-09, after `/speckit-analyze` flagged it CRITICAL). KPI
  item 8 is a route to spec `005`'s review queue carrying **no count**; new FR-016a bars every
  non-approved count from both screens; no exemption from Principle V is claimed. T052 is now the
  verification step, not the amendment
- **T064's enqueue test left a dead-lettered snapshot unrecoverable** (2026-12-12, forward-only
  migration `0044`, task T064b). The `newly_stale` gate enqueues only on a fresh-to-stale
  transition. A dead-lettered snapshot is stale already, so no approval ever reached it — and
  `0039`'s backstop excludes `compute_failed_at is not null` on purpose, while the read path
  enqueues only for an absent or computing snapshot, so **nothing in the system recomputed it
  again**. Not a missed 60-second target but an unbounded FR-025 breach, the same shape as the
  T017c correction below: a counter cannot defend a row nothing will act on. `0044` widens the gate
  to `newly_stale or failed` and clears the error columns when marking, which keeps the new
  condition self-limiting and re-arms the backstop. **Consequence to reconcile:** the error now
  leaves the figure on the next approval, before the retry resolves, which departs from FR-028 as
  worded. **Also found, and fixed OUTSIDE the migration series:** the production backstop is hourly, not five-minutely —
  `0039` reads `app.cron_backstop_schedule` once at migration time, so `alter database … set`
  reschedules nothing and `cron.job` still holds `0 * * * *`. **Delivered 2026-12-12:**
  `supabase/scripts/tighten_analysis_backstop.sql` is the production call the ADR's handoff
  prescribed — re-register directly at `*/5`, with the post-deploy check in the same output.
  **The two statements are not in conflict:** a migration replay still registers the hourly
  default, because `0039` is forward-only and reads the schedule once; the script is what
  moves a live database to `*/5`, and it has to be re-run after any `db:reset`. A local
  `cron.job` therefore still reads `0 * * * *` until someone runs it — measured again
  2026-12-12 — which is expected, not a regression.
  Measured while delivering: `alter database … set` on a custom parameter needs a parameter
  privilege Supabase's `postgres` does not hold, so the script records the GUC best-effort and
  the registered schedule is authoritative. See the ADR's handoff note.
- **The T017c register-before-read order has been corrected** (2026-12-12, forward-only migration
  `0043`, task T017f). T017c moved the snapshot and dependency registration ahead of the aggregate
  read and recorded that this closed the window an approval could slip through. It did not. Both run
  in **one transaction**, so the registered rows are invisible to every other session until it
  commits: an approval committing after the aggregate read and before that commit calls
  `app.invalidate_analysis_snapshots`, whose matcher joins `analysis_snapshots` to
  `analysis_snapshot_deps`, finds neither row, and bumps no `stale_gen`. The compute's
  `and s.stale_gen = v_gen` test then passed on an unmoved counter and cleared `stale_at` —
  publishing as **fresh** a payload that predated the approval, which FR-029's backstop can never
  recover because it sweeps only snapshots still marked stale. `stale_gen` was only ever able to
  defend a row an invalidation could **find**. `0043` clears `stale_at` only over a registration
  that was already committed and gained no new dependency row; otherwise the figures are stored,
  the snapshot stays stale and one pass is enqueued. **Consequence to reconcile:** a cold request
  now answers with figures labelled `state: stale` rather than `fresh`, which FR-030 still words as
  compute-inline-and-return — see the ADR's handoff note.
- **The T017a caller guard has been corrected** (2026-12-11, forward-only migration `0040`). T017a
  as written gated the guard on the presence of an identity — `when auth.uid() is not null` — and
  read the absent-identity branch as "the worker running as the service role". A null identity is
  also what the API produces for every request without a verifiable token
  (`apps/api/src/api/main.py` calls `request_connection(user_id=… if user else None)`, which sets no
  claims and still assumes the client role), so the guard was switched off on a path an end user
  could reach. Verified against the built schema: as `authenticated` with no claims,
  `app.analysis_compute` wrote a snapshot for a tenant the caller did not belong to,
  `app.analysis_touch_read` returned normally, and `audit.write` wrote a row into another tenant's
  audit trail attributing it to any user the caller named. The guard is now keyed on the caller's
  **role** — a role holding `BYPASSRLS` is the trusted worker and is exempt; every other caller must
  prove membership, so a client session with no identity is refused rather than exempted. The
  requirement is unchanged and now met more strictly: `analysis_compute` MUST itself reject a
  caller with no analysis role in `p_tenant_id`. `contracts/sql-interface.md` §5 rule 1 and
  `data-model.md` §7 carry the corrected wording; `supabase/tests/206_null_identity_guard.sql`
  holds the regression

## Phase 10: Convergence

- [x] T097 Run the `q_analysis` consumer unattended: the worker entrypoint/loop (`apps/worker/src/worker/main.py`, the P0.1 skeleton named in `docs/design/p0-monorepo-and-ci.md:52`) that calls `compute_analysis.handle_once` continuously, so a stale snapshot recomputes with no request and no manual call; prove SC-006's 60 seconds with the loop running, not with a test invoking the handler, per FR-027 / SC-006 (missing) — **Deferred 2026-12-19 (user decision):** built in its own focused PR from `main` after wave 5a merges; not part of wave 5a or 5b — **Ticked 2026-12-19 on evidence:** `apps/worker/src/worker/main.py` (`run`/`main`, the `worker` console script); `apps/worker/tests/integration/test_worker_loop.py` 10 tests -- SC-006 through the loop (approval to fresh), a backlog drained without idling, terminal failures leaving the loop alive, shutdown within `idle_sleep`, and reconnection after `pg_terminate_backend`; the worker suite is **19 passed**. The real V7 walk below measured **1.82 s** from the approving `POST /reviews/prices/{id}/transition` (the owner, a different reviewer) to a fresh figure.
- [x] T098 Reconcile the invalid-timezone refusal: `apps/api/src/api/problems.py` maps `P0020` to `validation_failed` (`errors[timezone: invalid]`), while `contracts/sql-interface.md:272` and `quickstart.md` V11 name `tenant_timezone_invalid` 422 - either add the slug to the catalogue and map `P0020` to it, or amend the contract and quickstart to the shipped answer, per FR-002a (contradicts) — **Ticked 2026-12-19 on evidence (user decision: keep the API, amend the wording; no new slug):** `contracts/sql-interface.md` §2 and the §9 map, `data-model.md` §3 and `quickstart.md` V11 now state that `P0020` is answered as `validation_failed` 422 with `errors: [{field: "timezone", code: "invalid"}]`, matching `problems.py` and `test_tenant_settings.py`; the pgTAP `200` assertion label follows
- [x] T099 Refresh `quickstart.md` Prerequisites/Setup: `apps/web` exists, and the commands are `pnpm run ...` not `npm run ...`, per Constitution C14 (partial) — **Ticked 2026-12-20 on evidence:** `quickstart.md` Prerequisites list `apps/web` as present (screen scenarios V13 and V14's Lighthouse); Setup and the Definition of Done use `pnpm run …` only (no `npm`), add `pnpm run db:provision` after the reset, scope pytest to `apps/api` and `apps/worker` (bare `uv run pytest` fails to collect), and include `pnpm test`
