# Decisions, Conflicts and Actions — Authoritative Tracker

**Version:** 1.2 · **Date:** 2026-12-02 · This file is the single registry for decision IDs,
conflicts and open actions. Where any other document disagrees with it, this file wins.

**v1.1 added** D35–D45 (the P0 implementation design and the three-implementer delegation model),
conflict C10, and actions A13–A19. Decisions marked *Accepted (forced)* are consequences of rules
the constitution already makes non-negotiable; they are recorded for traceability, not as new
choices. Decisions marked **Proposed** need a product-owner answer before Gate 0 sign-off.

**v1.2 (consistency pass, 2 Dec)** records the product owner's selections of 2 December on research
projects, AI providers and the hosting region (§1, evidence column); corrects conflict **C7** to
name constitution **1.4.0**, the only version that exists on disk; restates **A6** against plan
**v2.3** and conflicts C1–C10; downgrades **D35, D44 and D45** from *Accepted* to *Proposed*,
because their ADRs (0010, 0011) are still `Proposed` and they ride on A6 and C7; adds **D46**
(R1 AI-provider implementation scope) and **D47** (dark-mode default); adds actions **A20** and
**A21**; and adds §6, the Phase-0 blocking classification for every open action.

### What approving plan v2.3 does and does not do

Approving plan v2.3 (action **A6**) adopts the planning baseline and the conflict resolutions
C1–C10 that the plan carries. It does **not** approve every open decision in §1. Decisions whose
status below is **Proposed** and whose closing action is **A18** (D41, D42, D43), **A19** (D40),
**A20** (D46) or **A21** (D47) remain open after A6 is given and are tracked separately. A18 and
A19 in particular are **Gate 0 sign-off** items, not Phase 0 entry items — see §6.

## 1. Decision registry

Status: **Accepted** (product owner has decided) · **Proposed** (needs approval) ·
**Reserved** (ID in use elsewhere, content unknown).

The **Source** column names the evidence for an *Accepted* status. "PO 2 Dec (readiness
instruction §3C)" refers to the product owner's written selections in the Phase-0 readiness
instruction of 2 December 2026, which is the evidence of record for D25, D26, D30 and D47.

