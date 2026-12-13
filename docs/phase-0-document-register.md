# Project Document Register

**Version:** 1.3 · **Date:** 2026-12-11 · **Purpose:** the authoritative list of project documents,
their versions, status and dependencies — so that "which document wins" is never a judgement call.

**v1.2 records the product owner's approvals of 2026-12-02.** Every *Proposed* status below that
those approvals closed now reads **Accepted** or **Approved**, each citing the action that closed
it. Evidence of record: `open-items.md` §7.1.

**v1.3 records the Next.js 16 decision of 2026-12-11** — **D54**, **D55**, ADR **0012**,
**D2 superseded**. **Nine** version rows move with it: constitution **1.4.0 → 1.5.0**,
`open-items.md` **1.4 → 1.6**, `architecture/frontend.md` **1.1 → 1.2**,
**`architecture/multi-tenancy.md` 1.1 → 1.2**, `implementation-plan.md` **2.3.2 → 2.3.3**,
`project-plan.md` **2.3.2 → 2.3.3**, `phase-0-readiness-report.md` **→ 1.3**,
**`design/p0-monorepo-and-ci.md` 1.0.1 → 1.0.2** and
**`phase-0-execution-checklist.md` 1.2 → 1.3**; ADR 0012 takes its row in §6. The count read "six"
until the 11 Dec review: `p0-monorepo-and-ci.md` and `phase-0-execution-checklist.md` were bumped
after this line was written, and `multi-tenancy.md` was missed by ADR 0012's first propagation pass
altogether. A register that undercounts its own moved rows is the failure **C7** exists to prevent,
so the number is stated rather than left to be recounted. **Risk IDs:** the Next.js Active-LTS risk opened on 11 Dec
is **R20**. **R16 is not available for it** — that ID belongs to the design-token-deliverable risk
raised by the 2 Dec readiness audit and cited from `implementation-plan.md` §10.3.

**Verified repository baseline (2026-12-02).** Commit `08bb76c` is contained in `origin/main`;
**338 files tracked**; working tree clean. **`open-items.md` §6.2 is the single source of truth for
Git status — it is the only document that states the `HEAD` and `origin/main` values**, and every
other document defers to it rather than copying them. Action **A13** is closed; risk **R15** is
retired.

**Two normative cross-document tables**, stated identically wherever they appear:
`open-items.md` **§6.1** — the four approval tiers (what A6 covers) · `open-items.md` **§6.2** — the
Git baseline. `implementation-plan.md` **§10.3** carries the schedule rebaseline (**C11**).

**Schedule of record (conflict C11, APPROVED 2 Dec 2026 with A6 and C6).** The entry criteria were
recorded on Wed 2 Dec, so **P0 Day 1 is Thu 3 Dec 2026**; duration 7 working days, unchanged, ending
Sun 13 Dec. **Gate 0 Thu 17 Dec 2026** — firm, with **4 working days of float** · Gate 1 **Thu 31
Dec 2026** · Gate 2 **Thu 21 Jan 2027** · Gate 3 / **R1 Thu 4 Feb 2027** · Gate 4 / **R2 Thu 18 Mar
2027** · internal pilot **Sun 24 Jan 2027** · customer pilot **Sun 7 Feb 2027**. The 42 working days
to R1 are unchanged from the original plan; the float brings the real P0-Day-1-to-R1 window to 46.
**A6's scope:** it adopted **C1–C8 and C11**; **C9** and **C10** were explicitly outside it, and
**C10 was closed separately by A19 on the same day**. **C9 / A4 remains open.**

**Precedence, highest first:**

1. **`.specify/memory/constitution.md`** — overrides any other practice in the repository. A plan
   that conflicts with it must record the violation and its justification.
2. **`docs/open-items.md`** — the authoritative registry of decision IDs, conflicts and actions.
   Where any other document disagrees with it, it wins (**D34**).
3. **`docs/implementation-plan.md`** — the plan: scope, phases, work packages, tests, gates.
4. **`docs/design/p0-*.md`** — the design of record for P0 (**D35**).
5. **`docs/architecture/*.md`** — authoritative for their own subject area.
6. **`docs/feature-briefs/*.md`** — functional requirements, superseded in parts by later ADRs.

A **decision record** outranks a plan table on the same question: that is how conflict C1 was
resolved (D12 = hybrid delivery, because an accepted ADR outranks a plan table).

---

## 1. Governance

