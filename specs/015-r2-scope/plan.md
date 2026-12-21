# Implementation Plan: R2 Scope — MVP Completion

**Branch**: `015-r2-scope` | **Date**: 2026-12-14 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/015-r2-scope/spec.md`

**Phase**: P4 — MVP completion (Sun 7 Feb → Thu 18 Mar 2027, 30 working days) · **Gate 4 is R2**

## Summary

R2 completes what ADR 0008 and D15 moved out of R1. Almost all of it is **surface and depth over
data that R1 already holds**. The plan therefore adds little schema and reuses the hard machinery
R1 already proved.

The work is designed as ten slices, **S1–S10**, one per user story. At Gate 3 each slice becomes a
child spec (research R1). The technical approach, slice by slice:

- **S1 Pilot must-fix.** No code. GitHub issues labelled `must-fix`, each closed only by a PR with a
  proving test. Gate 4 is a mechanical query (R19).
- **S2 Analytical dashboards.**
  - Three new snapshot view kinds (price positioning, share and trends, locations) and a
    `custom` period on **spec 010's snapshot machinery**:
    `security invoker` aggregations over `v_approved_*`, the same compute, invalidation and
    hand-off (R2, R4).
  - The branch map uses MapLibre GL with PostGIS KNN for the nearest-competitor distance (R21, R22).
  - S2 owns the shared extensions that S3, S4, S5 and S7 reuse. That includes the single enum
    migration adding all **six** R2 view kinds: three for S2, `positioning_map` and `gaps` for S3,
    and `promotion_overlap` for S5.
- **S3 Positioning map and gaps.** Two of the six view kinds. The gap rule is the confirmed one (at most
  one competitor present) with deterministic five-equal-width price bands (R5).
- **S4 AI insights.**
  - The API builds the **fact pack as the caller**, through RLS. The worker only calls the adapter
    (purpose `insight`) and rejects any citation outside the pack (R6).
  - Versions are rows, and the AI original is immutable (R7).
  - Staleness is a join, not a stored flag (R8).
  - Read access covers four roles, enforced in the policy (R9).
- **S5 Sales and campaigns.** Frontend tabs over the R1 dimension routes, plus one approved-only
  promotion-overlap view (R10).
- **S6 Project workspace.** A contents endpoint whose queries run as the caller, so counts never
  leak. A catalogue test proves no policy reads `project_members` (R11).
- **S7 Report builder.** A closed section registry that renders the screens' own components on the
  R1 print route (R12).
- **S8 D15 items.** A history read model over the existing `record_history` and `record_reviews`
  (R13). The ownership-transfer UI over spec 001's operation, with an Owner-row lock against races
  (R15). The usage page takes its AI breakdown live from `ai_usage` (R17).
- **S9 AI tuning.** Versioned platform configuration, evaluation trials as worker jobs, and
  apply/revert without a deploy. Tenant control is unchanged (R18).
- **S10 Scheduled reports.** The A11 decision is recorded. The build is designed only to cost
  depth, and happens only if A11 = R2 (R14).

## Technical Context

**Language/Version**: SQL and PL/pgSQL on Postgres 17 for every aggregate, policy and function.
Python 3.15 (3.14 floor) for `apps/api`, `apps/worker` and `packages/py-core`. TypeScript
`strict` on Next.js **16.5.x** / React **19.3** for `apps/web`, which is now scaffolded (D54, D55).

**Primary Dependencies**: Supabase Postgres 17 with PostGIS (KNN), `pgmq` and `pg_cron`; FastAPI,
Pydantic v2, asyncpg; the provider adapter in `packages/py-core/llm/` (purpose `insight`); the P2.6
evaluation harness. On the frontend: next-intl 4.17.x, Tailwind v4, shadcn/ui, and **MapLibre GL**
with the RTL text plugin (R22). The **chart library is Recharts** (`recharts@3.11.3`): C13, reopened by R3, was closed
on 21 Dec by **D58** (ADR 0015) — a second recorded exception, ECharts remaining the architecture
default. Chart tasks in S2–S4 are unblocked.
Versions are confirmed against the registry before the lockfile changes (A24).

**Storage**: Supabase Postgres (`eu-central-1`). It gets two new tenant tables
(`analysis_insights`, `analysis_insight_citations`), two platform tables (`ai_config_versions`,
`ai_eval_runs`), enum additions, and conditional column changes (`data-model.md` §7). No new
bucket. The PDF output uses the R1 `exports` bucket.

**Testing**: pgTAP for every new function, policy and invariant (`contracts/sql-interface.md`,
"pgTAP files"), authored by Claude Code and never delegated. pytest for routes, the role matrix,
the cross-tenant sweep, and fact-pack citation validation against recorded provider responses.
Vitest for components. Playwright per route in `en` and `ar`, with dark × light × LTR × RTL visual
regression. axe-core. k6 `analysis-r2` for SC-002. The evaluation harness for S9 trials.

**Target Platform**: Bunny Magic Containers, Frankfurt (`web`, `api`, `worker`); Supabase
`eu-central-1`; Bunny CDN.

**Project Type**: Web application across all three deployables.

**Performance Goals**: Each R2 view under 2 s p95 at 20 competitors and 50,000 approved records
(SC-002). Cached analysis reads p95 under 800 ms. Dashboard LCP under 2.5 s. An approval reflected
in dependent figures within 60 s (inherited from spec 010).

**Constraints**:
- Tenant isolation (Principle I); approved-only (Principle V).
- AI retrieval as the caller, with citations and labelling (Principle V).
- Field Supervisors excluded from analysis surfaces (FR-009).
- Project membership never widens access (D25).
- Forward-only migrations.
- Tenant AI control frozen at its R1 scope (FR-046).
- The P4 calendar is exposed to Ramadan hours and Eid (A22, R19). Slices are protected P1 → P3.

**Scale/Scope**: 10 slices · 48 FRs · 4 new tables · 3 enum types extended plus 2 new · ~6
aggregation functions · 4 insight functions · 3 read models · 1 platform apply function · ~30
HTTP operations (new or promoted from draft) · ~18 routes · 2 new worker jobs (`ai_insight`,
`ai_eval_trial`) plus 1 conditional (scheduled reports).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-checked after Phase 1 design; the table records the
post-design result.*

| Principle | How this feature complies | Verdict |
|---|---|---|
| **I. Tenant Isolation** | Both new tenant tables carry `tenant_id NOT NULL`, `UNIQUE (tenant_id, id)`, composite FKs, the immutability trigger and four named policies. Every new function takes `tenant_id` explicitly for the service-role path. The platform tables have no `tenant_id` and no grant to `authenticated`, like `platform_admins`. A cross-tenant pgTAP check covers every new function, and the pytest sweep covers every new route. | PASS |
| **II. Spec-Driven** | Spec, clarification (4 answers), then this plan. The split into child specs at Gate 3 is designed in (R1). | PASS |
| **III. Test-First** | pgTAP for each function and policy is written first and failing. Recorded-response provider tests come before the insight worker. k6 scenarios come before tuning. | PASS |
| **IV. Bilingual and RTL** | `ui-contract.md` obligations 1–4 apply to every route. Mirrored charts, the RTL map text plugin, and RTL PDFs from the existing print route. E2E in `en` and `ar`. | PASS |
| **V. Provenance and Human-in-the-Loop AI** | Approved-only in every aggregation, proven per kind. Insights are built from approved aggregates **as the caller**, every item cited, citations confined to the fact pack, the AI-generated label everywhere, and the human-edited mark and original kept. Generation is refused, never downgraded, when AI is disabled or capped. Every LLM call goes through the one adapter. | PASS |
| **VI. Security and Privacy** | Three authorization layers on every route: the server-side page check, `require_role`, and RLS that names its roles. No credential appears in any new response. Platform routes use the service role with per-call audit. Scheduled-report recipients are member ids, so no address outside the tenant can be stored. Residency is unchanged. | PASS |
| **VII. Simplicity** | It reuses spec 010's snapshots, R1's print route, R1's dimension routes, `record_history` and spec 001's transfer. There is no new infrastructure and no new deployable. One chart library, not two (R3). The must-fix register is issues, not a new system. | PASS |
| **VIII. Observable and Recoverable** | Insights and trials are jobs with visible status and retry. Migrations are forward-only, with conditional changes as new files. Configuration apply and revert are audited and reversible. | PASS |
| **IX. Accountable AI-Assisted Implementation** | Claude Code writes the migrations, policies, definer functions (`insight_complete`, `ai_config_apply`, transfer lock), the insight prompt and adapter wiring, and all pgTAP. Qwen Code writes the endpoint bodies behind the frozen contracts. GLM-5.3 writes the screens from the approved designs. Nemotron writes test bodies, the reference seed and translations. `/sparc:reviewer` reviews, then Claude Code, then CI. | PASS |
| **X. Scope and Approval Integrity** | Scope is the approved R2 list and nothing more. FS is excluded from analysis. No self-approval path is touched. Project membership is filter-only, proven by test. The PSA reads AI usage metadata, never tenant business data. | PASS |

**Result**: No violations. Four items go to Complexity Tracking for traceability.

## Project Structure

### Documentation (this feature)

```text
specs/015-r2-scope/
├── plan.md              # this file
├── research.md          # Phase 0: decisions R1–R22
├── data-model.md        # Phase 1
├── quickstart.md        # Phase 1: per-slice validation
├── contracts/           # Phase 1: README, http-api, sql-interface, ui-contract
├── checklists/
│   └── requirements.md  # spec-quality checklist
└── tasks.md             # Phase 2 (/speckit-tasks; not created here)
```

### Source Code (repository root)

```text
supabase/
├── migrations/      # R2 sets, after R1's: analysis enum additions → R2 aggregations + compute
│                    #   registration + dep pairs → insights tables, functions, triggers →
│                    #   record_timeline / usage_month → transfer lock → platform AI config
│                    #   tables + apply → (conditional) report_schedules recipients
└── tests/           # pgTAP per contracts/sql-interface.md

