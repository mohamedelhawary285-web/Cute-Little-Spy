# Cute Little Co Spy AI — Implementation Plan

**Version:** 2.3.1 · **Date:** 2026-12-02 · **Owner:** Project manager (Claude Code)
**Status:** **proposed planning baseline — awaiting product-owner approval of v2.3 (action A6).**
The approval must explicitly reference **v2.3**. Phase 0 does not begin until A6 is given.
Approving v2.3 does **not** approve every open decision: **A18** (D41–D43), **A19** (D40),
**A20** (D46) and **A21** (D47) stay separately tracked and are **Gate 0** items, not Phase 0
entry items. See `open-items.md` §6 for the full classification.
**Supersedes:** plan v2.2, plan v2.1, and the plan v3 that was lost on 30 November (ADR 0009).
**Constitution:** this plan depends on constitution **1.4.0**, whose publication is conflict **C7**.

**v2.3.1** is a consistency pass only — no scope, phase, date or work package changed. It restates
every approval reference against v2.3, aligns the AI-provider scope with the product owner's
selection of all three providers (**D26**, **D46**), records the dark-mode requirement (**D47**),
and separates Phase 0 entry criteria from Gate 0 exit criteria in §10.

## 0. How to read this

This file is the spine: scope, method, phases, work packages, tests and gates. The detail lives in
focused documents so that each can be reviewed and changed on its own.

| Document | Contains |
|---|---|
| `open-items.md` | **Authoritative** decision registry, conflicts needing approval, open actions, Phase-0 blocking classification |
| `phase-0-readiness-report.md` | The readiness audit: findings, corrections, repository audit, P0 design verification, blockers |
| `phase-0-product-owner-approvals.md` | Every decision awaiting the product owner, with recommendation and consequences |
| `phase-0-execution-checklist.md` | Every P0 task in execution order, with owner, acceptance criteria and verification |
| `phase-0-document-register.md` | Which document is authoritative on what, and how superseded material is treated |
| `roadmap.md` | Calendar, releases R1/R2/R3, phase entry/exit criteria, parallel tracks, realism |
| `traceability.md` | Requirement → database → API → frontend → tests → acceptance → release tier |
| `architecture/multi-tenancy.md` | Tenancy, active-tenant validation, JWT vs database authorization, composite FKs |
| `architecture/roles-and-permissions.md` | Six roles, the 6 × 11 permission matrix, assignment model |
| `architecture/database.md` | Every entity, review-state columns, views, indexes, migration discipline |
| `architecture/backend.md` | FastAPI layout, `api_user` and RLS sessions, request pipeline, worker jobs |
| `architecture/api-contracts.md` | Endpoint inventory with minimum role and contract-stability marker |
| `architecture/frontend.md` | Next.js 14 structure, route map, role-driven navigation, RTL rules |
| `architecture/ai.md` | Provider interface, routing, fallback, cost, AI chat, retrieval as the security boundary |
| `architecture/data-lifecycle.md` | The review state machine, self-approval ban, approved-record edits |
| `architecture/invitations.md` | The one authoritative invitation workflow; Resend in three places |
| `architecture/security.md` | Threat table, authorization layers, secrets, audit, residency |
| `architecture/infrastructure.md` | Three environments, promotion, secrets, monitoring, backups, pilot control |
| `ai-dev-workflow.md` | How Claude Code and the local Qwen model divide the coding work |
| `design/p0-*.md` | P0 implementation design: monorepo and CI, schema foundations and helpers, the eight foundation tables with policies and pgTAP, auth configuration and the frozen contract |
| `feature-briefs/` | Functional requirements FB-001 … FB-014 |
| `decisions/` | ADR 0001 … 0009 |

## 1. What changed since v2.1