| ID | Decision | Status | Source |
|---|---|---|---|
| D1 | Environments: dev, staging, prod, all `eu-central-1`. Dev and prod exist; **staging is blocked on the Pro plan** | Accepted, revised v2.2 | PO 30 Nov + D29 |
| D2 | Next.js **14.2.35** pinned, React 18, Node 22. Upgrade on the constitution's trigger, as its own spec | Accepted | PO 30 Nov |
| D3 | AI: Anthropic Claude is the **default** provider; architecture is provider-independent. Default ≠ only implemented provider — see D26 and D46 | Accepted, revised by D26 | PO 30 Nov |
| D4 | Resend for all outbound email; sender `no-reply@littlecutespy.app` | Accepted, extended by D33 | PO 30 Nov |
| D5 | Store original currency; convert to tenant base currency via tenant-maintained rates | Accepted | PO 30 Nov |
| D6 | One user may belong to many tenants, one active at a time, different role per tenant | Accepted | PO 30 Nov |
| D7 | GPS from spreadsheet lat/lng, JPEG/WebP photo metadata, manual pin. KML/GeoJSON deferred | Accepted | PO 30 Nov |
| D8 | Product owner supplies 2–3 realistic files per data type | Accepted — **open, due Thu 3 Dec**, see A1 (the previous "now overdue" wording was wrong; the due date has not passed) | PO 30 Nov |
| D9 | Repo root is the nested `Cute-Little-Spy/` folder | Accepted | PO 30 Nov |
| D10 | Browser never queries Postgres. All data flows web → api → Postgres; Supabase JS for auth only | Accepted | v2.1 |
| D11 | Domain `littlecutespy.app`; prod on the apex, `dev.` and `staging.` subdomains; HTTPS only | Accepted | PO 30 Nov |
| D12 | **Hybrid delivery**: foundation first, then end-to-end feature slices | Accepted | ADR 0001 |
| D13 | **Reserved** — ID used by the lost plan v3; content unknown | Reserved | see C2 |
| D14 | Every AI-extracted record starts `pending_review`; auto-approve is per-tenant opt-in | Accepted, superseded in part by D27 | ADR 0001 |
| D15 | Scope trim: positioning map, gap list, monthly usage page, history viewer, ownership transfer deferred | Accepted, folded into R2 | ADR 0001 |
| D16 | **Reserved** — ID used by the lost plan v3; content unknown | Reserved | see C2 |
| D17 | Production readiness and platform admin before the pilot | Accepted, dates restated by C5 | ADR 0001 |
| D18 | The API connects as least-privilege `api_user`, which may only assume `authenticated` | Accepted | ADR 0001 |
| D19 | Membership and role are read from the database on every request; the JWT membership hook is dropped | Accepted | ADR 0001 |
| D20 | The API owns invitation tokens and sends them through the Resend API | Accepted | ADR 0001 |
| D21 | The service role is used only to create the invited auth user on acceptance | Accepted | ADR 0001 |
| D22 | Gmail is for account ownership and test inboxes only; a gmail.com sender is impossible | Accepted (was v2.1 "D12") | PO 30 Nov |
| D23 | Claude Code is engineer and reviewer; local `qwen3-coder:30b` implements within Principle IX | Accepted (was v2.1 "D13") | PO 30 Nov |
| D24 | **Six roles**: Platform Super Admin, Company Owner, Company Admin, Analyst, Field Supervisor, Viewer, with region/store assignment scope | Proposed | v2.2 · ADR 0002 |
| D25 | Research projects are **shared across the whole tenant** and are optional organisational containers, **never** a security or tenant boundary. The project filter may only **narrow** what a caller already sees; it can never widen tenant access. No RLS policy consults `project_members`, and **no project-level membership restriction on access exists** unless separately approved | **Accepted** | PO 2 Dec (readiness instruction §3C) · ADR 0003 |
| D26 | Provider-independent AI. The product owner selected **all three intended providers — OpenAI, Anthropic and Google Gemini** — not an Anthropic-only implementation; AWS Bedrock remains a configuration switch for EU residency. Purpose-based routing and fallback through one adapter; **AI Chat is in the MVP**. Anthropic remains the **default**. The implementation and testing depth per release is **D46** | **Accepted** | PO 2 Dec (readiness instruction §3C) · ADR 0004 |
| D27 | One review lifecycle for **all** sources. Spreadsheet imports and manual entries also require review; auto-approve is off by default and never applies to field submissions | Proposed | v2.2 · ADR 0005 |
| D28 | One authoritative invitation workflow; Supabase `inviteUserByEmail` is not used | Proposed | v2.2 · ADR 0006 |
| D29 | Three environments with promotion dev → staging → prod; production data is never used for unfinished development testing | Proposed | v2.2 · ADR 0007 |
| D30 | **Hosting region selected: EU / Frankfurt** (Supabase `eu-central-1`, Bunny Magic Containers Frankfurt). This records the **region selection only**. It is **not** a confirmation of Saudi PDPL compliance and **not** an approval of international personal-data transfers. The legal and data-residency approval remains a **gate before any customer data is loaded** (conflict C9, action A4) | **Accepted for the region; residency/legal basis still Proposed** | PO 2 Dec (readiness instruction §3C) · v2.2 |
| D31 | Saudi Sunday–Thursday working calendar; all milestones fall on a Thursday | Proposed | v2.2 |
| D32 | Two release tiers: R1 Pilot Core Thu 28 Jan, R2 MVP Complete Thu 11 Mar | Proposed | v2.2 · ADR 0008 |
| D33 | Resend is configured in three places (Supabase SMTP, FastAPI runtime, GitHub Actions environment secrets) with separate dev and prod keys | Proposed | v2.2 |
| D34 | This file is the authoritative decision registry; plan v2.2 supersedes v2.1 and the lost v3 | Proposed | v2.2 · ADR 0009 |
| D35 | The P0 implementation design in `docs/design/p0-*.md` is the design of record for P0, including its contract-stability positions and its CI guards (migration manifest, OpenAPI freeze, generated schema docs) | **Proposed** — rides on A6; ADR 0010 is still `Proposed` | v2.3 · ADR 0010 |
| D36 | `memberships.role` is a **five**-value enum; Platform Super Admin is a `platform_admins` row and never a membership | Accepted (forced) | v2.3 · ADR 0010 |
| D37 | Audit is **two** tables: `audit_log` with `tenant_id NOT NULL`, and `platform_audit_log` for actions that have no tenant | Accepted (forced) | v2.3 · ADR 0010 |
| D38 | `app.has_membership(tenant)` is added beside `app.is_member(tenant)`, so the API can distinguish 403 (not a member) from 423 (tenant suspended) | Accepted (forced) | v2.3 · ADR 0010 |
| D39 | Invitation acceptance by a person with no account is **two calls**; the service-role exception of D21 is not widened | Accepted (forced) | v2.3 · ADR 0010 |
| D40 | Store-level (`location`) assignments ship in **P2**, not P1. P1 delivers region assignments only, because `locations` does not exist until P2.1 | **Proposed** | v2.3 · C10 |
| D41 | The Supabase **Data API is disabled** (exposed schemas: none) in all three projects, and `anon` holds no privileges in `public` | **Proposed** | v2.3 · ADR 0010 |
| D42 | Supabase-sent auth emails (magic link, reset, confirmation) use **one bilingual template**; API-owned emails are localised per recipient | **Proposed** | v2.3 · ADR 0010 |
| D43 | `pgtap` is installed by migration in **all** environments, production included | **Proposed** | v2.3 · ADR 0010 |
| D44 | **Three local implementer models** — Qwen Code, GLM-5.3, Nemotron 3.5 Super VL — with ownership split by stack layer. Claude Code remains engineer, reviewer and the only accountable author. Extends D23 | **Proposed** — rides on A6 and on publishing constitution 1.4.0 (C7); ADR 0011 is still `Proposed` | v2.3 · ADR 0011 |
| D45 | Every delegated change passes **`/sparc:reviewer`** and then Claude Code's own review before a pull request is opened | **Proposed** — rides on A6 and C7; ADR 0011 is still `Proposed` | v2.3 · ADR 0011 |
| **D46** | **R1 AI-provider implementation scope.** All three selected providers — **Anthropic, OpenAI and Google Gemini** — are implemented as adapters, registered in `ai_provider_config`, covered by adapter contract tests and available for routing and fallback **in R1**. **Anthropic stays the default** for every purpose. Bedrock (Frankfurt) stays a configuration switch. R2 adds no new providers; it adds per-purpose tuning and the usage-detail UI. Reconciles D26 with the former roadmap text that deferred OpenAI and Gemini to R2 | **Proposed — recommended** (closes with **A20**) | v2.3.1 · reconciles D26 |
| **D47** | **Theme: dark mode is the default; light mode is supported.** Both themes ship in R1, driven by design tokens with a per-user preference persisted on `profiles`, and both are covered by the visual-regression and accessibility suites in EN and AR. Surfaced as an undocumented requirement during the Phase-0 readiness audit | **Accepted as a requirement** (PO 2 Dec); the **design deliverable** is pending — extends **A8**, closes with **A21** | PO 2 Dec (readiness instruction §6 "Frontend") |