packages/py-core/src/py_core/
├── domain/analysis.py        # extends filter canonicalisation: custom period, view_options
├── domain/insights.py        # fact-pack builder, output schema, citation validation
├── domain/report_sections.py # closed section registry
├── llm/prompts/insight_*.py  # versioned prompts (Claude Code)
└── repositories/             # insights, usage, ai_config

apps/api/src/api/routers/
├── analysis.py      # + price-positioning, market-share, trends, locations, positioning-map,
│                    #   gaps, promotion-overlap
├── insights.py      # new
├── projects.py      # + contents, members, restore
├── reports.py       # + sections registry
├── history.py       # /{dimension}/{id}/history
├── usage.py         # new: /usage/monthly
└── platform/ai_config.py, platform/ai_usage.py   # + versions, trials, apply, revert, usage detail

apps/worker/src/worker/jobs/
├── compute_analysis.py   # registers the new view kinds (no new consumer)
├── ai_insight.py         # new
└── ai_eval_trial.py      # new

apps/web/
├── app/[locale]/app/analysis/{price-positioning,share-trends,locations,positioning-map,gaps,promotions}/
├── app/[locale]/app/{insights,projects/[id],reports/{new,[id]},admin/usage}/
├── app/[locale]/platform/{ai-usage,ai-config/versions}/
├── src/components/{analysis,maps,insights,reports,projects,admin}/
├── src/lib/{analysis,api}/          # filter bar state, typed client calls
├── messages/{en,ar}.json            # every new string
└── e2e/                             # Playwright per route, en + ar