| Area | v2.1 | v2.2 |
|---|---|---|
| Roles | 4 (Owner, Admin, Analyst, Viewer) | **6**, adding Platform Super Admin and Field Supervisor, with region/store assignment scope (D24) |
| Authorization source | JWT membership claims via an access-token hook | **Database read per request**; hook dropped (D19) |
| Database connection | implied `postgres` | least-privilege **`api_user`** that may only assume `authenticated` (D18) |
| Spreadsheet imports | written as `approved` | **enter review like every other source** (D27) |
| Approval integrity | not specified | **no self-approval**, enforced by trigger and API (D27) |
| Invitations | ambiguous: Supabase `inviteUserByEmail` or Resend | **API-owned tokens via Resend**; `inviteUserByEmail` not used (D28) |
| AI | Claude with a Bedrock switch | **provider-independent**: Anthropic, OpenAI and Gemini all selected by the product owner, Anthropic as **default**, Bedrock as a configuration switch; **AI chat in the MVP** (D26, scope in D46) |
| Field operations | absent | visits, observations, photos, correction loop (FB-011) |
| Research projects | absent | containers that are **not** a security boundary (D25, FB-012) |
| Reports | exports only | saved report definitions; scheduled reports explicitly deferred (FB-014) |
| Environments | dev, prod | **dev, staging, prod** with promotion and restore testing (D29) |
| Delivery | strictly sequential phases | **hybrid**: database leads, then end-to-end slices, with parallel tracks (D12) |
| Calendar | mixed, several weekend dates | **Saudi Sun–Thu**; all milestones on Thursdays (D31) |
| Releases | one date | **R1 Thu 28 Jan, R2 Thu 11 Mar** (D32) |

Decisions retained unchanged: D2 (Next.js 14.2.35 pinned), D5–D11, D22, and the stack as a whole —
Next.js, FastAPI, Supabase, Bunny Magic Containers, `eu-central-1`.

## 1.1 What changed in v2.3

v2.3 adds no product scope. It folds in the P0 implementation design, the delegation model for
three local implementers, and the consequences both produced.

| Area | v2.2 | v2.3 |
|---|---|---|
| P0 design | Work packages only | Four design documents in `docs/design/` are the design of record (**D35**): monorepo and CI, schema foundations and helpers, the eight foundation tables with policies and pgTAP, auth configuration and the frozen contract |
| Implementers | One local model (Qwen3-Coder) | **Three local models** — Qwen Code (Python/API), GLM-5.3 (Frontend), Nemotron 3.5 Super VL (tests, fixtures, docs) — split **by stack layer**, one writer per layer (**D44**). Extends D23 |
| Review | Claude Code reviews every delegated change | Unchanged, plus **`/sparc:reviewer` as a mandatory first pass** on every delegated diff (**D45**) |
| Membership role enum | "6-value" | **Five** values; Platform Super Admin is a `platform_admins` row (**D36**) |
| Audit | One `audit_log` | **`audit_log` + `platform_audit_log`**, because Principle I forbids a nullable `tenant_id` (**D37**) |
| Membership helpers | `is_member`, `has_role`, `in_assigned_scope`, `is_platform_admin` | Adds **`has_membership`**, so 403 and 423 are distinguishable (**D38**) |
| Invitation acceptance | One transaction | **Two calls** for a person with no account; D21's service-role exception is not widened (**D39**) |
| Assignment scope in P1 | Region **and** store | **Region only** until P2 brings `locations` (**D40**, conflict **C10**) |
| Supabase surface | Not specified | **Data API disabled**, `anon` holds no privileges in `public` (**D41**, proposed) |
| Auth emails | "bilingual" | **One bilingual template** for Supabase-sent mail; API-owned mail localised per recipient (**D42**, proposed) |
| P0 work packages | P0.1–P0.8 | Adds **P0.9–P0.11**: `api_user`, the first platform admin, and the repository's own initial commit and branch protection |
| Risks | R1–R12 | Adds **R13** (three local models, one GPU), **R14** (review load), **R15** (zero commits) |

## 2. Scope

Release tiers and their contents are in `roadmap.md` §2; every requirement's tier is in
`traceability.md`. Nothing from the approved requirements has been removed: items move between R1,
R2 and R3, and the one item proposed for deferral beyond R2 — **scheduled reports** — is recorded
as deferred with a decision due at Gate 2 (action A11).

## 3. System shape

