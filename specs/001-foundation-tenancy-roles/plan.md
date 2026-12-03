# Implementation Plan: Foundation — Tenancy, Roles, Regions and Assignment Scope

**Branch**: `001-foundation-tenancy-roles` | **Date**: 2026-12-03 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/001-foundation-tenancy-roles/spec.md`

**Phase**: P0 (Thu 3 Dec → Sun 13 Dec 2026, Gate 0 Thu 17 Dec) and P1 (Sun 20 → Thu 31 Dec 2026)
**Work packages**: P0.3, P0.4, P0.5, P0.6, P0.9, P0.10 · P1.2, P1.3, part of P1.8
**Constitution**: 1.4.0 (ratified 2026-12-02) · **Design of record**: `docs/design/p0-*.md` (D35)

---

## Summary

Build the tenant boundary first, prove it mechanically, and put the six-role model and region
assignment scope on top of it — in the database, in the API, and in a frozen contract — before any
feature stores a customer record.

The technical approach is the design already approved as D35, extended by six decisions this plan
had to make because the specification asks for four things the design of record does not yet cover:
an operator-side security log for refused probes, a quantified failed-sign-in limit, personal-data
erasure that leaves the audit trail intact, and withdrawal of region scope when a Field Supervisor
is re-roled. Research resolved all four, and found two external constraints that change the plan:
**the Supabase hook that could have enforced the sign-in limit is Teams/Enterprise only**, and
**breach-password checking requires the Pro plan** — so the limit moves into the API and production
must be on Pro. Both are written up in [research.md](./research.md) with the decisions they force.

Delivered here: twelve forward-only migrations plus three additions, nine authorization helpers,
the four-policy RLS baseline with catalogue-driven coverage tests, the FastAPI authorization
pipeline, the frozen foundation OpenAPI document, and working endpoints for everything the six
user stories assert. Not delivered here: the invitation workflow and its emails (spec `002`), any
screen (specs `002` and `003`), and the Phase 0 enabling work — scaffold, CI, design tokens,
generated schema docs, repository hygiene — which has no user-visible behaviour and is tracked in
`docs/phase-0-execution-checklist.md`.

## Technical Context

**Language/Version**: Python 3.15 (`requires-python = ">=3.14,<3.16"`; fall back to 3.14 for the
whole repository if any of `pydantic-core`, `asyncpg`, `cryptography`, `PyJWT`, `orjson`,
`greenlet` lacks a 3.15 wheel — the decision rule is `p0-monorepo-and-ci.md` §4, and the check runs
as scaffold work outside this spec) · TypeScript 5.x `strict` for the generated client only

**Primary Dependencies**: FastAPI · Pydantic v2 · SQLAlchemy 2 async + asyncpg
(`statement_cache_size=0` behind Supavisor transaction mode) · PyJWT with JWKS verification · uv ·
Ruff · mypy `--strict`. No new runtime dependency is introduced by this feature.

**Storage**: Supabase Postgres 17, `eu-central-1` — PostGIS, pg_trgm, pgtap, pg_cron. RLS on every
table in `public`, exactly four named policies each. Forward-only migrations in
`supabase/migrations/`. **Data API disabled** (exposed schemas: none, D41); `anon` holds no
privilege in `public`.

**Testing**: pgTAP (schema, grants, RLS, helpers, triggers, concurrency) · pytest + pytest-asyncio
(pipeline, role matrix, scope, cross-tenant sweep, throttle) · Schemathesis (contract smoke) ·
Playwright wired but carrying no specs for this feature — see Constitution Check deviation 3.

**Target Platform**: Docker images on Bunny Magic Containers Frankfurt; `api` is the only deployable
this feature touches (`worker` and `web` receive nothing but the generated client).

**Project Type**: Multi-tenant web service — monorepo, three deployables. This feature is
database + API only.

**Performance Goals**: SC-010 — sign-in to the tenant home view under 3 s on a normal connection.
Authorization adds two indexed reads per request: a primary-key hit on
`memberships (user_id, tenant_id)` and, for Field Supervisors only, one partial-index read of
`user_assignments`. Target p95 under 25 ms for `active_tenant()` against the local stack.

**Constraints**: No membership or role in a JWT claim (D19) · no cache on the authorization path in
P0/P1 (research RD-05) · one refusal path, so a cross-tenant identifier and an unknown identifier
cannot be told apart by body, status or timing (FR-003, FR-049) · region hierarchy at most 8 levels
· `Idempotency-Key` accepted and ignored until P2 · no new infrastructure: rate-limit counters live
in Postgres, not in Redis (Principle VII).

**Scale/Scope**: Pilot scale — single-digit tenants, tens of members each, region trees of a few
hundred nodes. 11 tables (8 from the design of record + 3 added here), 9 authorization helpers, 11
trigger functions (4 generic, 7 specific), 6 security-definer write paths, 26 `stable` operations of
which 21 are implemented here and 5 return `501` until spec `002`, 17 pgTAP files, 13 pytest suites.

## Constitution Check

*GATE: evaluated before Phase 0 research, re-evaluated after Phase 1 design. Both runs below.*

| # | Principle | Initial | Post-design | Evidence in this plan |
|---|---|---|---|---|
| I | Tenant Isolation (NON-NEGOTIABLE) | PASS | **PASS with 2 recorded deviations** | `data-model.md` §1 house rules; every tenant table carries `tenant_id NOT NULL`, composite unique key, immutability trigger, four policies, leading tenant index. Two new tables are deliberately not tenant-owned — Complexity Tracking 1 and 2 |
| II | Spec-Driven Development | PASS | PASS | This plan is step 3 of the chain; `/speckit-tasks` follows. Scope changes go to `spec.md` first |
| III | Test-First Quality Gates | PASS | **PASS with 1 recorded deviation** | `quickstart.md` §3 lists every suite and the order it is written in. E2E for these stories arrives with spec `003` — Complexity Tracking 3 |
| IV | Bilingual and RTL by Default | PASS | PASS | `regions.name_en` and `name_ar` both required; `Accept-Language` drives problem-detail text and is never an authorization input; one bilingual template for Supabase-sent auth mail (D42) |
| V | Data Provenance and Human-in-the-Loop AI | N/A | N/A | This feature stores no market data and makes no LLM call. `review_state` and `v_approved_*` are P2 |
| VI | Security and Privacy by Design | PASS | **PASS with 1 recorded deviation** | Three enforcement layers; `api_user` least privilege; append-only audit enforced three ways; invitation token hashed and never selectable. Password sign-in now traverses the API — Complexity Tracking 4 |
| VII | Simplicity | PASS | PASS | No new infrastructure. Two Postgres tables instead of a cache or a rate-limit service |
| VIII | Observable and Recoverable | PASS | PASS | Forward-only migrations with the manifest guard; JSON logs carrying `request_id`, `tenant_id`, `user_id`; no down-migration |
| IX | Accountable AI-Assisted Implementation | PASS | PASS | §Authorship below. Migrations, RLS, security-definer functions, the authorization layer, secret handling and the whole pgTAP suite are Claude Code's and are never delegated |
| X | Scope and Approval Integrity | PASS | PASS | Five membership values plus the platform-admin row (D36); `app.has_role(tenant, roles[])` with an explicit array, never an ordinal comparison; Field Supervisor scope at API **and** RLS; no policy consults `project_members` |

**Gate result: PASS.** Four deviations are recorded in Complexity Tracking with their
justifications; none weakens a principle, and three of the four make an unstated rule explicit.

Six decisions and two external constraints needed registry identifiers and product-owner handling.
`docs/open-items.md` is the authoritative registry and the only place that may mint them. **A23 and
C12 were approved by the product owner on 2026-12-03 and are now recorded there**; D48–D53 remain
**proposed**, taking the next free numbers after D47:

| Proposed | What | Needs |
|---|---|---|
| **D48** | Password and magic-link sign-in are proxied through the API so the failed-attempt limits of FR-021/021a/021b/021c can exist at all | Decision record + amend `p0-auth-and-contract.md` §2, §4, §6 |
| **D49** | `security_events` is a separate operator-side table, never a tenant audit row (FR-046–049) | Decision record + a line in `security.md` §6 |
| **D50** | `actor_id` on both audit tables becomes `ON DELETE RESTRICT`, so erasure can never collapse two people into one anonymous actor (FR-045) | Decision record + amend `p0-core-schema.md` §8 |
| **D51** | Four membership and assignment integrity triggers that the design of record does not carry: assignment withdrawal on re-role, assignment-requires-supervisor, platform-admin-is-not-a-member, region cycle and depth | Decision record + amend `p0-foundation-tables.md` §3, §6, §7 |
| **D52** | No cache on the authorization path in P0/P1; `active_tenant()` reads the database every request | Decision record (narrows the option in `multi-tenancy.md` §3) |
| **D53** | Five problem slugs added to the frozen catalogue before it freezes | Decision record + amend `p0-auth-and-contract.md` §4 |
| **A23** | **Production on the Pro plan**, leaked-password protection enabled, and a breached password verified as refused on all three password-setting paths. **APPROVED by the product owner 2026-12-03.** No product-side breach checker. Dev stays Free, so Gate 0 evidence for FR-017 covers minimum length only | **Done** — recorded in `open-items.md` §3, §4, §6 and as a **blocking** Gate 3 / R1 exit criterion and customer-pilot precondition in `roadmap.md` §3, §5 |
| **C12** | `implementation-plan.md` §8 allocated dev and prod to the two Free slots and Pro to staging, which leaves FR-017 unmet where real credentials live. **APPROVED by the product owner 2026-12-03** | **Done** — §8 corrected; spec `001` carries FR-017, FR-017a and SC-015 |

## Project Structure

### Documentation (this feature)

```text
specs/001-foundation-tenancy-roles/
├── plan.md              # This file
├── spec.md              # The approved specification
├── research.md          # Phase 0 output — eight decisions, two external constraints
├── data-model.md        # Phase 1 output — entities, constraints, triggers, state transitions
├── quickstart.md        # Phase 1 output — how to run and prove the feature
├── contracts/           # Phase 1 output — the interface contracts this feature must satisfy
│   ├── README.md
│   ├── http-api.md      # Operations, stability, roles, problem catalogue
│   └── sql-interface.md # Helper and function signatures, triggers, grants, error codes
├── checklists/
│   └── requirements.md  # Specification quality checklist (already passing)
└── tasks.md             # Phase 2 output — NOT created by /speckit-plan
```

**Do not confuse `specs/001-foundation-tenancy-roles/contracts/` with the repository's top-level
`contracts/`.** This folder holds the design contract — what the implementation must satisfy. The
top-level folder holds `openapi.foundation.json`, the generated Gate 0 artifact, and
`contracts/stable.txt` and `contracts/CHANGELOG.md` alongside it.

### Source Code (repository root)

```text
supabase/
├── migrations/                      # forward-only; logical order fixed in data-model.md §2
│   ├── ..._foundation_schemas_extensions.sql
│   ├── ..._foundation_enums.sql
│   ├── ..._foundation_trigger_functions.sql
│   ├── ..._foundation_authz_helpers.sql
│   ├── ..._foundation_audit.sql
│   ├── ..._foundation_tenants.sql
│   ├── ..._foundation_profiles.sql
│   ├── ..._foundation_memberships.sql
│   ├── ..._foundation_platform_admins.sql
│   ├── ..._foundation_invitations.sql
│   ├── ..._foundation_regions.sql
│   ├── ..._foundation_user_assignments.sql
│   ├── ..._foundation_security_events.sql      # new, research RD-02
│   └── ..._foundation_auth_throttle.sql        # new, RD-01 — two tables
├── tests/                           # pgTAP, 16 files — quickstart.md §3.1
├── scripts/
│   ├── create_api_user.sql          # P0.9, run once per project
│   └── bootstrap_platform_admin.sql # P0.10, run once per project
├── seed.sql                         # 2 tenants + 1 suspended, one user per role
└── config.toml                      # local mirror of the hosted auth settings