| Document | Version | Purpose | Status | Depends on |
|---|---|---|---|---|
| `.specify/memory/constitution.md` | **1.5.0** | Ten non-negotiable principles, technology constraints, workflow and governance | **In force — 2026-12-11.** Ratified at **1.4.0** on 2026-12-02 (conflict **C7**, closed), then amended to 1.5.0 on the product owner's Next.js instruction: the Technology Constraints frontend row restated, Principle VI's authorization clause now naming `proxy.ts`, and the one-shot "Next.js upgrade trigger" replaced by the standing "Next.js upgrade cadence" (**D54**, **D55**). 1.3.0 recorded as skipped, never published | — |
| `docs/open-items.md` | **1.6** | **Authoritative** registry: **D1–D55, C1–C14, A1–A25**, the Phase-0 blocking classification (§6), the **approval tiers (§6.1)**, the **verified Git baseline (§6.2)** and the **approvals of record (§7.1, §7.2)** | **Current** | Nothing — it is the root of the decision tree |

## 2. Planning

| Document | Version | Purpose | Status | Depends on |
|---|---|---|---|---|
| `docs/implementation-plan.md` | **2.3.3** | The spine: scope, delivery method, phases P0–P4, work packages, test strategy, specs to write, operational checklists, risks, **Phase 0 entry (§10.1) and the four approval tiers (§10.1.1)**, **Gate 0 exit (§10.2)** and the **schedule rebaseline (§10.3)** | **APPROVED PLANNING BASELINE — 2026-12-02 (A6)**, naming v2.3; the approved content was v2.3.2. **v2.3.3 (11 Dec)** propagates D54/D55 and changes no scope, duration, work package or date, so the approval is not reopened | Constitution **1.5.0**; `open-items.md` |
| `docs/project-plan.md` | **2.3.3** | One-screen summary of the plan for stakeholders | **Approved** — mirrors the plan; **2.3.3 (11 Dec)** carries the Next.js 16 stack line | `implementation-plan.md` |
| `docs/roadmap.md` | **1.4** | Calendar, capacity, releases R1/R2/R3, phase entry and exit criteria, the five parallel tracks, milestones, realism — **all dates rebaselined by C11** | **Approved — 2026-12-02.** Tier assignment approved (**C6**) and dates approved (**C11**) | `implementation-plan.md` §10.3; D31, D32 |
| `docs/traceability.md` | **1.4** | Requirement → database → API → frontend → tests → acceptance → release tier, for 30 requirements | **Approved — 2026-12-02.** Tiers approved (**C6**) and tier dates approved (**C11**) | feature briefs; architecture set |

## 3. Phase 0 readiness package — new, 2 December

| Document | Version | Purpose | Status | Depends on |
|---|---|---|---|---|
| `docs/phase-0-readiness-report.md` | **1.3** | The audit: findings, corrections, the **verified repository state (§5.1)** against its **pre-commit history (§5.2)**, the **A6 scope resolution (§3.8)**, P0 design verification, blockers, risks, and the **schedule rebaseline (§9.1)** | **Current.** An audit as at 2026-12-02, kept as written; **v1.3 (11 Dec)** marks its **R1** finding superseded by D54/D55 and nothing else | the whole set |
| `docs/phase-0-execution-checklist.md` | **1.3** | Every P0 task in execution order with owner, dependencies, deliverable, acceptance criteria, verification method and whether it needs approval; **§1 records all five entry criteria PASS** and **§6 the fixed P0 window**. **1.3 (11 Dec)** rewrites **P0.1c** for the Next.js 16 pins, React Compiler off by decision, A24 as a dependency, the D55 patch-only bump, and the explicit ESLint-step acceptance criterion | **Current** | the P0 design set; `implementation-plan.md` §10.3; **D54, D55** |
| `docs/phase-0-product-owner-approvals.md` | **1.2** | The approval register: every decision with its position, recommendation, alternatives, consequences, the exact approval needed and **the decision the product owner gave on 2026-12-02**; **§0 is the summary, §1.0 the four tiers** | **Current** | `open-items.md` §6.1, §7.1 |
| `docs/phase-0-document-register.md` | **1.3** | This file | **Current** | — |

## 4. P0 design of record (D35)