```
                    Users (Gulf) ─── HTTPS only (.app is HSTS-preloaded)
                          │
            Bunny CDN (Dubai PoP serves static assets)
                          │
   ┌──── Bunny Magic Containers · Frankfurt · per environment ────┐
   │   web (Next.js 14.2.35)  ──►  api (FastAPI, api_user)        │
   │                               worker (pgmq consumers)        │
   └───────────────────────────┬──────────────────────────────────┘
                               │
        Supabase · eu-central-1 · dev / staging / prod
        Auth · Postgres 17 (RLS, PostGIS, pgmq, Vault) · Storage
                               │
   AI providers via one adapter: Anthropic (default) · OpenAI · Gemini · Bedrock (switch)
```

Three independent authorization layers — Next.js server-side, FastAPI dependencies, Postgres RLS —
and no layer may assume another has already checked (`architecture/security.md` §3).

## 4. Delivery method

Hybrid delivery (D12): the database leads each slice, then the slice is finished end to end so
every feature spec can meet the constitution's Definition of Done. Five tracks run in parallel
inside each phase (`roadmap.md` §4).

**The rule that makes parallel safe:** every endpoint is tagged `draft` or `stable` in the OpenAPI
document. Track C (design system and shell) builds against fixtures and an OpenAPI mock and never
waits for the backend; Track D may wire a screen to live data **only** against a `stable`
endpoint; and an endpoint becomes `stable` only once its tables and RLS exist. This keeps the
database as the foundation while letting frontend work start on day two.

Per feature spec: `/speckit-specify` → `/speckit-clarify` → `/speckit-plan` → `/speckit-tasks` →
`/speckit-analyze` (zero CRITICAL) → `/speckit-implement` → `/speckit-converge` (no unbuilt work)
→ `/speckit-checklist` → PR with green CI. **No Spec Kit command is run until the plan is
approved.**

**Who writes the code.** Claude Code is project manager, engineer and reviewer; it writes only what
Principle IX forbids delegating. Everything else goes to one of three local implementers, split by
stack layer — Qwen Code owns Python and the API, GLM-5.3 owns the Next.js frontend, Nemotron 3.5
Super VL owns tests, fixtures and documentation (**D44**). One writer per layer, each in its own
worktree, with the file scopes and the never-delegated list in `ai-dev-workflow.md` §2 and §3.
Shared manifests, `supabase/**`, `.github/**` and `docs/architecture/**` have no implementer owner:
Claude Code is the integration owner there.

**The review gate.** Every delegated diff passes `/sparc:reviewer` first, then Claude Code's own
review against the spec, then CI (**D45**). The first pass is cheap and catches the mechanical
failures; the second is the accountable one. A change that fails review twice is written by Claude
Code instead. Throughput is bounded by GPU memory rather than by model count — see risk R13.

## 5. Phases and work packages

Entry and exit criteria for each phase are in `roadmap.md` §3; they are the gate checklists.

Design of record: `design/p0-monorepo-and-ci.md`, `design/p0-core-schema.md`,
`design/p0-foundation-tables.md`, `design/p0-auth-and-contract.md` (**D35**). The "Writes it"
column names the accountable author, not a suggestion.

