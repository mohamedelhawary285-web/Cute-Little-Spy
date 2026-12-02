# Cute Little Co Spy AI — Project Plan (MVP)

**Owner:** Project manager (Claude Code) · **Version:** 2.3.2 · **Date:** 2026-12-02
**Status:** **proposed baseline — awaiting product-owner approval of plan v2.3 (A6)**, which must
name v2.3 explicitly. A18, A19, A20 and A21 are **Gate 0** items and are tracked separately; they
do not gate the start of Phase 0. · **Calendar:** Saudi Sun–Thu
**R1 Pilot Core:** **Thu 4 Feb 2027** · **R2 MVP Complete:** **Thu 18 Mar 2027**
*(rebaselined one working week by conflict **C11**; were Thu 28 Jan and Thu 11 Mar, which assumed a
Wed 2 Dec Phase 0 start that did not happen)*

**Repository baseline:** commit `08bb76c` is in `origin/main`; `HEAD` = `origin/main` = `7551fc1`;
338 files tracked; working tree clean. **A13 closed, risk R15 retired** — `open-items.md` §6.2.

This page is the one-screen summary. The plan itself is `docs/implementation-plan.md`.

## Goal

A multi-tenant web app where a team uploads competitor data and records store visits, the platform
turns both into structured market data under human review, and a dashboard, comparison view and AI
assistant place the tenant's company against its competitors. English and Arabic (RTL), six roles
including field staff, tenant and platform administration, PDF, CSV and XLSX output.

## Stack

