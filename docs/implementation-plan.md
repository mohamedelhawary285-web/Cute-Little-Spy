# Cute Little Co Spy AI — Implementation Plan

**Version:** 2.3.3 · **Date:** 2026-12-11 · **Owner:** Project manager (Claude Code)
**Status:** **APPROVED PLANNING BASELINE — approved by the product owner on 2026-12-02**, naming
**v2.3** (then v2.3.2 of this file), under action **A6**, now closed. Evidence of record:
`open-items.md` §7.1.

**v2.3.3 (11 Dec)** propagates the Next.js 16 decision — **D54** and **D55**, ADR **0012**,
constitution **1.5.0** — on the product owner's instruction of 2026-12-11. **D2 is superseded.**
No scope, phase duration, work package or date changed: the decision was taken while `apps/web`
was still unscaffolded, so it carried no migration. Risks **R1** and **R8** close; **R20** opens;
action **A24** opens. **Phase 0 is authorised and P0 Day 1 is Thu 3 Dec 2026** — the first Saudi
working day after the approvals were recorded.
The approval adopted the recorded resolutions of **C1–C8 and C11** and no more. The product owner
explicitly confirmed that **C9** (residency, **A4**) and **C10 / D40**, **D41–D43**, **D46** and
**D47**'s design consequence were **outside** it, and that **C3, C4, C5 and C8 are adopted but not
closed**. The four Gate 0 decisions were then given separately and on the same day: **A18** (D41,
D42, D43), **A19** (D40), **A20** (D46) and **A21** (D47) are all **closed**. **C9 / A4 remains
open** and still gates customer data. §10.1.1 gives the four tiers; `open-items.md` §6 classifies
every remaining open action.

**Verified repository baseline (2026-12-02).** Commit **`08bb76c`**
(`08bb76c0a3d4e5b8210f6001c1f204f753b72a51`) is the initial commit and is contained in
`origin/main`; **338 files tracked**; working tree clean. Action **A13 is closed** and risk **R15 is
retired**. **`open-items.md` §6.2 carries the current `HEAD` and `origin/main` values and is the
only place that does** — commit hashes are restated nowhere else, so they cannot drift.

**Schedule:** the original Wed 2 Dec → Thu 10 Dec P0 window **lapsed un-started** because the entry
criteria were not met. P0 keeps its seven working days and is rebaselined in §10.3 (conflict
**C11**): **Gate 0 Thu 17 Dec 2026**, **R1 Thu 4 Feb 2027**, **R2 Thu 18 Mar 2027** — a one-week
shift that preserves the 42 working days to R1.
**Supersedes:** plan v2.2, plan v2.1, and the plan v3 that was lost on 30 November (ADR 0009).
**Constitution:** this plan depends on constitution **1.5.0**, **in force from 2026-12-11** — the
amendment that replaced D2's one-shot "Next.js upgrade trigger" with the standing "Next.js upgrade
cadence" (**D54**, **D55**). Its predecessor **1.4.0** was **ratified by the product owner on
2026-12-02** (conflict **C7**, closed; 1.3.0 recorded as skipped), and **Phase 0's entry gate was
genuinely cleared against 1.4.0** — that record does not change.

**v2.3.1** was a consistency pass only — no scope, phase, date or work package changed. It restated
every approval reference against v2.3, aligned the AI-provider scope with the product owner's
selection of all three providers (**D26**, **D46**), recorded the dark-mode requirement (**D47**),
and separated Phase 0 entry criteria from Gate 0 exit criteria in §10.

**v2.3.2** changes **no scope and no phase duration**. It resolves the A6 approval-scope
contradiction (§10.1.1), records the verified Git baseline, and **rebaselines the calendar** by one
working week (§10.3, conflict **C11**) because the original P0 window lapsed before its entry
criteria were met.

## 0. How to read this

This file is the spine: scope, method, phases, work packages, tests and gates. The detail lives in
focused documents so that each can be reviewed and changed on its own.

| Document | Contains |
|---|---|
| `open-items.md` | **Authoritative** decision registry, conflicts needing approval, open actions, Phase-0 blocking classification |
| `phase-0-readiness-report.md` | The readiness audit: findings, corrections, repository audit, P0 design verification, blockers |
| `phase-0-product-owner-approvals.md` | The approval register: what was asked, what was recommended, and **what the product owner approved on 2 Dec 2026** |
| `phase-0-execution-checklist.md` | Every P0 task in execution order, with owner, acceptance criteria and verification |
| `phase-0-document-register.md` | Which document is authoritative on what, and how superseded material is treated |
| `roadmap.md` | Calendar, releases R1/R2/R3, phase entry/exit criteria, parallel tracks, realism |
| `traceability.md` | Requirement → database → API → frontend → tests → acceptance → release tier |
| `architecture/multi-tenancy.md` | Tenancy, active-tenant validation, JWT vs database authorization, composite FKs |
| `architecture/roles-and-permissions.md` | Six roles, the 6 × 11 permission matrix, assignment model |
| `architecture/database.md` | Every entity, review-state columns, views, indexes, migration discipline |
| `architecture/backend.md` | FastAPI layout, `api_user` and RLS sessions, request pipeline, worker jobs |
| `architecture/api-contracts.md` | Endpoint inventory with minimum role and contract-stability marker |
| `architecture/frontend.md` | Next.js 16 structure, `proxy.ts`, route map, role-driven navigation, RTL rules |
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
| Releases | one date | **two tiers, R1 then R2** (D32). The dates are rebaselined to **Thu 4 Feb** and **Thu 18 Mar 2027** by C11 — see §10.3 |