apps/api/src/api/
├── main.py                          # app factory, middleware order, router registration
├── problems.py                      # RFC 9457 catalogue — contracts/http-api.md §4
├── deps/
│   ├── current_user.py              # JWKS verification, identity only
│   ├── active_tenant.py             # X-Tenant-Id → TenantContext, database read per request
│   ├── require_role.py              # explicit role arrays, never ordinal
│   └── require_scope.py             # region scope for the target entity
├── security/
│   ├── throttle.py                  # per-address and per-origin counters (FR-021, 021b)
│   └── security_events.py           # post-response writer (FR-046–049)
└── routers/
    ├── health.py  me.py  tenant.py  members.py
    ├── regions.py  assignments.py  audit.py
    ├── auth.py                      # sign-in, magic-link, password-reset proxy (D48)
    └── invitations.py               # frozen shape, 501 until spec 002

packages/py-core/
├── domain/audit_actions.py          # the closed action registry
├── domain/roles.py                  # the five membership roles and the matrix cells
├── services/                        # membership, region, assignment, audit services
└── repositories/                    # tenant-scoped queries only

apps/api/tests/                      # pytest — quickstart.md §3.2
contracts/                           # openapi.foundation.json, stable.txt, CHANGELOG.md
```

**Structure Decision**: The monorepo layout of constitution §Technology Constraints, unchanged.
This feature writes only in `supabase/`, `apps/api/`, `packages/py-core/` and `contracts/`. It
creates no new workspace package and adds no top-level folder beyond the `contracts/` the design of
record already introduced. `apps/web` receives the regenerated `packages/api-client` and nothing
else.

## Phase sequencing and the critical path

The order is forced by two facts: an endpoint may only be frozen once its tables and RLS exist, and
every policy in a table's migration must be able to call a helper that already exists.

| Step | Work | Depends on | Phase |
|---|---|---|---|
| 1 | Migrations 1–5: schemas, extensions, privilege baseline, enums, generic triggers, helpers, audit | scaffold (P0.1) | P0 |
| 2 | Migrations 6–12: the eight foundation tables with their policies, triggers and grants | 1 | P0 |
| 3 | Migrations 13–14: `security_events`, `auth_throttle`, `auth_throttle_pairs` | 1 | P0 |
| 4 | pgTAP suite, all 16 files, green from an empty database | 2, 3 | P0 |
| 5 | `create_api_user.sql`, `bootstrap_platform_admin.sql` + their assertions (P0.9, P0.10) | 2 | P0 |
| 6 | Auth configuration in dev, Resend wiring, the bilingual template (P0.5) | — | P0 |
| 7 | FastAPI pipeline: `current_user`, `active_tenant`, `require_role`, `require_scope`, problems, throttle, security-event writer | 2 | P0 → P1.2 |
| 8 | OpenAPI document, stability tagging, the freeze into `contracts/`, client generation (P0.6) | 2, 7 | P0 |
| 9 | Handlers: me, tenant, members, regions, assignments, audit-log, auth proxy (P1.3) | 7, 8 | P1 |
| 10 | pytest suites: pipeline, role matrix, scope, cross-tenant sweep, throttle, erasure (P1.8) | 9 | P1 |

**The critical path is 1 → 2 → 4 → 8.** Gate 0 needs migrations applying clean from scratch, pgTAP
green, Supabase advisors clean, the email test, and the frozen contract. Step 9 is P1 work and is
not a Gate 0 item; step 7 straddles the gate because the pipeline tests are the first mechanical
proof that a missing `X-Tenant-Id` never resolves to a default.

## Authorship (Principle IX)

| Scope | Writer | Why |
|---|---|---|
| `supabase/**` — every migration, policy, trigger, security-definer function, the whole pgTAP suite, both bootstrap scripts | **Claude Code** | Principle IX never-delegate list; pgTAP is the proof of isolation, not an ordinary test layer |
| `apps/api/src/api/deps/**`, `security/**`, `problems.py`, `main.py` middleware order | **Claude Code** | The authentication, authorization and scope layers |
| `apps/api/src/api/routers/**` bodies behind the fixed contract and schema | Qwen Code | Endpoint bodies with the interface already decided |
| `packages/py-core/services/**`, `repositories/**` | Qwen Code, reviewed against `contracts/sql-interface.md` | Business rules behind a fixed interface |
| `apps/api/tests/**`, `supabase/seed.sql`, fixtures | Nemotron 3.5 Super VL | Tests, fixtures, seeds |
| `contracts/**`, `.github/**`, `docs/architecture/**`, shared manifests | **Claude Code** (integration owner) | No implementer owner |

Every delegated diff passes `/sparc:reviewer`, then Claude Code's review against this plan, then CI
(D45). Each writer works in its own worktree with a non-overlapping file scope.

## Complexity Tracking

> Four deviations from the constitution or from the design of record, each justified.

| Violation | Why Needed | Simpler Alternative Rejected Because |
|-----------|------------|-------------------------------------|
| **1. Three tables in `public` without `tenant_id`**: `security_events`, `auth_throttle` and `auth_throttle_pairs`, against Principle I's "every tenant-owned table MUST have a non-null `tenant_id`" | Neither is tenant-owned. `security_events` records a refused probe *against* a tenant and must never be visible to that tenant (FR-048), so a `tenant_id` column would invite exactly the RLS policy FR-048 forbids. the two throttle tables count attempts for an email address that may belong to no account and to no tenant | A `tenant_id` on any of them would make them tenant-owned data with a membership-based read policy — which is the defect, not the fix. All three keep RLS enabled, four named policies, and a read restricted to `app.is_platform_admin()`; the catalogue test gains a named **seven**-row allow-list so an eighth untenanted table cannot appear unnoticed |
| **2. `security_events.target_tenant_id` carries no foreign key**, against Principle I's composite-reference rule | A probe at a tenant identifier that **does not exist** must still be recorded (FR-047 with FR-010). A foreign key would reject precisely the most interesting row | Recording only probes at real tenants would lose the enumeration attempts, which are the ones worth seeing. The column is named `target_tenant_id`, not `tenant_id`, so no reader and no catalogue test mistakes it for ownership |
| **3. This feature's acceptance scenarios are proven at the API and SQL layers, not in Playwright**, against the Definition of Done's "acceptance scenarios pass in E2E tests (EN and AR)" | The feature ships no screen: the shell and the administration screens are specs `003` and `002`. There is no UI to drive | Writing throwaway Playwright specs against a UI that does not exist yet would prove nothing. Playwright is wired in P0 and the EN/AR journeys for US1–US6 land with spec `003`; `quickstart.md` §3.4 names each scenario and the spec that will carry it, so the debt is explicit and tracked rather than forgotten |
| **4. Password and magic-link sign-in traverse the API** (D48), departing from `p0-auth-and-contract.md` §2, where the browser authenticates against Supabase directly | FR-021/021a/021b/021c require 10 failures per address per hour, an escalating delay after the fifth, a separate per-origin cap and a refusal that does not disclose account existence. The only in-Supabase mechanism that can count failed password attempts is the Password Verification Attempt hook, which is **Teams/Enterprise only**; this project runs Free and Pro. Supabase's own limits are keyed on IP or on a 60-second per-user cooldown and cannot express the requirement | Three alternatives were rejected in research RD-01: the hook (wrong plan tier, and blind to addresses with no account), a Teams upgrade (large recurring cost for one hook), and accepting Supabase's defaults (does not meet an approved requirement). The proxy adds three operations to a contract that has not frozen yet, keeps counters in one Postgres table, and never stores or logs a password |

## What this plan does not decide

- **Alert thresholds, routing and retention for `security_events`** — deferred to spec `014` by the
  specification's own clarification. This plan guarantees the signal exists and is complete at the
  moment of refusal.
- **Whether and when erasure must be offered, and under which law** — conflict **C9** / action
  **A4**, open, and the gate before customer data is loaded. The capability is built here so the
  audit design cannot foreclose it.
- **Whether `Sb-Forwarded-For` is enabled so Supabase's own per-IP limits still see the real client
  after the proxy lands** — research RD-01 records it as a P1 refinement, because enabling it
  requires a secret API key on the sign-in call and that touches the service-role confinement rule.
- **The scaffold, CI, design tokens, generated schema documentation and repository hygiene** — no
  user-visible behaviour, tracked in `docs/phase-0-execution-checklist.md`.