| WP | Work | Track | Writes it |
|---|---|---|---|
| P0.1 | Monorepo scaffold: `apps/web`, `apps/api`, `apps/worker`, `packages/py-core`, `packages/api-client`, `supabase/`, `contracts/`, `scripts/`. pnpm + uv workspaces. Python 3.15 wheel check on day one | A/E | Claude Code (manifests are shared files) |
| P0.2 | CI: ruff, mypy strict, pytest, pgTAP against a local Supabase, Vitest, `supabase db lint`, secret scan, and the three guards — migration manifest, OpenAPI freeze, generated-docs drift. Environment-scoped GitHub secrets created (values entered by the product owner) | E | Claude Code (Principle IX: CI is never delegated) |
| P0.3 | Core schema: `tenants`, `profiles`, `memberships` (**5-role enum**, D36), `invitations`, `platform_admins`, `regions`, `user_assignments`, `audit_log` **and `platform_audit_log`** (D37) — each with RLS, all four policies, composite unique keys, immutability trigger, pgTAP | A | Claude Code (migrations, RLS, pgTAP) |
| P0.4 | Helpers `app.current_uid`, **`app.has_membership`** (D38), `app.is_member`, `app.has_role`, `app.shares_active_tenant`, `app.region_descendants`, `app.assigned_region_ids`, `app.in_assigned_scope`, `app.accept_invitation` (D39), `audit.write`; the privilege baseline that revokes `anon` | A | Claude Code (security-definer functions) |
| P0.5 | Auth configuration in dev: sign-ups disabled, password and magic-link policy, redirect allow-list, **Data API off** (D41), **Resend SMTP**, one bilingual auth template plus localised API-owned mail (D42) | A/B | Claude Code (secret handling, auth config) |
| P0.6 | OpenAPI skeleton; the foundation surface marked `stable` and frozen into `contracts/`; `/platform/*` and `/fx-rates` left `draft`; `packages/api-client` generation wired | B | Claude Code (contract), then Qwen Code for router stubs |
| P0.7 | Design tokens, EN/AR type scale, colour and spacing system, **dark theme (default) and light theme (D47)** | C | Claude Design authors; Claude Code wires the token build |
| P0.8 | ERD and RLS matrix generated from the live schema into `docs/database/` | A | Claude Code (generator); Nemotron maintains surrounding prose |
| **P0.9** | **`api_user` created in dev** via `supabase/scripts/create_api_user.sql`, password entered by the product owner, shape asserted by pgTAP | A | Claude Code writes the script; product owner runs it |
| **P0.10** | **First `platform_admins` row in dev** via `supabase/scripts/bootstrap_platform_admin.sql`; without it no tenant can be created in P1 | A | Claude Code writes the script; product owner runs it |
| **P0.11** | **Repository hygiene: initial commit and push (A13), branch protection with the required checks (A17), `gh` installed (A14)** | E | Claude Code commits on instruction; product owner does A14 and A17 |

P0.9–P0.11 are new in v2.3. They are not optional extras: `api_user` is the connection identity the
whole API design depends on (D18), the platform admin is the only account that can create a tenant,
and the repository had **zero commits** until 2 December, so nothing built so far was in version
control, CI had never run, and no pull request was possible. **P0.11's first half is now done:**
commit `08bb76c` (338 files) is pushed to `origin/main`. What remains in P0.11 is `gh` (**A14**) and
branch protection (**A17**), and A17 needs the P0.2 CI workflow to exist before its required checks
can be named.

Implementer involvement in P0 is deliberately near-zero: there is no router to fill in, tokens
arrive on Thu 3 Dec, and every remaining item is on Principle IX's never-delegate list. Delegation
starts in P1.

### P1 — Foundation vertical · Sun 13 Dec → Thu 24 Dec (10 working days)

| WP | Work | Track |
|---|---|---|
| P1.1 | Invitation workflow end to end per `architecture/invitations.md`: create, Resend email, accept (both branches), resend, revoke, cron expiry | B |
| P1.2 | Tenancy middleware: `current_user`, `active_tenant` (database lookup), `require_role`, `require_scope`, problem+json errors, rate limits | B |
| P1.3 | Members, roles, regions and **region** assignments APIs (D40: `scope_type: "location"` returns 422 until P2.3); last-Owner protection; audit on every change | B |
| P1.4 | App shell: `/[locale]` routing, `dir` switching, Arabic and Latin fonts, tenant switcher, **role-driven navigation**, the four shared states | C |
| P1.5 | Auth screens: sign-in, magic link, forgot/reset password, invitation acceptance — EN and AR | C/D |
| P1.6 | Tenant administration screens: members, invitations, assignments, regions, settings, audit log | D |
| P1.7 | Staging environment stood up (needs A3) and promotion pipeline dev → staging; rollback rehearsed once | E |
| P1.8 | Test suites: 6 × 11 role matrix, scope enforcement, invitation lifecycle, cross-tenant sweep over the route table | E |

From P1 onward, authorship inside each work package follows `ai-dev-workflow.md` §8: Claude Code
writes the security, tenancy, invitation and architecture layers; Qwen Code writes endpoint bodies
behind an existing router and schema; GLM-5.3 writes screens from an approved design; Nemotron 3.5
Super VL writes test bodies, fixtures, seeds and translations. pgTAP stays with Claude Code in every
phase, because it is the proof of tenant isolation rather than an ordinary test layer.

