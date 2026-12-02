<!--
Sync Impact Report
- Version change: 1.3.0 → 1.4.0 (MINOR: Principles I, VI and IX materially expanded; no
  principle removed or redefined, so not MAJOR; more than wording, so not PATCH)
- Modified: Principle I gains the `anon`-has-no-privileges and Data-API-disabled baseline, the
  five-value membership role enum, and the two-table audit split; Principle VI gains the
  `audit_log` / `platform_audit_log` naming and the bilingual auth-email rule; Principle IX is
  extended from one implementer to three with per-layer file ownership and a named review gate;
  Technology Constraints updates the coding-assistants row
- Added: no new principle or section
- Removed: nothing
- Decision records: docs/open-items.md §1 (authoritative registry), D35–D45; ADR 0010 (the P0
  foundation design and the six corrections it forced), ADR 0011 (three local implementers)
- Placement note: the user's amendment request put the five-value enum and the audit split under
  Principle I. The enum and the audit tables are stated in I as isolation mechanics, and VI
  carries the append-only audit rule under its own table names, so the two read together.
- **RATIFIED 2026-12-02** by the product owner (conflict **C7**): *"I ratify constitution 1.4.0 as
  published. Version 1.3.0 is recorded as skipped."* This version is in force from that date. The
  evidence of record is `docs/open-items.md` §7.1.
- Decisions that this file carried as *proposed* when it was written are now **approved**, by the
  product owner on 2026-12-02: D40 (region-only assignment scope in P1, conflict C10, action A19),
  D41 (Data API disabled), D42 (bilingual auth email) and D43 (pgtap in production) — the three of
  action A18. The principle text that depended on them no longer qualifies them, because the
  decisions are made. Nothing in the normative text changed except the removal of those two
  "pending" qualifiers; no principle, rule or version changed with them.
- Previous note retained: two different constitutions were published as 1.2.0 on 2026-11-30
  (conflict C7); 1.3.0 carried both sets of rules and 1.4.0 continues them.
- Conflict C7, investigated 2026-12-02 during the Phase-0 readiness audit: this file at **1.4.0**
  is the ONLY constitution content that exists on disk, and it is complete and internally
  consistent. **1.3.0 was never published as a file** — it exists only as the "from" version in the
  line above. The copy staged in git's index is the unfilled Spec Kit template
  (`[CONSTITUTION_VERSION]` placeholders), and because the repository has zero commits there is no
  history holding a 1.3.0 either. docs/open-items.md C7 previously recommended publishing 1.3.0;
  it has been corrected to recommend publishing **1.4.0**, and 1.3.0 is recorded as skipped. Every
  project document now references 1.4.0 and none references 1.3.0.
- The consistency pass of 2026-12-02 (plan v2.3.1, open-items v1.2) changed **no principle and no
  governance rule**. It made exactly one edit to normative text: the **Technology Constraints AI
  row**, which read "OpenAI and Gemini interface-ready" and so contradicted **D26** — the product
  owner's confirmed selection of all three providers, recorded 2026-12-02. The row now names
  Anthropic, OpenAI and Gemini as the selected providers with Anthropic as the default, and states
  that "default" is not "only implemented". The R1 implementation depth is D46, **approved by the
  product owner on 2026-12-02 (action A20)**: all three providers implemented and adapter-tested in
  R1, Anthropic the default.
- Why that edit does **not** bump the version: 1.4.0 has never been ratified, so this is an edit to
  an unpublished candidate rather than an amendment to a constitution in force, and the Governance
  amendment rule applies to the latter. Minting a 1.4.1 to supersede a never-published 1.4.0 would
  recreate precisely the phantom-version problem that conflict C7 exists to clean up. The version
  therefore stays **1.4.0**, and this report records the edit.
- Publication/ratification of 1.4.0 remains the product owner's, under the amendment rule in
  Governance, and is a Phase 0 **entry** condition (conflict C7).
- Deferred TODOs: none
-->

# Cute Little Co Spy AI Constitution

Cute Little Co Spy AI is a multi-tenant SaaS for competitor and market research. Tenants upload
competitor data and record field observations, the platform turns both into structured market data
under review, and an analysis dashboard and AI assistant compare competitors with the tenant's own
company to define its market position.