| Document | Version | Purpose | Status | Depends on |
|---|---|---|---|---|
| `docs/design/p0-monorepo-and-ci.md` | **1.0.2** | Repository layout, toolchain pinning, workspaces, the Python 3.15 wheel check, containers, the 13-job CI pipeline, the three guards, the design-token handoff (**two themes**, D47), generated schema docs, the Gate 0 evidence map, schedule reality. **1.0.2 (11 Dec)**: Next.js 16.5.x pins, `proxy.ts`, Tailwind v4 `@theme` in place of `tailwind.config.ts`, Turbopack as the default bundler, the standalone trace excluding `public/` and `.next/static` with **no deployment adapter**, and `web-lint` invoking the **ESLint CLI as its own step** — the job count stays **13**, deliberately, because the job names are A17's required status checks | **Verified; design only until A6.** Its Gate 0 date is **Thu 17 Dec** per C11 | constitution §Tech Constraints, §VII–§IX; **D54, D55** |
| `docs/design/p0-core-schema.md` | **1.0** | Migration order (12), house rules, schemas and the privilege baseline, enums, generic triggers, the nine authorization helpers, the audit tables, `api_user` | **Verified; design only until A6** | constitution §I, §VI, §VIII, §X |
| `docs/design/p0-foundation-tables.md` | **1.0** | The eight foundation tables with full DDL and policies, `app.accept_invitation`, the 13-file pgTAP suite, 8 findings + their disposition | **Verified; design only until A6** | `p0-core-schema.md` |
| `docs/design/p0-auth-and-contract.md` | **1.0** | Supabase auth configuration, per-message email localisation, the request pipeline, the 15-slug problem catalogue, OpenAPI structure and the freeze, the generated client, 5 findings + their disposition | **Verified; design only until A6** | constitution §VI |

**All thirteen findings in these documents have been applied** to the architecture set; the
disposition tables are §10 of the latter two documents.

## 5. Architecture

| Document | Version | Purpose | Status | Depends on |
|---|---|---|---|---|
| `architecture/multi-tenancy.md` | **1.2** | **Authoritative for tenancy and authorization**: the model, active-tenant validation, why membership is not in the JWT, the three enforcement layers (**§4 layer 1 names `proxy.ts` as of 1.2, D54**), the nine helpers, composite FKs, the platform-admin exception, 14 required tests | Current | constitution §I, §VI |
| `architecture/roles-and-permissions.md` | **1.1** | **Normative permission matrix**: six roles = five enum values + the platform-admin row, 6 × 11 matrix, six override rules, the assignment model incl. the D40 P1/P2 split, where each rule is enforced | Current | ADR 0002; D24, D25, D36, D40 |
| `architecture/database.md` | **1.1** | Every entity across 10 sections, review-state columns, views, indexing, migration discipline and the privilege baseline | Current | constitution §I, §VIII |
| `architecture/backend.md` | **1.1** | FastAPI layout, `api_user` and RLS sessions, the request pipeline, conventions, the ten worker jobs, the test matrix | Current | D10, D18, D19 |
| `architecture/api-contracts.md` | **1.1** | Endpoint inventory with minimum role and contract-stability marker; the platform-versus-tenant AI control split | Current | `backend.md`; the P0 freeze |
| `architecture/frontend.md` | **1.2** | **Next.js 16.5.x** structure (§1 stack, §2 `proxy.ts` and async request APIs, the new **§2a** framework rules, the new **§7a** performance budget), data access, i18n and RTL, **theme (§3a)**, **responsive scope (§3b)**, the route map, role-driven navigation, the four shared states, the test matrix | **Current — v1.2, 2026-12-11** (D54; was 1.1 on Next.js 14) | **D54**, D10, D47 — **D2 superseded** |
| `architecture/ai.md` | **1.1** | Provider interface, the six senses of provider support, purposes and routing, credentials and who controls them, usage and cost, AI chat with retrieval as the security boundary, extraction and insights, privacy, platform configuration, 11 required tests | Current | ADR 0004; D3, D26, D46 |
| `architecture/data-lifecycle.md` | **1.0** | The review state machine, who may do what, database-enforced rules, approved-record edits, optional auto-approval, what reaches dashboards and AI | Current — **no correction needed** | ADR 0005; D14, D27 |
| `architecture/invitations.md` | **1.1** | The one authoritative invitation workflow, the two-call acceptance split, the service-role boundary, the three Resend locations and per-message localisation | Current | ADR 0006; D20, D21, D28, D39, D42 |
| `architecture/security.md` | **1.1** | 13 threats with control and backstop, authentication, authorization layering, secrets, uploads, the two-table audit, transport hardening and the Data API, residency, verification | Current | constitution §I, §VI, §IX |
| `architecture/infrastructure.md` | **1.1** | Three environments incl. the Data-API row, the staging blocker, promotion, per-environment secrets, deployment topology, monitoring, backup/restore/rollback, pilot control, residency | Current | ADR 0007; D1, D29, D30, D41, D46 |