## 2. Decision-ID crosswalk

Two sessions issued decision numbers on 30 November without a shared registry, so D12 and D13 were
each used twice.

| ID | Plan v2.1 used it for | ADR 0001 (plan v3) used it for | Resolution in v2.2 |
|---|---|---|---|
| D12 | email identities | hybrid delivery | **D12 = hybrid delivery** (an accepted ADR outranks a plan table); email identities → **D22** |
| D13 | coding assistants | unknown (lost) | **D13 reserved**; coding assistants → **D23** |
| D16 | — | unknown (lost) | **D16 reserved** |

Reserved IDs are never reassigned. If the product owner can recall what D13 and D16 were, they are
restored to those numbers; otherwise they stay reserved so that older references remain readable.

## 3. Conflicts requiring product-owner decision

| # | Conflict | Recommendation | Status |
|---|---|---|---|
| **C1** | D12/D13 used for two different decisions | Adopt the crosswalk in §2 | **Needs approval** |
| **C2** | **Plan v3 was lost.** A session on 30 Nov produced a plan v3 (decisions D12–D21, ADR 0001). A later write from a different session overwrote `implementation-plan.md` with v2.1, discarding it. ADR 0001 survived on disk; the claude-flow memory store is empty, so the full text is unrecoverable. D13 and D16 are gone. **Recovery limitation confirmed 2 Dec:** the repository has **zero commits**, so there is no git history, no reflog and no stashed object to recover v3 from — `implementation-plan.md` has only ever existed as a working-tree file. Recovery is therefore impossible by any technical means, not merely difficult | Adopt **plan v2.3 plus the surviving ADRs (0001–0011) as the authoritative baseline**; v2.3 reinstates every decision ADR 0001 names. **D13 and D16 stay Reserved** and are never reassigned, because their original contents are unknown and will not be reconstructed. Confirm nothing else from v3 is missing (**A12**). **Cause: a forced file write that bypassed the modification-time guard; future writes to shared docs use the guard (ADR 0009), and A13 ends the no-history condition that made the loss unrecoverable** | **Needs approval** |
| **C3** | Gate 3 is Jan 9 in one planning update and Jan 29 in plan v2.1. **Both are weekend days** (Sat and Fri) | Gate 3 = **Thu 28 Jan 2027**. Jan 9 does not fit a final gate at any scope and most likely referred to a different milestone; it is not treated as Gate 3 | **Needs approval** |
| **C4** | O5 means design deliverables (due Dec 4) in one document and pilot customers (due Dec 31) in another | **O5 = design deliverables**, restated to Thu 3 Dec; pilot customers become **A9**. Rationale: the design date was a later decision and design is on the critical path for Track C | **Needs approval** |
| **C5** | D17 puts the pilot on Jan 12, which the expanded scope cannot support | Internal pilot on **staging from Sun 17 Jan**; customer pilot on production from **Sun 31 Jan**, after Gate 3 | **Needs approval** |
| **C6** | D15 trimmed scope to protect Jan 29; this revision adds field operations, research projects, AI chat, reports and a third environment | Two tiers: **R1 Thu 28 Jan**, **R2 Thu 11 Mar**. Nothing is dropped. Alternative: one release at Mar 11 with no January pilot | **Needs approval — blocks P0** |
| **C7** | Two different constitutions were both numbered 1.2.0, and the plan, project plan and ADR 0011 refer to **1.4.0** while this tracker previously recommended publishing **1.3.0**. **Investigated 2 Dec:** exactly one constitution exists on disk, `.specify/memory/constitution.md`, at **1.4.0**, complete and internally consistent — it carries Principle I's `anon`/Data-API baseline, the five-value membership enum and the two-table audit split, and Principle IX's three-implementer model with the `/sparc:reviewer` gate. **1.3.0 was never published as a file**: it exists only as the "from" version in 1.4.0's Sync Impact Report. The copy staged in git's index is the **unfilled Spec Kit template** (`[CONSTITUTION_VERSION]` placeholders), not a 1.3.0 document, and with zero commits there is no history holding one. The architecture depends on 1.4.0: the P0 design set, `api_user` (D18), the five-value enum (D36), the audit split (D37) and the delegation model (D44, D45) all cite rules that only 1.4.0 states | Publish **1.4.0** as the one authoritative version. It supersedes both 1.2.0 documents and the unpublished 1.3.0 intermediate; **1.3.0 is recorded as skipped, never published**. Every document now references 1.4.0 and no document references 1.3.0. The file is the final candidate and is **unchanged in substance by this consistency pass** — publication is the product owner's ratification under the constitution's own amendment rule, and the first commit (**A13**) is what makes the published version recoverable | **Needs approval — blocks P0** |
| **C8** | Design tokens and the sign-in/app-shell screens are due Thu 3 Dec — one working day from now | Keep Thu 3 Dec for **tokens and the type scale only** (enough to unblock Track C); full screen set by Thu 10 Dec | **Needs approval** |
| **C9** | Saudi PDPL residency versus EU hosting | Keep EU/Frankfurt for the pilot with the appropriate transfer basis; revisit before any customer requiring in-Kingdom residency | **Needs approval before customer data is loaded** |
| **C10** | **P1 cannot deliver store-level assignment scope.** `roadmap.md` §3 has P1 exit on "assignment scope enforced at API and SQL", and FB-001 describes region *and* store assignments, but `user_assignments.location_id` needs a composite foreign key to `locations`, which migration order puts in P2.1 (27 Dec). A column with no foreign key is how a cross-tenant reference gets created, so P0 blocks store targets with a CHECK until P2 adds the key | Adopt **D40**: P1 ships **region** assignments only, enforced at API and SQL; `POST /assignments` returns 422 for `scope_type: "location"` until P2.3; the Gate 1 exit criterion is reworded to "region assignment scope enforced at API and SQL". Nothing is dropped — store scope moves to P2 with the table it depends on | **Needs approval — affects Gate 1 exit** |