Decisions retained unchanged: D5–D11, D22, and the stack as a whole — Next.js, FastAPI, Supabase,
Bunny Magic Containers, `eu-central-1`. **D2** (Next.js 14.2.35 pinned) was retained unchanged
through v2.3.2 and is **superseded by D54** on 11 Dec (Next.js **16.5.x**, ADR 0012); its ID stays
reserved and is never reassigned.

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
| Invitation acceptance | One transaction | One call, also for a person with no account, who sends the password they chose; the service role only creates the account (**D80**, which replaced D39) |
| Assignment scope in P1 | Region **and** store | **Region only** until P2 brings `locations` (**D40**, conflict **C10**, approved 2 Dec) |
| Supabase surface | Not specified | **Data API disabled**, `anon` holds no privileges in `public` (**D41**, approved 2 Dec) |
| Auth emails | "bilingual" | **One bilingual template** for Supabase-sent mail; API-owned mail localised per recipient (**D42**, approved 2 Dec) |
| P0 work packages | P0.1–P0.8 | Adds **P0.9–P0.11**: `api_user`, the first platform admin, and the repository's own initial commit and branch protection |
| Risks | R1–R12 | Adds **R13** (three local models, one GPU), **R14** (review load), **R15** (nothing in version control — **retired 2 Dec**, see §9) |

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
   │   web (Next.js 16.5.x)   ──►  api (FastAPI, api_user)        │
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
approved** — a bar that was **met on 2026-12-02**, when the product owner approved v2.3 (A6), so
Spec Kit commands are permitted from P0 Day 1 onward.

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
and, until 2 December, the repository had no commits at all — so nothing built so far was in version
control, CI had never run, and no pull request was possible.

**That is no longer the case.** P0.11's first half is **done and verified**: commit `08bb76c`, 338
files tracked, contained in `origin/main`, working tree clean; see `open-items.md` §6.2 for the
current `HEAD`.
What remains in P0.11 is `gh` (**A14**, non-blocking for P0) and branch protection (**A17**), and
A17 needs the P0.2 CI workflow to exist before its required status checks can be named.

Implementer involvement in P0 is deliberately near-zero: there is no router to fill in, tokens
arrive on Thu 3 Dec, and every remaining item is on Principle IX's never-delegate list. Delegation
starts in P1.

### P1 — Foundation vertical · **Sun 20 Dec 2026 → Thu 31 Dec 2026** (10 working days)

*Rebaselined by C11 (§10.3); was Sun 13 Dec → Thu 24 Dec.*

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

### P2 — Data core vertical · **Sun 3 Jan 2027 → Thu 21 Jan 2027** (15 working days)

*Rebaselined by C11 (§10.3); was Sun 27 Dec → Thu 14 Jan.*

| WP | Work | Track |
|---|---|---|
| P2.1 | Market-data schema: companies, products, features, prices, promotions, campaigns, market shares, revenues, sales estimates, messaging, reviews, headcounts, locations (PostGIS), store images, fx rates — with the review-state block, provenance, composite FKs, history trigger | A |
| P2.2 | Review lifecycle in the database: `review_state` enum, `app.transition_record`, direct-update rejection trigger, `record_reviews`, self-approval trigger, `v_approved_*` views | A |
| P2.3 | Companies and records APIs (all dimensions), feature dictionary (**a new tenant-wide table — it does not exist; `public.features` is per-product**, see `A26`), FX rates | B |
| P2.4 | Uploads: signed URLs, magic-byte validation, dedupe, `jobs`, spreadsheet preview and column mapping, mapping templates — imports write `submitted` | B |
| P2.5 | Worker parsers: CSV/XLSX (encoding detection incl. Windows-1256), PDF via PyMuPDF, images via Pillow with EXIF GPS and nearest-store match | B |
| P2.6 | AI extraction and bilingual summaries through the provider adapter; **all three provider adapters implemented and registered — Anthropic (default), OpenAI, Gemini — with routing and fallback across them (D26, D46)**; `ai_usage`; eval harness with the product owner's samples (A1), run against each provider | B |
| P2.7 | Field operations: `field_visits`, `observations`, `correction_requests`, field-photo bucket and policies, submit/correct/resubmit APIs, promotion of approved observations into prices and promotions | A/B |
| P2.8 | Research projects: schema, APIs, `project_id` on the seven host tables, project filter that can only narrow | A/B |
| P2.9 | Frontend: our company, competitors registry and detail tabs, record tables, map picker, upload centre, column mapper, review queue with side-by-side source viewer, field screens, projects list | C/D |
| P2.10 | Seeds: two tenants plus one suspended, a user per role, assignments, and a production-scale set (20 competitors, 50k records) for staging | A/E |
| P2.11 | Tests: transition matrix, no-approved-on-insert sweep, self-approval per role, field scope, parser golden files, AI eval, load test | E |