tests/perf/analysis-r2.js            # k6, one scenario per R2 view kind (SC-002)
```

**Structure Decision**: This uses the monorepo layout spec 001 established, with no new top-level
directory. Database work is in `supabase/` (Claude Code only). Domain logic shared by the API and
the worker lives in `packages/py-core`, so the fact pack and section registry each have one
implementation.

## Complexity Tracking

> No Constitution Check violations. Four items are recorded for traceability.

| Item | Why needed | Handling / simpler alternative rejected because |
|---|---|---|
| **C13 reopened: chart library** (R3) | C13 confined Recharts to spec 010 and said a second spec wanting it reopens the conflict | It is raised as a product-owner decision with a recommendation: Recharts project-wide. Chart tasks in S2–S4 are blocked until it is answered; their database, API and worker work is not. Adding ECharts beside Recharts was rejected as two libraries with two RTL wrappers **Resolved 21 Dec: D58, ADR 0015** — Recharts for spec 015 as a second exception; not project-wide |
| **Insight select policy names four roles** (R9) | `app.is_member` admits Field Supervisors, and FR-009 excludes them | This is the same documented departure from house rule 5 as spec 010 R7. FastAPI-only enforcement was rejected because the database would then serve the row (Principle VI) |
| **Platform tables without `tenant_id`** (`ai_config_versions`, `ai_eval_runs`) | Configuration and evaluation are platform-wide, with no tenant | They follow `platform_admins`: RLS on, deny-all policies, service role only, audited. A nullable `tenant_id` was rejected; Principle I forbids it (D37 reasoning) |
| **Document conflicts the integration owner must fix** | `database.md` §6 lists four AI purposes against `ai.md`'s five (R18). `api-contracts.md` lists insight read at Analyst against the clarified Viewer (R20). `api-contracts.md` marks the R2 analysis routes `S` before their functions exist | Edits to `docs/architecture/**` are Claude Code's alone (Principle IX). They are made in the PR of the slice that relies on them (S9, S4, S2), not silently assumed |

**Upstream dependencies.** Specs `002`, `003`, `006`–`009` and `011`–`014` are not yet written.
This plan depends only on what their traceability rows commit them to deliver (`data-model.md` §1).
Where a slice starts before its dependency lands, the dependency becomes a prerequisite task in
that slice. This is the pattern specs 004 and 010 used.