## 4. Open actions

Dates are Saudi working days (Sun–Thu).

| ID | Action | Owner | Due | Blocks |
|---|---|---|---|---|
| **A1** | Supply 2–3 realistic files per data type (pricing, catalogue, branch list with lat/lng, store photos, PDF report) | Product owner | Thu 3 Dec | parser and AI extraction work in P2 |
| **A2** | Register `littlecutespy.app`, confirm registrar/DNS access, publish Resend SPF, DKIM and DMARC records | Product owner | Thu 3 Dec | Gate 0 email test |
| **A3** | Upgrade the Supabase organisation to **Pro**; delete the paused Sydney project; then staging can be created | Product owner | Thu 17 Dec | staging, Gate 1 exit, backups |
| **A4** | Confirm whether Saudi PDPL in-Kingdom residency applies to pilot customers, and record the lawful transfer basis for EU hosting (C9). **The EU/Frankfurt region selection in D30 does not satisfy this action**: selecting a region is not a compliance determination | Product owner | Thu 17 Dec | **loading customer data** — a hard gate, not a Phase 0 or Gate 0 item |
| **A5** | Create Resend dev and prod API keys; enter them in the two Supabase projects and in GitHub Actions environment secrets (`development`, `production`) — **the product owner enters key values; Claude never handles them** | Product owner | **Thu 3 Dec** | invitation emails, Gate 0 |
| **A6** | **Approve or amend plan v2.3** (the proposed planning baseline, `implementation-plan.md` v2.3.1), including conflicts **C1–C10** and the decisions that ride on it (D35, D44, D45). The approval must **explicitly reference v2.3**. Approving v2.3 does **not** approve D40–D43 (A18, A19), D46 (A20) or D47's design deliverable (A21), which stay separately tracked | Product owner | Thu 3 Dec | **all of P0** |
| **A7** | Confirm the GPU VRAM available for `qwen3-coder:30b` (decides Q4, Q8, or no local model). **Superseded in scope by A16**, which covers all three implementers | Product owner | Thu 10 Dec | delegation plan in `ai-dev-workflow.md` |
| **A8** | Deliver design tokens and the EN/AR type scale (C8). **Extended by D47:** the token set must carry **both a dark theme (default) and a light theme** from the start, because retro-fitting a second theme after components exist is a repaint of every screen | Claude Design | Thu 3 Dec | Track C; Gate 0 "design tokens approved" |
| **A9** | Name the pilot customers and confirm the pilot window (was "O5"/"O8" pilot item) | Product owner | Thu 31 Dec | pilot onboarding |
| **A10** | Create the AI provider accounts and keys. **Widened by D26/D46:** this now covers **three** accounts — Anthropic, OpenAI and Google Gemini — not one, plus the Bedrock Frankfurt path if D30's residency position tightens. Keys are entered by the product owner into the environment-scoped GitHub secrets; Claude never handles key values | Product owner | Thu 17 Dec | AI extraction and chat in P2/P3; the P2.6 eval harness across all three providers |
| **A11** | Decide the scheduled-reports question: R2 or dropped | Product owner | Thu 14 Jan | R2 scope |
| **A12** | Confirm whether anything else from the lost plan v3 is missing, and the content of D13 and D16 if recalled (C2) | Product owner | Thu 10 Dec | decision registry completeness |
| **A13** | ~~The repository has zero commits. Make the initial commit and push `main` to `origin`~~ · **DONE 2026-12-02.** Commit `08bb76c` — 338 files, 60,321 insertions — pushed to `origin/main`, which now matches local HEAD exactly. Secret scan clean before committing; the **working tree** was committed deliberately, because git's index held the unfilled Spec Kit constitution template and committing the index alone would have recorded a blank constitution. Nothing was force-pushed and no history was overwritten | Claude Code, on the product owner's instruction | Thu 3 Dec | **Closed.** Risk **R15** is retired. **A17** (branch protection) is now unblocked, but still needs the CI workflow from P0.2 to exist before its checks can be made required |
| **A14** | Install the **GitHub CLI** (`gh`) and authenticate it | Product owner | Thu 10 Dec | issues, milestones, the project board, and every PR automation in `.claude/skills/github-*` |
| **A15** | Install the three local implementers and record their **exact model tags** (Qwen Code, GLM-5.3, Nemotron 3.5 Super VL), then smoke-test each on a trivial task | Product owner | Thu 10 Dec | all delegation; until then Claude Code writes everything |
| **A16** | Confirm **total GPU VRAM** and whether more than one of the three models can be resident at once (extends A7) | Product owner | Thu 10 Dec | whether delegation is parallel or sequential — see risk R13 |
| **A17** | Configure **branch protection** on `main` with the required status checks listed in `design/p0-monorepo-and-ci.md` §7 | Product owner | Thu 10 Dec | Gate 0; depends on A13 |
| **A18** | Decide **D41, D42 and D43**: Data API disabled, one bilingual template for auth emails, `pgtap` present in production | Product owner | Thu 10 Dec | Gate 0 sign-off |
| **A19** | Approve or amend **D40 / C10**: region-only assignment scope in P1 | Product owner | Thu 10 Dec | P1 scope and the Gate 1 exit criterion |
| **A20** | Approve or amend **D46**: all three providers (Anthropic, OpenAI, Gemini) implemented, registered and adapter-tested in **R1**, with Anthropic as the default — rather than OpenAI and Gemini deferred to R2 as the roadmap previously said. Consequences in the approvals register | Product owner | Thu 10 Dec | P2.6 and P3.2 scope, the AI eval harness, A10's account count |
| **A21** | Confirm **D47**'s design consequence: Claude Design delivers **dark (default) and light** token sets in A8, and both themes enter the visual-regression and accessibility suites | Product owner + Claude Design | Thu 10 Dec | Track C token build; Gate 0 "design tokens approved" |