### P3 — Intelligence and release · **Sun 24 Jan 2027 → Thu 4 Feb 2027** (10 working days)

*Rebaselined by C11 (§10.3); was Sun 17 Jan → Thu 28 Jan. Gate 3 is **R1**.*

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

### P4 — MVP completion · **Sun 7 Feb 2027 → Thu 18 Mar 2027** (30 working days)

*Rebaselined by C11 (§10.3); was Sun 31 Jan → Thu 11 Mar. Gate 4 is **R2**.*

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

Written only after **v2.3** is approved (action **A6**) — **approved 2026-12-02, so this is now
unblocked** — in this order. Each spec takes its functional requirements from the matching feature
brief and its technical shape from the architecture documents.

| Spec | Scope | Phase | Briefs |
|---|---|---|---|
| `001-foundation-tenancy-roles` | tenancy, six roles, regions, assignments, RLS core, auth config | P0–P1 | FB-001 |
| `002-invitations-and-members` | auth screens, invitation workflow, members and ownership, regions and assignments administration, "My area", tenant switch, audit | P1 | FB-001, FB-008 |
| `003-app-shell-i18n` | what is left of the `/[locale]` shell: profile page and theme choice. Spec `002` already built the auth screens, the tenant switch, RTL for them, and the role-driven navigation of Administration and "My area" | P1 | FB-001 |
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
- **Supabase plan** — Free allows two active projects. **Production MUST be on Pro** before the
  customer pilot or before it stores any real customer credential or data, whichever comes first:
  breached-password checking is a Pro feature and spec `001` FR-017/FR-017a require it there, and
  daily verified backups require it too. **This is a Gate 3 / R1 exit criterion and a hard
  precondition of the customer pilot (`roadmap.md` §3 and §5), not a documentation note** — action
  **A23**, conflict **C12**. Development stays on Free, where the 10-character minimum is the whole
  of the enforced password policy. Staging's plan is governed by **A3** and is unchanged by A23;
  breached-password protection is never treated as verified on a non-Pro project.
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