### P2 — Data core vertical · Sun 27 Dec → Thu 14 Jan (15 working days)

| WP | Work | Track |
|---|---|---|
| P2.1 | Market-data schema: companies, products, features, prices, promotions, campaigns, market shares, revenues, sales estimates, messaging, reviews, headcounts, locations (PostGIS), store images, fx rates — with the review-state block, provenance, composite FKs, history trigger | A |
| P2.2 | Review lifecycle in the database: `review_state` enum, `app.transition_record`, direct-update rejection trigger, `record_reviews`, self-approval trigger, `v_approved_*` views | A |
| P2.3 | Companies and records APIs (all dimensions), feature dictionary, FX rates | B |
| P2.4 | Uploads: signed URLs, magic-byte validation, dedupe, `jobs`, spreadsheet preview and column mapping, mapping templates — imports write `submitted` | B |
| P2.5 | Worker parsers: CSV/XLSX (encoding detection incl. Windows-1256), PDF via PyMuPDF, images via Pillow with EXIF GPS and nearest-store match | B |
| P2.6 | AI extraction and bilingual summaries through the provider adapter; **all three provider adapters implemented and registered — Anthropic (default), OpenAI, Gemini — with routing and fallback across them (D26, D46)**; `ai_usage`; eval harness with the product owner's samples (A1), run against each provider | B |
| P2.7 | Field operations: `field_visits`, `observations`, `correction_requests`, field-photo bucket and policies, submit/correct/resubmit APIs, promotion of approved observations into prices and promotions | A/B |
| P2.8 | Research projects: schema, APIs, `project_id` on the seven host tables, project filter that can only narrow | A/B |
| P2.9 | Frontend: our company, competitors registry and detail tabs, record tables, map picker, upload centre, column mapper, review queue with side-by-side source viewer, field screens, projects list | C/D |
| P2.10 | Seeds: two tenants plus one suspended, a user per role, assignments, and a production-scale set (20 competitors, 50k records) for staging | A/E |
| P2.11 | Tests: transition matrix, no-approved-on-insert sweep, self-approval per role, field scope, parser golden files, AI eval, load test | E |

### P3 — Intelligence and release · Sun 17 Jan → Thu 28 Jan (10 working days)

| WP | Work | Track |
|---|---|---|
| P3.1 | Analysis: `analysis_snapshots`, unified market comparison, executive dashboard KPIs, snapshot invalidation on approval | A/B |
| P3.2 | AI Assistant: conversations, messages, streaming, citations, retrieval as the caller through RLS, injection posture, token caps | B |
| P3.3 | Exports: CSV/XLSX on every list (UTF-8 BOM for Excel with Arabic), one PDF report via the print route and Playwright in the worker | B |
| P3.4 | Platform Super Admin: tenants, users, usage, jobs, AI configuration — service role, audited | B |
| P3.5 | Frontend: comparison, executive dashboard, assistant, reports and exports, platform shell | C/D |
| P3.6 | Hardening: dependency scan, ZAP baseline on staging, Supabase advisors clean, Arabic QA sweep, axe-core, Lighthouse, CSP and headers | E |
| P3.7 | Production: promotion of the staging image, custom domain and TLS, CDN, monitoring and alerts, **restore from backup verified and timed**, runbook | E |
| P3.8 | Pilot: tenant created, onboarding rehearsed on staging, feature flags, 48-hour rollback decision point scheduled | E |

### P4 — MVP completion · Sun 31 Jan → Thu 11 Mar (30 working days)

Pilot feedback first, then the R2 list in `roadmap.md` §2: sales and campaigns UI, AI insights,
analytical dashboards, research-project workspace, report builder, the D15-deferred items,
per-purpose AI provider tuning and the usage-detail UI, and the scheduled-reports decision.

**No AI provider is deferred to R2.** All three selected providers ship in R1 under D46; what R2
adds is tuning, not coverage. The earlier "additional AI providers (OpenAI, Gemini)" R2 line
contradicted the product owner's selection and has been removed.

## 6. Test strategy