## 5. Legacy open-item crosswalk

Plan v2.1 used O1–O7; external updates referred to O5 and O8. Those identifiers are retired in
favour of the A-series above, which cannot collide with decision IDs.

| Old | Was | Now |
|---|---|---|
| O1 | register domain, DNS access | A2 |
| O2 | sample files | A1 |
| O3 | delete paused Sydney project | folded into A3 |
| O4 | Gmail address for service accounts | closed — supplied 30 Nov (D22) |
| O5 | **collision**: design deliverables *or* pilot customers | design → A8; pilot customers → A9 (see C4) |
| O6 | Supabase Pro upgrade | A3 |
| O7 | GPU VRAM | A7 |
| O8 | Resend API key configuration, due **Thu 3 Dec** | A5 |

## 6. Phase-0 blocking classification

Every open action in §4, classified once. "Verified" says whether a completion or status claim was
checked against evidence during the 2 December readiness audit, rather than taken from a document
that asserts it.

Classes: **BLOCKS-P0** (Phase 0 cannot start) · **GATE-0** (required before Gate 0 exit) ·
**LATER-PHASE** (required before a later phase or gate) · **CUSTOMER-DATA** (required before
customer data is loaded) · **NON-BLOCKING** (preparation; no gate depends on it) · **DONE**
(complete, with evidence).