## 6. Decision records

**All twelve ADRs are now Accepted.** The one thing inside an ADR that is still open is the
**residency / legal basis** in ADR 0007, which is conflict **C9** and action **A4**, and it gates
customer data rather than any phase.

| ADR | Decisions | Status | Closed by |
|---|---|---|---|
| `0001-plan-v3-hybrid-delivery.md` | D12, D14–D21 | **Accepted** (30 Nov) — the only surviving artefact of plan v3 | — |
| `0002-role-model-and-assignment-scope.md` | D24 | **Accepted** — PO 2 Dec (A6) | — |
| `0003-research-projects-as-containers.md` | D25 | **Accepted** — PO 2 Dec | — |
| `0004-provider-independent-ai.md` | D3 (revised), D26, D46 | **Accepted** in full — the selection (D26) and the R1 depth (D46), PO 2 Dec (A20) | — |
| `0005-universal-review-lifecycle.md` | D14 (part), D27 | **Accepted** — PO 2 Dec (A6) | — |
| `0006-authoritative-invitation-workflow.md` | D20, D21, D28, D39 | **Accepted** — PO 2 Dec (A6) | — |
| `0007-three-environments-and-residency.md` | D1, D29, D30 | **Accepted** for the region (D30, PO 2 Dec) and the three-environment model (D1, D29, A6). **The residency/legal basis is still open** | **A4 / C9** for residency |
| `0008-staged-releases-r1-r2.md` | D31, D32 | **Accepted** — structure PO 2 Dec (**C6**), dates PO 2 Dec (**C11**) | — |
| `0009-decision-registry-and-lost-plan-v3.md` | D34 | **Accepted** — PO 2 Dec (**C1, C2**); D13 and D16 Reserved permanently. Carries the confirmed recovery limitation | — |
| `0010-p0-foundation-design.md` | D35–D39, D41–D43 | **Accepted** — D36–D39 accepted (forced); **D35** PO 2 Dec (A6); **D41, D42, D43** PO 2 Dec (A18) | — |
| `0011-three-local-implementers.md` | D44, D45 | **Accepted** — PO 2 Dec (A6 **and** C7). Delegation still starts in P1, after A15 | — |
| `0012-nextjs-16-active-lts.md` | **D54, D55** — **supersedes D2** | **Accepted** (11 Dec) — on the product owner's instruction of 2026-12-11, after a written research brief on the Next.js support policy, the unpatched 14.x advisories and the 16.x breaking-change surface. Constitution **1.5.0** states the constraint; this ADR is the record Governance requires. D2's ID stays reserved and is never reassigned | — |

## 7. Feature briefs — functional requirements

FB-001 … FB-014 in `docs/feature-briefs/`, with a `README.md` stating their status.

| Brief | Status |
|---|---|
| 001 Foundation, tenancy, auth | **Partly superseded.** Its four-role model is replaced by the six-role model (`roles-and-permissions.md`, D24) |
| 004 Data ingestion | **Partly superseded.** Mapped imports no longer create approved records (D27) |
| 005 AI extraction and review | **Extended.** The review queue now serves every source, not only AI |
| 002, 003, 006–010 | Current |
| 011–014 (field operations, research projects, AI assistant, reports and exports) | Added in plan v2.2; current |

**Superseded parts are marked in place, in the brief itself.** They are kept rather than rewritten,
because a brief records what was asked for and an ADR records what was decided — collapsing the two
would erase the history of the change.

## 8. Workflow

| Document | Version | Purpose | Status |
|---|---|---|---|
| `docs/ai-dev-workflow.md` | **2.0** | How Claude Code and the three local implementers divide the work: roles, per-layer file ownership, the never-delegate list, the delegation loop, worktree concurrency, the one-GPU capacity reality, model setup, per-phase assignment | **Current.** Supersedes v1.0, which described a single implementer. Depends on D44, D45 (pending A6 and C7) and on A15 for the two unconfirmed model tags |
| `CLAUDE.md` (root) | — | Claude Code / Ruflo configuration: rules, coordination, swarm and routing, memory, agents, build and test | Current — tooling configuration, not a project-governance document |
| `README.md` (root) | 1.0 | Repository orientation and setup | **Created 2 Dec and committed** — the repository had none, and `design/p0-monorepo-and-ci.md` §1 expects one |