| Layer | Tool | Target | Gate |
|---|---|---|---|
| Schema and RLS | pgTAP | every tenant table × every role, plus non-member, `anon`, suspended tenant; composite-FK and `tenant_id` immutability | 0 onward |
| Role matrix | pytest | 6 roles × 11 areas | 1 |
| Scope | pytest + pgTAP | Field Supervisor in and out of assigned scope, region-tree resolution | 1 |
| Cross-tenant sweep | pytest, generated over the route table | tenant-A token against tenant-B ids → 403/404 for every endpoint | 1 onward |
| Lifecycle | pgTAP + pytest | the full transition matrix, self-approval ban, no `approved` on insert | 2 |
| Invitations | pytest | expiry, revocation, supersession, existing user, concurrent accept, token never logged | 1 |
| Parsers | pytest golden files | the product owner's sample files | 2 |
| AI | eval harness | ≥ 85 % correct price records before human edits; retrieval-scope and injection tests | 2–3 |
| Contract | Schemathesis | no 5xx; responses match OpenAPI | 2 onward |
| Component | Vitest | shared components, forms, locale helpers | 1 onward |
| End to end | Playwright | every P1 story, in **both `en` and `ar`**; one journey per role | 1 onward |
| Accessibility | axe-core | WCAG 2.1 AA, zero serious | 3 |
| Performance | k6 + Lighthouse | analysis p95 < 800 ms; dashboard LCP < 2.5 s at scale | 2–3 |
| Security | ZAP baseline, dependency and secret scan, Supabase advisors | no high findings, zero advisor errors | 3 |
| Recovery | manual, scripted | restore from backup; rollback by image tag | 1 (rollback), 3 (restore) |

Spec Kit `analyze`, `converge` and `checklist` are spec-to-code review gates. They do not replace
any row above.

Neither does `/sparc:reviewer`. It is the mandatory first pass on every delegated diff (**D45**),
sitting before Claude Code's accountable review and before CI. Three review layers, in order:
`/sparc:reviewer` → Claude Code against the spec → CI. None of them may be skipped because another
one ran.

## 7. Specs to write

Written only after **v2.3** is approved (action **A6**), in this order. Each spec takes its
functional requirements from the matching feature brief and its technical shape from the
architecture documents. **No Spec Kit command is run before A6.**

| Spec | Scope | Phase | Briefs |
|---|---|---|---|
| `001-foundation-tenancy-roles` | tenancy, six roles, regions, assignments, RLS core, auth config | P0–P1 | FB-001 |
| `002-invitations-and-members` | invitation workflow, members, assignments administration, audit | P1 | FB-001, FB-008 |
| `003-app-shell-i18n` | `/[locale]` shell, RTL, role-driven navigation, auth screens | P1 | FB-001 |
| `004-market-data-model` | all market dimensions, provenance, history, FX, approved views | P2 | FB-002, FB-003 |
| `005-review-lifecycle` | state machine, transitions, self-approval ban, corrections | P2 | FB-005, FB-011 |
| `006-ingestion-and-mapping` | uploads, parsers, mapping templates, job status | P2 | FB-004 |
| `007-ai-extraction` | provider adapter, extraction, summaries, usage accounting | P2 | FB-005 |
| `008-field-operations` | visits, observations, photos, correction loop, promotion to prices | P2 | FB-011 |
| `009-research-projects` | projects, membership, attachment, narrowing-only filter | P2 | FB-012 |
| `010-comparison-and-dashboard` | unified comparison, executive dashboard, snapshots | P3 | FB-006 |
| `011-ai-assistant` | conversations, retrieval through RLS, citations, caps | P3 | FB-013 |
| `012-reports-and-exports` | report definitions, CSV/XLSX, PDF print route | P3 | FB-007, FB-014 |
| `013-platform-admin` | tenants, users, usage, jobs, AI configuration | P3 | FB-009 |
| `014-release-hardening` | security, accessibility, performance, production, restore, pilot | P3 | FB-010 |
| `015-r2-scope` | the R2 list, split into specs at Gate 3 | P4 | FB-006, FB-014 |

## 8. Operational checklists

- **Email and invitations** — `architecture/invitations.md` §4 lists the three Resend locations and
  the separate dev and prod keys. The product owner enters every key value (action A5, due Thu 3
  Dec); Claude never handles them.