## Core Principles

### I. Tenant Isolation (NON-NEGOTIABLE)

- Every tenant-owned table MUST have a non-null `tenant_id` and Row Level Security enabled with
  explicit policies for SELECT, INSERT, UPDATE and DELETE. No table in an exposed schema may ship
  without RLS.
- `tenant_id` MUST be immutable: a trigger rejects any update that changes it, so a row can never
  move between tenants.
- Every tenant-owned child table MUST reference its parent through a **composite foreign key**
  that includes `tenant_id`, so a row in one tenant cannot point at a row in another.
- Every Storage object MUST live under a `{tenant_id}/` path prefix in a private bucket, with
  `storage.objects` policies enforcing the same membership check as the database.
- Every RLS policy MUST have a pgTAP test proving that a user of tenant A cannot read, write or
  infer data of tenant B.
- **Membership and role are read from the database on every request.** They MUST NOT be taken
  from JWT claims, which go stale between refreshes; no access-token hook carries authorization
  data. A cache of at most 30 seconds is permitted, invalidated on membership, assignment or
  tenant-status change, and never used for approval or platform-admin checks.
- The active tenant arrives from the client and MUST be validated against `memberships` on the
  server. `profiles.last_tenant_id` is a convenience default and MUST NOT be used as an
  authorization input.
- The API MUST connect as a least-privilege `api_user` that can only assume `authenticated`. It
  MUST NOT connect as `postgres`, hold `BYPASSRLS`, or bypass RLS with the service role to "make
  things work".
- The **service role** is confined to the worker, `/platform/*` endpoints, and one function that
  creates an invited auth user on acceptance. Every service-role write MUST be audited.
- The browser MUST NOT query the database directly. All data flows web → api → Postgres;
  Supabase JS in the browser is used only for authentication.
- **`anon` MUST hold no privilege on any application object.** A Supabase project grants new tables
  to `anon` by default, so the first migration MUST revoke those default privileges and `usage` on
  `public`, and a test MUST assert the absence over the whole catalogue rather than per table.
  Because the browser never queries Postgres, the **Data API MUST be disabled** (exposed schemas:
  none) in every environment (**D41**, approved 2026-12-02).
- Membership roles are a **five-value** enum: Company Owner, Company Admin, Analyst, Field
  Supervisor, Viewer. Platform Super Admin is a row in `platform_admins` and MUST NOT be
  representable as a membership (D36).
- Audit is **two** tables: `audit_log`, whose `tenant_id` is `NOT NULL` like every other
  tenant-owned table, and `platform_audit_log` for actions that have no tenant. A nullable
  `tenant_id` on an audit table is not an acceptable shortcut around this principle (D37).

### II. Spec-Driven Development

- No production code without an approved spec → plan → tasks chain in `specs/NNN-feature/`.
- Order per feature: `/speckit-specify` → `/speckit-clarify` → `/speckit-plan` → `/speckit-tasks`
  → `/speckit-analyze` (MUST report zero CRITICAL issues) → `/speckit-implement` →
  `/speckit-converge` (MUST show no remaining unbuilt work) → `/speckit-checklist`.
- Specs describe WHAT and WHY in user terms. Technology choices belong in `plan.md`.
- A change of scope MUST update the spec first, then flow down to plan and tasks.

### III. Test-First Quality Gates

- Tests are written with or before the code they cover, and MUST fail before the implementation
  makes them pass.
- Required test layers: pytest (API and worker; ≥ 80% line coverage on `domain/` and
  `services/`), Vitest + Testing Library (web components), pgTAP (schema, RLS, functions),
  Playwright end-to-end tests for every P1 user story, run in both `en` (LTR) and `ar` (RTL).
- CI MUST be green (lint, type-check, tests, migration dry-run) before any merge to `main`.
- Spec Kit `analyze` and `converge` are review gates for spec ↔ code consistency. They do not
  replace automated tests.

### IV. Bilingual and RTL by Default

- Every user-facing string MUST come from translation files (English and Arabic). No hard-coded
  UI text.
