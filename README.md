# Cute Little Co Spy AI

A multi-tenant SaaS for competitor and market research. Tenants upload competitor data and record
field observations in stores; the platform turns both into structured market data **under human
review**; and an analysis dashboard, a unified market comparison and an AI assistant place the
tenant's own company against its competitors.

English and Arabic throughout, including RTL. Six roles including field staff. Multi-currency.
Tenant and platform administration. PDF, CSV and XLSX output.

> **Status: Phase 0 authorised — P0 Day 1 is Thu 3 Dec 2026.** No application code exists yet; the
> repository holds the plan, the constitution, the architecture set and the Phase 0 design. The
> product owner gave **all five Phase 0 entry approvals and all four Gate 0 decisions on
> Wed 2 Dec 2026** — recorded in
> [`docs/phase-0-product-owner-approvals.md`](docs/phase-0-product-owner-approvals.md), with
> [`docs/open-items.md`](docs/open-items.md) §7.1 as the evidence of record. **Gate 0: Thu 17 Dec
> 2026.** One decision remains open and gates **customer data**, not any phase: the PDPL and
> data-residency confirmation (**C9 / A4**).
> Start with [`docs/phase-0-execution-checklist.md`](docs/phase-0-execution-checklist.md).

## Stack

| Layer | Choice |
|---|---|
| Frontend | Next.js **16.5.x** (exact pin), React **19.3** (exact), TypeScript `strict` (>= 5.1), Tailwind **v4**, shadcn/ui, next-intl **4.17.x** |
| Backend | Python 3.15 (3.14 fallback), FastAPI, Pydantic v2, uv, Ruff, mypy `--strict` |
| Data | Supabase Postgres 17 — RLS, PostGIS, pgmq, pg_cron, pg_trgm — plus Supabase Auth, Storage and Vault |
| AI | One provider-independent adapter: Anthropic (default), OpenAI, Gemini; AWS Bedrock Frankfurt as a configuration switch |
| Hosting | Bunny Magic Containers (Frankfurt) + Bunny CDN (Dubai PoP) |
| Email | Resend, sender `no-reply@littlecutespy.app` |
| Region | EU / Frankfurt (`eu-central-1`) |
| Environments | development → staging → production |

## Repository layout

The top level is fixed by the constitution. Paths marked *(P0)* do not exist yet — they are Phase 0
deliverables.

```
apps/web          Next.js 16 frontend — not scaffolded, spec 010 T001a (P0)
apps/api          FastAPI service                               (P0)
apps/worker       Python job runner: parsing, AI, analysis       (P0)
packages/py-core  shared Python domain and services, incl. llm/  (P0)
packages/api-client  TypeScript client GENERATED from OpenAPI    (P0)
supabase/         migrations, seed, pgTAP tests, scripts         (P0)
contracts/        the frozen OpenAPI snapshot                    (P0)
specs/            Spec Kit feature folders                       (P0+)
docs/             plan, architecture, design, decisions, briefs
.specify/         Spec Kit configuration and the constitution
```

## Where to start reading

| If you want | Read |
|---|---|
| Whether the project can start, and what is blocking it | [`docs/phase-0-readiness-report.md`](docs/phase-0-readiness-report.md) |
| What the product owner approved, and what is still open | [`docs/phase-0-product-owner-approvals.md`](docs/phase-0-product-owner-approvals.md) |
| Which document is authoritative on a question | [`docs/phase-0-document-register.md`](docs/phase-0-document-register.md) |
| The non-negotiable rules | [`.specify/memory/constitution.md`](.specify/memory/constitution.md) |
| Every decision, conflict and open action | [`docs/open-items.md`](docs/open-items.md) — **authoritative registry** |
| Scope, phases, work packages, gates | [`docs/implementation-plan.md`](docs/implementation-plan.md) |
| Dates, releases, entry and exit criteria | [`docs/roadmap.md`](docs/roadmap.md) |
| What to build in Phase 0, concretely | [`docs/design/`](docs/design/) — four documents, the design of record |
| How a subsystem works | [`docs/architecture/`](docs/architecture/) — eleven documents |
| What a feature must do | [`docs/feature-briefs/`](docs/feature-briefs/) — FB-001 … FB-014 |
| Why something was decided | [`docs/decisions/`](docs/decisions/) — ADR 0001 … 0011 |

## The four rules that shape everything else

1. **Tenant isolation is non-negotiable.** Every tenant-owned table carries a non-null `tenant_id`
   and RLS with four explicit policies; every child references its parent through a **composite**
   foreign key including `tenant_id`; every policy has a pgTAP test proving tenant A cannot reach
   tenant B. Membership and role are read **from the database on every request**, never from a JWT
   claim.
2. **Every record enters review.** Manual entry, mapped spreadsheet import, AI extraction and field
   submission alike — **no code path writes an approved record on insert**, and **nobody approves
   their own work**, including Owners. Only approved records reach dashboards, reports, exports and
   AI retrieval.
3. **Authorization is enforced three times, independently** — Next.js server components, route
   handlers and Server Actions; FastAPI dependencies; Postgres RLS — and **no layer may assume
   another already checked**. `proxy.ts` (which replaces `middleware.ts` in Next.js 16) is never an
   authorization boundary.
4. **AI retrieval runs as the calling user**, through RLS and the approved views, so the assistant
   can never surface data the user could not open themselves. Every answer carries record citations.

## Development (once Phase 0 has run)

```bash
pnpm install --frozen-lockfile   # web + api-client
uv sync                          # api + worker + py-core
pnpm supabase start              # local Postgres 17, Auth, Storage
pnpm db:reset                    # drop, apply every migration in order, seed
pnpm db:test                     # pgTAP
pnpm dev                         # web :3000, api :8000, worker in watch mode
```

`pnpm db:reset` from scratch is the same command CI runs, which is what keeps "migrations apply
clean from scratch" from quietly ceasing to be true.

## Contributing

- **Spec-driven:** no production code without an approved spec → plan → tasks chain in
  `specs/NNN-feature/`. The Spec Kit order is in constitution §II.
- **Branch per feature:** `NNN-short-name`, matching its `specs/` folder. A pull request links its
  spec, passes CI, and carries an updated `tasks.md`.
- **Three review layers, in order:** `/sparc:reviewer` → the engineer assistant against the spec →
  CI. None may be skipped because another ran.
- **Tests first**, and they must fail before the implementation makes them pass. Playwright runs in
  both `en` and `ar`.
- **Never commit a secret.** `.env*` is ignored, pre-commit runs gitleaks, and CI scans again. Real
  values live in GitHub environment secrets, the container runtime, or Supabase Vault.
- **Generated files are committed and drift-checked** — `packages/api-client`, `docs/database/`,
  the token CSS. Never hand-edit them; regenerate.
- **Forward-only migrations.** No down-migration against customer data, and no schema change in the
  Supabase dashboard.

## Licence

Proprietary. All rights reserved.