- **Supabase plan** — Free allows two active projects; dev and prod use both. Staging therefore
  needs **Pro**, which is also required before the pilot for daily backups (action A3).
- **Bunny** — three apps per environment in Frankfurt, health checks, worker without a public
  endpoint, CDN in front of web; hostnames in `architecture/infrastructure.md` §1.
- **Domain** — `littlecutespy.app` registered with DNS access, Resend SPF/DKIM/DMARC published
  (action A2).
- **Repository** — **initial commit and push done** (**A13**, commit `08bb76c`, 2 Dec), so history
  and a remote backup now exist and CI has a basis to run on. Still open: `gh` installed and
  authenticated (**A14**, non-blocking for P0) and branch protection with the required checks
  (**A17**, which follows P0.2 because the checks must exist before they can be required).
- **Local implementers** — installed with their exact tags recorded (**A15**), and total GPU VRAM
  confirmed so the sequential-versus-parallel question is settled (**A16**).

## 9. Risks

| # | Risk | Impact | Mitigation |
|---|---|---|---|
| R1 | **Next.js 14 receives no security patches**; a new CVE in 14.x will have no official fix | High | Accepted by D2 with compensating controls: authorization never relies on middleware, RLS on every query, weekly advisory review, upgrade trigger in the constitution, upgrade as its own spec |
| R2 | **Scope versus 42 working days** to Jan 28 | High | The R1/R2 split (D32). If it is rejected, the date moves rather than the test coverage |
| R3 | Review load from mapped imports makes the queue unusable | Medium | Bulk approval per upload after spot-checking the mapping; never for field submissions |
| R4 | AI extraction quality on Arabic and scanned PDFs | Medium | Samples by Thu 3 Dec (A1), eval harness, human review, prompt iteration |
| R5 | Staging blocked on the Pro upgrade | High for Gate 1 | Action A3 due Thu 17 Dec; until then verification stays on dev and Gate 1 exit is partial |
| R6 | PDPL residency forces a hosting change | High if it lands late | Action A4 before customer data; Bedrock Frankfurt switch already in the adapter |
| R7 | Field photos contain people and GPS (privacy) | Medium | Dedicated bucket with scope policies, retention rules, residency decision |
| R8 | Frontend ecosystem moving past 14.x | Medium | Pin every frontend dependency to a 14-compatible version; check before adding any library |
| R9 | A delegated AI-written change introduces an isolation flaw | High | Principle IX: security code never delegated; review by Claude Code; cross-tenant suite in CI |
| R10 | Local model unusable on the available hardware | Low | Action A7; fall back to boilerplate-only or to Claude Code writing everything |
| R11 | Two sessions editing shared documents again | Medium | ADR 0009: writes to shared docs use the modification-time guard, never forced |
| R12 | Python 3.15 wheel gaps | Low | Checked on day one of P0; constitution permits falling back to 3.14. `requires-python = ">=3.14,<3.16"` makes the fallback a one-line change |
| R13 | **Three local models cannot be resident on one GPU.** A 30B-class coder at Q4 holds 16–20 GB before the KV cache; Ollama unloads one model to serve another, so "three implementers" does not mean three-way parallelism | Medium — throughput, not correctness | Treat delegation as sequential by default, one resident model at a time; keep task files small; A16 settles whether two layers can run concurrently; R10's fallback still applies if VRAM is under ~16 GB |
| R14 | **Three implementers multiply review load** on the one accountable reviewer | Medium | Stack-layer ownership keeps diffs separable and single-concern; `/sparc:reviewer` absorbs the mechanical pass (D45); the two-strike rule stops a weak task consuming three review cycles |
| R15 | ~~Nothing is in version control.~~ **RETIRED 2 Dec.** A13 executed: commit `08bb76c`, 338 files, pushed to `origin/main`. History, remote backup and a basis for CI now exist | ~~High, live~~ → **closed** | Closed by A13. The residual item is **A17** (branch protection), which needs the P0.2 CI workflow to exist before its required checks can be named |

## 10. Phase 0 entry criteria and Gate 0 exit criteria