- Layout MUST use CSS logical properties (`ms-*`, `me-*`, `start`, `end`) so the `dir="rtl"`
  switch needs no per-component overrides. Charts, maps, tables, emails and PDF exports MUST
  render correctly in both directions.
- Numbers, currencies and dates MUST be formatted through locale-aware helpers.

### V. Data Provenance and Human-in-the-Loop AI

- Every market data point MUST record its source: upload or observation id, file, page or row,
  extraction method (`manual`, `mapped`, `ai`, `observed`), confidence and timestamps.
- **Every record enters review, whatever its source** — manual entry, mapped spreadsheet import,
  AI extraction or field submission. No code path may write an approved record on insert.
- Only approved records MAY feed dashboards, comparison, reports, exports and AI retrieval,
  through the `v_approved_*` views.
- Optional auto-approval MUST be disabled by default, enabled only per tenant by an Owner, limited
  to AI records above the tenant's confidence threshold, and never applied to field submissions,
  spreadsheet imports or manual entries. Each auto-approval is logged like a human one.
- All LLM calls MUST go through one provider adapter (`py-core/llm/`) with versioned prompts,
  structured outputs, timeouts, retries, fallback and per-tenant token and cost metering. No
  provider SDK is imported outside that package.
- **AI retrieval MUST run as the calling user**, through RLS and the approved views, so the
  assistant can never surface data the user could not open themselves. Every answer carries record
  citations, and AI-generated text is labelled as such in the UI.
- Tenant data MUST NOT be used to train models. A tenant MAY forbid external AI processing, in
  which case AI features are disabled for that tenant rather than silently downgraded.

### VI. Security and Privacy by Design

- Secrets live in environment variables, GitHub environment secrets or Supabase Vault, never in
  the repository, a log line, an error message or an API response. Claude never handles key values.
- Authentication is enforced at three layers: Next.js server components and route handlers,
  FastAPI dependencies, and Postgres RLS. No layer may assume another has already checked.
  Next.js `middleware.ts` MUST NOT be trusted for authorization; it may only refresh sessions and
  route locales (the same applies to `proxy.ts` after the Next.js 16 upgrade).
- Uploads MUST be validated by magic bytes and size (≤ 50 MB). Originals are reached only through
  short-lived signed URLs and are never executed or served from the application origin.
- Invitation tokens MUST be stored hashed, expire within 7 days, and appear in no log, audit row
  or response body.
- Data residency: database and storage in Supabase `eu-central-1` (Frankfurt), application
  containers in Bunny Magic Containers Frankfurt, unless a decision record approves otherwise.
- Security-relevant events (sign-in, role change, assignment change, invitation, review
  transition, approved-record edit, export, admin action, deletion, service-role write) MUST be
  written to an append-only audit log — `audit_log` for tenant-scoped events and
  `platform_audit_log` for platform-wide ones. Append-only MUST be enforced three ways: no
  `UPDATE` or `DELETE` grant, deny policies for those commands, and a trigger, so that neither the
  table owner nor the service role can rewrite history.
- User-facing email MUST be in the recipient's language where the recipient is known. Email that
  Supabase Auth itself sends (magic link, password reset, confirmation, email change) is requested
  by someone who is not signed in, so it MUST ship as a single bilingual template — English and
  Arabic in one message, the Arabic part in an RTL container — rather than defaulting to English
  only (**D42**, approved 2026-12-02).

### VII. Simplicity

- One monorepo, three deployables: `web` (Next.js), `api` (FastAPI), `worker` (Python jobs).
- Postgres is the queue (`pgmq`). No extra infrastructure (Redis, Kafka, separate search) without
  a written decision record.
- Prefer boring, well-documented libraries. YAGNI: build for the release tier a requirement is
  assigned to in `docs/traceability.md`.

### VIII. Observable and Recoverable

- Structured JSON logs with `request_id`, `tenant_id` and `user_id` across web, API and worker.
- Every background job has a visible status (`queued`, `processing`, `needs_review`, `done`,
  `failed`) with an error message shown to users and a retry action.
- Schema changes only through forward-only Supabase CLI migrations in `supabase/migrations/`,
  applied by CI in the order dev → staging → prod. Never edit the schema from the dashboard, and
  never write a down-migration against customer data.