**A note on the numbering, because this table has a real gap.** It runs **R1–R15, then jumps to
R19**, and now **R20**. **R16, R17 and R18 are not missing IDs — they exist**, minted by the
Phase-0 readiness audit of 2 Dec in `phase-0-readiness-report.md` §8, and never back-ported here:
**R16** is the design-token deliverable being wider than its deadline (cited from §10.3 below and
from the product owner's approval record of 2 Dec), **R17** is three AI providers widening P2.6 and
A10, **R18** is the seven decisions whose ADRs contradicted their status. They are live risks held
in another document, which is a registry defect worth naming: this plan is not the single register
of risks it reads as. **R20 and R21 are added here** rather than in the audit report because each is a
standing risk of the current baseline, not an audit finding. **R21 (13 Dec 2026)** is the unbounded market-data list,
opened by the route that discharged spec 010 T029. Risk IDs follow the same rule as
decision IDs — **never reused, never reassigned, a closed ID stays reserved** — which is why the
Next.js Active-LTS risk below is R20 and not R16.

| # | Risk | Impact | Mitigation |
|---|---|---|---|
| R1 | ~~**Next.js 14 receives no security patches**; a new CVE in 14.x will have no official fix.~~ **CLOSED 11 Dec.** D2's own upgrade trigger fired on condition (a) — 14.x is unsupported and the 2026 advisories (an RSC denial of service, a Server Function CPU-exhaustion denial of service, and an SSRF reported against self-hosted `next start`, which **is** this project's production path) have no planned patch. **D54** moves the project to **16.5.x**, the Active LTS line, and it was taken while `apps/web` was still unscaffolded, so the exposure is **resolved rather than mitigated** | ~~High~~ → **closed** | Closed by **D54 / D55** (ADR 0012, constitution 1.5.0). The High rating and D2's compensating-control regime **retire with it**; the weekly advisory review is replaced by automated patch-only bumps (**D55**), reviewing advisories you cannot act on never having been a control. **RLS on every query and the non-authoritative proxy survive this closure on their own merits**, as Principle I and Principle VI requirements. The residual risk is **R20** |
| R2 | **Scope versus 42 working days** to R1 (now Thu 4 Feb 2027 under C11; the 42 working days are unchanged) | High | The R1/R2 split (D32). If it is rejected, the date moves rather than the test coverage. The C11 rebaseline moved the date **without** changing capacity, so it gives no scope relief |
| R3 | Review load from mapped imports makes the queue unusable | Medium | Bulk approval per upload after spot-checking the mapping; never for field submissions |
| R4 | AI extraction quality on Arabic and scanned PDFs | Medium | Samples by Thu 3 Dec (A1), eval harness, human review, prompt iteration |
| R5 | Staging blocked on the Pro upgrade | High for Gate 1 | Action A3 due Thu 17 Dec; until then verification stays on dev and Gate 1 exit is partial |
| R6 | PDPL residency forces a hosting change | High if it lands late | Action A4 before customer data; Bedrock Frankfurt switch already in the adapter |
| R7 | Field photos contain people and GPS (privacy) | Medium | Dedicated bucket with scope policies, retention rules, residency decision |
| R8 | ~~Frontend ecosystem moving past 14.x.~~ **CLOSED 11 Dec** — its premise was being stranded *behind* the ecosystem on an abandoned major, and **D54** puts the project on the current Active LTS line instead. "Pin every frontend dependency to a 14-compatible version" is no longer the rule | ~~Medium~~ → **closed** | Closed by **D54**. Its forward-looking residue is **A24** — confirm the real peer-dependency ranges of `next-intl`, `@supabase/ssr`, TanStack Query and TanStack Table against `next@16.5` and `react@19.3`, from each package's own metadata, before the lockfile is written — and the churn now sits in **R20** |
| R9 | A delegated AI-written change introduces an isolation flaw | High | Principle IX: security code never delegated; review by Claude Code; cross-tenant suite in CI |
| R10 | Local model unusable on the available hardware | Low | Action A7; fall back to boilerplate-only or to Claude Code writing everything |
| R11 | Two sessions editing shared documents again | Medium | ADR 0009: writes to shared docs use the modification-time guard, never forced |
| R12 | Python 3.15 wheel gaps | Low | Checked on day one of P0; constitution permits falling back to 3.14. `requires-python = ">=3.14,<3.16"` makes the fallback a one-line change |
| R13 | **Three local models cannot be resident on one GPU.** A 30B-class coder at Q4 holds 16–20 GB before the KV cache; Ollama unloads one model to serve another, so "three implementers" does not mean three-way parallelism | Medium — throughput, not correctness | Treat delegation as sequential by default, one resident model at a time; keep task files small; A16 settles whether two layers can run concurrently; R10's fallback still applies if VRAM is under ~16 GB |
| R14 | **Three implementers multiply review load** on the one accountable reviewer | Medium | Stack-layer ownership keeps diffs separable and single-concern; `/sparc:reviewer` absorbs the mechanical pass (D45); the two-strike rule stops a weak task consuming three review cycles |
| R15 | ~~Nothing is in version control.~~ **RETIRED 2 Dec.** A13 executed: commit `08bb76c`, 338 files, pushed to `origin/main`. History, remote backup and a basis for CI now exist | ~~High, live~~ → **closed** | Closed by A13. The residual item is **A17** (branch protection), which needs the P0.2 CI workflow to exist before its required checks can be named |
| **R19** | **The planning calendar asserted no Saudi public holidays, and that was wrong.** Founding Day is 22 February and **Mon 22 Feb 2027 is a working day** in the Sun–Thu week; **Ramadan 1448 is expected to begin in Feb 2027** with statutory reduced hours, and **Eid al-Fitr is expected around mid-March 2027** — possibly on or beside the rebaselined R2 date | **Medium, and confined.** All three fall **after R1 (Thu 4 Feb 2027)**, so P0–P3, Gates 0–3 and the 42-working-day capacity are **unaffected**. Only **P4 and R2** are exposed | **A22** — confirm the official holiday calendar and the Ramadan working-hours policy by Thu 14 Jan 2027, then recount P4's 30 working days before Gate 3. Exact Eid dates come from official announcement and are not assertable in advance |
| **R20** | **The Active LTS line keeps moving** — the standing cost of R1's closure. Minors remove what an earlier release offered: `experimental.viewTransition` went in **16.3.0**, `experimental.appNewScrollHandler` in **16.4.0**, `experimental.lockDistDir` in **16.5.0**. And when Next.js 17 ships, 16 enters **Maintenance LTS** two years from its own initial release of 21 Oct 2025 — approximately **Oct 2027**, subject to the kind of extension 15.x received | **Low–Medium, and bounded.** 17 has not shipped and 16.5 (2 Dec 2026) is current, so nothing is due now. It is the price of being on a supported line, which is the position the constitution requires | No `experimental.*` flag may be depended on, and none is used (constitution, *Next.js upgrade cadence*); pins stay **exact** and are paired with an **automated patch-only** bump that auto-merges on a green gate (**D55**), minors and majors staying manual and reviewed; **one further major upgrade is budgeted inside the first phase after launch**, as its own spec — condition (c) of the trigger D2 wrote, now serving its intended purpose. **A24** confirms the ecosystem's real peer ranges before the lockfile is written |
| **R21** | **The market-data dimension reads return an UNBOUNDED list.** `apps/api/src/api/routers/market_data.py` serves `GET /prices` and `GET /locations` with filters but **no `limit`/`offset`**, while spec 004 `contracts/http-api.md` describes dimensions as *"filterable & paginated"* — so the contract promises pagination the implementation does not provide. **Deliberate for now, and narrow:** the route exists to discharge SC-004's per-company row-count identity (spec 010 **T029**), which compares a full count against a figure and would be *defeated* by a page boundary — a paginated first page would make the identity assert the page size. **Opened 13 Dec 2026** with the route itself, not discovered later. | **Low today, Medium at pilot scale.** The seed holds 8 prices and 5 locations per tenant, so nothing is slow now; the exposure is a real tenant with a large approved history, where one request materialises every row into memory and onto the wire. It is a resource-exhaustion risk, **not** a disclosure one: RLS and the `v_approved_*` views still bound every row to the caller's tenant and to approved records | Add keyset pagination as part of the **remaining T042 work** (the nine dimensions still unspecified), and keep the identity assertable by having the drill-through response carry the full `total` alongside the page — the shape the route already returns. **Until then these routes stay `@contract("draft")` and out of `contracts/stable.txt`**, so no client may depend on the unbounded shape. Tracked to closure as **A30** (`docs/open-items.md`). Must close **before any production deploy**, alongside **A29**'s deployment gate |