These are **two different checklists** and were previously mixed together. Being ready to *start*
Phase 0 is not the same as having *completed* Gate 0.

### 10.1 Phase 0 entry criteria — all must hold before any P0 work package starts

| # | Entry condition | Closes with |
|---|---|---|
| E1 | **Plan v2.3 approved by the product owner, explicitly naming v2.3**, including the conflict resolutions C1–C10 it carries | **A6** |
| E2 | **Constitution 1.4.0 published and ratified.** It carries the rules every P0 work package depends on — `api_user` (D18), the five-value enum (D36), the audit split (D37), the `anon`/Data-API baseline, Principle IX's delegation limits | **C7** |
| E3 | **The decision baseline is settled**: the ID crosswalk adopted and the lost-v3 position accepted, with D13 and D16 left Reserved | **C1, C2** |
| E4 | **The release split and dates accepted**, or replaced by a product-owner alternative | **C6 / D32** |
| E5 | ~~An initial commit exists and is pushed~~ · **PASS — 2 Dec.** Commit `08bb76c`, 338 files, pushed to `origin/main` | **A13 — closed** |

**E5 is met. E1–E4 remain, and all four are the product owner's.**

Conflicts **C3** (the January 9 gate), **C4** (the O5 collision), **C5** (pilot dates), **C8**
(design deadline) and **C9** (residency) carry recommendations but are **not** Phase 0 entry
conditions: C3, C4 and C5 affect later milestones, C8 affects Track C's start inside P0, and C9 is
the customer-data gate (**A4**).

### 10.2 Gate 0 exit criteria — Thu 10 Dec

The engineering criteria and their evidence are in `roadmap.md` §3 and
`design/p0-monorepo-and-ci.md` §11. On top of those, Gate 0 sign-off needs these decisions closed,
**none of which blocks the start of Phase 0**:

| # | Gate 0 exit condition | Closes with |
|---|---|---|
| X1 | **D41, D42, D43** decided: Data API disabled, one bilingual template for Supabase-sent auth email, `pgtap` present in production | **A18** |
| X2 | **D40 / C10** decided: region-only assignment scope in P1, and the reworded Gate 1 exit criterion that follows | **A19** |
| X3 | **D46** decided: all three AI providers implemented and tested in R1, Anthropic default | **A20** |
| X4 | **D47** design consequence confirmed: dark and light token sets delivered in A8 | **A21** |
| X5 | Domain, DNS and Resend records live; Resend keys entered | **A2, A5** |
| X6 | Design tokens approved | **A8** |
| X7 | Branch protection active on `main` with the required status checks | **A17** (depends on E5) |

`open-items.md` §6 classifies every open action against these two lists.

## 11. Change log

| Version | Date | Note |
|---|---|---|
| 1.0 | 30 Nov | Initial plan in `project-plan.md` |
| 2.0 | 30 Nov | Three sequential phases |
| 2.1 | 30 Nov | Next.js 14 reinstated, domain, email identities, coding assistants |
| v3 | 30 Nov | Hybrid delivery and data-access decisions — **lost**; see ADR 0009. ADR 0001 survives |
| 2.2 | 2 Dec | Six roles with assignment scope, field operations, research projects, provider-independent AI with chat, universal review lifecycle, authoritative invitations, three environments, hybrid parallel delivery, Saudi calendar, R1/R2 releases, architecture document set, traceability matrix |
| 2.3 | 2 Dec | The P0 design set as design of record (D35); three local implementers split by stack layer (D44) with `/sparc:reviewer` as the first review pass (D45); the six schema and workflow corrections D36–D39, D41, D42; region-only assignment scope in P1 (D40, C10); work packages P0.9–P0.11; risks R13–R15; actions A13–A19 |
| **2.3.1** | **2 Dec** | Consistency pass, no scope change. All approval references restated against **v2.3**; constitution pinned to **1.4.0** throughout; §10 split into Phase 0 **entry** criteria and Gate 0 **exit** criteria; AI-provider scope aligned with the product owner's selection of all three providers (**D26**, **D46**) and the R2 deferral removed from P4; dark-mode default recorded (**D47**) in P0.7; P2.6 widened to all three adapters |