- Backups are verified by restore, not by configuration: a timed restore MUST be performed before
  the pilot and quarterly thereafter, and rollback MUST be exercised on staging before a release.

### IX. Accountable AI-Assisted Implementation

- Code may be written by any assistant, but accountability does not transfer, and it does not
  divide: however many implementers exist, the engineer assistant (Claude Code) MUST review every
  change against its spec before it is proposed for merge, and no change reaches `main` without
  green CI. Adding implementers increases throughput, never the number of accountable authors.
- The following MUST be authored by the engineer assistant and MUST NOT be delegated to a local
  or smaller model: database migrations, RLS policies and security-definer functions, the
  authentication, authorization and scope layers, the review-transition function, the LLM adapter
  and prompts, secret handling, payment or billing logic, CI/CD configuration, and **the pgTAP
  suite** — which is tests by file type but the proof of tenant isolation by purpose.
- Implementation is delegated to **three local models**, each owning exactly one stack layer:
  Python and the API, the Next.js frontend, and tests with fixtures and documentation (D44).
  **One writer per layer**, each in its own worktree with an explicit file scope. Shared
  manifests, `supabase/**`, `.github/**` and `docs/architecture/**` have no implementer owner: the
  engineer assistant is the integration owner and the only writer there.
- Delegated work MUST be specified first: the task, the files it may touch, the interface already
  decided, and the tests that prove it. For security-relevant paths, tests are written and failing
  before the implementation is delegated.
- Every delegated change MUST pass **`/sparc:reviewer`** and then the engineer assistant's own
  review against the spec, in that order, before a pull request is opened (D45). Neither review
  may be skipped because the other ran. A change that fails review twice MUST be written by the
  engineer assistant instead.
- Implementers MUST run locally unless a decision record says otherwise, so that project code and
  the product owner's sample data do not leave the machine.
- The division of labour, the per-layer file scopes and the setup are recorded in
  `docs/ai-dev-workflow.md`.

### X. Scope and Approval Integrity

- Roles are exactly: Platform Super Admin, Company Owner, Company Admin, Analyst, Field
  Supervisor, Viewer. A user holds one role per tenant and MAY hold different roles in different
  tenants. The normative permission matrix is `docs/architecture/roles-and-permissions.md`.
  Six roles means **five membership values plus the platform-admin row** of Principle I, not a
  six-value membership enum.
- A Field Supervisor's access MUST be limited to assigned regions and stores, enforced by FastAPI
  dependencies **and** RLS policies. Frontend visibility is never a control.
- **No user MAY approve or reject a record they submitted or last edited**, including Owners and
  Admins. This is enforced by a database trigger as well as in the API.
- Field Supervisors MUST NOT approve anything, and MUST NOT edit or delete a submission once it is
  submitted.
- `review_state` MUST be writable only through the transition function, which validates the
  transition, the actor's role and scope, and writes the review and audit records in the same
  transaction.
- Research projects are organisational containers inside a tenant and MUST NOT be a security
  boundary: project membership may narrow what is shown, never widen what is permitted.
- A Platform Super Admin has no access to tenant business data by default; any exception MUST be
  an explicit, time-boxed, audited grant.

## Technology Constraints

| Area | Constraint |
|---|---|
| Frontend | Next.js **14.2.x** (pin `14.2.35` exactly in the lockfile), App Router, React 18, TypeScript `strict`, Tailwind CSS, shadcn/ui, next-intl v3 |
| Backend | Python 3.15 (fall back to 3.14 if a required dependency lacks 3.15 wheels), FastAPI, Pydantic v2, uv, Ruff, mypy `--strict` |
| Data | Supabase Postgres 17 with PostGIS, pgmq, pg_cron and pg_trgm; Supabase Auth, Storage and Vault |
| AI | Provider-independent adapter in `packages/py-core/llm/`. The selected providers are **Anthropic, OpenAI and Google Gemini** (D26), all implemented behind the one interface, with **Anthropic Claude as the default** for every purpose; AWS Bedrock (Frankfurt) by configuration for the EU-residency option. No provider SDK is imported outside that package. "Default" names the first provider in a purpose's routing chain and MUST NOT be read as the only provider implemented |
| Deploy | Docker images per deployable on Bunny Magic Containers; Bunny CDN in front of `web` |
| Environments | **development, staging, production**, all `eu-central-1`; promotion dev → staging → prod; production data is never used for unfinished development testing |
| Node | Node.js 22 LTS, pnpm workspaces |
| Domain | `littlecutespy.app` — production on the apex, `dev.` and `staging.` subdomains; HTTPS only (the `.app` TLD is HSTS-preloaded) |
| Email | Supabase Auth through Resend SMTP plus the Resend API from the backend, sender `no-reply@littlecutespy.app`. A free-webmail sender (gmail.com) MUST NOT be used; Gmail is only for account ownership and test inboxes |
| Coding assistants | Claude Code as project manager, engineer and reviewer. Three **local** implementers, one per stack layer: **Qwen Code** (Python and the API), **GLM-5.3** (Next.js frontend), **Nemotron 3.5 Super VL** (tests, fixtures, documentation, and RTL screenshot checks). `/sparc:reviewer` is the first review pass on every delegated diff. All within the limits of Principle IX |