## 10. Phase 0 entry criteria and Gate 0 exit criteria

These are **two different checklists** and were previously mixed together. Being ready to *start*
Phase 0 is not the same as having *completed* Gate 0.

### 10.1 Phase 0 entry criteria — **all five PASS as of Wed 2 Dec 2026**

| # | Entry condition | Closes with | Status |
|---|---|---|---|
| E1 | **Plan v2.3 approved by the product owner, explicitly naming v2.3**, adopting the recorded resolutions of **C1–C8 and C11** (see §10.1.1 for what that does and does not include) | **A6** | **PASS — 2 Dec.** Approval names v2.3, confirms C9, C10, A18–A21 outside it, and C3/C4/C5/C8 adopted but not closed |
| E2 | **Constitution 1.4.0 published and ratified.** It carries the rules every P0 work package depends on — `api_user` (D18), the five-value enum (D36), the audit split (D37), the `anon`/Data-API baseline, Principle IX's delegation limits | **C7** | **PASS — 2 Dec.** 1.4.0 ratified as published; 1.3.0 recorded as skipped |
| E3 | **The decision baseline is settled**: the ID crosswalk adopted and the lost-v3 position accepted, with D13 and D16 left Reserved | **C1, C2** | **PASS — 2 Dec.** §2 crosswalk plus plan v2.3 and ADRs 0001–0011 adopted; **D13 and D16 Reserved permanently** |
| E4 | **The release split and the rebaselined dates accepted**, or replaced by a product-owner alternative | **C6 / D32 · C11** | **PASS — 2 Dec.** Two-tier structure approved, and the rebaseline with it: Gate 0 **Thu 17 Dec 2026**, R1 **Thu 4 Feb 2027**, R2 **Thu 18 Mar 2027** |
| E5 | ~~An initial commit exists and is pushed~~ · Commit `08bb76c` (`08bb76c0a3d4e5b8210f6001c1f204f753b72a51`), contained in `origin/main`; 338 files tracked; working tree clean. Current `HEAD`: `open-items.md` §6.2 | **A13 — closed** | **PASS — verified 2 Dec** |

**All five entry criteria are PASS. Phase 0 is authorised; P0 Day 1 is Thu 3 Dec 2026.** The
evidence of record for E1–E4 is `open-items.md` §7.1.

#### 10.1.1 What A6's approval covers — the four tiers

A6 previously read "including conflicts C1–C10", while this section listed C3, C4, C5, C8 and C9 as
non-blocking. Both statements were true of different things and together they read as a
contradiction. The distinction is between a conflict that **blocks entry** and one whose
recommendation is simply **adopted with the baseline**. Resolved as four explicit tiers:

