# Phase 0 Execution Checklist

**Version:** 1.3 · **Date:** 2026-12-11 · **For:** the product owner and Claude Code
**v1.3 retargets P0.1c to Next.js 16.5.x** (**D54**, **D55**, ADR
`decisions/0012-nextjs-16-active-lts.md`, constitution **1.5.0**; **D2 superseded**). One row
changes, plus the acceptance criteria that verify it. No task is added or removed, no owner or
dependency changes, the P0 window and **Gate 0 Thu 17 Dec 2026** are untouched, and the CI job
count stays at 13 — the new ESLint step and the new **D54 off-flags assertion** both live inside
`web-lint`.
**v1.2 records the product owner's approvals of 2026-12-02.** All five §1 entry criteria are
**PASS**, and the four Gate 0 decision criteria (X-j to X-m) are **cleared**.

> ## ✅ PHASE 0 AUTHORISED
>
> **P0 Day 1 = Thu 3 Dec 2026** — the first Saudi working day after the approvals were recorded on
> Wed 2 Dec. Duration **7 Saudi working days**, unchanged: Thu 3, Sun 6, Mon 7, Tue 8, Wed 9,
> Thu 10, Sun 13 Dec. **Gate 0 stays at the approved Thu 17 Dec 2026**, leaving **4 working days of
> float** against A2, A5 and A8. Evidence of record: `open-items.md` §7.1.

*The original Wed 2 Dec → Thu 10 Dec window **lapsed un-started** — the entry criteria were not met
at the start of Wed 2 Dec, which became the day they were obtained instead. Arithmetic and the full
cascade are in `implementation-plan.md` §10.3.*

**Verified repository baseline (2026-12-02):** commit `08bb76c` is contained in `origin/main`;
**338 files tracked**; working tree clean. `open-items.md` §6.2 is the baseline of record and the
only place that states the current `HEAD` and `origin/main`.

In execution order. **No task in §2 onward starts until every row in §1 is PASS.**
Design of record: `design/p0-monorepo-and-ci.md`, `design/p0-core-schema.md`,
`design/p0-foundation-tables.md`, `design/p0-auth-and-contract.md` (D35).

**PO?** = does this need product-owner approval or action.
Owner **CC** = Claude Code · **PO** = product owner · **CD** = Claude Design.

---

## 1. Entry requirements — the gate on starting Phase 0

| ID | Description | Owner | Dependencies | Deliverable | Acceptance criteria | Verification | PO? |
|---|---|---|---|---|---|---|---|
| **E1** | ~~Approve plan **v2.3**~~ · **PASS, 2 Dec** | PO | — | A written approval, dated, naming v2.3 | **Met.** The approval names **v2.3 (v2.3.2)**; it states that **C9, C10, A18, A19, A20 and A21 remain open and outside it**; and it confirms **C3, C4, C5 and C8 adopted but not closed** | `implementation-plan.md` status line reads *approved planning baseline*, dated; `open-items.md` A6 **closed**, §7.1 holds the evidence | Done |
| **E2** | ~~Publish and ratify constitution **1.4.0**~~ · **PASS, 2 Dec** | PO | — | `.specify/memory/constitution.md` ratified at 1.4.0 | **Met.** *"I ratify constitution 1.4.0 as published. Version 1.3.0 is recorded as skipped."* The footer records the ratification date; the Sync Impact Report records it and clears the two "pending A18" qualifiers in Principles I and VI | `grep -rn "1\.3\.0" docs/` returns only historical notes; C7 **closed** | Done |
| **E3** | ~~Adopt the decision-ID crosswalk and the lost-v3 baseline~~ · **PASS, 2 Dec** | PO | — | C1 and C2 marked approved | **Met.** The §2 crosswalk and plan v2.3 plus ADRs 0001–0011 adopted as the baseline; **D13 and D16 Reserved permanently** | `open-items.md` §2 and §3 statuses; ADR 0009 **Accepted** | Done |
| **E4** | ~~Accept the R1/R2 split (**C6 / D32**) and the rebaselined calendar (**C11**)~~ · **PASS, 2 Dec** | PO | — | C6, D32 and C11 marked approved | **Met.** Both approved separately and explicitly: the two-tier structure, and the dates **Gate 0 Thu 17 Dec 2026 · R1 Thu 4 Feb 2027 · R2 Thu 18 Mar 2027** | `roadmap.md` §2 and §5 confirmed; ADR 0008 **Accepted** | Done |
| **E5** | ~~Initial commit and push~~ · **PASS, 2 Dec** | CC | — | Commit `08bb76c`, 338 files, 60,321 insertions, pushed to `origin/main` | **Met.** `git log` shows the commit; `git rev-parse HEAD` equals `git rev-parse origin/main`; the pushed constitution reads **1.4.0**, not the template; working tree clean | Verified as stated | Done |

**Gate:** all five PASS → Phase 0 starts. Any FAIL → Phase 0 does not start, whatever the calendar
says.

**Current position: all five PASS, recorded Wed 2 Dec 2026. The gate is open and §2 may begin on
P0 Day 1, Thu 3 Dec 2026.**

**What the early approval bought.** Approval landed on **Wed 2 Dec**, six days inside the Tue 8 Dec
deadline. That did **not** pull Gate 0 forward — it bought **4 working days of float** against
**A2**, **A5** and **A8**, whose external lead times (DNS propagation, Resend domain verification,
two theme token sets) are what Gate 0's email and token criteria actually wait on. Those three
actions are still open and are now the only things that can move Gate 0.

---

## 2. Phase 0 implementation work

Critical path: **P0.1 → P0.3 / P0.4 → P0.6.** The OpenAPI freeze depends on the tables existing;
that is the rule, not a side effect. P0.2 and P0.7 run alongside it.

### 2.1 Day one — before any schema work

| ID | Description | Owner | Dependencies | Deliverable | Acceptance criteria | Verification | PO? |
|---|---|---|---|---|---|---|---|
| **P0.0** | **Day 1, Thu 3 Dec. Python 3.15 wheel check.** Run `uv sync` on a clean 3.15 interpreter and confirm a binary wheel — not an sdist build — for the P0 set: `pydantic-core`, `asyncpg`, `cryptography`, `PyJWT`, `orjson`, `greenlet`. Also check `psycopg[binary]`, `Pillow`, `PyMuPDF`, `pandas`, `numpy`, `openpyxl`, `playwright` and record the result | CC | E1–E5 | A recorded wheel-availability result | **Decision rule, fixed in advance:** every member of the P0 set has a 3.15 wheel → stay on 3.15 and re-run on day one of P2. Any P0-set member lacks one → fall back to **3.14 for the whole repository** immediately and record a decision in `docs/decisions/` | The recorded output, filed with the gate record. Mixing interpreters across deployables is not an option: `py-core` is shared by `api` and `worker` | No |