---

## 9. Obsolete and superseded material

**Nothing is deleted. No historical document is removed from the repository.**

| Item | Where it is now | Recommended treatment |
|---|---|---|
| **Plan v1.0, v2.0, v2.1** | Not on disk as files; recorded in `implementation-plan.md` §11's change log | **Keep as change-log entries.** They were never separate files, so there is nothing to archive |
| **Plan v3 (30 Nov)** | **Lost.** ADR 0001 is the only surviving artefact | **Do not reconstruct.** C2 records the loss, the confirmed recovery limitation and the agreed replacement baseline. **D13 and D16 stay Reserved permanently** |
| **Plan v2.2** | Superseded by v2.3 | **Keep its provenance notes.** Feature briefs and `database.md` carry "added in plan v2.2" markers; the plan's §1 keeps the v2.1→v2.2 comparison. These are evidence of what changed and when, not stale references |
| **Constitution 1.1.0, 1.2.0 (×2)** | Not on disk; referenced in ADR 0001 and in 1.4.0's change report | **Keep the references.** Two documents were both numbered 1.2.0 — that collision **is** conflict C7 and is part of the record |
| **Constitution 1.3.0** | **Never existed as a file.** Only the "1.3.0 → 1.4.0" line in 1.4.0's report | **Record as skipped.** `open-items.md` C7 and the constitution's report both now say so, so a future reader does not go looking for it |
| **Spec Kit constitution template that had been staged in git's index** | Was `.specify/memory/constitution.md` in the index, with `[CONSTITUTION_VERSION]` placeholders | **Resolved.** The commit deliberately recorded the **working tree**, so `origin/main` now carries the real **1.4.0** — verified by reading the file back out of the remote branch. Committing the index alone would have made a blank constitution the project's founding document; this was the one genuine trap the repository audit found |
| **The original Wed 2 Dec → Thu 10 Dec Phase 0 window** | Superseded by the rebaseline in `implementation-plan.md` §10.3 | **Keep as the "was" column.** It lapsed un-started because its entry criteria were never met, and conflict **C11** records both the original dates and the replacements, so the slip is auditable rather than quietly overwritten |
| **D32's original dates (R1 Thu 28 Jan, R2 Thu 11 Mar 2027)** | Superseded by **C11**; D32's two-tier *structure* is untouched | **Keep D32 and C11 as separate rows.** They are deliberately not merged, so that approving the release split under C6 cannot be mistaken for approving a Thu 28 Jan R1 that is no longer reachable |
| **Legacy open items O1–O8** | `open-items.md` §5 crosswalk | **Keep the crosswalk.** External updates still refer to O5 and O8; the mapping is what makes those readable |
| **`ai-dev-workflow.md` v1.0** | Superseded by v2.0, which states so in its header | **Keep the supersession note.** The single-implementer model is referenced by D23, which D44 extends rather than replaces |

## 10. Documents expected but not yet existing

Not gaps in governance — these are **deliverables** of P0 and later phases.

| Expected | Produced by | Phase |
|---|---|---|
| `docs/database/erd.md`, `rls-matrix.md`, `grants.md` | `scripts/gen_schema_docs.py` — **generated, never hand-written** | P0.8 |
| `contracts/openapi.foundation.json`, `contracts/stable.txt`, `contracts/CHANGELOG.md` | The OpenAPI freeze | P0.6 |
| `.github/workflows/ci.yml`, `deploy.yml` | CI setup | P0.2 |
| `specs/NNN-*/` — 15 feature folders | Spec Kit, **only after A6** | P0 onward |
| Runbook (deploy, rollback, secret rotation, restore, tenant suspend/onboard) | Operations | P1–P3 |

## 11. Convention note

The project's documents refer to each other by **bare filename plus section** in prose
(`database.md` §1) and by **relative path** in markdown hyperlinks (`../architecture/database.md`).
A link check over all 48 documents found **zero broken hyperlinks**. The bare-filename prose style
is consistent and resolves unambiguously by context; it is recorded here so a future automated link
checker is not mistaken for finding 47 errors.