| Tier | Items | What approval means | Blocks Phase 0 entry? |
|---|---|---|---|
| **1 — Must be explicitly approved before Phase 0 starts** | **A6** (the plan itself) · **C1** ID crosswalk · **C2** lost-v3 baseline · **C6 / D32** release split · **C11** rebaselined calendar · **C7** constitution 1.4.0 | Each is named in the approval and confirmed on its own. P0 work packages depend directly on all of them | **YES** |
| **2 — Recommendations adopted as part of the planning baseline** | **C3** Gate 3 = a single dated gate, not Jan 9 · **C4** O5 = design deliverables, pilot customers → A9 · **C5** internal pilot on staging, customer pilot on production after Gate 3 · **C8** tokens and type scale first, full screen set later | A6 adopts the resolution already written into the plan and roadmap. They are calendar and identifier restatements that no P0 work package depends on, so they do not gate the start — but they are **not** thereby closed silently: each keeps its own row and status in `open-items.md` §3, and the product owner may amend any of them | No |
| **3 — Required before Gate 0 exit** | **C10 / D40** (**A19**) · **D41, D42, D43** (**A18**) · **D46** (**A20**) · **D47** design consequence (**A21**) | Explicitly **outside** A6's scope. Gate 0 cannot be signed off until each is decided | No — but Gate 0 cannot close |
| **4 — Required before customer data is loaded** | **C9 / D30 residency** (**A4**) | Explicitly **outside** A6's scope. The EU/Frankfurt region selection does **not** satisfy it | No — but no customer data may be loaded |

**C9 and C10 are therefore not in A6's scope.** A6 adopts C1–C8 and C11; C9 remains the
customer-data gate and C10 was a Gate 0 item. Nothing in tiers 2, 3 or 4 was closed by A6 alone.

**Where the four tiers stand after the approvals of 2 December** (`open-items.md` §7.1):

| Tier | Position on 2 Dec 2026 |
|---|---|
| **1** | **All closed.** A6, C1, C2, C6/D32, C11 and C7 approved. Phase 0 authorised |
| **2** | **Adopted with the baseline, not closed**, at the product owner's explicit confirmation. C3, C4, C5 and C8 each keep their row and may still be amended |
| **3** | **All closed**, by four separate approvals given the same day and not by A6: **A18** (D41, D42, D43), **A19** (D40), **A20** (D46), **A21** (D47). Gate 0's decision criteria X1–X4 are cleared |
| **4** | **Open. C9 / A4 is unchanged** and still gates customer data. Choosing EU/Frankfurt did not satisfy it |

One item in tier 2 still needs attention on its own timetable: **C8**, because the design-token
deliverable (**A8**) is the Gate 0 criterion with the longest external lead time and **D47** has
widened it to two themes. The product owner adopted C8's resolution with the baseline but did not
close it, so its timetable is still answerable.

### 10.2 Gate 0 exit criteria — Thu 17 Dec 2026 (rebaselined; see §10.3)

The engineering criteria and their evidence are in `roadmap.md` §3 and
`design/p0-monorepo-and-ci.md` §11. On top of those, Gate 0 sign-off needs these decisions closed.
None of them blocked the start of Phase 0, and **the four decision criteria X1–X4 were all given on
2 December**, with the approvals that authorised entry:

| # | Gate 0 exit condition | Closes with | Status |
|---|---|---|---|
| X1 | **D41, D42, D43** decided: Data API disabled, one bilingual template for Supabase-sent auth email, `pgtap` present in production | **A18** | **CLEARED — approved 2 Dec** |
| X2 | **D40 / C10** decided: region-only assignment scope in P1, and the reworded Gate 1 exit criterion that follows | **A19** | **CLEARED — approved 2 Dec** |
| X3 | **D46** decided: all three AI providers implemented and tested in R1, Anthropic default | **A20** | **CLEARED — approved 2 Dec.** A10 now needs three provider accounts |
| X4 | **D47** design consequence confirmed: dark and light token sets delivered in A8 | **A21** | **CLEARED — confirmed 2 Dec.** A8's deliverable is two complete themes |
| X5 | Domain, DNS and Resend records live; Resend keys entered | **A2, A5** | **Open** — the product owner's, in progress |
| X6 | Design tokens approved | **A8** | **Open** — the product owner's and Claude Design's, in progress; two themes under D47 |
| X7 | Branch protection active on `main` with the required status checks | **A17** | **Open** — unblocked by E5, but still needs the product owner's GitHub-settings authorisation and the P0.2 workflow, whose job names *are* the required checks |

**Only X5, X6 and X7 remain, and none of them is a decision** — each is an external or
configuration action. `open-items.md` §6 classifies every open action against these two lists.

### 10.3 Schedule rebaseline — conflict C11

> **Settled on 2 Dec 2026.** The product owner approved all five entry criteria on **Wed 2 Dec**,
> ahead of the Tue 8 Dec deadline, and directed that P0 begin on the next Saudi working day.
> **P0 Day 1 = Thu 3 Dec 2026. Gate 0 stays at the approved Thu 17 Dec 2026.** The analysis below
> is the reasoning that produced that baseline and is kept as the record of it.

**The original window lapsed.** P0 was planned as Wed 2 Dec → Thu 10 Dec (7 working days). The
entry criteria E1–E4 were not met at the start of Wed 2 Dec, so **no P0 work package started and
Dec 2 was not a P0 working day** — it was the day the approvals were obtained. Holding Thu 10 Dec
would have meant either starting without approval or compressing seven days of work into fewer, and
the compression would have landed on testing, which is the one thing this plan will not trade.

**P0 keeps its full seven working days.** Only its position on the calendar moves.