Resolves or triggers risk **R12** on day one rather than in January.

### 2.2 P0.1 — Monorepo scaffold

| ID | Description | Owner | Dependencies | Deliverable | Acceptance criteria | Verification | PO? |
|---|---|---|---|---|---|---|---|
| **P0.1a** | Create the layout of `design/p0-monorepo-and-ci.md` §1: `apps/{web,api,worker}`, `packages/{py-core,api-client}`, `supabase/`, `contracts/`, `scripts/`, `specs/`, `.github/workflows/` | CC | P0.0 | The directory tree with its manifests | Matches §1 exactly, including the two documented departures (tokens in `apps/web/design/`, `contracts/` at top level) | Directory listing against §1 | No |
| **P0.1b** | pnpm workspace (`apps/web`, `packages/api-client`) and uv workspace (`apps/api`, `apps/worker`, `packages/py-core`), single `uv.lock` and `pnpm-lock.yaml` | CC | P0.1a | `pnpm-workspace.yaml`, root `pyproject.toml`, lockfiles | `pnpm install --frozen-lockfile` and `uv sync` both succeed from clean | Both commands run in CI | No |
| **P0.1c** | Exact version pinning (**D54**): Next.js **16.5.x** (no `^`, no `~`, re-asserted through the `overrides` setting in `pnpm-workspace.yaml`), **`react` and `react-dom` 19.3 exact**, **next-intl 4.17.x**, **Tailwind v4**, TypeScript **≥ 5.1** `strict`, Node 22 in `.nvmrc` and `engines` (16 requires ≥ 20.9), pnpm pinned via `packageManager`, Supabase CLI pinned in devDependencies, `requires-python = ">=3.14,<3.16"`. **React Compiler off by decision (D54), reversible** on the INP budget — it is no longer a framework constraint. `cacheComponents` / `"use cache"` and **every `experimental.*` flag** off, each needing its own decision. **Precondition: A24** — confirm the real peer ranges of `next-intl`, `@supabase/ssr`, TanStack Query and TanStack Table against `next@16.5` and `react@19.3` from each package's own metadata **before the lockfile is written** | CC | P0.1b, **A24** | Pinned manifests; the **patch-only** Renovate/Dependabot configuration (**D55**) | No frontend dependency carries a range; `pnpm why next` resolves to **16.5.x only**; the `overrides` setting in `pnpm-workspace.yaml` re-asserts `next`, `react` and `react-dom`; **CI fails if `next.config.*` enables `cacheComponents` (or the `"use cache"` directive), `reactCompiler`, or any `experimental.*` key (D54)** — read from the *resolved* config, not grepped, so a value arriving via a spread, an import or a conditional is caught; **`web-lint` invokes the ESLint CLI as its own step** (`next lint` is removed in 16 and `next build` no longer lints) against a flat config on `eslint-config-next@16` / **ESLint 9+**; the patch-only bump opens one PR per patch release and **auto-merges on a green gate**, with minor and major bumps manual — this **replaces D2's weekly advisory review**, which was a workaround for being unpatchable | Lockfile inspection; a CI assertion on the resolved Next version; one deliberate lint violation to prove `web-lint` fails without `next build`; **three negative cases, one per held-off flag, each setting it in `next.config.*` and expected to fail CI**; the A24 metadata record filed with the gate | No |
| **P0.1d** | Root orchestration scripts (`dev`, `lint`, `test`, `db:reset`, `db:test`, `gen:client`, `gen:docs`, `gen:tokens`), containing no logic. **No Makefile** — the development machine is Windows | CC | P0.1b | `package.json` scripts | Every script runs identically in PowerShell, Git Bash and CI | Run each in all three shells | No |
| **P0.1e** | Three Dockerfiles, multi-stage, non-root, slim; `.dockerignore` excluding `docs/`, `specs/`, `supabase/`, tests and caches; **no secret enters a build** | CC | P0.1c | `apps/*/Dockerfile` | Each image builds; the same image is runnable in all three environments with only environment variables differing | Local build of each image | No |

### 2.3 P0.2 — CI pipeline *(never delegated — Principle IX)*