Next.js 14.2.35 (pinned; upgrade on the constitution's trigger) · FastAPI (Python 3.15) ·
Supabase (Auth, Postgres 17 with RLS/PostGIS/pgmq, Storage, Vault) in `eu-central-1` (**EU /
Frankfurt, the selected hosting region — D30**) · one provider-independent AI adapter carrying
**Anthropic (default), OpenAI and Gemini**, with Bedrock as a configuration switch (D26, D46) ·
Resend for all email from
`no-reply@littlecutespy.app` · Bunny Magic Containers (Frankfurt) + Bunny CDN (Dubai PoP).
Domain `littlecutespy.app`, HTTPS only.

## Phases

Hybrid delivery: the database leads each slice, then the slice is finished end to end. Five tracks
run in parallel; frontend work integrates only against frozen API contracts.

| Phase | Dates | Delivers | Gate |
|---|---|---|---|
| P0 Foundations and contracts | **start per C11 → Thu 17 Dec** | Scaffold, CI, core schema with RLS, auth + Resend, frozen foundation contract, design tokens (**both themes**), **`api_user` and the first platform admin, branch protection** (the initial commit is **done**) | **Thu 17 Dec** |
| P1 Foundation vertical | **Sun 20 → Thu 31 Dec** | Invitations, members, roles, regions, **region** assignments (store scope follows in P2 — D40), bilingual shell, staging | **Thu 31 Dec** |
| P2 Data core vertical | **Sun 3 → Thu 21 Jan 2027** | Companies, competitors, pricing, locations, uploads and mapping, AI extraction, review lifecycle, field operations, projects | **Thu 21 Jan** |
| P3 Intelligence and release | **Sun 24 Jan → Thu 4 Feb 2027** | Comparison, executive dashboard, AI assistant, exports and one report, platform admin, hardening, production | **Thu 4 Feb — R1** |
| P4 MVP completion | **Sun 7 Feb → Thu 18 Mar 2027** | Pilot feedback, sales and campaigns UI, AI insights, analytical dashboards, project workspace, report builder | **Thu 18 Mar — R2** |

Internal pilot on staging from **Sun 24 Jan 2027**; customer pilot on production from **Sun 7 Feb
2027**. Every phase keeps its original duration — the rebaseline moved the window, not the work, so
the 42 working days to R1 are unchanged and no testing was shortened (`implementation-plan.md`
§10.3).

## Environments

| Env | Supabase | Purpose |
|---|---|---|
| development | `cute-little-spy-dev` (`ntkpnqbpazmmgakhvwwp`) | feature work, seeded fake data |
| staging | **not yet created — needs the Pro plan (action A3)** | release-candidate verification at production scale, UAT, internal pilot |
| production | `cute-little-spy-prod` (`nlelmmvrnwsbufkhalcg`) | customer data only |

## Team

| Role | Responsibility |
|---|---|
| Product owner | Priorities, approvals, sample data, domain/Resend/Supabase account actions, pilot customers |
| Project manager + engineer (Claude Code) | Plan, constitution, architecture, spec inputs, database and RLS, security, CI/CD, the accountable review of every delegated change, risks, weekly status |
| Qwen Code (local) | **Python and the API layer**: endpoint bodies behind an existing router and schema, domain and repository code |
| GLM-5.3 (local) | **Next.js frontend layer**: components from approved designs, forms, tables, translations |
| Nemotron 3.5 Super VL (local) | **Tests, fixtures and documentation**: test bodies against a committed plan, factories, seeds, RTL screenshot checks |
| `/sparc:reviewer` | Mandatory first review pass on every delegated diff, before Claude Code's own review |
| Claude Design | Design system and all screens (EN/AR), PDF report layout |

No implementer touches migrations, RLS, security-definer functions, auth, scope, the review
transition, prompts, secrets, CI/CD or pgTAP. One writer per layer, each in its own worktree —
`docs/ai-dev-workflow.md` §2, §3, §5.

## Documents

| File | Purpose |
|---|---|
| `.specify/memory/constitution.md` | Non-negotiable rules (**v1.4.0** — the only version that exists; publication pending C7) |
| `docs/phase-0-readiness-report.md` | **Start here.** The readiness audit and the Go/No-Go position |
| `docs/phase-0-product-owner-approvals.md` | **Your decisions**, with recommendations and consequences |
| `docs/phase-0-execution-checklist.md` | Every P0 task in order, with acceptance criteria |
| `docs/phase-0-document-register.md` | Which document wins on what |
| `docs/implementation-plan.md` | The plan: phases, work packages, tests, gates, specs to write |
| `docs/design/` | P0 implementation design: monorepo and CI, schema foundations, foundation tables with policies and pgTAP, auth and the frozen contract |
| `docs/roadmap.md` | Calendar, releases, entry/exit criteria, parallel tracks, realism |
| `docs/open-items.md` | **Authoritative** decisions, conflicts awaiting approval, open actions |
| `docs/traceability.md` | Requirement → database → API → frontend → tests → acceptance → tier |
| `docs/architecture/` | Multi-tenancy, roles, database, backend, API contracts, frontend, AI, data lifecycle, invitations, security, infrastructure |
| `docs/decisions/` | ADR 0001 – 0011 |
| `docs/ai-dev-workflow.md` | How Claude Code and the three local implementers divide the work |
| `docs/feature-briefs/` | Functional requirements FB-001 – FB-014 |

## What needs the product owner

**Eleven** conflicts are open in `docs/open-items.md` §3. **Four block the start of P0:** the R1/R2
release split (C6), the decision-ID reconciliation after the loss of plan v3 (C1, C2), the
**rebaselined calendar (C11)**, and publishing the constitution at **1.4.0** (C7 — 1.4.0 is the only
version that exists on disk; 1.3.0 was never published).

**Phase 0 cannot start until five things hold** (`docs/implementation-plan.md` §10.1): plan **v2.3**
approved naming v2.3 (A6), constitution 1.4.0 published (C7), the decision baseline settled (C1,
C2), the release split and rebaselined dates accepted (C6, C11), and an initial commit pushed
(A13 — **done and verified**, `08bb76c`). **Only the four product-owner items remain.**

**What A6's approval covers** (four tiers, `docs/implementation-plan.md` §10.1.1): it adopts the
resolutions of **C1–C8 and C11**. Of those, only **C1, C2, C6 and C11** gate the start; **C3, C4, C5
and C8** are recommendations adopted with the baseline and are *not* closed by it. **C9**
(residency — the customer-data gate, A4) and **C10 / D40** (a Gate 0 item, A19) are explicitly
**outside** A6's scope, as are **D41–D43** (A18), **D46** (A20) and **D47**'s design deliverable
(A21) — all of which belong to the **Gate 0 exit** checklist in §10.2.

Twenty-one actions were open; **A13 is now closed and verified**, so the repository finally has
history and a remote backup. Three remain due **Thu 3 Dec**: sample files (A1), the domain and DNS
(A2) and the Resend keys (A5). **A6 is now due Tue 8 Dec** — the hard deadline for holding Gate 0 on
Thu 17 Dec — and it is the only action blocking the start of Phase 0. **C8** needs an answer sooner
than that, because the design-token deliverable is immediate and **D47** widened it to two themes.