**Next.js upgrade trigger.** Next.js 14 is outside Vercel's support policy and receives no
security patches. The project starts on 14.2.35 by decision D2 and MUST be upgraded to the
current supported major when any of these occurs: (a) a CVE affecting 14.x with no backport is
published, (b) a required dependency drops 14.x support, or (c) the first phase after launch
begins. Until then, compensating controls are mandatory: authorization never relies on
`middleware.ts`, RLS is enforced for every query, and dependency advisories are reviewed weekly.
The upgrade is planned as its own spec, not as incidental work.

Repository layout:

```
apps/web        Next.js 14 frontend
apps/api        FastAPI service (HTTP)
apps/worker     Python job runner (parsing, AI, analysis, exports)
packages/py-core     shared Python domain models and services, incl. llm/
packages/api-client  TypeScript client generated from the API's OpenAPI spec
supabase/       migrations, seed, pgTAP tests
specs/          Spec Kit feature folders
docs/           plan, architecture, roadmap, traceability, decision records
```

## Development Workflow and Quality Gates

- Delivery is **hybrid**: the database leads each slice, then the slice is completed end to end so
  every feature spec can meet the Definition of Done. Phases, entry and exit criteria are in
  `docs/roadmap.md`; each phase ends with a review gate signed off by the product owner.
- An endpoint is tagged `draft` or `stable` in OpenAPI. Frontend work MAY integrate only against
  `stable` endpoints, and an endpoint becomes `stable` only once its tables and RLS exist.
- Branch per feature: `NNN-short-name`, matching its `specs/` folder.
- A pull request MUST link its spec, pass CI, and include an updated `tasks.md` with completed
  items checked.
- Frontend design comes from Claude Design. Implementation follows the approved design tokens and
  components, not ad-hoc styles.
- Every change carries three independent review layers, in order: `/sparc:reviewer`, then the
  engineer assistant against the spec, then CI. Spec Kit `analyze`, `converge` and `checklist` are
  spec-to-code gates on top of those and replace none of them.
- Definition of Done: acceptance scenarios pass in E2E tests (EN and AR), RLS and role-matrix
  tests pass, `/speckit-converge` reports no gaps, docs and translations updated.
- Shared documents are written with the file-modification guard, never forced; a forced write is
  acceptable only for a file created in the same session (ADR 0009).

## Governance

- This constitution overrides any other practice in the repository. Plans that conflict with it
  MUST record the violation and its justification in the plan's Complexity Tracking table.
- `docs/open-items.md` is the authoritative registry of decision identifiers. Decision IDs are
  never reused or reassigned; a lost or superseded ID stays reserved.
- Amendments require a pull request that updates this file, bumps the version (semantic
  versioning: MAJOR for removed or redefined principles, MINOR for new principles or sections,
  PATCH for wording) and records a decision in `docs/decisions/`.
- Every `/speckit-analyze` run checks plans and tasks against these principles.

**Version**: 1.4.0 | **Constitution first ratified**: 2026-11-30 |
**1.4.0 ratified**: 2026-12-02 by the product owner (conflict C7; 1.3.0 skipped, never published) |
**Last Amended**: 2026-12-02