| ID | Class | Due | Verified against evidence | Note |
|---|---|---|---|---|
| **A6** | **BLOCKS-P0** | Thu 3 Dec | Open — no approval record exists anywhere in the repository | Must name **v2.3**. C1, C2, C6 and C7 ride on it |
| **A13** | ~~BLOCKS-P0~~ → **DONE** | Thu 3 Dec | **Was confirmed open** (`git log`: *"your current branch 'main' does not have any commits yet"*, 333 files uncommitted), then **executed and verified**: commit `08bb76c`, 338 files, pushed; `git rev-parse HEAD` equals `git rev-parse origin/main`; the pushed constitution reads 1.4.0 | **Closed with evidence** — the only such action in this audit. Risk R15 retired. Unblocks A17 |
| **A2** | **GATE-0** | Thu 3 Dec | Open — not verifiable from the repository; DNS is external | Gate 0's email criterion needs SPF/DKIM/DMARC published |
| **A5** | **GATE-0** | Thu 3 Dec | Open — and confirmed clean: a secret scan over all 333 candidate files found no key material, so no Resend key has leaked into the repository | Gate 0's email criterion cannot pass without the keys |
| **A8** | **GATE-0** | Thu 3 Dec | Open — `apps/web/design/tokens.json` does not exist; no `apps/` tree exists at all | Extended by **D47** to two themes |
| **A17** | **GATE-0** | Thu 10 Dec | Open — no `.github/` directory exists, so none of the required status checks exist yet to be made required; depends on A13 | Check names are in `design/p0-monorepo-and-ci.md` §7 |
| **A18** | **GATE-0** | Thu 10 Dec | Open — D41, D42 and D43 all read `Proposed` | **Not a Phase 0 entry item.** Gate 0 sign-off |
| **A19** | **GATE-0** | Thu 10 Dec | Open — D40 reads `Proposed` | **Not a Phase 0 entry item.** Affects the **Gate 1** exit wording |
| **A20** | **GATE-0** | Thu 10 Dec | New in v1.2 | Settles R1 provider scope before P2.6 is specified |
| **A21** | **GATE-0** | Thu 10 Dec | New in v1.2 | Rides with A8; Gate 0 "design tokens approved" |
| **A15** | **LATER-PHASE** (P1) | Thu 10 Dec | Open — two of three model tags are unconfirmed (`ai-dev-workflow.md` §7) | Implementer involvement in P0 is near-zero by design; delegation starts in P1 |
| **A16** | **LATER-PHASE** (P1) | Thu 10 Dec | Open — supersedes A7 in scope | Decides sequential vs parallel delegation (risk R13) |
| **A3** | **LATER-PHASE** (P1/P2) | Thu 17 Dec | Open — the staging Supabase project does not exist (`infrastructure.md` §2) | Blocks P1.7, Gate 1 exit and Gate 2's "Pro plan active" |
| **A1** | **LATER-PHASE** (P2) | Thu 3 Dec | Open — **and D8's status line is wrong**: it calls A1 *"now overdue"*, but §4 gives it Thu 3 Dec, which has not yet passed on 2 Dec | Blocks P2.6 parsers and AI extraction, **not** P0 |
| **A10** | **LATER-PHASE** (P2) | Thu 17 Dec | Open — widened from one account to three by D26/D46 | Blocks P2.6 and P3.2 |
| **A9** | **LATER-PHASE** (P3) | Thu 31 Dec | Open | Blocks pilot onboarding (P3.8), not Gate 0 |
| **A11** | **LATER-PHASE** (Gate 2) | Thu 14 Jan | Open | Scheduled-reports decision; the table ships empty in R1 |
| **A14** | **NON-BLOCKING** | Thu 10 Dec | Open — `gh` availability is a workstation fact, not a repository fact | Nothing in P0 needs `gh`; it unblocks PR and board automation in P1 |
| **A7** | **NON-BLOCKING** | Thu 10 Dec | **Superseded in scope by A16.** Do not work it separately | ID retained so older references stay readable |
| **A12** | **NON-BLOCKING** | Thu 10 Dec | Open — and now **bounded** by C2: recovery is technically impossible, so A12 can only capture what the product owner recalls | D13 and D16 stay Reserved whatever the answer |
| **A4** | **CUSTOMER-DATA** | Thu 17 Dec | Open — **not** satisfied by D30's region selection | Precedes any real customer data; the one gate that no engineering work can clear |

