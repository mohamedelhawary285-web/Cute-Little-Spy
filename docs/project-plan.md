# Cute Little Co Spy AI — Project Plan (MVP)

**Owner:** Project manager (Claude Code) · **Version:** 2.3.3 · **Date:** 2026-12-11
**Status:** **APPROVED BASELINE — plan v2.3 approved by the product owner on 2026-12-02 (action
A6)**, naming v2.3 explicitly. The four Gate 0 decisions **A18, A19, A20 and A21 were given the
same day**. **Phase 0 is authorised; P0 Day 1 is Thu 3 Dec 2026.** · **Calendar:** Saudi Sun–Thu
**R1 Pilot Core:** **Thu 4 Feb 2027** · **R2 MVP Complete:** **Thu 18 Mar 2027**
*(rebaselined one working week by conflict **C11**; were Thu 28 Jan and Thu 11 Mar, which assumed a
Wed 2 Dec Phase 0 start that did not happen)*

**Repository baseline:** commit `08bb76c` is in `origin/main`; 338 files tracked; working tree
clean. **A13 closed, risk R15 retired.** Current `HEAD` and `origin/main`: `open-items.md` §6.2,
which is the only document that states them.

This page is the one-screen summary. The plan itself is `docs/implementation-plan.md`.

## Goal

A multi-tenant web app where a team uploads competitor data and records store visits, the platform
turns both into structured market data under human review, and a dashboard, comparison view and AI
assistant place the tenant's company against its competitors. English and Arabic (RTL), six roles
including field staff, tenant and platform administration, PDF, CSV and XLSX output.

## Stack

Next.js **16.5.x** — the Active LTS line, pinned exactly, with React 19.3 and Tailwind v4
(**D54**, ADR 0012; supersedes D2's 14.2.35 pin) · FastAPI (Python 3.15) ·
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
| P0 Foundations and contracts | **Thu 3 → Sun 13 Dec** | Scaffold, CI, core schema with RLS, auth + Resend, frozen foundation contract, design tokens (**both themes**), **`api_user` and the first platform admin, branch protection** (the initial commit is **done**) | **Thu 17 Dec** |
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
| `.specify/memory/constitution.md` | Non-negotiable rules (**v1.5.0**, in force 11 Dec — ratified at 1.4.0 on 2 Dec under C7, then amended for the Next.js upgrade cadence) |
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

## What the product owner approved — Wed 2 Dec 2026

**All five Phase 0 entry criteria** (`docs/implementation-plan.md` §10.1): plan **v2.3** approved
naming v2.3 (**A6**), constitution **1.4.0** ratified (**C7**, 1.3.0 skipped), the decision baseline
settled with D13 and D16 Reserved permanently (**C1, C2**), the release split and the rebaselined
dates accepted (**C6, C11**), and an initial commit pushed (**A13**, `08bb76c`).

**And all four Gate 0 decisions**, two weeks early: **A18** (Data API disabled, one bilingual auth
template, `pgtap` in every environment), **A19** (P1 ships region scope; store scope in P2; Gate 1
reworded), **A20** (all three AI providers in R1, Anthropic default) and **A21** (dark-default plus
light token sets in A8).

**Phase 0 is authorised. P0 Day 1 is Thu 3 Dec 2026**, and Gate 0 stays at **Thu 17 Dec 2026** with
4 working days of float. Evidence of record: `docs/open-items.md` §7.1.

## What still needs the product owner

| Item | What it gates |
|---|---|
| **A1** sample files · **A2** domain and DNS · **A5** Resend keys · **A8** design tokens, both themes | Due **Thu 3 Dec**, in progress. A2, A5 and A8 are Gate 0 criteria with external lead times, and are now the only things that can move Gate 0 |
| **A4 / C9** PDPL and data residency | **Customer data.** Still open; choosing EU/Frankfurt did not close it |
| **A10** three AI provider accounts and keys | P2.6 and P3.2. Widened from one account to three by **D46** |
| **A17** branch protection on `main` | Gate 0 criterion X-i; needs GitHub-settings authorisation and the P0.2 workflow |
| **C8** the design-deliverable split | **Adopted with the baseline but not closed.** Its timetable is still answerable |
| **A22** Saudi holiday calendar and Ramadan hours | **P4 and R2 only**, not R1. Due Thu 14 Jan 2027 |
| **A3, A14, A15, A16** | Pro plan for staging; `gh` CLI; local implementer setup and the VRAM question — none blocks P0 |

**C3, C4 and C5** are adopted with the baseline and not closed; each keeps its row in
`docs/open-items.md` §3 and may be amended.