**The rule.** P0 day 1 is the **first Saudi working day after all five entry criteria are
recorded**. Saudi working week Sun–Thu (D31); Fri and Sat are non-working.

| Entry criteria recorded | P0 day 1 | P0 day 7 | Gate 0 |
|---|---|---|---|
| **Wed 2 Dec — what happened** | **Thu 3 Dec** | **Sun 13 Dec** | **Thu 17 Dec**, with **4 working days of float** |
| Thu 3 Dec | Sun 6 Dec | Mon 14 Dec | Thu 17 Dec |
| Sun 6 Dec | Mon 7 Dec | Tue 15 Dec | Thu 17 Dec |
| Mon 7 Dec | Tue 8 Dec | Wed 16 Dec | Thu 17 Dec |
| **Tue 8 Dec — the deadline** | **Wed 9 Dec** | **Thu 17 Dec** | **Thu 17 Dec**, zero float |
| Wed 9 Dec | Thu 10 Dec | Sun 20 Dec | would have moved a week |
| Thu 10 Dec | Sun 13 Dec | Mon 21 Dec | would have moved a week |

**Baseline, as approved: Gate 0 on Thu 17 Dec 2026.** It held for any approval from Thu 3 Dec to
Tue 8 Dec, and the approval landed earlier still, on Wed 2 Dec. Three reasons, not one:

1. **D31 requires every milestone to fall on a Thursday**, and every downstream phase must start on
   a Sunday. Thu 17 Dec is the only Gate 0 date in the table that satisfies both.
2. **Approval earlier than Tue 8 Dec buys float, not an earlier gate.** Gate 0's email criterion
   depends on **A2** (registrar access plus SPF, DKIM and DMARC published, then Resend domain
   verification) and **A5** (keys); its token criterion depends on **A8**, now two complete theme
   sets under **D47**. All three were due Thu 3 Dec, all three are still open, and DNS propagation
   and domain verification are external lead times that engineering cannot compress. **As it fell
   out:** approval on Wed 2 Dec gives a Thu 3 Dec start and **11 working days of window for 7
   working days of work** — **4 working days of float**, sitting against exactly those
   dependencies (risk **R16**).
3. **It preserves the delivery capacity the plan was costed on.** Wed 9 Dec → R1 is **42 working
   days**, identical to the original Dec 2 → Thu 28 Jan figure.

**Tue 8 Dec was therefore a hard decision deadline, and it was met on Wed 2 Dec.** Approval after
Tue 8 Dec would have moved every date in the cascade by a further week; it did not.

#### The rebaselined cascade

Every phase keeps its original duration. Nothing is shortened, and no test layer is removed.

| Phase | Working days | Was | **Rebaselined** | Gate |
|---|---|---|---|---|
| **P0** Foundations and contracts | 7 | Wed 2 Dec → Thu 10 Dec | **Thu 3 Dec → Sun 13 Dec 2026** (7 working days), **Gate 0 Thu 17 Dec 2026** with 4 working days of float | Gate 0 |
| **P1** Foundation vertical | 10 | Sun 13 Dec → Thu 24 Dec | **Sun 20 Dec 2026 → Thu 31 Dec 2026** | Gate 1 |
| **P2** Data core vertical | 15 | Sun 27 Dec → Thu 14 Jan | **Sun 3 Jan 2027 → Thu 21 Jan 2027** | Gate 2 |
| **P3** Intelligence and release | 10 | Sun 17 Jan → Thu 28 Jan | **Sun 24 Jan 2027 → Thu 4 Feb 2027** | **Gate 3 — R1** |
| **P4** MVP completion | 30 | Sun 31 Jan → Thu 11 Mar | **Sun 7 Feb 2027 → Thu 18 Mar 2027** | **Gate 4 — R2** |

| Milestone | Was | **Rebaselined** |
|---|---|---|
| Internal pilot on staging | Sun 17 Jan | **Sun 24 Jan 2027** |
| **R1 — Pilot Core live** | Thu 28 Jan | **Thu 4 Feb 2027** |
| Customer pilot on production | Sun 31 Jan | **Sun 7 Feb 2027** |
| **R2 — MVP Complete** | Thu 11 Mar | **Thu 18 Mar 2027** |

**R1 and R2 each move by exactly seven calendar days — one working week.** Every gate still falls on
a Thursday and every phase still starts on a Sunday, so D31 holds. The 42 working days to R1 are
unchanged, so the scope-versus-capacity position in risk **R2** is unchanged: this rebaseline buys
no scope relief, it only tells the truth about when the clock started.

**This supersedes the dates inside D32** (R1 Thu 28 Jan, R2 Thu 11 Mar), which assumed a Wed 2 Dec
start that did not happen. D32's two-tier *structure* is unchanged. The date change was recorded
separately as **conflict C11** so that approving C6 could not be mistaken for approving a January 28
R1 that is no longer reachable — and on 2 December the product owner approved **both**, separately
and explicitly: the two-tier structure under C6 and the rebaselined dates under C11.