**Exactly one action is closed with evidence: A13**, executed during this audit and verified against
`git log` and `origin/main`. No other action could be closed: there are still no CI runs, no `apps/`
tree, no `.github/` directory and no approval records in the repository, so every other completion
claim would have to rest on a document asserting it rather than on evidence. One status claim was
checked and found wrong — D8's "now overdue" for A1 — and is corrected above.

**The Phase 0 entry gate is now A6 alone**, together with the three conflicts that ride on it (C1,
C2, C6) and the constitution's publication (C7). Everything else is Gate 0, a later phase,
preparation, or the customer-data gate.

## 7. Change log

| Version | Date | Note |
|---|---|---|
| 1.0 | 2 Dec | Initial registry: D1–D34, C1–C9, A1–A12 |
| 1.1 | 2 Dec | D35–D45, conflict C10, actions A13–A19 |
| **1.2** | **2 Dec** | Consistency pass. Product-owner selections recorded (D25, D26, D30 region, D47); C7 corrected to **1.4.0** with the investigation findings; C2 restated with the confirmed recovery limitation; A6 restated against **v2.3** and C1–C10; D35, D44 and D45 downgraded to **Proposed** to match their ADRs; **D46** and **D47** added; **A20** and **A21** added; A4, A8 and A10 widened; D8's A1 status line corrected; §6 blocking classification and this change log added |