| ID | Description | Owner | Dependencies | Deliverable | Acceptance criteria | Verification | PO? |
|---|---|---|---|---|---|---|---|
| **P0.2a** | `.github/workflows/ci.yml` with all 13 jobs of §7: `py-lint`, `py-types`, `py-test`, `web-lint`, `web-types`, `web-test`, `db`, `db-forward-only`, `contract`, `client-drift`, `schema-docs-drift`, `secrets`, `e2e`; `concurrency` cancelling superseded runs | CC | P0.1, E5 | A green CI run on a pull request | All jobs present and green; `py-test` fails under 80 % coverage on `py-core/{domain,services}`; **no job has access to a GitHub environment**, so a pull request cannot read a key | The run's job list and logs | No |
| **P0.2b** | The three guards: `scripts/check_migrations.py` (forward-only manifest), the `contract` OpenAPI freeze diff, `schema-docs-drift` | CC | P0.2a | Three scripts plus their jobs | Each guard **fails** on a deliberately introduced violation — a rewritten migration, a changed `stable` operation, a hand-edited generated doc | Run each negative case once and record it | No |
| **P0.2c** | The RTL lint guard: `web-lint` fails on any physical direction — CSS `left`/`right`, `margin-left`, `padding-right`, `text-align: left\|right`, and Tailwind `ml-*`, `mr-*`, `pl-*`, `pr-*`, `left-*`, `right-*`, `text-left`, `text-right`, `border-l*`, `border-r*`, `rounded-l*`, `rounded-r*` | CC | P0.2a | A lint rule | A component using `ml-4` fails CI | One negative test case | No |
| **P0.2d** | Pre-commit: Ruff lint and format, trailing whitespace, end-of-file fixer, large-file guard, **gitleaks**, and a check that no `.env*` file is ever staged | CC | P0.1 | `.pre-commit-config.yaml` | Staging a file containing a fake key is refused | One negative test case | No |
| **P0.2e** | Create the three **environment-scoped** GitHub environments (`development`, `staging`, `production`) with their secret names declared and empty: `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `API_DB_URL`, `RESEND_API_KEY_*`, `JWT_JWKS_URL`, `ANTHROPIC_API_KEY`, **`OPENAI_API_KEY`**, **`GEMINI_API_KEY`** | CC creates the environments; **PO enters every value** | P0.2a, A5, A10 | Named environments, wired into the workflow | The deliverable is the named, empty environments plus the wiring — **finishable before any value exists**. Claude never handles a key value | GitHub environment settings page | **Yes** — values only |

### 2.4 P0.3 — Core schema *(never delegated)*

Migration order is fixed: `design/p0-core-schema.md` §2, twelve migrations.

| ID | Description | Owner | Dependencies | Deliverable | Acceptance criteria | Verification | PO? |
|---|---|---|---|---|---|---|---|
| **P0.3a** | Migration 1: schemas `app` and `audit`; extensions `postgis`, `pg_trgm`, `pgtap`, `pg_cron`; **the privilege baseline** that revokes `anon`'s default privileges on tables, sequences and functions plus `usage on schema public` | CC | P0.1 · **A18 closed 2 Dec**: D43 (`pgtap`) and D41 (the Data API pairing) are both approved | One migration file | `anon` holds zero privileges catalogue-wide after it runs | pgTAP `010_grants` | No — D41 and D43 decided |
| **P0.3b** | Migration 2: the five enums. `app.member_role` has **five** values (D36). Never compared ordinally | CC | P0.3a | One migration | `member_role` has exactly five labels | pgTAP; `\dT+` | No |
| **P0.3c** | Migration 3: generic triggers `app.tg_tenant_id_immutable`, `tg_set_updated_at`, `tg_append_only`, `tg_columns_immutable` | CC | P0.3a | One migration | Each raises on its violation | pgTAP `050_tenant_immutability`, `090_audit_append_only` | No |
| **P0.3d** | Migration 4: the nine authorization helpers, **all PL/pgSQL** (never `language sql`), `stable`, `security definer`, `set search_path = ''`, execute granted only to `authenticated`. Includes **`app.has_membership`** (D38) | CC | P0.3c | One migration | Created before the tables they read, which is legal only because PL/pgSQL bodies are not resolved at creation | pgTAP `070_helpers` | No |
| **P0.3e** | Migration 5: `audit_log` (`tenant_id NOT NULL`) **and `platform_audit_log`** (D37), with `audit.write` and `audit.write_platform`; append-only enforced three ways | CC | P0.3d | One migration | `UPDATE` and `DELETE` fail for owner, admin **and the table owner**; the action regex rejects a malformed action | pgTAP `090_audit_append_only` | No |
| **P0.3f** | Migrations 6–12: `tenants`, `profiles` (+ the `auth.users` trigger), `memberships` (+ last-owner guard), `platform_admins`, `invitations` (+ column grants, `app.accept_invitation`), `regions` (+ cycle guard), `user_assignments` (+ the `location_id` CHECK). Every table: `tenant_id`, RLS, **exactly four named policies**, composite unique key, immutability trigger, explicit grants, leading tenant index, timestamps | CC | P0.3e · **A19 closed 2 Dec**: D40 approved, so the `user_assignments` `CHECK (location_id is null)` is the agreed P0 shape | Seven migrations | Every house rule in `p0-core-schema.md` §3 holds on every table | pgTAP `020_rls_coverage` counts policies catalogue-wide | No — D40 decided |
| **P0.3g** | `profiles.theme` column (`dark` default / `light`) per **D47** | CC | P0.3f · **A21 confirmed 2 Dec** | Part of migration 7 | Default is `dark` | pgTAP `110_profiles` | No — D47 confirmed |

### 2.5 P0.4 — Helpers and the privilege baseline

Delivered by P0.3a and P0.3d above; listed separately in the plan because `p0-core-schema.md` §4
and §7 are its design.

| ID | Description | Owner | Dependencies | Deliverable | Acceptance criteria | Verification | PO? |
|---|---|---|---|---|---|---|---|
| **P0.4a** | pgTAP suite: all 13 files of `p0-foundation-tables.md` §8. `010_grants` and `020_rls_coverage` written as **catalogue queries**, not per-table assertions, so a table added later without policies fails the suite the day it is written | CC (**never delegated** — pgTAP is the proof of tenant isolation, not an ordinary test layer) | P0.3 | `supabase/tests/*.sql` | `supabase test db` green; `000_setup.sql` provides the four `tests.*` helpers with no third-party database dependency | The `db` CI job | No |

### 2.6 P0.5 — Auth configuration *(dev only)*

| ID | Description | Owner | Dependencies | Deliverable | Acceptance criteria | Verification | PO? |
|---|---|---|---|---|---|---|---|
| **P0.5a** | Apply every row of `p0-auth-and-contract.md` §2 to the **dev** project: sign-ups disabled, anonymous sign-ins disabled, email confirmation required, 10-character password policy, leaked-password protection on, 3600 s magic-link lifetime, refresh-token rotation, **asymmetric JWT signing**, the four-entry redirect allow-list, MFA off but `aal` logged, lowest workable auth rate limits, **Data API exposed schemas: none** | CC | E1–E5 (all PASS) · **A18/D41 approved 2 Dec** | A reviewed checklist, applied and filed with the gate record | Every row applied and recorded. `config.toml` mirrors it for the local stack; the **hosted** project is dashboard/Management-API configured, so the deliverable is the filed checklist. A Management-API drift check is a **P1** candidate, explicitly not P0 | The filed checklist plus a dashboard screenshot per section | No — D41 decided |
| **P0.5b** | Resend SMTP in Supabase (location 1 of three): `smtp.resend.com:465`, user `resend`, sender `no-reply@littlecutespy.app` | CC wires; **PO enters the password** | A5 | SMTP configured in dev | A test email leaves Supabase | The Gate 0 email test | **Yes** — key value |
| **P0.5c** | **One bilingual template** per Supabase-sent auth email — English block, then an Arabic block in a `dir="rtl" lang="ar"` container, both carrying the same action link (D42). Localised API-owned templates for invitations | CC | A5 · **A18/D42 approved 2 Dec** | Four auth templates + the invitation template | Both blocks render correctly **in Gmail and Outlook web**; logical properties only, no layout left to the client | Received emails, captured | **Yes** — the Resend password (A5) only; D42 is decided |
| **P0.5d** | `supabase/scripts/create_api_user.sql` — **P0.9** | CC writes; **PO runs it** with the password | P0.3a | One script plus a runbook entry | `api_user` exists with `login noinherit`, is a member of `authenticated` **and nothing else**, holds no `rolbypassrls`, and has the statement and idle timeouts set. The password cannot live in a migration | pgTAP `015_connection_role` asserts all four negatives | **Yes** — runs it |
| **P0.5e** | `supabase/scripts/bootstrap_platform_admin.sql` — **P0.10** | CC writes; **PO runs it** with their user id | P0.3f | One script plus a runbook entry | Exactly one `platform_admins` row in dev. **Without it no tenant can be created in P1** | `select count(*) from platform_admins` | **Yes** — runs it |

#### P0.5 evidence record — filed 3 Dec 2026

This is the filed checklist that **P0.5a**'s deliverable calls for. It separates what is verified in
the repository from what is not yet evidenced, because a record that implies more than was checked
is worse than no record.

**Verified in the repository** (`supabase/config.toml`, reviewed 3 Dec):

| Setting | Local stack | Key used |
|---|---|---|
| Data API off | ✅ | `api.enabled = false` — `api.schemas` cannot express "none", as `public` and `storage` are force-included |
| Postgres 17 | ✅ | `db.major_version` |
| Sign-ups disabled | ✅ | `auth.enable_signup = false` (`GOTRUE_DISABLE_SIGNUP`, every provider). **Corrected 2026-12-14:** `auth.email.enable_signup` was also `false`, but the CLI maps it to `GOTRUE_EXTERNAL_EMAIL_ENABLED` — it disabled email *sign-in* entirely (`email_provider_disabled`). It is now `true`; on a hosted project the dashboard's "Enable Email provider" must likewise stay **on** while "Allow new users to sign up" stays off |
| Anonymous sign-ins disabled | ✅ | `auth.enable_anonymous_sign_ins` |
| Email confirmation required | ✅ | `auth.email.enable_confirmations` |
| Magic-link lifetime 3600 s | ✅ | `auth.email.otp_expiry` |
| Refresh-token rotation | ✅ | `auth.enable_refresh_token_rotation`, `refresh_token_reuse_interval = 10` (the default; shorter is stricter) |
| Redirect allow-list | ✅ | `auth.additional_redirect_urls`, four **exact** URLs — Supabase supports globs here, but they are deliberately not used; only callbacks we control are allowed |
| MFA off, `aal` logged | ✅ | `auth.mfa.totp.*` off; `aal` is read and audited by the API, never gated on |
| Auth rate limits | ✅ | `auth.rate_limit.email_sent = 2`, `token_verifications = 30` — Supabase's defaults, which are already the lowest workable values |
| Four bilingual templates | ✅ | `auth.email.template.{magic_link,confirmation,recovery,email_change}` with bilingual subjects |

**Hosted-only, and therefore NOT evidenced by any file in this repository.** Four settings in
`p0-auth-and-contract.md` §2 have no `config.toml` equivalent and exist only on the dev project,
applied through the dashboard or the Management API:

| Setting | Status | Evidence still owed |
|---|---|---|
| 10-character password minimum | ⬜ **not evidenced** | Dashboard capture, plus the T060 check that a nine-character password is refused |
| Required password character classes | ⬜ **not evidenced** | Dashboard capture |
| Leaked-password protection | ⬜ **not applicable on dev** | Pro-plan only. Dev stays Free and enforces length only; production verification is action **A23**, blocking at Gate 3 / R1. **Do not record this as satisfied anywhere** |
| Asymmetric JWT signing | ⬜ **not evidenced** | Dashboard capture of the signing-key configuration |

**P0.5b (Resend SMTP)**: ⬜ wired in `config.toml` with `pass = "env(RESEND_SMTP_PASSWORD)"`, so no
key is committed. The key value itself is action **A5** and is the product owner's to enter. Not
evidenced until a test email leaves Supabase.

**P0.5c (templates)**: ✅ authored and registered — four files in `supabase/templates/`, one per
Supabase-sent auth email, each English-then-Arabic with the Arabic block in a
`dir="rtl" lang="ar"` container and both blocks carrying the same action link. Supabase's own
`invite` template is deliberately absent: invitations are API-owned and localised per recipient
through the Resend API (spec `002`). ⬜ The Gmail and Outlook-web render check in the acceptance
criteria is **not** done and needs a live send, so it waits on A5.

**P0.5d, P0.5e**: not started. They are tasks **T023** and **T024** of spec `001`.

**Net**: P0.5 is **part complete**. The local mirror and the templates are done and reviewed; the
hosted application, the four hosted-only settings and the email render check are outstanding, and
three of them wait on the product owner (A5) rather than on engineering.

#### Hosted dev verification record — 21 Dec 2026

Read-only checks against the **dev** project, **LCCS** (Supabase, `eu-west-1` — a recorded dev-only
region exception, **D59**), each call approved by the product owner in advance. The project ref, URL
and keys are deliberately **not** written here; the dashboard is where they live. Calls were made
through the Supabase MCP connection and plain HTTPS with the project's publishable key; nothing was
written to the project.

**Headline: the P0 schema and the P0.5 auth configuration are not on dev.** The project has no
migration history and no tables, and public sign-up is open. Every hosted Gate 0 item below that
depends on either is therefore **not met**, and a zero-error advisor run on an empty database is not
evidence for SC-011.

| # | Check | Result | Status |
|---|---|---|---|
| A1 | Project details | `LCCS`, region **`eu-west-1`**, Postgres 17, `ACTIVE_HEALTHY` (resumed by the PO on 21 Dec; it was paused) | Recorded |
| A2 | Migration history | **Empty** — none of `0001`–`0056` applied | ❌ schema absent |
| A3 | Tables in `public`, `app`, `audit` | **None** | ❌ schema absent |
| A4 | Security advisors | **0 ERROR**, 2 WARN — both on `public.rls_auto_enable()`, a `SECURITY DEFINER` event-trigger function executable by `anon` and `authenticated` via `/rest/v1/rpc/`. **Not created by this repository** (no migration defines it); it appears to come from a project-level option outside our migrations | ⚠️ zero errors, but vacuous (no project objects) |
| A5 | Performance advisors | **0 lints** | ⚠️ vacuous (no project objects) |
| A6, A7 | Project URL, publishable keys | Read for B1–B3 only; not recorded | — |
| B1 | `GET /auth/v1/settings` | `disable_signup = false` (**sign-up open**); `external.anonymous_users = false`; `mailer_autoconfirm = false` (confirmation required); providers: `email` only | ❌ sign-up · ✅ anonymous off · ✅ confirmation |
| B2 | `GET /auth/v1/.well-known/jwks.json` | One key, `EC` P-256, `ES256`, `use = sig` | ✅ asymmetric signing |
| B3 | `GET /rest/v1/tenants` | HTTP 404 `PGRST205` "Could not find the table 'public.tenants' in the schema cache" — PostgREST is serving `public`, so **exposed schemas is not "none"** (D41). The table is absent only because the schema is | ❌ Data API on |

One call outside the approved list is recorded here, as it was reported to the product owner: a
`GET /rest/v1/rpc/rls_auto_enable` probe. It returned HTTP 400 `0A000` ("cannot display a value of
type event_trigger"); an event-trigger function cannot be invoked directly, so nothing ran. It does
show the RPC path is reachable by `anon`.

**A8 — SELECT-only SQL, each query approved by the product owner before it ran:**

| # | Query (summary) | Result |
|---|---|---|
| 1 | Event triggers and their functions (`pg_event_trigger` ⋈ `pg_proc`) | `public.rls_auto_enable()` backs event trigger **`ensure_rls`** on `ddl_command_end`. The other six are the platform's own (`pgrst_ddl_watch`, `pgrst_drop_watch`, `issue_pg_cron_access`, `issue_pg_net_access`, `issue_pg_graphql_access`, `issue_graphql_placeholder`, all in `extensions`) |
| 2 | `EXECUTE` grants on `rls_auto_enable` | `PUBLIC`, `postgres`, `anon`, `authenticated`, `service_role` |
| 3 | `count(*)` from `auth.users` (count only) | **0** — the open sign-up has not been used |
| 4 | Relations per non-system schema | `public` **0**; platform schemas only (auth 140, storage 37, realtime 13, vault 4, extensions 2) |

**`rls_auto_enable()` is classified INFORMATIONAL.** It is the platform's project-level "enable RLS
on new tables" option, not an object of this repository. Although `anon` and `authenticated` hold
`EXECUTE`, it returns `event_trigger`, and Postgres refuses to call such a function directly (the
`0A000` above), so no client role can invoke it on our tables. It runs only inside DDL, where it
enables RLS on new `public` tables — which every migration here already does, and which
`020_rls_coverage` requires. The two advisor WARNs are therefore accepted as informational. It will
fire during the migration push; that is expected and harmless.

**Not run, and why:**

| Check | Reason |
|---|---|
| C1 sign-up attempt, C2 anonymous attempt | Approved only if B1 showed both disabled. B1 shows sign-up **open**, so C1 would create a user and send mail; neither was run |
| C3 nine-character password (T060) | Held: the only way to create the throwaway user is the open sign-up path (C1's), the minimum is very likely still the platform default because P0.5a is not applied, and deleting the user needs the service-role key or a `DELETE` on `auth.users`, neither approved |
| C4 redirect allow-list | Declined by the PO — read it in the dashboard |
| C5 magic-link expiry, C6 three emails | Product owner's own checks; the Resend key (A5) is not touched |
| C7 `db reset --linked`, `test db --linked` | Declined by the PO for now |

**What closes these**, in order: apply P0.5a in the dashboard (sign-ups off, exposed schemas none,
password minimum 10 with character classes, the rest of `p0-auth-and-contract.md` §2); apply migrations `0001`+ to dev with
`supabase link` + `supabase db push` (non-destructive; the product owner enters the database password;
`db reset --linked` and `test db --linked` stay declined);
then re-run A2–A5, B1, B3 and C1–C3.

#### Hosted dev re-run — 21 Dec 2026, after the dashboard changes and the migration push

Same project (LCCS), same rules: each call approved in advance, read-only except the three
sign-up attempts approved as C1–C3, no ref, URL or key written here.

**What changed in between (product owner):** the P0.5a dashboard settings were applied — password
minimum **10** with letters and digits, email OTP / magic-link lifetime **3600 s**, JWT expiry 3600 s,
refresh-token rotation on with a reuse interval, MFA off, auth rate limits lowered, Site URL and
redirect URLs set, Data API disabled, and finally sign-up disabled. Leaked-password protection stays
**off**: it is Pro-only and **not verifiable on Free** (A23 verifies it on production). Migrations
were applied with `supabase link` + `supabase db push` — non-destructive, **no `--include-seed`**,
no `db reset --linked`, no `test db --linked`. The push stopped at `0021`, and resumed from it once
the product owner had confirmed that the role `search_path` in `pg_db_role_setting` includes
`extensions` (see **A33**).

| # | Check | Result | Status |
|---|---|---|---|
| A2 | Migration history | `0001`–`0056`, all 56, in order | ✅ |
| A3 | Tables in `public`, `app`, `audit` | 29 tables in `public`, **every one `rls_enabled`**, 0 rows each | ✅ |
| A4 | Security advisors | **0 ERROR**; 2 WARN, both `public.rls_auto_enable()` — informational, as classified above | ✅ SC-011 |
| A5 | Performance advisors | **0 ERROR, 0 WARN**; INFO only: 16 unindexed foreign keys, 35 unused indexes (expected on an empty database) | ✅ |
| C3 | Sign-up with a **9-character** letters-and-digits password, throwaway `example.com` address (sign-up still on) | HTTP 422 `weak_password`, "Password should be at least 10 characters.", reasons `[length]`; `auth.users` count **0** afterwards — no user, nothing to clean up | ✅ FR-017 (length) |
| B1 | `GET /auth/v1/settings` | `disable_signup = true`, `anonymous_users = false`, `mailer_autoconfirm = false`, providers: `email` | ✅ |
| B2 | JWKS | One key, `EC` P-256, `ES256`, `use = sig` | ✅ |
| B3 | `GET /rest/v1/tenants` as `anon` | HTTP 401 `42501` "permission denied for schema public" — **no data path** for `anon` (the privilege baseline revokes schema usage). The answer still comes from PostgREST, so "exposed schemas: none" (D41) is **not** evidenced from outside: possibly propagation, re-check | ✅ FR-004 outcome · ⚠️ D41 setting |
| C1 | Email sign-up, policy-valid password, throwaway address | HTTP 422 `signup_disabled`, "Signups not allowed for this instance"; no user | ✅ FR-014 / SC-005 |
| C2 | Anonymous sign-in | HTTP 422 `anonymous_provider_disabled`; no user | ✅ FR-015 |
| — | `auth.users` count after C1–C3 (count only) | **0** | ✅ clean |

**Still open for Gate 0 on dev:** Resend SMTP and the three captured emails (A5, the product owner's);
the magic-link expiry walk-through (the product owner's); the redirect allow-list read in the
dashboard (recorded above as set, not independently evidenced); a recorded `db reset` and pgTAP on
dev (C7, declined for now); the D41 exposed-schemas setting (B3 note).

#### Hosted dev SMTP, templates and D41 — 22 Dec 2026

Same project (LCCS), same rules; no ref, URL or key written here. The dashboard work below is the
product owner's and is recorded as applied by them; the only call made from outside was one B3.

**Applied by the product owner:**

- Resend domain `littlecutespy.app` verified (SPF, DKIM, DMARC); a dev API key created and entered
  in the dashboard only — not shared, not recorded (A5).
- Custom SMTP on: `smtp.resend.com`, port 465, user `resend`; sender `no-reply@littlecutespy.app`
  (D4, matching `supabase/config.toml`), sender name `Cute Little Co Spy AI`.
- The four auth templates pasted from `supabase/templates/` (`magic-link`, `confirmation`,
  `recovery`, `email-change`) with the bilingual subjects copied from the local files (D42).
- Site URL set to the dev host; redirect URLs are exactly the four `/auth/callback` URLs of
  `config.toml` (localhost, dev, staging, production), no wildcards; screenshot taken.
- Data API disabled / exposed schemas: none (D41).
- One test user created on the product owner's own inbox; magic link 1 and a password-reset email
  received and captured (emails 1 and 2, held by the product owner).

| # | Check | Result | Status |
|---|---|---|---|
| B3 | `GET /rest/v1/tenants?select=id&limit=1` with the publishable key, run once | HTTP **503** `{"code":"PGRST002","details":null,"hint":null,"message":"Could not query the database for the schema cache. Retrying."}` — PostgREST is up but serves no schema; **no data path**, `anon` cannot read `public` | ✅ D41 — accepted by the product owner as closing D41 for dev |

**Test user and emails (product owner, 22 Dec; times Asia/Riyadh, UTC+3):**

| Item | Observed | Status |
|---|---|---|
| Test user | Created and confirmed 10:45 (auto-confirmed: **yes**, created in the dashboard; no confirmation email sent); last signed in: **never**; **deleted** afterwards | ✅ clean |
| Email 1 — magic link | Sent 11:02; received and captured, **English and Arabic** rendered | ✅ D42 |
| Email 2 — password reset | Sent 11:07; received and captured, but **not rendered in English and Arabic** | ❌ D42 — the `recovery` template on dev is not the bilingual one, or did not save; re-paste and re-send |
| Magic-link expiry | Link from email 1 clicked at 12:07, **65 minutes** after sending; the browser showed `DNS_PROBE_FINISHED_NXDOMAIN` for `dev.littlecutespy.app` | ⚠️ **not evidenced** — see below |

The expiry click is **not proof of FR-018**. The error is the browser failing to resolve the dev host
(no DNS record for `dev.littlecutespy.app` yet), which happens *after* Supabase has handled the link
and redirected to the Site URL. Whatever Supabase decided — expired or not — was carried in the
redirect URL and never shown. "Last signed in: never" is consistent with the link being refused but
does not establish it, because a successful verification that could not land on the app would also
leave no visible session. To evidence it: repeat with a fresh link, wait more than 60 minutes, and
record the full address-bar URL after the click (an expired link redirects with
`error_code=otp_expired` in it), or wait until the dev host resolves.

**Repeat walk-through (product owner, 22 Dec; times Asia/Riyadh, UTC+3), after re-pasting the
`recovery` template:**

| Item | Observed | Status |
|---|---|---|
| Test user | A second test user, created and confirmed 12:28 (auto-confirmed: **yes**, dashboard-created; no confirmation email sent); last signed in: **never**; **kept** on dev | ✅ — one test user now exists on dev |
| Email 1 — magic link | Sent 12:28; received and captured, **English and Arabic** rendered | ✅ D42 |
| Email 2 — password reset | Sent 12:29; received and captured, **English and Arabic** rendered | ✅ D42 — supersedes the failure above |
| Magic-link expiry | Link from email 1 clicked at 13:42, **74 minutes** after sending; the browser landed on `https://dev.littlecutespy.app/#error=access_denied&error_code=otp_expired&error_description=Email+link+is+invalid+or+has+expired&sb=` | ✅ FR-018 — Supabase refused the link as expired; the dev host still does not resolve, which does not affect the verdict carried in the URL |

**Still open for Gate 0 on dev:** email 3, the invitation, which the API sends through the Resend
API (spec 002) and not through Supabase — a separate step; a
recorded `db reset` and pgTAP on dev (C7, declined for now).

### 2.7 P0.6 — OpenAPI skeleton and the frozen contract

| ID | Description | Owner | Dependencies | Deliverable | Acceptance criteria | Verification | PO? |
|---|---|---|---|---|---|---|---|
| **P0.6a** | FastAPI app factory and the full request pipeline: `request_id` → log context → rate limit → `current_user()` → `active_tenant()` → `require_role()` → `require_scope()`. Handlers return **501** behind a complete typed contract | CC (auth, tenancy and scope are never delegated); Qwen Code may fill router stubs **after** the contract exists | P0.3, P0.5 | `apps/api` serving `/openapi.json` | `current_user()` caches JWKS with a short TTL and **refuses an unknown `kid`** rather than refetching. `active_tenant()` reads the database per request with the ≤ 30 s cache, bypassed for approval and platform checks | The pipeline pytest row below | No |
| **P0.6b** | The RFC 9457 problem catalogue: all 15 slugs of §4, including `self_approval_forbidden` and `invalid_transition` **reserved in P0** so the client's error handling does not change shape in P2 | CC | P0.6a | Error handlers | Every error response in the document uses the problem schema and every slug appears in it | Contract test | No |
| **P0.6c** | Stability tagging: every operation declares `x-contract-status`; the `stable` set equals `contracts/stable.txt` | CC | P0.6a | The `contract()` helper and two unit tests | A new endpoint **cannot** be silently untagged | Unit tests | No |
| **P0.6d** | Freeze the foundation surface into `contracts/openapi.foundation.json`. `stable`: health, `/me`, `/tenant`, `/members`, `/invitations*`, `/regions`, `/assignments`, `/audit-log`. **`draft`: `/fx-rates` and every `/platform/*`** | CC | P0.6c, P0.3f | The frozen snapshot — **the Gate 0 artefact** | Every `stable` operation is backed by a table that exists after migration 12. Nothing is frozen whose table or service-role path does not exist | `contract` CI job | No |
| **P0.6e** | `packages/api-client` generated from the document: types, a typed fetch client, zod schemas. Committed and drift-checked | CC | P0.6d | The generated package | Regenerating produces **no diff** | `client-drift` CI job | No |
| **P0.6f** | Prism mock against the frozen snapshot, so Track C builds against the real contract from day two | CC | P0.6d | A mock command | The mock serves every `stable` operation | Track C's first component | No |

### 2.8 P0.7 — Design tokens

| ID | Description | Owner | Dependencies | Deliverable | Acceptance criteria | Verification | PO? |
|---|---|---|---|---|---|---|---|
| **P0.7a** | `apps/web/design/tokens.json` in W3C DTCG format: colour, spacing, radius, shadow, the **EN/AR type scale** as two font stacks (Latin, IBM Plex Sans Arabic) with per-locale line-height and letter-spacing, and **two colour sets — dark (default) and light** (D47) | **CD** | A8 · **A21 confirmed 2 Dec** | `tokens.json` | Both themes complete. Arabic carries more leading at the same optical size | Design review | **Yes** — **A8** only; A21 is confirmed |
| **P0.7b** | `pnpm gen:tokens` emits `src/styles/tokens.css` — a `:root` block of **dark** defaults, a `[data-theme="light"]` block, and a `[dir="rtl"]` block — plus `tailwind.preset.ts`. Output committed and drift-checked | CC | P0.7a | The token build | A raw hex or bare pixel value in a component is a **lint failure** | `web-lint`; a drift job like `client-drift` | No |

### 2.9 P0.8 — Generated schema documentation

| ID | Description | Owner | Dependencies | Deliverable | Acceptance criteria | Verification | PO? |
|---|---|---|---|---|---|---|---|
| **P0.8a** | `scripts/gen_schema_docs.py` writes `docs/database/erd.md` (Mermaid from `pg_constraint`, composite FKs rendered **as composite**), `rls-matrix.md` (one row per table × command, flagging any table with fewer than four policies or RLS disabled) and `grants.md` (table and **column** privileges, with an `anon` section that must be empty) | CC writes the generator; Nemotron may maintain surrounding prose | P0.3 | Three generated files | Never hand-written, so a dropped RLS policy appears as a documentation diff **in the pull request that drops it** | `schema-docs-drift` CI job | No |

### 2.10 P0.11 — Repository hygiene

| ID | Description | Owner | Dependencies | Deliverable | Acceptance criteria | Verification | PO? |
|---|---|---|---|---|---|---|---|
| **P0.11a** | ~~Initial commit and push~~ | CC | — | **DONE** — commit `08bb76c`, 338 files, contained in `origin/main`; working tree clean; current `HEAD` in `open-items.md` §6.2 | Met and verified; see §1 E5 and `open-items.md` §6.2 | `git log`, `git rev-parse HEAD`, `git rev-parse origin/main`, `git branch -vv` — all consistent | Done |
| **P0.11b** | Install and authenticate the **GitHub CLI** (`gh`) — **A14** | PO | — | `gh auth status` succeeding | Not needed by any P0 task; unblocks PR, issue, milestone and board automation in P1 | `gh auth status` | **Yes** |
| **P0.11c** | **Branch protection on `main`** — **A17**. Required status checks: `py-lint`, `py-types`, `py-test`, `web-lint`, `web-types`, `web-test`, `db`, `db-forward-only`, `contract`, `client-drift`, `schema-docs-drift`, `secrets`. Plus **linear history** and **no force push**. `e2e` becomes required at **Gate 1** | **PO** (GitHub settings authorisation) | **P0.2a** (P0.11a is done) | Protection active | The checks must **exist** before they can be required, so this follows P0.2a. A direct push to `main` is refused | GitHub branch-protection settings; attempt one direct push and confirm refusal | **Yes** |

---

## 3. Testing and validation

| ID | Description | Owner | Dependencies | Deliverable | Acceptance criteria | Verification | PO? |
|---|---|---|---|---|---|---|---|
| **T1** | **pgTAP, all 13 files** | CC | P0.3, P0.4a | Green `db` job | `anon` zero privileges catalogue-wide · `api_user` shape, all four negatives · every `public` table RLS-enabled with exactly four correctly named policies · cross-tenant isolation over 8 tables × 5 roles · non-member and `anon` see nothing · a suspended tenant's member reads no business data **but can still read `tenants.status`** · `tenant_id` immutable everywhere · three composite-FK violations rejected · helper semantics incl. the region depth cap and cycle trigger · last-owner protection incl. concurrency · audit append-only against the table owner · invitations: one-live-per-email, 7-day window, 32-byte hash, **identical error for all six failure modes**, two concurrent accepts create exactly one membership · profile trigger creates exactly one row | `supabase test db` in CI | No |
| **T2** | **Pipeline tests (pytest)** — the most important Gate 0 test | CC | P0.6a | Green `py-test` | Missing `X-Tenant-Id` → **400, never resolved to a default tenant** · a tenant the caller does not belong to → 403 · a suspended tenant → 423 · an unknown **or other-tenant** id → 404 with no existence leak · an expired token → 401 | CI | No |
| **T3** | Contract tests | CC | P0.6d | Green `contract`, `client-drift` | Generated document equals the snapshot · every route tagged · the `stable` set equals `contracts/stable.txt` · every error uses the problem schema · Schemathesis finds no 5xx · regenerating the client yields no diff | CI | No |
| **T4** | Guard negative tests | CC | P0.2b | Three recorded failures | Each guard refuses its violation | One deliberate negative case each | No |
| **T5** | Migrations apply clean **from scratch** | CC | P0.3 | Green `db` | `supabase db reset` — drop, apply all twelve in order, seed — succeeds; the same command CI runs, which is what stops "applies clean from scratch" from quietly ceasing to be true | CI, plus one recorded run against the dev project | No |
| **T6** | Supabase advisors | CC | P0.3, P0.5a | Advisor output filed | **Zero errors** | Advisor run on dev, output filed with the gate record | No |
| **T7** | Email test | CC | P0.5b, P0.5c, A2, A5 | Three captured emails | An invitation **in the recipient's language**; magic-link and password-reset **as the bilingual template**, both blocks correct in Gmail and Outlook web | The captured emails | No |
| **T8** | Playwright wired, EN and AR | CC; Nemotron may write bodies from P1 | P0.1, P0.7b | A running `e2e` job | Wired in P0 with a smoke spec; first real specs in P1. **Not** a required check until Gate 1 | CI | No |

---

## 4. Gate 0 exit requirements — Thu 17 Dec 2026

| # | Exit condition | Evidence | Depends on | PO? |
|---|---|---|---|---|
| **X-a** | Migrations apply clean on dev from scratch | Green `db` job + a recorded `supabase db reset` against dev | T5 | No |
| **X-b** | pgTAP green, incl. cross-tenant, composite-FK, `anon`-no-grants and `api_user`-shape | Green `db` job | T1 | No |
| **X-c** | Supabase advisors zero errors | Filed advisor output | T6 | No |
| **X-d** | Invitation in the recipient's language; magic-link and reset as the bilingual template | Three captured emails | T7, **A2**, **A5** | **Yes** |
| **X-e** | Foundation OpenAPI frozen into `contracts/` | `contracts/openapi.foundation.json` committed, `contract` green | T3 | No |
| **X-f** | Design tokens approved, **both themes** | `tokens.json` merged, generated CSS committed | P0.7, **A8**, **A21** | **Yes** |
| **X-g** | **`api_user` created in dev** | pgTAP `015_connection_role` green against dev | P0.5d, PO runs the script | **Yes** |
| **X-h** | **First `platform_admins` row in dev** | One row, recorded in the runbook | P0.5e, PO runs the script | **Yes** |
| **X-i** | **Initial commit pushed and branch protection active** with the required checks | `git log`; GitHub protection settings; one refused direct push | P0.11a, P0.11c, **A13**, **A17** | **Yes** |
| ~~**X-j**~~ | **A18 closed** — D41, D42, D43 · **CLEARED 2 Dec** | `open-items.md` §7.1; ADR 0010 Accepted | — | Done |
| ~~**X-k**~~ | **A19 closed** — D40 / C10, with Gate 1 reworded · **CLEARED 2 Dec** | `open-items.md` §7.1; `roadmap.md` Gate 1 | — | Done |
| ~~**X-l**~~ | **A20 closed** — D46, R1 provider scope · **CLEARED 2 Dec** | `open-items.md` §7.1; ADR 0004 Accepted | — | Done |
| ~~**X-m**~~ | **A21 closed** — D47 design consequence · **CLEARED 2 Dec** | `open-items.md` §7.1 | — | Done |

**Four of the thirteen Gate 0 criteria — all four decision criteria — were cleared on Wed 2 Dec**,
two weeks before the gate. What remains is engineering evidence (X-a, X-b, X-c, X-e), the product
owner's external actions (**X-d** needs A2 and A5, **X-f** needs A8), the two scripts the product
owner runs (**X-g**, **X-h**) and branch protection (**X-i**, needs **A17** and P0.2).

**Gate 0 is signed off by the product owner**, with the evidence above filed as the gate record.

---

## 5. Not in Phase 0 — recorded so it is not started early

Deliberately **excluded** from P0, per `design/p0-core-schema.md` §1: `review_state` and its enum,
`app.transition_record`, `record_reviews`, `record_history`, every market-data and field-operations
table, storage buckets, `pgmq` queues and all `v_*` views. They belong to **P2** and depend on
nothing added in P0 being changed.

Also not P0: the staging environment (**A3**, needs Pro) · local implementer setup (**A15**) and the
VRAM question (**A16**) — implementer involvement in P0 is near-zero by design, and delegation
starts in **P1** · the PDPL confirmation (**A4**), which gates **customer data** · pilot customers
(**A9**, now due Thu 14 Jan 2027) · the scheduled-reports decision (**A11**, now due Thu 21 Jan
2027 with Gate 2). Both rebaselined by **C11**.

## 6. Schedule reality — rebaselined

P0 is **7 working days** for eleven work packages, unchanged. What changed is where those seven days
sit, because the original window lapsed before its entry criteria were met.

**The rule:** P0 day 1 = the first Saudi working day after all five §1 entry criteria are recorded.
**They were recorded on Wed 2 Dec 2026**, so:

| | |
|---|---|
| Entry criteria recorded | **Wed 2 Dec 2026** |
| **P0 Day 1** | **Thu 3 Dec 2026** |
| The seven P0 working days | Thu 3 · Sun 6 · Mon 7 · Tue 8 · Wed 9 · Thu 10 · **Sun 13 Dec** |
| **Gate 0** | **Thu 17 Dec 2026**, as approved |
| Window | **11 working days for 7 days of work — 4 working days of float** |

**Gate 0 stays at Thu 17 Dec 2026** because it is the only candidate date that lands on a Thursday
(**D31**) and lets P1 start on a Sunday. The Tue 8 Dec approval deadline is **met and spent**; it no
longer constrains anything.

### What can still stop the gate — all external, none recoverable by working faster

- ~~**A6 gates the start**~~ — **closed Wed 2 Dec.** The start is authorised and the gate date is
  fixed, not floating.
- **A2 and A5 gate the email criterion (X-d).** A2 needs registrar access, SPF, DKIM and DMARC
  published, *then* Resend domain verification — DNS propagation is a lead time, not a task. **This
  is now the single largest risk to Gate 0.**
- **A8 gates the token criterion (X-f).** It is **immediate**, and **D47** — confirmed under A21 on
  2 Dec — widened it to two complete themes. Conflict **C8** was adopted with the baseline but
  **not closed**, so its timetable (tokens and the EN/AR type scale first, full screen set by
  Gate 0) is still answerable.
- **A17 gates X-i**, and it cannot be done until **P0.2** exists, because the required status checks
  *are* the CI job names. A13 is already done, so A17's remaining dependencies are P0.2 and the
  product owner's GitHub-settings authorisation.

The early approval converted into **4 working days of float**, and those four days sit exactly where
the external risk is — on A2, A5 and A8.

### Downstream, if Gate 0 holds at Thu 17 Dec

P1 **Sun 20 Dec → Thu 31 Dec** · P2 **Sun 3 Jan → Thu 21 Jan 2027** ·
P3 **Sun 24 Jan → Thu 4 Feb 2027 (R1)** · P4 **Sun 7 Feb → Thu 18 Mar 2027 (R2)**.
Internal pilot on staging **Sun 24 Jan**; customer pilot **Sun 7 Feb**.

**42 working days of delivery to R1 — identical to the original plan**, plus the 4 days of float the
early approval bought inside the P0 window, which is **46 working days from P0 Day 1 to R1**. Every
phase keeps its full duration and no test layer was removed to recover the date.