## 11. Change log

| Version | Date | Note |
|---|---|---|
| 1.0 | 30 Nov | Initial plan in `project-plan.md` |
| 2.0 | 30 Nov | Three sequential phases |
| 2.1 | 30 Nov | Next.js 14 reinstated, domain, email identities, coding assistants |
| v3 | 30 Nov | Hybrid delivery and data-access decisions — **lost**; see ADR 0009. ADR 0001 survives |
| 2.2 | 2 Dec | Six roles with assignment scope, field operations, research projects, provider-independent AI with chat, universal review lifecycle, authoritative invitations, three environments, hybrid parallel delivery, Saudi calendar, R1/R2 releases, architecture document set, traceability matrix |
| 2.3 | 2 Dec | The P0 design set as design of record (D35); three local implementers split by stack layer (D44) with `/sparc:reviewer` as the first review pass (D45); the six schema and workflow corrections D36–D39, D41, D42; region-only assignment scope in P1 (D40, C10); work packages P0.9–P0.11; risks R13–R15; actions A13–A19 |
| 2.3.1 | 2 Dec | Consistency pass, no scope change. All approval references restated against **v2.3**; constitution pinned to **1.4.0** throughout; §10 split into Phase 0 **entry** criteria and Gate 0 **exit** criteria; AI-provider scope aligned with the product owner's selection of all three providers (**D26**, **D46**) and the R2 deferral removed from P4; dark-mode default recorded (**D47**) in P0.7; P2.6 widened to all three adapters |
| **2.3.2** | **2 Dec** | Final consistency correction. No scope, phase duration or work package changed. **§10.1.1** added, resolving the contradiction between A6 "including C1–C10" and C3/C4/C5/C8/C9 being non-blocking, as four explicit tiers — C9 and C10 are now stated to be outside A6's scope. **§10.3** added: the verified Git baseline replaces every zero-commit statement, and the calendar is **rebaselined one working week** as conflict **C11** because the Wed 2 Dec → Thu 10 Dec P0 window lapsed un-started. Gate 0 **Thu 17 Dec 2026**, Gate 1 **Thu 31 Dec**, Gate 2 **Thu 21 Jan 2027**, R1 **Thu 4 Feb**, R2 **Thu 18 Mar**. All phase durations and the 42 working days to R1 are unchanged; risk R15 retired |
| **2.3.2** — **APPROVED** | **2 Dec** | **Approval record, not a revision.** The product owner approved **v2.3 (this file, v2.3.2)** on 2026-12-02 under action **A6**, together with **C7**, **C1**, **C2**, **C6** and **C11**, and gave the four Gate 0 decisions **A18**, **A19**, **A20** and **A21** the same day. **No scope, date, phase duration or work package changed with this record** — only status lines, the §10.1/§10.2 criterion tables and §10.3's recorded start date. The version stays **2.3.2** deliberately: the approval names this content, and minting a 2.3.3 would mean the approved artefact no longer exists on disk. Phase 0 authorised; **P0 Day 1 Thu 3 Dec 2026**; Gate 0 unchanged at **Thu 17 Dec 2026** with 4 working days of float. **C9 / A4 remains open** and still gates customer data |
| **2.3.3** | **11 Dec** | **Next.js 16 adopted; D2 superseded.** On the product owner's instruction of 11 Dec, recorded as ADR **0012** with constitution **1.5.0**. **D54**: the project builds on **16.5.x** — the Active LTS line — scaffolded directly, with React **19.3** exact, next-intl **4.17.x**, Tailwind **v4**, TypeScript ≥ **5.1** `strict` and Node **22 LTS** unchanged from D2; `cacheComponents` / `"use cache"`, the React Compiler and every `experimental.*` flag are **off**, each needing its own decision; `middleware.ts` becomes **`proxy.ts`**, which runs on the Node runtime only and is still **not** an authorization boundary. **D55**: exact pins are retained and paired with automated patch-only dependency bumps, replacing D2's weekly advisory review. There is **no interim 14 scaffold and no separate upgrade spec** — the upgrade spec D2 contemplated is discharged, because there was nothing to upgrade. Risk **R1 closes** (resolved, not mitigated) and **R8** closes with it; risk **R20 opens** at Low–Medium (**R16 was not available** — it belongs to the design-token risk of the 2 Dec readiness audit, and risk IDs are never reassigned); action **A24 opens**. §9 gains a note recording that its table runs R1–R15 then R19 because **R16–R18 were minted in `phase-0-readiness-report.md` §8 and never back-ported** — a registry defect named here, not fixed here. Constitution dependency moves **1.4.0 → 1.5.0**; the 1.4.0 ratification and the Phase 0 entry gate cleared against it stand as recorded. **No scope, phase duration, work package or date changed** — `apps/web` did not yet exist (spec 010 **T001a** unchecked), so the change was free and avoided writing spec 010's two screens twice |
