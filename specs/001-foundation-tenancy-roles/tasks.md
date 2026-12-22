---

description: "Task list for 001-foundation-tenancy-roles"
---

# Tasks: Foundation — Tenancy, Roles, Regions and Assignment Scope

**Input**: Design documents from `/specs/001-foundation-tenancy-roles/`

**Prerequisites**: [plan.md](./plan.md), [spec.md](./spec.md), [research.md](./research.md),
[data-model.md](./data-model.md), [contracts/](./contracts/), [quickstart.md](./quickstart.md)

**Tests**: **Required, not optional.** Constitution 1.4.0 Principle III makes tests-with-or-before-code
a gate, and Principle IX requires a failing test before any security-relevant path is delegated.
Every test task below is written and **failing** before the task that makes it pass.

**Organization**: Tasks are grouped by user story. Phase 2 is unusually large for a reason stated
below — read it before reorganising anything.

**Revision**: corrected after `/speckit-analyze`, 2026-12-03 — see
[Corrections applied](#corrections-applied-2026-12-03) at the end.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel — different files, no dependency on an incomplete task
- **[Story]**: US1 … US6, mapping to the user stories in `spec.md`
- Exact file paths are in every task

## Path conventions

Monorepo, per `plan.md` §Project Structure. Paths are repository-relative:
`supabase/migrations/`, `supabase/tests/`, `apps/api/src/api/`, `apps/api/tests/`,
`packages/py-core/`, `contracts/`.

## Why Phase 2 is so large

Phase 2 carries **all fourteen migrations and the whole authorization pipeline**. Four constraints
make that unavoidable, and they are worth stating once so nobody tries to redistribute them across
story phases:

1. **Forward-only migrations with a manifest guard.** `scripts/check_migrations.py` fails when a new
   file sorts before a file already on `main`. A story phase cannot insert a migration between two
   that already exist, so the fourteen files are authored once, in the fixed logical order of
   `data-model.md` §2.
2. **Policies call helpers, and helpers precede tables.** Migration 4 creates the nine helpers; every
   table migration from 6 onward carries its own policies, which call them.
3. **Every tenant-scoped endpoint needs the acting-tenant, role and scope dependencies.** They are
   not US2's, US4's and US5's private machinery — they are the shared pipeline the very first
   endpoint in US1 passes through. Each story phase then *proves* the behaviour the pipeline owes it.
4. **An endpoint may only be frozen once its tables and RLS exist** (constitution §Development
   Workflow). The contract freeze is the Gate 0 artifact, so the schema must be complete first.

This aligns with the plan's own sequencing: **Phases 1–2 are P0 work ending at Gate 0; Phases 3–8 are
P1 work.** Each story phase still delivers an independently testable increment — its own behavioural
proofs, its own API surface — on top of one schema and one pipeline.

---

## Phase 1: Setup (shared infrastructure)

**Purpose**: the decision record this feature implements against, and the harness its tests run in.
Assumes the scaffold and CI of P0.1/P0.2, which `spec.md` deliberately excludes and
`docs/phase-0-execution-checklist.md` tracks.

- [x] T001 Record decisions **D48–D53** in `docs/open-items.md` §1 and amend the four documents they touch: `docs/design/p0-auth-and-contract.md` §2, §4 and §6 (D48, D53), `docs/design/p0-core-schema.md` §8 (D50), `docs/design/p0-foundation-tables.md` §3, §6 and §7 (D51), and the cache note in `docs/architecture/multi-tenancy.md` §3 (D52). **This comes first**: `docs/open-items.md` is the authoritative registry of decision identifiers under the constitution's Governance section, and Phase 2 implements all six — **Ticked 2026-12-14 on evidence:** D48–D53 recorded at `docs/open-items.md:115-120`, each with its amendment marked applied (status still *Proposed*, awaiting PO)
- [x] T002 Verify the scaffold prerequisites exist and fail loudly if not: `pnpm-workspace.yaml` listing `apps/web` and `packages/api-client`, the uv workspace in root `pyproject.toml` listing `apps/api`, `apps/worker` and `packages/py-core`, and the directories `supabase/migrations/`, `supabase/tests/`, `supabase/scripts/`, `contracts/` — **Ticked 2026-12-14 on evidence:** `pnpm-workspace.yaml` lists `apps/web` + `packages/api-client`; root `pyproject.toml` `[tool.uv.workspace] members` lists the three; all four directories present
- [x] T003 [P] Create the pgTAP harness in `supabase/tests/000_setup.sql`: a `tests` schema with `tests.create_user(email)`, `tests.create_tenant(slug, status)`, `tests.join(tenant, user, role)` and `tests.authenticate_as(email)` (which sets `request.jwt.claims` and `role authenticated`), hand-written rather than pulled from dbdev — **Ticked 2026-12-14 on evidence:** `supabase/tests/000_setup.sql` defines `tests.create_user`, `create_tenant`, `join`, `authenticate_as` (`:45-149`)
- [x] T004 [P] Create `apps/api/tests/conftest.py` with fixtures for an RLS-scoped session against the local stack, a token factory per role, and a `problem_json` assertion helper — **Ticked 2026-12-14 on evidence:** `apps/api/tests/conftest.py` — `db_session` + `set_claims`, `token_factory`, `problem_json` fixtures
- [x] T005 [P] Write `supabase/config.toml` mirroring every hosted auth setting in `docs/design/p0-auth-and-contract.md` §2, including Postgres major version 17, so a laptop behaves like dev — **Ticked 2026-12-14 on evidence:** `supabase/config.toml` — `major_version = 17`, sign-up and anonymous sign-in off, `otp_expiry = 3600`
- [x] T006 Apply the auth configuration to the **dev** Supabase project per `docs/design/p0-auth-and-contract.md` §2 — public sign-ups disabled, anonymous sign-ins disabled, password minimum 10, **magic-link lifetime 3600 s (FR-018)**, asymmetric JWT signing, redirect allow-list, **Data API exposed schemas: none** (D41), Resend SMTP — and file the completed checklist with the Gate 0 record (FR-015, FR-017, FR-018) **Hosted check 2026-12-21 (LCCS, read-only): NOT MET.** Sign-ups **open** (`disable_signup = false`) and the Data API serves `public` (`PGRST205`), so P0.5a is not applied; anonymous sign-ins off, email confirmation required and ES256 asymmetric signing confirmed. Password policy, magic-link lifetime, redirect allow-list and SMTP are dashboard-only and unevidenced. Record: `docs/phase-0-execution-checklist.md` §2.6, *Hosted dev verification record — 21 Dec 2026*. **Re-run 2026-12-21 after the PO's dashboard changes: mostly applied, still NOT complete.** Evidenced from outside: sign-ups off (`signup_disabled`), anonymous off (`anonymous_provider_disabled`), password minimum 10 (`weak_password` on 9), asymmetric ES256 signing, email confirmation required, no anonymous data path (`42501`). Applied per the PO, not independently evidenced: 3600 s magic link, redirect allow-list and Site URL, refresh-token rotation, MFA off, rate limits. Outstanding: **Resend SMTP (A5)** and the D41 exposed-schemas setting (PostgREST still answers). Record: `docs/phase-0-execution-checklist.md` §2.6, *Hosted dev re-run — 21 Dec 2026*. **Done 2026-12-22:** the remaining two items are in place on dev. Resend SMTP configured by the PO (domain verified, sender `no-reply@littlecutespy.app`, the four bilingual templates pasted from `supabase/templates/`), and D41 closed: Data API disabled, and B3 returns HTTP 503 `PGRST002` (schema cache not loadable) with no data path for `anon` — accepted by the PO as closing D41 for dev. Site URL and the four exact redirect URLs set (screenshot held by the PO). Record: `docs/phase-0-execution-checklist.md` §2.6, *Hosted dev SMTP, templates and D41 — 22 Dec 2026*.
- [x] T007 Wire Resend and author the single bilingual auth-email template (English block, then an Arabic block in a `dir="rtl" lang="ar"` container, one action link) per D42, in `supabase/templates/` — **Ticked 2026-12-14 on evidence:** Resend SMTP wired in `config.toml` (`pass = env(RESEND_SMTP_PASSWORD)`); four bilingual templates in `supabase/templates/`, each with a `dir="rtl"` block. Live send and the render check still wait on A5

**Checkpoint**: the decisions are recorded, the local stack starts, the harness loads, dev is configured.

---

## Phase 2: Foundational (blocking prerequisites)

**Purpose**: the complete schema, the authorization primitives, the shared authorization pipeline,
and the API skeleton.

**⚠️ CRITICAL**: no user story work begins until this phase is complete.

Every migration task below follows the same internal order, per Principle III: **write the pgTAP
assertions first, run them, see them fail, then write the DDL that makes them pass.** The nine house
rules of `data-model.md` §1 apply to every tenant-owned table and are not restated per task.

### Schema primitives

- [x] T008 Migration 1 `supabase/migrations/*_foundation_schemas_extensions.sql`: schemas `app` and `audit`; extensions postgis, pg_trgm, pgtap, pg_cron; **the privilege baseline that revokes `anon`'s default and existing privileges and `usage` on `public`** — with `supabase/tests/010_grants.sql` asserting over the whole catalogue that `anon` holds nothing (FR-004, FR-005) — **Ticked 2026-12-14 on evidence:** `0001_foundation_schemas_extensions.sql` (four extensions, `anon` revokes) + `supabase/tests/010_grants.sql`
- [x] T009 [P] Migration 2 `supabase/migrations/*_foundation_enums.sql`: the five enums of `data-model.md` §3 — `app.tenant_status`, `app.member_role` (**five values**, D36), `app.assignment_scope`, `app.actor_type`, `app.approved_edit_policy` — **Ticked 2026-12-14 on evidence:** `0002_foundation_enums.sql` — the five enums, `member_role` with five values
- [x] T010 [P] Migration 3 `supabase/migrations/*_foundation_trigger_functions.sql`: the four generic triggers — `app.tg_tenant_id_immutable`, `app.tg_set_updated_at`, `app.tg_append_only`, `app.tg_columns_immutable` (variadic through `tg_argv`) — **Ticked 2026-12-14 on evidence:** `0003_foundation_trigger_functions.sql` defines all four generic triggers
- [x] T011 Migration 4 `supabase/migrations/*_foundation_authz_helpers.sql`: the nine helpers with the exact signatures in `contracts/sql-interface.md` §2 — PL/pgSQL only, `stable`, `security definer`, `set search_path = ''`, execute granted to `authenticated` only (depends on T009) — **Ticked 2026-12-14 on evidence:** `0004_foundation_authz_helpers.sql` defines the nine helpers
- [x] T012 Migration 5 `supabase/migrations/*_foundation_audit.sql`: `audit_log` and `platform_audit_log` (D37) plus `audit.write` and `audit.write_platform`. Fields per `data-model.md` §4.8 — `audit_log.id`, `audit_log.created_at`, `audit_log.tenant_id`, `audit_log.actor_id` (**`ON DELETE RESTRICT`**, D50 / research RD-03), `audit_log.actor_type`, `audit_log.action`, `audit_log.entity_type`, `audit_log.entity_id`, `audit_log.metadata`, `audit_log.ip`. Append-only three ways: no grant, deny policies, `app.tg_append_only` (FR-040, FR-041, FR-043) — **Ticked 2026-12-14 on evidence:** `0009_foundation_audit.sql` — both tables, `actor_id … on delete restrict` (`:16`, `:34`), `audit.write` / `audit.write_platform`, `tg_append_only`

### Tables

- [x] T013 Migration 6 `supabase/migrations/*_foundation_tenants.sql` with its four policies and `supabase/tests/011_tenants.sql`. Fields per `data-model.md` §4.1 — `tenants.id` (opaque and unguessable, so an identifier alone reveals nothing), `tenants.name`, `tenants.slug`, `tenants.country`, `tenants.base_currency`, `tenants.default_locale`, `tenants.status`, `tenants.auto_approve_enabled`, `tenants.ai_confidence_threshold`, `tenants.approved_edit_policy`, `tenants.ai_external_allowed`. `select` uses **`has_membership`**, not `is_member` (FR-011); `insert` and `delete` are `false` (FR-050) — **Ticked 2026-12-14 on evidence:** `0005_foundation_tenants.sql` + `supabase/tests/011_tenants.sql`
- [x] T014 Migration 7 `supabase/migrations/*_foundation_profiles.sql`: the table, the `after insert on auth.users` trigger `app.tg_create_profile` with `on conflict do nothing`, and `app.erase_person`. Fields per `data-model.md` §4.2 — `profiles.user_id`, `profiles.full_name`, `profiles.locale`, `profiles.theme`, `profiles.last_tenant_id` (with the `comment on column` stating it is never an authorization input), `profiles.erased_at`. Tests in `supabase/tests/110_profiles.sql` (FR-022, FR-043, FR-044, FR-045, FR-045a) — **Ticked 2026-12-14 on evidence:** `0006_foundation_profiles.sql` (`tg_create_profile`, `erase_person`) + `supabase/tests/110_profiles.sql`
- [x] T015 Migration 8 `supabase/migrations/*_foundation_memberships.sql`: the table, four policies with `insert` denied outright (D39), and four triggers — `app.tg_membership_change_guard` (counting owners `FOR UPDATE`), `app.tg_withdraw_assignments_on_role_change` (new, RD-04), `app.tg_membership_no_platform_admin` (new, RD-04), `app.tg_columns_immutable('tenant_id','user_id')`. Fields per `data-model.md` §4.3 — `memberships.role`, `memberships.tenant_id` and `memberships.user_id`, whose `UNIQUE (tenant_id, user_id)` is both the one-role-per-tenant rule and the FK target for assignments (FR-013, FR-023, FR-028, FR-030, FR-036a) — **Ticked 2026-12-14 on evidence:** `0007_foundation_memberships.sql` — all four triggers present; `supabase/tests/120_memberships.sql`
- [x] T016 [P] Migration 9 `supabase/migrations/*_foundation_platform_admins.sql`: the table, `select` restricted to `app.is_platform_admin()`, all writes `false`, and `app.tg_platform_admin_no_membership` (new, RD-04). Field per `data-model.md` §4.4 — `platform_admins.user_id` (FR-024, FR-027) — **Ticked 2026-12-14 on evidence:** `0008_foundation_platform_admins.sql` with `tg_platform_admin_no_membership`
- [x] T017 Migration 10 `supabase/migrations/*_foundation_invitations.sql`: the table, **column-level grants that exclude `token_hash`**, the `invitations_one_live_per_email` partial unique index, and `app.accept_invitation` raising one identical `P0002` for every failure. Fields per `data-model.md` §4.5 — `invitations.email`, `invitations.role`, `invitations.token_hash`, `invitations.expires_at`, `invitations.accepted_at`, `invitations.revoked_at`, `invitations.superseded_by`. Tests in `supabase/tests/100_invitations.sql` including two concurrent accepts (FR-014) — **Ticked 2026-12-14 on evidence:** migration `0010_foundation_invitations.sql` and `100_invitations.sql` as ticked before; the two-concurrent-accepts case cannot run in single-session pgTAP and lives in `apps/api/tests/integration/test_concurrent_guards.py::test_two_concurrent_accepts_create_exactly_one_membership` (second session observed blocked on the row lock, then `P0002`; exactly one membership, one `invitation.accepted` row)
- [x] T018 Migration 11 `supabase/migrations/*_foundation_regions.sql`: the table, the composite self-reference `ON DELETE RESTRICT`, and `app.tg_region_no_cycle` (new, RD-08) rejecting a cycle with `P0006` and depth over eight with `P0007`, its loop bounded at nine iterations. Fields per `data-model.md` §4.6 — `regions.name_en` and `regions.name_ar` (**both required**, FR-031), `regions.parent_region_id`, `regions.country`, `regions.geom` (FR-032) — **Ticked 2026-12-14 on evidence:** `0011_foundation_regions.sql` with `tg_region_no_cycle`; `supabase/tests/130_regions.sql`
- [x] T019 Migration 12 `supabase/migrations/*_foundation_user_assignments.sql`: the table, both partial indexes, and `app.tg_assignment_role_guard` (new, RD-04) raising `P0008`. Fields per `data-model.md` §4.7 — `user_assignments.scope_type`, `user_assignments.region_id`, `user_assignments.location_id` (carrying the **P0-only `CHECK (location_id is null)`** that the P2 migration drops in the same file that adds the composite FK, D40), `user_assignments.can_submit`, `user_assignments.revoked_at` (FR-033, FR-036, FR-038) — **Ticked 2026-12-14 on evidence:** `0012_foundation_user_assignments.sql` — both partial indexes (`:25-28`), `tg_assignment_role_guard`, P0 `check (location_id is null)`; `supabase/tests/140_assignments.sql`
- [x] T020 [P] Migration 13 `supabase/migrations/*_foundation_security_events.sql`: the table and `audit.write_security_event`, `select` restricted to `app.is_platform_admin()` alone, all writes `false`, append-only three ways. Fields per `data-model.md` §4.9 — `security_events.id`, `security_events.created_at`, `security_events.actor_id`, `security_events.target_tenant_id` (**no foreign key, and not named `tenant_id`** — a probe at an identifier that was never issued must still record), `security_events.kind`, `security_events.route`, `security_events.method`, `security_events.entity_type`, `security_events.entity_id`, `security_events.ip`, `security_events.request_id` (FR-046, FR-047, FR-048) — **Ticked 2026-12-14 on evidence:** `0013_foundation_security_events.sql` with `audit.write_security_event` and `tg_append_only`
- [x] T021 [P] Migration 14 `supabase/migrations/*_foundation_auth_throttle.sql`: both counter tables, `app.throttle_check_and_count`, and the hourly `pg_cron` prune. Fields per `data-model.md` §4.10 — `auth_throttle.scope`, `auth_throttle.key_hash`, `auth_throttle.window_start`, `auth_throttle.failure_count`, `auth_throttle.last_failure_at` — and `data-model.md` §4.11 — `auth_throttle_pairs.origin_hash`, `auth_throttle_pairs.email_hash`, `auth_throttle_pairs.window_start`, whose row count per origin and window **is** the distinct-address count (FR-021, FR-021b, FR-021d) — **Ticked 2026-12-14 on evidence:** `0014_foundation_auth_throttle.sql` — `app.throttle_check_and_count` + `cron.schedule` prune

### Catalogue guards, bootstrap and the empty-to-full pass

- [x] T022 `supabase/tests/020_rls_coverage.sql`: generated over `pg_class` — every table in `public` has RLS enabled and **exactly four** policies named by convention, each `TO authenticated`, and carries `tenant_id` **or** appears in the seven-name untenanted allow-list (`tenants`, `profiles`, `platform_admins`, `platform_audit_log`, `security_events`, `auth_throttle`, `auth_throttle_pairs`). A table added later without policies must fail this on the day it is written (FR-005, SC-002) — **Ticked 2026-12-14 on evidence:** `supabase/tests/020_rls_coverage.sql` — exactly four policies per table, spelled-out allow-list
- [x] T023 [P] `supabase/scripts/create_api_user.sql` (P0.9) with the password supplied at runtime, and `supabase/tests/015_connection_role.sql` asserting all four negatives: `noinherit`, member of `authenticated` and nothing else, no `rolbypassrls`, and no application role with `rolsuper` (FR-052) — **Ticked 2026-12-14 on evidence:** `supabase/scripts/create_api_user.sql` + `supabase/tests/015_connection_role.sql` (running it on dev is the PO's, gate item X-g)
- [x] T024 [P] `supabase/scripts/bootstrap_platform_admin.sql` (P0.10), taking a user id as a parameter so no credential or personal identifier enters the change history, with a runbook entry (FR-051) — **Ticked 2026-12-14 on evidence:** `supabase/scripts/bootstrap_platform_admin.sql`, user id at runtime; runbook entry `docs/phase-0-execution-checklist.md` P0.5e (running it on dev is the PO's, gate item X-h)
- [x] T025 `supabase/seed.sql`: two active tenants plus one suspended, one person per role in each, one person holding **different roles in two tenants**, and a region tree **eight levels deep** — the fixtures US1 scenario 2, US4 scenario 2 and US5 scenario 1 need (depends on T013–T021) — **Ticked 2026-12-14 on evidence:** `supabase/seed.sql` — two active tenants plus suspended `dormant`, one person per role, the dual-role person, eight-level region tree (`:117-135`)
- [x] T026 Run `pnpm db:reset` then `pnpm db:test` from an empty database and confirm both green — the single automated pass from empty to complete that SC-012 requires (depends on T025) — **Ticked 2026-12-14 on evidence:** CI on `main` @ `17647ee` green (`supabase db reset` + pgTAP from empty); local `pnpm db:test` 43 files / 679 tests PASS

### API skeleton

- [x] T027 [P] `apps/api/src/api/main.py`: the app factory and the middleware order of `contracts/http-api.md` — `request_id` → structured log context → rate limit — with JSON logs carrying `request_id`, `tenant_id`, `user_id`, `route` and `duration_ms`, and never a token, key or password — **Ticked 2026-12-14 on evidence:** `apps/api/src/api/main.py` — request_id → log context → rate limit (`:124-170`)
- [x] T028 [P] `apps/api/src/api/problems.py`: all twenty problem slugs of `contracts/http-api.md` §4 as RFC 9457 `application/problem+json`, the SQLSTATE-to-slug map of `contracts/sql-interface.md` §5, and `Accept-Language` localisation of `detail` — which never names another tenant, an address, a token or a database message — **Ticked 2026-12-14 on evidence:** `apps/api/src/api/problems.py` `DETAILS` (en + ar for every slug), `negotiate_locale` (RFC 9110 q-values, bounded, never an authorization input), `Content-Language` + `Vary` on every problem; `tests/unit/test_problems.py` (23) and `test_problem_detail_follows_accept_language`. The Arabic strings await native review, and `apps/web/src/lib/api/client.ts` does not yet send `Accept-Language` -- a web follow-up
- [x] T029 [P] `apps/api/src/api/deps/current_user.py`: JWT verification against the project JWKS with an in-process cache and a short TTL, refusing an unknown `kid` rather than refetching, so a malformed token cannot drive fetch traffic. Identity only — `sub`, `email`, `aal` (D19) — **Ticked 2026-12-14 on evidence:** `apps/api/src/api/deps/current_user.py` — JWKS with TTL, unknown `kid` refused rather than refetched; `test_an_unknown_kid_is_refused_not_refetched`
- [x] T030 [P] `apps/api/src/api/db.py`: the per-request transaction issuing `set local role authenticated` and `set_config('request.jwt.claims', …, true)`, with asyncpg `statement_cache_size=0` for Supavisor transaction mode — **Ticked 2026-12-14 on evidence:** `apps/api/src/api/db.py` — `statement_cache_size=0` (`:134`), `set_config('request.jwt.claims', …, true)` (`:180`), `set local role authenticated` (`:186`)
- [x] T031 [P] `packages/py-core/domain/audit_actions.py` (the closed action registry) and `packages/py-core/domain/roles.py` (the five membership roles and the matrix cells of `contracts/http-api.md` §3), with a pytest asserting every string reaching `audit.write` is a registry member — **Ticked 2026-12-14 on evidence:** `packages/py-core/src/py_core/domain/roles.py` (`MemberRole`, `MATRIX` = contract §3 cell for cell, `roles_allowed`); `apps/api/tests/unit/test_audit_action_registry.py` scans migrations, scripts, seed and Python SQL strings and asserts registry membership -- it found `person.erased` written since 0006 and never registered, now added with `tenant.auto_approval_changed`. `require_role.ROLES` now derives from `MemberRole`
- [x] T032 [P] `apps/api/src/api/routers/health.py` — `GET /healthz` and `GET /readyz` — plus the contract machinery: the `contract("stable"|"draft")` helper, `contracts/stable.txt`, `contracts/not_implemented.txt`, and the three tagging tests of `contracts/http-api.md` §5 in `apps/api/tests/test_contract.py` — **Ticked 2026-12-14 on evidence:** `routers/health.py` (`/healthz`, `/readyz`), `api/contract.py`, `contracts/stable.txt` + `not_implemented.txt`, and `test_snapshot` / `test_tagging` / `test_not_implemented` in `apps/api/tests/test_contract.py`

### The shared authorization pipeline

Every tenant-scoped endpoint in every story passes through these four files. They are built once,
here, so that no story phase depends on a later one.

- [x] T033 `apps/api/src/api/deps/active_tenant.py`: reads `X-Tenant-Id`, resolves membership and role from the database on **every** request, and returns `TenantContext(tenant_id, role, assignments)`. **No cache** (D52 / research RD-05), and `profiles.last_tenant_id` is never consulted (FR-007, FR-008, FR-012) — **Ticked 2026-12-14 on evidence:** `apps/api/src/api/deps/active_tenant.py` — DB read every request, no cache, `last_tenant_id` never consulted; covered by `integration/test_authorization_pipeline.py`
- [x] T034 Map the four acting-tenant outcomes in `apps/api/src/api/problems.py` using `app.has_membership` versus `app.is_member` (D38): `tenant_header_missing` 400, `tenant_not_member` 403 — also for a tenant that does not exist — `tenant_suspended` 423, and `unauthenticated` 401 (FR-010) — **Ticked 2026-12-14 on evidence:** the four outcomes through `has_membership` vs `is_member` (`active_tenant.py:14-19`); asserted by `test_a_missing_tenant_header_is_400_never_a_default`, `…_does_not_belong_to_is_403`, `…_does_not_exist_is_the_same_403`, `test_a_suspended_tenant_is_423`
- [x] T035 [P] `apps/api/src/api/deps/require_role.py`: explicit role arrays only, passed to `app.has_role(tenant, roles[])`, plus a Ruff rule banning ordinal comparison of `app.member_role` anywhere in the repository — Postgres orders enum values by declaration, so `role >= 'analyst'` compiles and changes meaning the day a value is inserted (FR-025) — **Ticked 2026-12-14 on evidence:** `require_role.py` passes explicit arrays to `app.has_role` (unchanged). **Ruff rule replaced by a pytest scanner** (user decision, 2026-12-14: Ruff cannot read SQL, where most role checks live): `apps/api/tests/unit/test_role_comparisons.py` fails on `<`/`>`/`<=`/`>=`/`between`/`min`/`max`/`greatest`/`least` on a role across SQL, Python (AST) and `apps/web` TypeScript, with positive and negative self-tests (28 pass)
- [x] T036 [P] `apps/api/src/api/deps/require_scope.py`: scope enforced at the API as well as by RLS, combining role and scope explicitly — Owner, Admin and Analyst are not scope-limited — rather than hiding that rule inside a helper where it would be invisible at the point of use (FR-037) — **Ticked 2026-12-14 on evidence:** `apps/api/src/api/deps/require_scope.py` — Owner/Admin/Analyst exempted explicitly, no assignments → nothing; `test_scope_exempts_the_unlimited_roles_explicitly`

**Checkpoint**: the schema is complete and proven from empty; the pipeline resolves tenant, role and
scope; the API starts and refuses everything. Gate 0's engineering criteria are reachable from here.
**User stories can now begin, and none of them depends on a later one.**

---

## Phase 3: User Story 1 — A tenant's data is invisible to every other tenant (Priority: P1) 🎯 MVP

**Goal**: a person reaches their tenant's information and nothing else, and no response, status or
timing distinguishes "belongs to someone else" from "does not exist".

**Independent Test**: the SQL-level sweep stands alone — every role against every tenant-owned table
across two tenants, by identifier and by listing. The API-level sweep runs against `GET /tenant` and
`PATCH /tenant` here, and is **re-run over the whole route table in T074** once the remaining
endpoints exist; T043's generator picks those up automatically.

### Tests for User Story 1 (write first, confirm failing)

- [x] T037 [P] [US1] `supabase/tests/030_isolation.sql`: table-driven over every tenant-owned table × all five roles — a member of tenant A cannot select, insert, update or delete a tenant-B row (FR-002, SC-001) — **Ticked 2026-12-14 on evidence:** `supabase/tests/030_isolation.sql` (40): `tests.populate_tenant` puts a real row in every tenant-owned table, then 5 roles x select/insert/update/delete via `tests.cross_tenant_offenders`; a planted policy hole was shown to be named by the sweep
- [x] T038 [P] [US1] `supabase/tests/035_non_member.sql`: a person with no membership sees nothing anywhere, and `anon` sees nothing anywhere (FR-004) — **Ticked 2026-12-14 on evidence:** `supabase/tests/035_non_member.sql` (9): non-member and `anon` sweeps over every tenant table
- [x] T039 [P] [US1] `supabase/tests/050_tenant_immutability.sql`: `update … set tenant_id = <other>` fails on every tenant-owned table (FR-001) — **Ticked 2026-12-14 on evidence:** `supabase/tests/050_tenant_immutability.sql` (5): every tenant table refuses a `tenant_id` rewrite even for the table owner
- [x] T040 [P] [US1] `supabase/tests/060_composite_fk.sql`: a region parented into another tenant, an assignment pointing at another tenant's region, and an invitation superseded by another tenant's all fail (FR-006) — **Ticked 2026-12-14 on evidence:** `supabase/tests/060_composite_fk.sql` (7): three cross-tenant references fail 23503 with controls, plus a catalogue check that every tenant-to-tenant FK includes `tenant_id`
- [x] T041 [P] [US1] `apps/api/tests/test_security_events.py`: every refusal the application decides lands in `security_events` with who, what, which tenant and when; **none** appears in the targeted tenant's `audit_log`; a probe at a tenant id that does not exist is still recorded; the response is unchanged by the write (FR-046, FR-047, FR-048, FR-049, SC-014) — **Done 2026-12-14 (Wave 1):** `apps/api/tests/test_security_events.py` (6): not_a_member (also for a tenant that does not exist), role_refused and a cross-tenant member probe each land with actor, kind, route template, method, target and IP; the target's `audit_log` is unchanged; a failed write leaves the response byte-identical and is logged.
- [x] T042 [P] [US1] `apps/api/tests/test_timing.py`: the cross-tenant and unknown-identifier responses are **byte-identical**, and their median latencies differ by **under 10%** across **200** paired samples (FR-003, FR-003a) — **Done 2026-12-14 (Wave 1):** `apps/api/tests/test_timing.py`: byte-identical bodies and headers (same `X-Request-Id`) and medians within 10% over 200 interleaved pairs on `PATCH /members/{user_id}`.
- [x] T043 [P] [US1] `apps/api/tests/test_cross_tenant_sweep.py`: generated over the FastAPI route table so it covers every operation that exists when it runs — a tenant-A token against tenant-B identifiers returns 403 or 404 with a body identical to the unknown-identifier response. **Includes the acting-tenant switch**: the person seeded with different roles in two tenants switches and every list changes completely, with no row from the other tenant surviving the switch (FR-003, FR-013, SC-001) — **Done 2026-12-14 (Wave 1):** `apps/api/tests/test_cross_tenant_sweep.py`, generated from `iter_api_routes(create_app())` with a `PROBES` table that fails on any unswept or stale route; path, query and body identifiers probed with the same `X-Request-Id` for byte comparison; `dual@acme.example` switch shows no row surviving. Skips health, `/auth/*` and the five `implemented=False` invitations.

### Implementation for User Story 1

- [x] T044 [US1] `packages/py-core/repositories/base.py`: the tenant-scoped repository base — every query carries the acting tenant by construction, so a cross-tenant identifier returns zero rows exactly as an unknown one does. **One refusal path**, raising `not_found` from a single place, with nothing branching on "exists in another tenant" (FR-003a, research RD-06) — **Done 2026-12-14 (Wave 1):** `py_core.repositories.base.TenantRepository` (every query filters the acting tenant; `RecordNotFound` is the one refusal path, rendered as `not_found` in `main.py` and probe-checked after the response by `audit.record_id_probe`, migration 0053).
- [x] T045 [US1] `apps/api/src/api/security/security_events.py`: the post-response writer — a request-scoped background task in its own short transaction, never inside the caller's, with a write failure logged and never raised, so recording a refusal cannot change the refusal or its latency (FR-049) — **Done 2026-12-14 (Wave 1):** `note_refusal`/`note_probe`/`note_session` + `dispatch` after the request transaction closes; the write runs as `security_event_writer` (D57, migration 0053) in its own transaction; failures are logged, never raised.
- [x] T046 [US1] Wire all four refusal decision points to the writer in `apps/api/src/api/deps/active_tenant.py`, `apps/api/src/api/deps/require_role.py`, `apps/api/src/api/deps/require_scope.py` and `apps/api/src/api/problems.py`: not a member, role refused, out of assigned scope, and an identifier belonging to another tenant — the complete set of refusal events, since the data store refuses by returning nothing and reports none (FR-046a) — **Done 2026-12-14 (Wave 1):** not_a_member in `active_tenant.py`, role_refused in `require_role.py`, out_of_scope in `require_scope.py`, cross_tenant_* through `RecordNotFound` (`main.py`).
- [x] T047 [US1] `apps/api/src/api/routers/tenant.py`: `GET /tenant` (Viewer and above) and `PATCH /tenant` (Admin and above, through `require_role`), with `tenants.status` and `tenants.slug` read-only here by design (`data-model.md` §4.1). **Every settings change writes one `audit.write` row in the same transaction** (FR-039), giving the sweep its first tenant-scoped target — **Done 2026-12-14 (Wave 1):** `PATCH /tenant` (Owner/Admin): status, slug and the auto-approval fields are `read_only` 422; one `tenant.settings_changed` row per change, none for a no-op. `tests/integration/test_tenant_settings.py` (27).

**Checkpoint**: isolation is proven at the data store for every table and role, and at the API for the
endpoints that exist. This is the MVP: nothing else in the specification matters if this fails.

---

## Phase 4: User Story 2 — Access reflects today's permissions, not yesterday's (Priority: P1)

**Goal**: every action states its tenant, membership and role are read from the stored record at that
moment, and a removal, re-role or suspension takes effect on the very next action.

**Note on size**: this phase is four tasks because the *mechanism* — reading membership and role from
the database on every request, with no cache — is Phase 2's T033 and T034, shared by all six stories.
What is proven here is the *behaviour* that mechanism owes US2, which nothing else proves.

**Independent Test**: while a person is actively using the product, change their role, then remove
their membership, then suspend the tenant. Each change takes effect on their next action with no
sign-out, and each produces a distinct, accurate outcome.

### Tests for User Story 2 (write first, confirm failing)

- [x] T048 [P] [US2] `supabase/tests/040_suspended_tenant.sql`: a member of a suspended tenant reads no business data **but can still read `tenants.status`** for that tenant (FR-011, SC-004) — **Ticked 2026-12-14 on evidence:** `supabase/tests/040_suspended_tenant.sql` (8): sweep reads exactly the member's own membership row, status readable, every insert refused
- [x] T049 [P] [US2] `apps/api/tests/test_pipeline.py`: a missing `X-Tenant-Id` → 400 and **never** a default tenant; a tenant the caller does not belong to → 403; **a tenant that does not exist → the identical 403**; a suspended tenant → 423; an unknown or other-tenant id → 404; an expired token → 401 (FR-007, FR-010) — **Ticked 2026-12-14 on evidence:** cases live in `apps/api/tests/integration/test_authorization_pipeline.py`, not `tests/test_pipeline.py`: 400/403/identical-403/423/401 as before, plus `test_an_unknown_or_other_tenant_id_is_the_same_404` (another tenant's real price id and a random id give identical bodies; the owning tenant reads it, 200)
- [x] T050 [P] [US2] `apps/api/tests/test_revocation.py`: role change, membership removal and tenant suspension each take effect on the next request, **with no sign-out and no TTL allowance**; and the acting-tenant dependency is shown to read the database on every request rather than from any cache (FR-008, FR-009, FR-012, SC-003) — **Done 2026-12-14 (Wave 1):** `apps/api/tests/integration/test_revocation.py` (4) — under `integration/`, not the path named above.

### Implementation for User Story 2

- [x] T051 [US2] `apps/api/src/api/routers/me.py`: `GET /me` and `PATCH /me`, the only authenticated routes needing no `X-Tenant-Id`. `/me` lists every membership **with its tenant's status** so a suspended tenant can be rendered (FR-011); `PATCH` writes `profiles.full_name`, `profiles.locale`, `profiles.theme` and `profiles.last_tenant_id` per `data-model.md` §4.2 — **Done 2026-12-14 (Wave 1):** `GET /me` / `PATCH /me` (no `X-Tenant-Id`; memberships with tenant status, suspended included; no address). `tests/integration/test_me.py` (21).

**Checkpoint**: revocation is immediate, and the four failure outcomes are distinguishable exactly as
far as FR-010 permits — and no further.

---

## Phase 5: User Story 3 — Accounts exist only by invitation (Priority: P1)

**Goal**: nobody creates an account for themselves, identity is proved by email with a password or a
single-use link, and failed sign-ins are capped without an administrator ever being involved.

**Independent Test**: attempt account creation by every self-service route the deployment exposes —
every attempt fails. Then exercise the throttle: the eleventh attempt for one address inside the hour
is refused, the twenty-first distinct address from one origin is refused, and both clear by
themselves.

### Tests for User Story 3 (write first, confirm failing)

- [x] T052 [P] [US3] `apps/api/tests/test_no_self_registration.py`: every self-service route the deployment exposes is attempted and **zero** accounts are created; no anonymous identity is issued (FR-014, FR-015, SC-005) — **Done 2026-12-14 (Wave 1):** `apps/api/tests/test_no_self_registration.py`: GoTrue signup, anonymous sign-in, OTP with create_user, invite with the publishable key, and the proxy's three routes — zero accounts, no anonymous identity. Needs the `[auth.email] enable_signup = true` config fix (it had disabled email sign-in entirely).
- [x] T053 [P] [US3] `apps/api/tests/test_throttle.py`: the eleventh attempt for one address inside the hour is refused and the delay escalates after the fifth; **the twenty-first distinct address from one origin is refused, while twelve attempts across six addresses — the shared-office case — are not**; no response reveals whether the address exists; the refusal clears with no administrator (FR-021, FR-021a, FR-021b, FR-021c, FR-021d, SC-013) — **Done 2026-12-14 (Wave 1):** `apps/api/tests/test_throttle.py` (7): 11th attempt refused, delays 1-2-4-8-8 after the fifth, 21st distinct address refused, 12 attempts / 6 addresses admitted, 100-failure origin cap, identical bodies for real and unknown addresses, refusal clears when the window passes, digests only.
- [x] T054 [P] [US3] `apps/api/tests/test_auth_routes.py`: a wrong password and an unknown address return one identical `unauthenticated` body; a `redirect_to` outside the allow-list returns `redirect_not_allowed`; a successful sign-in writes `session.started` carrying `metadata.aal` and no address; **and sign-in returns a usable session in under 1 second at the median over 50 attempts** (FR-016, FR-019, FR-020, SC-010) — **Done 2026-12-14 (Wave 1):** `apps/api/tests/test_auth_routes.py` (6) against the real local GoTrue: one `unauthenticated` body, `redirect_not_allowed`, `session.started` with `metadata.aal` and no address, 50 sign-ins with median under 1 s. Required the seed fix (NULL token columns made every grant 500).

### Implementation for User Story 3

- [x] T055 [US3] `apps/api/src/api/security/throttle.py`: both per-origin caps — 100 failed attempts and 20 distinct addresses per hour — plus the per-address limit, keyed by SHA-256 so no address or IP is held in the clear, with the 1-2-4-8 second escalating delay awaited **after** the transaction closes so no database connection is held (FR-021, FR-021b, FR-021d) — **Done 2026-12-14 (Wave 1):** `api/security/throttle.py` + migration 0054 `app.throttle_peek` (consult without counting); counters in their own short transactions, delay awaited with no connection held (`/auth/*` opens no request transaction).
- [x] T056 [US3] `apps/api/src/api/routers/auth.py`: `POST /auth/sign-in`, `POST /auth/magic-link` and `POST /auth/password-reset` per `contracts/http-api.md` §2.2 (D48 / research RD-01) — counters consulted first, the grant performed server-side with the **publishable** key so the service-role confinement is not widened, the session returned for the browser to install, and the request body excluded from logging **explicitly** rather than by omission — **Done 2026-12-14 (Wave 1):** `api/routers/auth.py`: publishable key only; validation never echoes input (global `RequestValidationError` handler); `"body": "excluded"` in the request log line for `/auth/*`.
- [x] T057 [US3] In `apps/api/src/api/routers/auth.py` and `packages/py-core/services/session_service.py`, write `session.started` with `metadata.aal`, and `session.refused` with a reason and no address, to `platform_audit_log` via `audit.write_platform` (FR-019) — **Done 2026-12-14 (Wave 1):** `py_core.services.session_service` → `audit.record_session` (migration 0054; closed reasons, no actor or address on a refusal), written after the response as `security_event_writer`. pgTAP 165.
- [x] T058 [P] [US3] Add the ESLint `no-restricted-properties` rule to `apps/web/.eslintrc` banning `signInWithPassword` and `signInWithOtp` in browser code, so the proxy cannot be bypassed by habit, and wire it into the `web-lint` CI job — **Ticked 2026-12-14 on evidence:** the ban lives in `apps/web/eslint.config.mjs:56` (flat config; `.eslintrc` does not exist under ESLint 9+), and the `web-lint` CI job runs `pnpm lint`
- [x] T059 [P] [US3] `apps/api/src/api/routers/invitations.py`: the five operations of `contracts/http-api.md` §2.8 declared `stable` with their final request and response shapes, returning **501** and listed in `contracts/not_implemented.txt` — the workflow is spec `002`, while the table and `app.accept_invitation` already exist (FR-014) — **Done 2026-12-14 (Wave 1):** Five operations declared with final shapes via `contract("stable", implemented=False)`, answering 501; still in `contracts/not_implemented.txt`. `accept` takes no session (invitations.md §2). `tests/integration/test_invitations_declared.py`.
- [x] T060 [US3] Verify FR-017 against the dev project: a nine-character password is refused. Record the result, and the fact that breach checking is **not** verifiable on the Free plan, in the Gate 0 evidence file `docs/phase-0-execution-checklist.md`; its production verification is action **A23**, blocking at Gate 3 / R1 (FR-017, FR-017a, SC-015) **Not run 2026-12-21:** held because P0.5a is not applied on dev (sign-up open, so the throwaway user could only come from that path) and deleting the user needs an unapproved write path. Record: `docs/phase-0-execution-checklist.md` §2.6, *Hosted dev verification record — 21 Dec 2026*. **Done 2026-12-21:** a 9-character password is refused on dev — HTTP 422 `weak_password`, "Password should be at least 10 characters." — and no user was created (`auth.users` count 0). Breach checking is **not verifiable on Free** and is recorded so; production verification is **A23**. Record: `docs/phase-0-execution-checklist.md` §2.6, *Hosted dev re-run — 21 Dec 2026*.

**Checkpoint**: the only door into the product is an invitation, and automated guessing is capped
without stranding a field team.

---

## Phase 6: User Story 4 — Six roles, each with enumerated permissions (Priority: P2)

**Goal**: one role per tenant per person, five membership values plus a platform-admin row, and every
authorization decision naming its permitted roles explicitly.

**Independent Test**: for each of the five membership roles, attempt every action in the permission
matrix and confirm each outcome matches the matrix cell — with no cell untested.

### Tests for User Story 4 (write first, confirm failing)

- [x] T061 [P] [US4] `supabase/tests/130_platform_admin_exclusivity.sql`: a platform admin cannot be given a membership — through `app.accept_invitation` either — a member cannot be made a platform admin, and a platform admin reads no business data (FR-024, FR-027) — **Ticked 2026-12-14 on evidence:** `supabase/tests/130_platform_admin_exclusivity.sql` (8): P0005 through `accept_invitation` and the direct paths; read sweep pinned to the current set -- the contract/data-model disagreement is **C19** in `docs/open-items.md`
- [x] T062 [P] [US4] `apps/api/tests/test_role_matrix.py`: every cell of `contracts/http-api.md` §3 for all five membership roles across every operation of this surface, driven from `packages/py-core/domain/roles.py` so no cell can be skipped (FR-026, SC-006) — **Done 2026-12-14 (Wave 1):** `apps/api/tests/test_role_matrix.py`: §3 transcribed and asserted equal to `roles.MATRIX`; route table × five roles asserted to equal the case set; 130 cells plus 2 table checks pass.
- [x] T063 [P] [US4] `supabase/tests/070_helpers.sql` (membership half): `is_member` versus `has_membership` on active and suspended tenants, and `has_role` for each of the five roles (FR-010, FR-025) — **Ticked 2026-12-14 on evidence:** `supabase/tests/070_helpers.sql` membership half (28 total in the file)

### Implementation for User Story 4

- [x] T064 [US4] `apps/api/src/api/routers/members.py`: `GET /members`, `PATCH /members/{user_id}` and `DELETE /members/{user_id}` per `contracts/http-api.md` §2.4, gated through `require_role`, writing `memberships.role` changes through the guards of `data-model.md` §4.3 and mapping `P0005` to `platform_admin_conflict` (FR-023, FR-030) — **Done 2026-12-14 (Wave 1):** `api/routers/members.py` with cursor paging (§1). `tests/integration/test_members.py` (23).
- [x] T065 [US4] In `packages/py-core/services/membership_service.py`, audit every membership and role change in the same transaction as the change, through `audit.write` with actions taken from the closed registry in `packages/py-core/domain/audit_actions.py` (FR-039) — **Done 2026-12-14 (Wave 1):** `py_core/services/membership_service.py`: `membership.role_changed` / `.removed` / `.ownership_transferred`, one row each, same transaction.

**Checkpoint**: the role model every later feature's permission checks refer to is built and verified
cell by cell, on top of isolation that already holds.

---

## Phase 7: User Story 5 — A Field Supervisor sees only their assigned area (Priority: P2)

**Goal**: a region hierarchy, assignments that grant scope over a region and everything beneath it,
withdrawal that takes effect on the next action, and store-level scope refused with a documented
reason until a later phase.

**Independent Test**: build a region hierarchy several levels deep, assign a supervisor to a middle
region, confirm they reach everything beneath it and nothing outside it, then withdraw the assignment
and confirm access ends on the next action.

### Tests for User Story 5 (write first, confirm failing)

- [x] T066 [P] [US5] `supabase/tests/070_helpers.sql` (scope half): `app.region_descendants` depth cap and tenant confinement, the cycle and depth trigger, `app.assigned_region_ids` expanding through the tree, and `app.in_assigned_scope` true only for live assignments (FR-032, FR-034) — **Ticked 2026-12-14 on evidence:** `supabase/tests/070_helpers.sql` scope half: 8-level chain, P0006 cycle and self-parent, P0007 at level nine, tenant confinement, revocation
- [x] T067 [P] [US5] `supabase/tests/120_assignment_integrity.sql`: an assignment for a non-supervisor is refused; re-roling a supervisor revokes every live assignment **and writes one audit row each**; returning them to the role restores nothing; a store-level target is refused by the CHECK (FR-033, FR-036, FR-036a, FR-038) — **Ticked 2026-12-14 on evidence:** `supabase/tests/120_assignment_integrity.sql` (9). **Found a defect**: the re-role withdrawal wrote no audit row (D51); fixed by `0049_assignment_withdrawal_audit.sql` (failed 3/9 before)
- [x] T068 [P] [US5] `apps/api/tests/test_scope.py`: a supervisor assigned partway down an **eight-level** tree reaches 100% beneath it and 0% outside; with no assignment reaches nothing; a withdrawn assignment stops working on the next request (FR-034, FR-035, FR-036, SC-007) — **Done 2026-12-14 (Wave 1):** `apps/api/tests/integration/test_scope.py` (6) — eight-level tree; the docstring names the probe route used, since no production route yet serves scoped data to a Field Supervisor.

### Implementation for User Story 5

- [x] T069 [US5] `apps/api/src/api/routers/regions.py`: the four operations of `contracts/http-api.md` §2.5, writing `regions.name_en` and `regions.name_ar` as both required per `data-model.md` §4.6, mapping `P0006`, `P0007` and composite-FK violations to `region_hierarchy_invalid` with its `reason`, and a region with children or live assignments to `region_in_use`. **Every create, rename, re-parent and delete writes one `audit.write` row in the same transaction** (FR-031, FR-032, FR-039) — **Done 2026-12-14 (Wave 1):** `api/routers/regions.py`; the router also refuses a delete that CASCADE keys would otherwise allow (locations, market_share). `tests/integration/test_regions.py` (25). 23503 now maps by the real constraint names (`tests/unit/test_sqlstate_mapping.py`).
- [x] T070 [US5] `apps/api/src/api/routers/assignments.py`: the three operations of `contracts/http-api.md` §2.6, gated through `require_scope`. A `user_assignments.scope_type` of `location` returns **`assignment_target_not_yet_supported` 422** naming the later phase, with the request shape final so no client changes when the behaviour is enabled; `P0008` maps to `assignment_role_invalid`; `DELETE` is a revocation writing `user_assignments.revoked_at`. **Every grant and revocation writes one `audit.write` row in the same transaction** (FR-033, FR-035, FR-036, FR-038, FR-039) — **Done 2026-12-14 (Wave 1):** `api/routers/assignments.py`; `location` → `assignment_target_not_yet_supported`. **Not** gated through `require_scope`: that dependency refuses a supervisor on any route naming no region, which would block their own rows; writes are Owner/Admin only. `tests/integration/test_assignments.py` (25).

**Checkpoint**: field scope exists and is enforced in both layers, before any field work is built on
it in a later phase.

---

## Phase 8: User Story 6 — A tenant never loses its last Owner (Priority: P3)

**Goal**: every tenant has at least one Owner at all times, including under two administrators acting
in the same moment.

**Independent Test**: in a tenant with one Owner, attempt to remove them and to downgrade them — both
refused. Add a second Owner and repeat — both succeed. Then have two administrators attempt to
remove the two remaining Owners simultaneously and confirm exactly one succeeds.

### Tests for User Story 6 (write first, confirm failing)

- [x] T071 [P] [US6] `supabase/tests/080_last_owner.sql`: the last owner can be neither deleted nor downgraded; an admin can neither re-role nor remove an owner; with two owners both operations succeed; and **two concurrent downgrades leave exactly one owner** (FR-028, FR-030, SC-008) — **Ticked 2026-12-14 on evidence:** `supabase/tests/080_last_owner.sql` (12) sequential half; concurrent half `apps/api/tests/integration/test_concurrent_guards.py::test_two_concurrent_owner_downgrades_leave_exactly_one_owner` (second session observed blocked on the tenant lock, then `P0001`; exactly one owner)
- [x] T072 [P] [US6] `apps/api/tests/test_ownership.py`: `last_owner_protected` 409 surfaces on both `PATCH` and `DELETE`; transfer promotes before demoting, so the tenant has an Owner at every instant (FR-028, FR-029) — the only US6 task needing `members.py`, so it waits for T064 and T073 — **Done 2026-12-14 (Wave 1):** `apps/api/tests/integration/test_ownership.py` (7).

### Implementation for User Story 6

- [x] T073 [US6] `apps/api/src/api/routers/members.py`: add `POST /members/transfer-ownership`, Owner only, promoting the recipient **before** demoting the predecessor inside one transaction, and map `P0001` to `last_owner_protected` 409 on every path that can raise it (FR-029) — **Done 2026-12-14 (Wave 1):** `POST /members/transfer-ownership`: recipient promoted, then caller demoted, one audit row.

**Checkpoint**: all six user stories are independently functional.

---

## Phase 9: Polish & cross-cutting concerns

- [x] T074 Re-run `apps/api/tests/test_cross_tenant_sweep.py` now that every endpoint exists, and record the route count it covered — the figure SC-001 is claimed against (FR-002, SC-001) — **Done 2026-12-14 (Wave 1):** Re-run on the full surface: **22 operations** covered of 32 in the route table (10 skipped as above) — the SC-001 figure, also asserted by `test_operation_count`.
- [x] T075 [P] `apps/api/src/api/routers/audit.py`: `GET /audit-log` with its filters and `?format=csv` streaming UTF-8 with a BOM, Admin and Owner, own tenant only. `security_events` gets **no** tenant-facing operation in any form (FR-042, FR-048) — **Done 2026-12-14 (Wave 1):** `api/routers/audit.py`: filters, cursor paging, CSV with BOM and formula neutralisation built from rows fetched inside the handler. `tests/integration/test_audit_log.py` (38).
- [x] T076 [P] `apps/api/tests/test_audit_coverage.py`: every membership, role, region, assignment, tenant-setting and tenant-status change produces exactly one audit row, and the CSV export round-trips (FR-039, FR-042) — **Done 2026-12-14 (Wave 1):** `apps/api/tests/test_audit_coverage.py` (34): exactly one row per membership, role, region, assignment, tenant-setting and tenant-status change (operator SQL path for the three with no API route), none for refusals or no-ops, every action in the registry; CSV round-trips the JSON pages for five filter sets.
- [x] T077 [P] `supabase/tests/140_erasure.sql`: `app.erase_person` leaves every audit row byte-identical, two erased people stay distinguishable by actor reference, the account survives disabled, and deleting an `auth.users` row that has audit rows **fails** (FR-043, FR-044, FR-045, FR-045a) — **Ticked 2026-12-14 on evidence:** `supabase/tests/140_erasure.sql` (13). **Found a defect**: `erase_person` left the account enabled with its real address (FR-045a); fixed by `0050_erase_person_disables_account.sql` (failed 3/13 before). PR #3 review found two more gaps, fixed by `0052_erasure_reach.sql` with `145_erasure_reach.sql` (16, failed 12/16 before) and `apps/api/tests/integration/test_erased_token.py`: the real address survived in `invitations.email`, and an unexpired token kept its roles for up to an hour
- [x] T078 [P] `supabase/tests/090_audit_append_only.sql`: `update` and `delete` on both audit tables and on `security_events` fail for owner, admin **and the table owner**; `audit.write` inserts; the action regex rejects a malformed action (FR-040, SC-009) — **Ticked 2026-12-14 on evidence:** `supabase/tests/090_audit_append_only.sql` (19): client roles and the table owner refused on all three tables, trigger attachment checked, `audit.write` inserts, malformed action 23514
- [x] T079 Freeze the contract: commit `contracts/openapi.foundation.json`, `contracts/stable.txt` and the first `contracts/CHANGELOG.md` entry, **with the two reserved slugs `self_approval_forbidden` and `invalid_transition` recorded in the frozen document as reserved for spec `005`** (`contracts/http-api.md` §4), and confirm the `contract` CI job is green (depends on T047, T051, T056, T059, T064, T069, T070, T073, T075) — **Ticked 2026-12-17 on evidence:** the freeze is in `contracts/` -- `stable.txt` holds the 88 stable operations, `openapi.foundation.json` is regenerated, and the 2026-12-17 CHANGELOG entry records the promotion, the discharged reserved slugs and spec 005 staying draft; `uv run pytest apps/api/tests/test_contract.py` 7 passed; the `contract` job is `.github/workflows/ci.yml:216` and **its run on this branch is pending CI** (the local equivalent -- regenerate and diff -- passes).
- [x] T080 Generate `packages/api-client` from the frozen document with the pinned generator — types, a typed fetch client and zod schemas — commit the output, and confirm the `client-drift` job produces no diff (depends on T079) — **Ticked 2026-12-17 on evidence:** `pnpm gen:client` regenerated 91 operations / 69 schemas from the frozen document and a second run is a no-op (`client-drift` is `.github/workflows/ci.yml:243`, **its run pending CI**); `test_client_status_matches_the_snapshot` passes.
- [x] T081 [P] Run Schemathesis over the implemented operations from `apps/api/tests/test_contract.py`: no 5xx, and every response matching the schema (depends on T079) — **Ticked 2026-12-17 on evidence:** `test_schemathesis_over_the_stable_operations` (`apps/api/tests/test_contract.py`) runs one deterministic case per stable operation against a disposable tenant: no 5xx, every documented response body schema-valid; 7 contract tests pass. It exposed, and this wave fixed, a real 500 (unbounded `headcount.count` against int4), missing `errors[]` on `validation_failed`, and undeclared 404/422 responses.
- [x] T082 [P] Confirm pytest coverage is at or above **80%** of lines on `packages/py-core/domain` and `packages/py-core/services` — **Ticked 2026-12-17 on evidence:** `pytest-cov` added to the workspace dev group; `uv run pytest apps/api/tests/unit --cov=py_core.domain` = **98%** (195 statements, 4 missed); unit + members/ownership/market-data CRUD+roles/auth routes `--cov=py_core.services` = **82%** (138 statements, 25 missed). Both above 80%.
- [x] T083 Run the Supabase advisors against the dev project and file the output with the Gate 0 record — **zero errors** (SC-011) **Run 2026-12-21 (LCCS): 0 ERROR, 2 WARN security, 0 performance — but NOT accepted as SC-011 evidence:** dev has no migrations and no tables, so the run covers none of this project's objects. Both WARNs are `public.rls_auto_enable()` (`SECURITY DEFINER`, executable by `anon`/`authenticated`), not created by this repository. Re-run after the migrations are applied. Record: `docs/phase-0-execution-checklist.md` §2.6, *Hosted dev verification record — 21 Dec 2026*. **Done 2026-12-21 (after `supabase db push`, 0001–0056):** security advisors **0 ERROR** (2 WARN on the platform's `rls_auto_enable()`, classified informational), performance **0 ERROR, 0 WARN** (INFO only: 16 unindexed FKs, 35 unused indexes on an empty database). Filed in `docs/phase-0-execution-checklist.md` §2.6, *Hosted dev re-run — 21 Dec 2026*.
- [ ] T084 Complete the hosted dev verification matrix of `quickstart.md` §3.3: a recorded `db reset`, pgTAP green on dev, self-service sign-up and anonymous identity both impossible, the magic link expiring at one hour, the redirect allow-list, the Data API returning no data path, and the three emails captured **Partial matrix 2026-12-21 (LCCS): not met.** `db reset` and pgTAP on dev not run (declined for now); sign-up **possible** (settings); anonymous identity off (settings only, no attempt); Data API **on**; magic link, redirect allow-list and emails left to the product owner. Record: `docs/phase-0-execution-checklist.md` §2.6, *Hosted dev verification record — 21 Dec 2026*. **Re-run 2026-12-21: more of the matrix met, still not complete.** Met: sign-up impossible (C1 `signup_disabled`), anonymous identity impossible (C2), 9-character password refused (C3), no Data API data path for `anon` (`42501`), advisors zero errors. Open: recorded `db reset` and pgTAP on dev (declined for now), magic-link expiry and the three emails (PO; email waits on A5), redirect allow-list evidence. Record: `docs/phase-0-execution-checklist.md` §2.6, *Hosted dev re-run — 21 Dec 2026*. **2026-12-22: still not complete.** Now met: the redirect allow-list (exact four URLs, PO's screenshot), the Data API returning no data path (B3 `PGRST002`, D41 closed), emails 1 and 2 (magic link, password reset) captured by the PO. PO walk-through the same day (test user auto-confirmed, never signed in, deleted): email 1 (magic link) captured in English and Arabic; email 2 (password reset) captured but **not** bilingual — the dev `recovery` template must be re-pasted and re-sent (D42); the magic link clicked 65 minutes after sending ended in `DNS_PROBE_FINISHED_NXDOMAIN` for the dev host, so the expiry (FR-018) is **not evidenced** — repeat and record the redirect URL's `error_code`. **Repeat the same day, after re-pasting the `recovery` template:** magic link sent 12:28 and clicked 74 minutes later landed on `#error=access_denied&error_code=otp_expired` ("Email link is invalid or has expired") — **FR-018 expiry evidenced**; email 1 and email 2 (reset) both captured in English and Arabic (D42 met); the second test user (auto-confirmed, never signed in) is **kept** on dev. Open: email 3 — the invitation, sent by the API through Resend (spec 002), a separate step — and the recorded `db reset` and pgTAP on dev (C7, declined for now). Record: `docs/phase-0-execution-checklist.md` §2.6, *Hosted dev SMTP, templates and D41 — 22 Dec 2026*.
- [x] T085 Carry the end-to-end debt forward explicitly, discharging the Definition-of-Done item in `quickstart.md` §5 and Complexity Tracking deviation 3 in `plan.md`: write the six EN and AR Playwright journeys for US1–US6, one per row of `quickstart.md` §3.4, into the input documents of specs `002` and `003` — `docs/feature-briefs/002-*.md` and `docs/feature-briefs/003-*.md` — so that Principle III's bilingual acceptance gate is owned by the spec that ships the screen rather than left to prose here, then tick the §5 checkbox — **Ticked 2026-12-17 on evidence:** the six EN/AR journeys are in `docs/feature-briefs/002-market-data-model.md` and `003-company-profile-competitors.md` under "Carried E2E journeys (from spec 001 quickstart §3.4)", and `quickstart.md` §5's checkbox is ticked.
- [x] T086 Walk `quickstart.md` §4 by hand end to end, all twelve steps, and confirm each stated outcome — the last check that the specification and the build agree — **Walked 2026-12-17 against a fresh `pnpm db:reset` + `pnpm db:provision`** (a scripted session through the ROUTES, in-process app, seeded users; sign-in through the real local GoTrue, every later call with a harness RS256 token because local GoTrue signs HS256 only — the same seam `scripts/live_api_server.py` documents). **Left UNTICKED: one step is PARTIAL.** **1 PASS** sign-in 200 with a session; **2 PASS** `GET /me` with no header lists every membership with its tenant status; **3 PASS** 400 `tenant_header_missing`; **4 PARTIAL** — the step names `GET /regions/{id}`, which does not exist (405: the contract has only PATCH/DELETE on that path); walked through `PATCH /regions/{tenant-B id}` instead: 404 `not_found` byte-identical to a never-issued uuid, one `security_events` row (`cross_tenant_write`, read as the DB superuser: no platform-admin route exists, FR-048, and the seed has no `platform_admins` row), nothing in tenant B's `GET /audit-log`; **5 PASS** 403 `tenant_not_member` for a random tenant id, byte-identical to a real non-member tenant; **6 PASS** suspended member signs in (200), `GET /tenant` 423 `tenant_suspended`, `GET /me` shows the status; **7 PASS** region assignment 201, the supervisor reads only their own rows, `scope_type: location` 422 `assignment_target_not_yet_supported` (reason `P2`, asserted by `test_assignments.py:271`); **8 PASS** re-role to viewer revokes both assignments with one `assignment.revoked` audit row each (`reason: role_changed`), restoring the role restores nothing; **9 PASS** 409 `last_owner_protected`, transfer 204, the repeat succeeds, one Owner remains; **10 PASS** 422 `region_hierarchy_invalid` reason `cycle`, then `depth_exceeded` on a ninth level; **11 PASS** eleven wrong passwords: attempts 6–10 delayed 1.2/2.3/4.3/8.2/8.2 s, the 11th 429 `rate_limited` with `Retry-After`, an unknown address gives the identical status/body sequence, and the distinct-address cap refuses the 21st address; **12 PASS** `UPDATE audit_log` as `postgres` refused: `public.audit_log is append-only`. Closes when quickstart §4 step 4 names a route that exists (e.g. `PATCH /regions/{id}`) and the step is re-walked; the walk script was throwaway and is not committed — **Ticked 2026-12-19 on evidence:** quickstart §4 step 4 corrected to `PATCH /regions/{a-region-id-from-tenant-B}` (the route that exists) and re-walked against a fresh `pnpm db:reset` + `pnpm db:provision`: 404 `not_found` byte-identical to a never-issued uuid, one `security_events` row (`cross_tenant_write`, naming the probed region), nothing in tenant B's `GET /audit-log`, tenant B's row unchanged, no tenant or region id in the body. With steps 1-3 and 5-12 PASS from 2026-12-17, all twelve steps now PASS **Note 2026-12-20:** the reason this walk used a harness RS256 token -- 'local GoTrue signs HS256 only' -- was out of date when written: since `db36e54` (A29, 2026-12-13) local GoTrue signs ES256 and the API verifies it from its startup JWKS. Real sign-in end to end is now covered by `pnpm e2e:prod` (spec 010 T090).

---

## Dependencies & execution order

### Phase dependencies

- **Setup (Phase 1)**: T001 first, before any migration; T006 and T007 need the Resend keys of action **A5**
- **Foundational (Phase 2)**: needs Setup — **blocks every user story**
- **User stories (Phases 3–8)**: all need Phase 2, and **none needs another story**. US1 goes first; the rest may then run in parallel
- **Polish (Phase 9)**: needs every story whose endpoints it freezes

### User story dependencies

- **US1 (P1)**: independent. Its API-level sweep broadens as later endpoints land, which T043's generator handles and T074 confirms
- **US2 (P1)**: independent
- **US3 (P1)**: independent
- **US4 (P2)**: independent
- **US5 (P2)**: independent. T067 is pgTAP and drives the re-role path in SQL, so it needs no router
- **US6 (P3)**: independent at the data layer — T071 is pgTAP and needs no router. Only T072, a pytest suite, waits for T064 and T073

### Within each story

Tests are written and **failing** first, then: repositories → routers → audit wiring. Schema and
pipeline are already in place from Phase 2.

### Parallel opportunities

- T003, T004 and T005 in Setup
- T009 with T010; then T016, T020 and T021 together; T023 with T024; T027–T032 all together; T035 with T036
- Every test task inside a story phase — all are marked [P]
- Once Phase 2 is done, US2, US3, US4, US5 and US6 can proceed on separate writers in separate
  worktrees; US1 goes first because nothing else matters if it fails
- T075, T076, T077, T078, T081 and T082 in Polish

---

## Parallel example: User Story 1

```bash
# All seven US1 tests, written first and confirmed failing:
Task: "supabase/tests/030_isolation.sql — every role × every tenant-owned table"
Task: "supabase/tests/035_non_member.sql — no membership, and anon"
Task: "supabase/tests/050_tenant_immutability.sql — tenant_id cannot move"
Task: "supabase/tests/060_composite_fk.sql — no cross-tenant reference"
Task: "apps/api/tests/test_security_events.py — refusals recorded, never to the victim"
Task: "apps/api/tests/test_timing.py — byte-identical, within 10% of median"
Task: "apps/api/tests/test_cross_tenant_sweep.py — generated over the route table, plus the switch"
```

---

## Implementation strategy

### MVP first (User Story 1)

1. Phase 1 Setup — T001 to T007
2. Phase 2 Foundational — T008 to T036, **the whole schema and pipeline, for the four reasons at the top of this file**
3. Phase 3 User Story 1 — T037 to T047
4. **Stop and validate**: run the SQL-level sweep across two tenants and five roles
5. Nothing else in the specification matters if this fails, so do not proceed past a red T037–T043

MVP scope is therefore **T001–T047**, and it is self-contained: no task in it depends on a task
outside it.

### Incremental delivery

Phase 2 closes at **Gate 0** with pgTAP green from an empty database. Phases 3–8 are **P1**, and each
closes an increment: US1 isolation → US2 revocation → US3 the only door in → US4 the role model →
US5 field scope → US6 the last Owner. Phase 9 freezes the contract the next three specs build on.

### Who writes what (Principle IX)

| Tasks | Writer |
|---|---|
| T003, T008–T026, T037–T040, T048, T061, T063, T066, T067, T071, T077, T078 — every migration, policy, trigger, security-definer function, bootstrap script and the whole pgTAP suite | **Claude Code**, never delegated |
| T027–T030, T033–T036, T044–T046, T055, T056 — the authentication, authorization, scope and refusal layers | **Claude Code**, never delegated |
| T047, T051, T057, T059, T064, T065, T069, T070, T073, T075 — router and service bodies behind a fixed contract and schema | Qwen Code |
| T004, T025, T041–T043, T049, T050, T052–T054, T062, T068, T072, T076 — pytest bodies, fixtures and seeds | Nemotron 3.5 Super VL |
| T058 — the web lint rule | GLM-5.3 |
| T001, T002, T031, T032, T079, T080, T085 — shared manifests, contracts and documentation | **Claude Code** as integration owner |

Every delegated diff passes `/sparc:reviewer`, then Claude Code's review against this plan, then CI
(D45). One writer per layer, each in its own worktree with a non-overlapping file scope.

---

## Notes

- **Test-first is structural here, not a preference.** Each migration task means: write the pgTAP
  assertions, run them, see them fail, then write the DDL. For security-relevant paths Principle IX
  requires the failing test to exist *before* the work is delegated
- `data-model.md` is the canonical source for every field constraint; tasks cite `Entity.field`
  rather than restating rules, so there is one place to change a constraint
- [P] means different files and no dependency on an incomplete task
- Commit after each task or logical group; stop at any checkpoint to validate a story on its own
- **Blocking at Gate 3 / R1, not here**: action **A23** — production on Pro with breached-password
  refusal verified. T060 records the dev-side limit; the production verification is not this
  feature's to close

---

## Corrections applied 2026-12-03

`/speckit-analyze` found fifteen defects in the first draft of this file and in its sibling
artifacts. All are fixed here or in the file named.

| Finding | Fix |
|---|---|
| **C1** Principle III's bilingual end-to-end gate had no task | **T085** now carries the six EN/AR journeys into specs `002` and `003` and discharges `quickstart.md` §5 |
| **I1** US1's endpoints needed the acting-tenant dependency from US2's phase | `active_tenant` and the four outcome mappings moved to Phase 2 as **T033** and **T034** |
| **I2** `PATCH /tenant` is Admin-only but `require_role` sat in US4's phase | moved to Phase 2 as **T035** |
| **I3** US1 wired an out-of-scope refusal point that US5's phase created | `require_scope` moved to Phase 2 as **T036** |
| **G1** SC-010 had no task and was unmeasurable without a screen | rescoped in `spec.md` to sign-in latency, asserted in **T054** |
| **G2** FR-039's audit writes were tested but unimplemented for three change categories | added to **T047** (tenant settings), **T069** (regions) and **T070** (assignments) |
| **I4** D48–D53 were implemented from Phase 2 but recorded only in Phase 9 | recording moved to **T001**, the first task in the feature |
| **I5** test inventory drift — 16 vs 17 pgTAP files, 12 vs 13 pytest suites | `plan.md` scale line and `quickstart.md` §3.1–3.2 corrected |
| **U1** generated schema documentation is outside this spec's declared scope | that task removed; it belongs to `docs/phase-0-execution-checklist.md` |
| **G3** US1 scenario 2's tenant switch had a fixture but no assertion | folded into **T043** |
| **I6** the spec-quality checklist's validation record stopped at 2026-12-02 | iteration 4 recorded in `checklists/requirements.md` |
| **G4** FR-018 was covered but never cited | cited in **T006** |
| **I7** `plan.md` said 5 generic and 6 specific triggers | corrected to 4 and 7; the eleven names were already consistent |
| **I8** the dependency note overstated US5's and US6's reliance on `members.py` | corrected: only **T072** waits for a router |
| **G5** the two reserved problem slugs were documented but unfrozen | recorded in **T079** |
