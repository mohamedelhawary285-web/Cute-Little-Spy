# Cute Little Co Spy AI — Project Plan (MVP)

**Owner:** Project manager (Claude Code) · **Version:** 2.3.1 · **Date:** 2026-12-02
**Status:** **proposed baseline — awaiting product-owner approval of plan v2.3 (A6)**, which must
name v2.3 explicitly. A18, A19, A20 and A21 are **Gate 0** items and are tracked separately; they
do not gate the start of Phase 0. · **Calendar:** Saudi Sun–Thu
**R1 Pilot Core:** Thu 28 Jan 2027 · **R2 MVP Complete:** Thu 11 Mar 2027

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
| P0 Foundations and contracts | Wed 2 → Thu 10 Dec | Scaffold, CI, core schema with RLS, auth + Resend, frozen foundation contract, design tokens, **`api_user` and the first platform admin, initial commit and branch protection** | Thu 10 Dec |
| P1 Foundation vertical | Sun 13 → Thu 24 Dec | Invitations, members, roles, regions, **region** assignments (store scope follows in P2 — D40), bilingual shell, staging | Thu 24 Dec |
| P2 Data core vertical | Sun 27 Dec → Thu 14 Jan | Companies, competitors, pricing, locations, uploads and mapping, AI extraction, review lifecycle, field operations, projects | Thu 14 Jan |
| P3 Intelligence and release | Sun 17 → Thu 28 Jan | Comparison, executive dashboard, AI assistant, exports and one report, platform admin, hardening, production | **Thu 28 Jan — R1** |
| P4 MVP completion | Sun 31 Jan → Thu 11 Mar | Pilot feedback, sales and campaigns UI, AI insights, analytical dashboards, project workspace, report builder | **Thu 11 Mar — R2** |

Internal pilot on staging from Sun 17 Jan; customer pilot on production from Sun 31 Jan.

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

Ten conflicts are open in `docs/open-items.md` §3. Three block the start of P0: the R1/R2 release
split (C6), the decision-ID reconciliation after the loss of plan v3 (C1, C2), and publishing the
constitution at **1.4.0** (C7 — 1.4.0 is the only version that exists on disk; 1.3.0 was never
published). C10 — region-only assignment scope in P1 — affects the **Gate 1** exit criterion, not
the start.

**Phase 0 cannot start until five things hold** (`docs/implementation-plan.md` §10.1): plan **v2.3**
approved naming v2.3 (A6), constitution 1.4.0 published (C7), the decision baseline settled (C1,
C2), the release split accepted (C6), and an initial commit pushed (A13 — **done**, `08bb76c`).
**Only the four product-owner items remain.** Everything else —
including A18, A19, A20 and A21 — belongs to the **Gate 0 exit** checklist in §10.2.

Twenty-one actions were open; **A13 is now closed** (commit `08bb76c`, pushed 2 Dec), so the
repository finally has history and a remote backup. Four remain due **Thu 3 Dec**: sample files
(A1), the domain and DNS (A2), the Resend keys (A5) and **approval of the plan itself (A6)** — which
is now the only action blocking the start of Phase 0.
