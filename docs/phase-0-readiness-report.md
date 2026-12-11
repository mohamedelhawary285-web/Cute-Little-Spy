# Phase 0 Readiness Report

**Version:** 1.3 · **Date:** 2026-12-11 (audit as at 2026-12-02) · **Audit scope:** the whole
repository and its Git state,
all project documents, the constitution, and the four P0 design documents
**v1.1** re-verified the Git baseline directly (§5.1), resolved the A6 approval-scope contradiction
(§3.8) and **rebaselined the schedule** (§9.1, conflict **C11**).
**v1.2 records the outcome:** the product owner gave **all five entry approvals and all four Gate 0
decisions on Wed 2 Dec 2026**. This report is an audit of a point in time and its findings are kept
as written; the status lines that the approvals changed are marked. Evidence of record:
`open-items.md` §7.1.
**v1.3 marks one superseded finding only:** the **R1** row in §8 is closed by **D54 / D55** (ADR
0012, constitution 1.5.0, 11 Dec). The audit's own text is unaltered and no other finding moves.
**Note on IDs:** this report's **R16** is the design-token-deliverable risk it raised on 2 Dec and
keeps that meaning here and in `implementation-plan.md` §10.3; the Next.js Active-LTS risk opened
on 11 Dec is **R20**, not R16.

> ## ✅ OUTCOME — the audit's blockers are closed
>
> **Phase 0 is authorised. P0 Day 1 is Thu 3 Dec 2026.** A6, C7, C1, C2, C6 and C11 approved;
> A18, A19, A20 and A21 given with them. **C9 / A4 (PDPL and residency) remains open** and still
> gates customer data. A2, A5, A8 and A17 remain open and are now the only items that can move
> Gate 0.
**Audited by:** Claude Code, as release-readiness auditor
**For:** the product owner

**Companions:** `phase-0-product-owner-approvals.md` (the decisions needed) ·
`phase-0-execution-checklist.md` (the work, in order) ·
`phase-0-document-register.md` (what is authoritative) · `open-items.md` (the registry)

---

## 1. Overall readiness status

### READY AFTER PRODUCT OWNER APPROVALS → **APPROVALS GIVEN 2 DEC 2026; PHASE 0 AUTHORISED**

The documentation set is in better shape than its own trackers claimed. The four P0 design
documents all exist and are implementation-ready — detailed enough to write migrations from, with
real SQL, named policies, a 13-file pgTAP suite and a CI pipeline specified job by job. The
architecture set is internally coherent on the things that matter most: tenant isolation,
authorization layering, the review lifecycle and the approval-integrity rules.

What was wrong was **governance bookkeeping**, and there was a lot of it: approval references
pointing at a superseded version, a constitution version conflict, seven decisions whose status
contradicted their own ADRs, and thirteen design findings that had been correctly identified but
never written back into the documents they corrected. All of that is now resolved or explicitly
assigned.

**One thing blocked the start of Phase 0, and it was not technical:** the product owner's approval
of plan v2.3 (**A6**), together with the four conflicts that ride on it (**C1, C2, C6** and the new
**C11**) and the constitution's publication (**C7**). **All five were given on Wed 2 Dec 2026**, so
nothing blocks the start now.

**The schedule has been rebaselined, and approved.** The Wed 2 Dec → Thu 10 Dec Phase 0 window
lapsed before its entry criteria were met, so §9.1 moves the programme one working week:
**Gate 0 Thu 17 Dec 2026**, **R1 Thu 4 Feb 2027**, **R2 Thu 18 Mar 2027**. Every phase keeps its
full duration and the 42 working days to R1 are unchanged — nothing was compressed to protect a
date. The **Tue 8 Dec** deadline for the approvals was met on **Wed 2 Dec**, so **P0 Day 1 is
Thu 3 Dec 2026** and the P0 window carries **4 working days of float**.

**The audit's most urgent finding has been fixed.** The repository had **zero commits**: the plan,
the entire architecture set and all four P0 design documents — roughly 4,900 lines of design work —
existed only as working-tree files on one Windows machine, with no history, no reflog and no remote
copy. That was not a theoretical risk; it is exactly how plan v3 was lost on 30 November, and §5
confirms that loss is permanently unrecoverable for the same reason.

**Action A13 was executed during this audit and has been re-verified.** Commit **`08bb76c`**
(`08bb76c0a3d4e5b8210f6001c1f204f753b72a51`) exists and is **contained in `origin/main`**;
**338 files tracked**; working tree
**clean**; and the constitution read back out of `origin/main` is **1.4.0**. Risk **R15** is
retired, and A13 is the one action this audit could close with evidence. §5.1 is the baseline of
record and every other statement in this report defers to it.

---

## 2. Summary of work completed

| Area | Outcome |
|---|---|
| **Baseline established** | Plan v2.3 confirmed as the proposed baseline, now `v2.3.1` after a consistency pass that changed no scope, phase, date or work package. Open Items advanced to v1.2, Roadmap to v1.2, Traceability to v1.2 |
| **Approval references** | Every "v2.2" approval reference corrected to **v2.3** across the plan, roadmap, registry and P0 design set. Phase 0 **entry** criteria separated from Gate 0 **exit** criteria, which had been conflated |
| **Constitution** | Investigated and resolved: **1.4.0 is the only version that exists**, and it is what the architecture depends on. 1.3.0 was never published. C7 corrected to recommend publishing 1.4.0 |
| **Product owner selections** | D25 (research projects), D26 (all three AI providers) and D30 (EU/Frankfurt region) recorded as **Accepted** with the evidence named, and the residency approval kept explicitly separate from the region selection |
| **AI provider scope** | The R2 deferral of OpenAI and Gemini removed from the roadmap, the plan and `architecture/ai.md`; **D46** records the recommended R1 depth; the six senses of "provider support" tabulated so they cannot drift back together |
| **Lost plan v3** | C2 restated with the confirmed recovery limitation; D13 and D16 kept **Reserved**; nothing invented |
| **P0 design verification** | All four documents verified. **Thirteen §9 findings** traced; all thirteen now carried by the documents they correct, with a disposition table in each design document |
| **Decision-status integrity** | Seven decisions whose registry status contradicted their ADR reconciled. D35, D44 and D45 **downgraded** from Accepted to Proposed — the audit removed approval claims rather than adding them |
| **Architecture consistency** | 11 architecture documents updated; three contract-stability marker errors corrected; two missing requirements recorded (**D47** theme, responsive scope) |
| **Repository audit** | Git state, branches, remote and ignore rules audited; secret scan clean over all candidate files. **A13 executed and re-verified**: `08bb76c` contained in `origin/main`, 338 files tracked, working tree clean. §5.1 is this report's baseline; the live Git state is `open-items.md` §6.2 |
| **Quality assurance** | Link validation (0 broken hyperlinks), stale-version sweep, approval-status sweep, provider-scope sweep, region sweep, ID sweep. No Spec Kit command run; no implementation started |

**New documents created:** this report, the execution checklist, the approval register, the document
register, and a root `README.md` (the repository had none, and `design/p0-monorepo-and-ci.md` §1
expects one).

---

## 3. Documentation inconsistencies corrected

### 3.1 Approval references and Phase 0 entry conditions

| Finding | Where | Correction |
|---|---|---|
| Plan v2.3 told the reader specs are "written only after **v2.2** is approved" | `implementation-plan.md` §7 | Restated against **v2.3**, with "no Spec Kit command before A6" |
| Roadmap's P0 entry condition read "**v2.2** approved" | `roadmap.md` §3 | Restated as all five entry conditions, with a note that A18–A21 are Gate 0 items |
| A6 asked for approval of "plan **v2.2**, including conflicts C1–**C9**" | `open-items.md` §4 | Restated: plan **v2.3**, adopting **C1–C8 and C11**, with **C9 and C10 named as outside its scope** and an explicit statement of what approval does *not* cover (§3.8) |
| The P0 CI design's status line read "A6 (plan **v2.2** approval)" | `design/p0-monorepo-and-ci.md` | Restated against v2.3 |
| Entry and exit criteria were mixed in one list headed "Approval needed before Phase 0" | `implementation-plan.md` §10 | Split into **§10.1 Phase 0 entry** (5 conditions, E1–E5) and **§10.2 Gate 0 exit** (7 conditions, X1–X7) |
| Approving the plan appeared to approve everything | plan, project plan, registry | All three now state that A18, A19, A20 and A21 survive A6 |

### 3.8 The A6 approval-scope contradiction — resolved

**The contradiction.** A6 read *"approve plan v2.3, including conflicts **C1–C10**"*, while the
plan's §10.1 listed **C3, C4, C5, C8 and C9** as **not** Phase 0 entry conditions. Read together,
the two statements said both that A6 covers all ten conflicts and that five of them do not matter
for entry. A product owner could reasonably have concluded either that signing A6 silently closed
the residency question (C9) and the Gate 1 scope change (C10), or that C3–C5 needed separate
sign-off before anything could start. Neither is right.

**The distinction that was missing** is between a conflict that **blocks entry** and one whose
recommendation is merely **adopted with the baseline**. Both are "approved by A6" in a loose sense,
but only the first stops work. Resolved as **four explicit tiers**, now stated identically in
`implementation-plan.md` §10.1.1, `open-items.md` §6.1, the execution checklist §1 and the approval
register §1:

| Tier | Items | Blocks Phase 0 entry? | Closed by A6? |
|---|---|---|---|
| **1 — Explicitly approved before Phase 0 starts** | **A6** · **C1** ID crosswalk · **C2** lost-v3 baseline · **C6 / D32** release split · **C11** rebaselined calendar · **C7** constitution 1.4.0 | **YES** — every P0 work package depends directly on these | Yes, each named in the approval |
| **2 — Recommendations adopted as part of the baseline** | **C3** Gate 3 date · **C4** O5 identifier collision · **C5** pilot dates · **C8** design-deliverable split | No — calendar and identifier restatements that no P0 work package depends on | **Adopted, not closed.** Each keeps its own row and status in `open-items.md` §3 and may be amended |
| **3 — Required before Gate 0 exit** | **C10 / D40** (A19) · **D41, D42, D43** (A18) · **D46** (A20) · **D47** design consequence (A21) | No, but Gate 0 cannot be signed off | **No — explicitly outside A6's scope** |
| **4 — Required before customer data is loaded** | **C9 / D30 residency** (A4) | No, but no customer data may be loaded | **No — explicitly outside A6's scope** |

**A6's wording is therefore corrected to "adopts C1–C8 and C11".** C9 and C10 are named as outside
it. Nothing in tiers 2, 3 or 4 is closed by A6 alone, and **no decision was closed silently** by
this correction — every one of the eleven conflicts still carries its own status row.

One tier-2 item needs attention ahead of A6 rather than with it: **C8**. It is non-blocking by
scope, but the design-token deliverable (**A8**) is immediate, **D47** has widened it to two
complete themes, and it is the Gate 0 criterion with the longest external lead time.

Remaining "v2.2" references are **historical and correct** — change-log rows, "added in plan v2.2"
provenance notes on feature briefs, and the v2.1→v2.2 comparison table. Those are evidence, not
inconsistency, and were deliberately left alone.

### 3.2 Constitution version conflict — resolved

**What exists:** one file, `.specify/memory/constitution.md`, at **1.4.0**, 283 lines, complete and
internally consistent.

**What the conflict was:** the plan, project plan and ADR 0011 referenced **1.4.0**, while
`open-items.md` C7 recommended publishing **1.3.0**.

**What the investigation found:**

1. **1.3.0 was never published as a file.** It exists only as the "from" version in 1.4.0's own
   Sync Impact Report. There is no 1.3.0 document anywhere in the repository.
2. **The copy staged in git's index is the unfilled Spec Kit template** — `[CONSTITUTION_VERSION]`,
   `[RATIFICATION_DATE]` placeholders. The staged copy differs from the working tree by 268
   insertions and 35 deletions. It is not a 1.3.0 document; it is a blank.
3. **There was no history to hold one.** At the time of the investigation the repository had no
   commits, so there was no reflog and no prior object either. The initial commit has since recorded
   the working tree, so `origin/main` now carries the real 1.4.0 — verified by reading the file out
   of the remote branch.
4. **The architecture depends on 1.4.0 specifically.** `api_user` (D18), the five-value enum (D36),
   the two-table audit split (D37), the `anon`/Data-API baseline, the three-implementer delegation
   model (D44, D45) — every one of these cites a rule that **only 1.4.0 states**. P0.3 and P0.4
   cannot be written against anything earlier.
5. **1.4.0 is internally consistent.** Its Sync Impact Report matches its body; Principle I carries
   the enum and audit mechanics, Principle VI carries the audit table names and the bilingual email
   rule, Principle IX carries the three implementers and the review gate, and the Technology
   Constraints coding-assistants row matches.

**Authoritative reference, now used everywhere: 1.4.0.** C7's recommendation is corrected from
"publish 1.3.0" to "publish 1.4.0", with 1.3.0 recorded as **skipped, never published**.

**One edit was made to the constitution's normative text**, and it is the only one: the Technology
Constraints **AI row** read "OpenAI and Gemini interface-ready", which directly contradicted
**D26** — the product owner's selection of all three providers. Left alone, the document that
overrides every other practice in the repository would have contradicted an accepted decision,
which is the worst possible place to leave an inconsistency. The row now names Anthropic, OpenAI
and Gemini as the selected providers, with Anthropic as the default, and says explicitly that
"default" is not "only implemented".

**No principle and no governance rule changed, and the version stays 1.4.0.** The reason is
deliberate: 1.4.0 has never been ratified, so this is an edit to an unpublished candidate rather
than an amendment to a constitution in force, and minting a **1.4.1** to supersede a
never-published **1.4.0** would recreate precisely the phantom-version problem that C7 exists to
clean up. The edit is recorded in the file's own change report instead. Publication remains the
product owner's ratification, and it is a Phase 0 **entry** condition.

### 3.3 Product owner selections now recorded

| Selection | How it was recorded before | Now |
|---|---|---|
| **Research projects** shared across the tenant; containers not boundaries; filter narrows only | D25 marked *Proposed*; ADR 0003 *Proposed*. **And one document actively contradicted it:** `roles-and-permissions.md` §2 gated the Field Supervisor's project access on "(if project member)" | D25 and ADR 0003 **Accepted** with evidence. The contradicting qualifier **removed**; the cell reads `R S`; a new rule 6 states that project membership is never an access condition and that no RLS policy consults `project_members`. Added to the §4 enforcement table and the §5 test list, and to traceability row 12 |
| **AI providers** — all three selected | D26 *Proposed*; `ai.md` marked OpenAI and Gemini "**interface only**"; roadmap deferred both to **R2**; plan's P4 list said "additional AI providers" | D26 **Accepted** with evidence. All three now R1 across `ai.md`, the roadmap, the plan and ADR 0004. **D46** records the recommended depth (A20). See §3.5 |
| **Hosting region** EU/Frankfurt | D30 *Proposed* and worded so that the region and the PDPL question were a single open item | D30 **Accepted for the region**, with the residency/legal basis held separately. `security.md` §8, `infrastructure.md` §9 and ADR 0007 all now say plainly that selecting the region is **not** a compliance determination and **not** transfer approval, and that **A4 gates customer data** |

### 3.4 Lost plan v3 — recorded, bounded, not invented

C2 now records the **confirmed recovery limitation**: at the time v3 was lost, and right up to the
initial commit, the repository had no commits — so there was no history, no reflog and no dangling
object — and the memory store is empty. Recovery is therefore **impossible by any technical means**
rather than merely difficult. ADR 0001 is the only surviving artefact of v3. The commit made on
2 December preserves everything from that point forward but cannot reach back.

**D13 and D16 stay Reserved permanently** unless the product owner recalls them. ADR 0009 gained a
"Recovery limitation" section making this explicit, and noting that the condition which made the
loss unrecoverable **is still live until A13**. Nothing was invented to fill either ID.

Agreed baseline: **plan v2.3 plus the surviving ADRs 0001–0011**, pending C1/C2 approval.

### 3.5 AI scope consistency

The inconsistency was real and material: the product owner selected three providers, and three
separate documents deferred two of them to R2.

| Dimension | Position now, consistent across `ai.md`, the roadmap, the plan, ADR 0004 and traceability row 29 |
|---|---|
| Architecture support | One `LLMProvider` interface; a provider is one class and one config row |
| Actual integrations in R1 | **Anthropic, OpenAI, Gemini** all implemented; Bedrock as a configuration switch |
| Testing in R1 | Adapter contract tests per implemented provider; the P2.6 eval harness runs per provider |
| Default provider | **Anthropic**, per purpose, unchanged |
| Routing | By **purpose**, never by naming a model at the call site |
| Fallback | Ordered chain per purpose, **spanning providers**; falls through on timeout, 429, 5xx, open circuit — **never** on schema-validation failure |
| AI chat availability | R1, with retrieval as the security boundary |
| Usage and cost | `ai_usage` per call including failures; monthly cap disables rather than downgrades |
| Prompt management | Versioned in `py-core/llm/prompts/`, version recorded on every call |
| Retrieval isolation | Runs **as the caller** through RLS, reading only `v_approved_*` |
| Evaluation | ≥ 85 % on price records, measured **per provider** |
| R1 vs R2 | **R1: all providers.** R2: per-purpose tuning and usage-detail UI — **no provider is deferred** |

**Credential control was under-specified and is now explicit.** Platform-wide provider credentials,
which providers are enabled, per-purpose model selection, routing, fallback order and cost ceilings
are **Platform Super Admin only**, through `/platform/ai-config`. A tenant may do exactly three
things: turn AI off for itself, prefer a provider **among those the platform has enabled**, and set
its own token cap. A tenant cannot enable a platform-disabled provider, cannot change routing, and
cannot read, set or rotate any credential. Bring-your-own keys live in Supabase Vault, referenced
by name only; no endpoint returns one. Recorded in `ai.md` §3 and §8, `api-contracts.md`, and
`infrastructure.md` §4.

### 3.6 Decision-status integrity — approval claims removed

The registry marked seven decisions **Accepted** whose source ADRs read **Proposed**. Resolved in
the direction that removes approval claims rather than adding them:

| Decision | Was | Now | Reason |
|---|---|---|---|
| D36, D37, D38, D39 | Accepted (forced) | **Accepted (forced)** — unchanged | Genuine forced consequences of constitution §I and §VI. ADR 0010's status line now says so per decision instead of a blanket "Proposed" |
| **D35** | Accepted | **Proposed**, closes with A6 → **Accepted 2 Dec on the actual approval** | Adopting a design set is a choice, not a forced consequence. The audit removed an unevidenced claim; the approval then supplied the evidence |
| **D44, D45** | Accepted | **Proposed**, close with A6 **and C7** → **Accepted 2 Dec**, when 1.4.0 was ratified | Both are stated by constitution 1.4.0 Principle IX, which was **unpublished** at the time of the audit. They could not be in force before the document that states them — and from 2 Dec that document is in force |

**This is the part of the audit worth remembering.** Three decisions were *downgraded* from Accepted
to Proposed because nothing evidenced the approval, and six days of calendar were not spent arguing
about it: the product owner was asked, and answered. All three are now Accepted **on evidence**
(`open-items.md` §7.1) rather than on assumption. Delegation under D44/D45 still does not begin
until **P1**, and **A15** must complete first.

### 3.7 Two missing requirements recorded

| Requirement | Finding | Recorded as |
|---|---|---|
| **Dark mode default, light mode supported** | **Absent from every document.** A search for "dark mode", "light mode" and "theme" across all 48 documents and the constitution returned only unrelated hits (a `messaging.theme` column, a marketing "theme/tagline" field). This was a requirement with no home at all | **D47**, Accepted as a requirement on the product owner's statement; **design deliverable confirmed under A21 on 2 Dec**, so A8 now delivers two complete token sets. Written into `frontend.md` §3a, `database.md` §1 (`profiles.theme`), `api-contracts.md` (`PATCH /me`), `design/p0-monorepo-and-ci.md` §9 (two token sets, `[data-theme="light"]`), the plan's P0.7, the roadmap's R1 list and traceability row 30 |
| **Responsive Field Supervisor experience** | Only partially covered: FB-011 mentioned a tablet and `frontend.md` tested "desktop and tablet". Nothing said the field screens must work on a **phone**, which is what a supervisor actually carries into a store | `frontend.md` §3b, a per-surface responsive table making the field screens **phone-first**, with Playwright and visual regression exercising that journey at a phone viewport |

---

## 4. P0 design-document verification

All four exist. All four are **sufficiently detailed to implement from** — this is the strongest
part of the project's documentation.

| Document | Lines | Covers | Verdict |
|---|---|---|---|
| `design/p0-monorepo-and-ci.md` | 282 | P0.1, P0.2, P0.7 handoff, P0.8 | **Verified** |
| `design/p0-core-schema.md` | 397 | P0.3 (part), P0.4 | **Verified** |
| `design/p0-foundation-tables.md` | 399 | P0.3 | **Verified** |
| `design/p0-auth-and-contract.md` | 255 | P0.5, P0.6 | **Verified** |

### 4.1 Verification findings

**Sufficient detail.** Each document contains the actual artefact, not a description of one:
complete `CREATE TABLE` statements with every constraint; named policies with their `USING` and
`WITH CHECK` expressions; full PL/pgSQL bodies for all nine authorization helpers and
`app.accept_invitation`; a 12-step migration order; a 13-file pgTAP suite listed assertion by
assertion; a CI pipeline specified job by job with its dependencies.

**Consistency with the constitution.** Checked against all ten principles. No contradiction found.
Three places where the design is *stricter* than the constitution, each justified in the text:
exactly four named policies per table even where one denies (making "RLS is complete" a counting
assertion rather than a reading exercise); the privilege baseline revoking `anon` catalogue-wide;
and a CHECK constraint blocking store assignments until the composite foreign key can exist.

**Two deliberate departures from the constitution's literal layout block**, both chosen over adding
a workspace package under Principle VII, and both stated openly: design tokens in `apps/web/design/`
rather than a `packages/design-tokens`, and `contracts/` as a new top-level folder for the frozen
OpenAPI snapshot. Both are reasonable and documented.

**Security and authorization assumptions — all sound.** `security definer` with
`set search_path = ''` and fully-qualified names on every helper; `noinherit` on `api_user` so it
holds no privilege until a request sets the role; append-only audit enforced three independent ways
so neither the table owner nor the service role can rewrite history; invitation `token_hash`
protected by **column** privileges because RLS cannot hide a column; one identical error for every
invitation failure so the endpoint cannot be used to enumerate tokens; `FOR UPDATE` on last-owner
protection so concurrent downgrades serialise.

**One design decision worth the product owner's attention, because it is deliberate and
counter-intuitive:** `FORCE ROW LEVEL SECURITY` is **not** used. The reasoning is given — the API
never connects as a table owner, the worker uses the service role which bypasses RLS anyway, and
forcing it would break the security-definer helpers that must read `memberships` and insert audit
rows. The protection comes from `api_user`'s shape instead, asserted by pgTAP. This is correct, but
it is the kind of choice that looks like an omission to a later reviewer, so it is flagged here.

**No contradiction between the four documents.** Cross-references resolve; the shared house rules
are stated once in `p0-core-schema.md` §3 and referenced rather than restated; `in_assigned_scope`
has one final signature with a P0 body and a documented P2 replacement.

**Dependencies and acceptance criteria are explicit.** `p0-monorepo-and-ci.md` §11 maps each Gate 0
criterion to its evidence and its external dependency, and §12 states plainly that the two things
which can stop the gate are both external (A6 gated the start, and is now closed; A2 and A5 gate
the email criterion) and that neither can be recovered by working faster.

### 4.2 The thirteen findings — all now applied

The design documents had correctly identified thirteen corrections their own architecture documents
needed. **None had been applied.** All thirteen now are, with a disposition table in
`p0-foundation-tables.md` §10 and `p0-auth-and-contract.md` §10.

| # | Finding | Applied to |
|---|---|---|
| FT-1 | `memberships.role` is five-valued, not six | `database.md` §1, `roles-and-permissions.md` §1 |
| FT-2 | `audit_log` splits into two tables | `database.md` §1, `security.md` §6 |
| FT-3 | `app.has_membership` is missing from the helper list | `multi-tenancy.md` §4, with the "data policies use `is_member`" rule |
| FT-4 | Membership creation on acceptance cannot run under the caller's RLS | `invitations.md` §3 — the claim that it does was **not implementable** |
| FT-5 | Store-level assignments cannot ship in P1 | `roles-and-permissions.md` §3, plan P1.3, roadmap Gate 1 |
| FT-6 | `anon` is granted new tables by default on Supabase | `database.md` §10, `security.md` §1 (T1, T1b), `multi-tenancy.md` §7 |
| FT-7 | Two environment-specific bootstrap steps missing from P0 | Already closed by P0.9 and P0.10 — confirmed, and the design note updated to say so |
| FT-8 | `GET /fx-rates` wrongly marked frozen in the identity block | `api-contracts.md` — now `D` until P2.3, moved to the market-data block |
| AC-1 | Per-locale auth email is impossible through Supabase's mailer | `invitations.md` §4 localisation table; the roadmap's Gate 0 wording was already correct |
| AC-2 | The new-user acceptance branch needs two calls | `invitations.md` §2, including the abandoned-call-1 state |
| AC-3 | Disabling the Data API is recorded nowhere | `infrastructure.md` §1, `security.md` §1 (T1b) and §7 |
| AC-4 | `Idempotency-Key` has no storage anywhere in the schema | `database.md` §7 (`idempotency_keys`, P2), `backend.md` §4 |
| AC-5 | `/platform/*` should not be frozen at Gate 0 | `api-contracts.md` — all routes now `D` until P3 |

**No gap required a security-sensitive assumption to fill.** Every correction was supported by an
existing decision (D36–D42) or by constitution 1.4.0 text. Where a decision was genuinely absent —
the R1 provider depth, the theme requirement — a new decision was **recorded as pending** rather
than assumed.

---

## 5. Repository audit results

### 5.1 Current verified state — 2026-12-02

Re-verified directly against `git status`, `git log`, `git rev-parse HEAD`,
`git rev-parse origin/main` and `git branch -vv`. This table, and `open-items.md` §6.2, are the
**single source of truth** for Git status; every other statement in this report defers to them.

| Check | Verified result |
|---|---|
| **Commits** | **TWO at the time of this audit.** `08bb76c` (initial) and `7551fc1` (A13 status record). Two more followed on the same day — `3665db9` and `c4ee2d2` — so the live count is in `open-items.md` §6.2 |
| **Initial commit `08bb76c`** | **Exists and is pushed.** Full SHA `08bb76c0a3d4e5b8210f6001c1f204f753b72a51`; `git merge-base --is-ancestor 08bb76c origin/main` succeeds, so it is contained in the remote branch |
| `HEAD` *(at the audit)* | `7551fc16732687b6d271f0f4c9eeb087c875f6a2` |
| `origin/main` *(at the audit)* | `7551fc16732687b6d271f0f4c9eeb087c875f6a2` — **identical to `HEAD`** |
| **Live values** | `open-items.md` §6.2 — the only document that states them |
| Branch *(at the audit)* | `main`, tracking `origin/main`, **up to date**; **0 unpushed commits**. Two commits have followed since — live state in `open-items.md` §6.2 |
| Working tree | **Clean** — nothing to commit |
| Tracked files at `HEAD` | **338** |
| Remote | `origin` → `https://github.com/mohamedelhawary285-web/Cute-Little-Spy.git`, fetch and push |
| Constitution as pushed | **1.4.0** — confirmed by reading the file out of `origin/main`, not the working tree |
| **Backup / recovery evidence** | **Present.** Two commits on a configured remote. Risk **R15** retired |
| **A13** | **CLOSED, verified** |

### 5.2 State before the commit — historical

Recorded because it is the evidence for risk R15, conflict C2 and the C7 investigation. **None of
it describes the repository today.**

| Check | State on 2 Dec, before `08bb76c` |
|---|---|
| Commits | **Zero.** `git log`: *"your current branch 'main' does not have any commits yet"* |
| Branch | `main`, no upstream tracking — nothing to track |
| Uncommitted files | **333** (30 staged, the rest untracked) |
| **Staged anomaly** | `.specify/memory/constitution.md` was staged as the **unfilled Spec Kit template** while the working tree held the real 1.4.0. A `git commit` of the index alone would have committed a **blank constitution** as the project's founding document. Avoided by committing the working tree — confirmed afterwards by reading 1.4.0 back out of `origin/main` |
| Secrets | **Clean.** A scan for OpenAI/Anthropic/Resend/GitHub/AWS key formats, JWTs and private-key headers across all 333 candidate files found **nothing**. No `.env` file present |
| Backup / recovery evidence | **None.** No commit, no remote copy, no archive. ~4,900 lines of design work on one machine |

### 5.3 Unchanged findings — still true today

| Check | Result |
|---|---|
| `.gitignore` | **Present and unusually good** — 11 KB, secrets sections deliberately first and broad, with an explicit "generated but tracked" section protecting the files CI drift-checks, and a considered split between tracked shared config and ignored runtime state |
| `.claude/settings.json` | Tracked **intentionally** (the ignore file says so). Inspected: hook command definitions only, no secrets |
| `.claude-flow/protector-mod/alerts.jsonl` | Present and **empty** (0 bytes) |
| **README** | Was **missing**; `design/p0-monorepo-and-ci.md` §1 expects `README.md` at the root. **Created and committed** in this pass |
| **GitHub Actions** | **Still absent** — no `.github/` directory. Correct for today: `.github/workflows/ci.yml` and `deploy.yml` are **P0.2** deliverables |
| **CI checks** | **Still none have run.** A commit now exists, but no workflow does |
| **Branch protection** | **Still not configured, and still not yet configurable**: the required status checks *are* the CI job names, and no workflow exists to produce them. **A13 no longer blocks it** — its only remaining dependency is **P0.2** |

### 5.4 A13 — what was executed

Your readiness instruction authorised the initial commit if the repository was safe and a remote was
configured. Both held, so it was executed.

1. **Files committed:** 338. `docs/` (51 files after the readiness package), `.specify/` (21),
   `.claude/` (245 — shared agent, command, helper and skill definitions, tracked by deliberate
   `.gitignore` policy), `.claude-flow/` (15 config and policy files), `CLAUDE.md`, `.mcp.json`,
   `.gitignore`, `README.md`, `.agents/`, `.swarm/schema.sql`.
2. **Secrets and sensitive configuration:** scanned, clean. `.mcp.json` holds only an `npx`
   invocation and non-secret environment flags.
3. **Generated files, caches and local credentials:** excluded by the existing ignore rules, which
   already cover `.claude/settings.local.json`, `.claude-flow/{data,logs,sessions,metrics,learning}`
   and `.swarm/memory.db*`.
4. **The working tree was committed, not the index** — see the staged anomaly in §5.2.
5. **Pushed and verified.** Nothing was force-pushed and no history was overwritten, because there
   was none to overwrite. A second commit, `7551fc1`, records A13's closure across the trackers.

Branch protection and other GitHub settings were **not** changed: that needs authorisation your
instruction withheld. The exact recommended configuration is in the execution checklist (P0.11c).

---

## 6. Remaining blockers — **all Phase-0 blockers closed 2 Dec 2026**

### 6.1 Blocking Phase 0 start — **NONE REMAIN**

| # | Blocker | Owner | Status |
|---|---|---|---|
| 1 | **A6** — plan v2.3 approval, naming v2.3 | Product owner | **CLOSED — approved Wed 2 Dec**, naming v2.3 (v2.3.2) |
| 2 | **C7** — publish constitution 1.4.0 | Product owner | **CLOSED — ratified Wed 2 Dec**; 1.3.0 skipped |
| 3 | **C1, C2** — adopt the ID crosswalk and the lost-v3 baseline | Product owner | **CLOSED — adopted Wed 2 Dec**; D13 and D16 Reserved permanently |
| 4 | **C6** — accept the R1/R2 split | Product owner | **CLOSED — approved Wed 2 Dec** |
| 5 | **C11** — accept the rebaselined calendar (see §9.1) | Product owner | **CLOSED — approved Wed 2 Dec** on the stated dates |
| 6 | ~~**A13** — the initial commit~~ | Claude Code | **PASS, verified** — `08bb76c` in `origin/main` |

**All five were the product owner's and none required engineering work. All five were given on
Wed 2 Dec 2026**, six days inside the Tue 8 Dec deadline, which is why P0 Day 1 is **Thu 3 Dec**
and the window carries 4 working days of float.

**C9 and C10 were not blockers** and were explicitly outside A6's scope: C9 gates **customer data**
(A4) and **remains open**; C10 was a **Gate 0** item and was **closed on 2 Dec by A19**. See §3.8.

### 6.2 Technical blockers

**None.** There is no missing design document, no unresolved technical contradiction and no
repository problem that engineering must solve before P0 can start. Every contradiction found in
this audit was resolved or assigned to a named decision.

Two conditions are *expected absences* rather than blockers, because they are P0's own deliverables:
no `.github/workflows/` (P0.2) and no `apps/` tree (P0.1).

### 6.3 Due tomorrow, Thu 3 Dec — not blockers for the start, but tight

**A1** sample files · **A2** domain, DNS and Resend DNS records · **A5** Resend keys · **A8** design
tokens, now covering two themes. A2, A5 and A8 are Gate 0 criteria. **C8** already flags A8 as one
working day away, and **D47 has widened it** — a widening the product owner confirmed under **A21**
on 2 Dec.

**These four are now the critical path to Gate 0**, because every decision ahead of them is made.
The product owner reported on 2 Dec that A1, A2, A5 and A8 are in progress. A2 is the one with a
lead time nobody can compress: registrar access, then SPF, DKIM and DMARC published, then Resend
domain verification, then DNS propagation.

---

## 7. Product owner decisions required

Eleven were required; **ten were given on Wed 2 Dec 2026** and one remains. In full in
`phase-0-product-owner-approvals.md` §0. In brief:

**Blocking the start:** ~~A6 · C7 · C1+C2 · C6 · C11~~ — **all approved 2 Dec.** *(A13 was already
closed and verified.)*
**Before Gate 0:** ~~A18 (D41, D42, D43) · A19 (D40) · A20 (D46) · A21 (D47)~~ — **all four given
2 Dec**, two weeks early.
**Before customer data: A4 (C9) — STILL OPEN.** It is the only product-owner *decision* left, and
it gates customer data rather than any phase. Selecting EU/Frankfurt did not close it.

**Not decisions, but still the product owner's, and now the only things that can move Gate 0:**
**A2**, **A5** (email criterion X-d) · **A8** (token criterion X-f) · **A17** (branch protection,
X-i) · plus **A10**, which **D46 widened from one AI provider account to three**.

---

## 8. Risks and mitigations

| # | Risk | Status after this audit |
|---|---|---|
| **R15** | **Nothing is in version control** | **RETIRED.** Was live and was this audit's most urgent finding. Confirmed by `git log`, then closed by executing **A13**: commit `08bb76c`, 338 files, pushed to `origin/main` and verified. The residual item is **A17** (branch protection), which must wait for the P0.2 CI workflow so its required checks exist to be named |
| **R2** | Scope versus **42 working days to R1** (now Thu 4 Feb 2027) | **Unchanged in substance.** The C11 rebaseline moved the window without changing its length, so it gives **no scope relief**. The R1/R2 split (C6) is the mitigation; if rejected, the recommendation is still to move the date rather than the test coverage |
| **R16 (new)** | **The design-token deliverable is wider than its deadline.** A8 is immediate and **D47** has added a second complete theme to it, on top of **C8** already flagging the date as tight. A8 is the Gate 0 criterion with the longest external lead time | Decide **C8 and A21 together, and sooner than A6** — C8 is a tier-2 item by scope but urgent by date. Recommended: tokens and the EN/AR type scale for **both themes** on **Thu 3 Dec** (enough to unblock Track C), full screen set by **Gate 0, Thu 17 Dec**. The C11 rebaseline gives this risk real float rather than none |
| **R19 (new)** | **The calendar asserted no Saudi public holidays in the window, and that was wrong** — for the original plan as much as the rebaselined one. Founding Day is 22 February and **Mon 22 Feb 2027 is a working day**; Ramadan 1448 is expected to begin Feb 2027 with statutory reduced hours, and Eid al-Fitr around mid-March 2027, possibly on or beside R2 | **Confined, and that is the good news.** All three fall **after R1 (Thu 4 Feb 2027)**, so P0–P3, Gates 0–3 and the 42-working-day capacity stand. Only **P4 and R2** are exposed. Action **A22**: confirm the official holiday calendar and Ramadan hours by Thu 14 Jan 2027, then recount P4 before Gate 3 |
| **R17 (new)** | **Three AI providers widen P2.6 and A10.** If A20 is approved, the eval harness runs per provider and three accounts are needed rather than one | Adapter work is genuinely small (one thin HTTP client per provider behind one Protocol). The real dependency is **A10's lead time** — three accounts by Thu 17 Dec |
| **R18 (new)** | **Seven decisions carried a status their own ADRs contradicted.** Left unchecked, work would have proceeded on "approved" decisions nobody approved | Resolved. The registry now defers to each ADR per decision, and the audit **removed** approval claims rather than adding them. The general mitigation is that `open-items.md` stays the single registry and ADR status lines are now per decision |
| **R6 / C9** | PDPL residency forces a hosting change | Unchanged, and now **recorded more honestly**: the region selection no longer reads as a partial answer to the compliance question |
| **R13** | Three local models, one GPU | Unchanged. Delegation is sequential by default; **A16** settles it; no P0 work depends on it |
| **R1** | Next.js 14 receives no security patches | **Unchanged as at this audit** — accepted by D2 with the compensating controls in the constitution. **Superseded 11 Dec 2026: R1 is CLOSED**, resolved rather than mitigated, by **D54 / D55** (ADR 0012, constitution **1.5.0**), which move the project to Next.js **16.5.x** Active LTS while `apps/web` was still unscaffolded. D2's compensating-control regime retires with the risk, except that RLS on every query and the non-authoritative proxy survive on their own merits as Principle I and VI requirements. The successor risk is **R20** in `implementation-plan.md` §9 |

---

## 9. Exact conditions for Phase 0 start

All five, from `implementation-plan.md` §10.1:

| # | Condition | Closes with | Status |
|---|---|---|---|
| **E1** | Plan **v2.3** approved, explicitly naming v2.3, **adopting C1–C8 and C11**; C9 and C10 are outside its scope (§3.8) | A6 | **PASS — 2 Dec** |
| **E2** | Constitution **1.4.0** published and ratified | C7 | **PASS — 2 Dec** |
| **E3** | Decision baseline settled; D13 and D16 left Reserved | C1, C2 | **PASS — 2 Dec**, Reserved *permanently* |
| **E4** | Release **split** accepted, **and the rebaselined dates accepted** | C6 / D32 · **C11** | **PASS — 2 Dec**, both separately |
| **E5** | ~~An initial commit exists and is pushed~~ · `08bb76c` contained in `origin/main`; 338 files; clean tree | A13 — **closed** | **PASS, re-verified** |

**All five PASS, recorded Wed 2 Dec 2026. Nothing gates the start.** In particular **A18, A19, A20,
A21, A14, A15, A16, A3, A4, A9, A10 and A11 never did**, and neither did **C9** or **C10**, which
were explicitly outside A6's scope (§3.8). Of those, A18–A21 are now closed as well; **A4 / C9
remains open** and gates customer data.

**E4 now carries C11 as well as C6**: accepting the two-tier release structure and accepting the
rebaselined dates are two different things, and the plan keeps them separate so that approving the
split is not mistaken for approving a Thu 28 Jan R1 that is no longer reachable.

### 9.1 Schedule rebaseline — conflict C11

> **Resolved the same day.** The product owner approved the rebaseline on **Wed 2 Dec**, so the
> criteria were recorded that day and **P0 Day 1 is Thu 3 Dec 2026**: the seven working days are
> Thu 3, Sun 6, Mon 7, Tue 8, Wed 9, Thu 10 and **Sun 13 Dec**, with **Gate 0 Thu 17 Dec 2026** and
> **4 working days of float**. The analysis below is the reasoning the baseline was set on.

**The original window lapsed un-started.** P0 was planned as Wed 2 Dec → Thu 10 Dec (7 working
days). At the start of Wed 2 Dec the entry criteria E1–E4 were not met, so **no P0 work package
began and Dec 2 was not a P0 working day** — it became the day the approvals were obtained. Keeping
Thu 10 Dec would have meant either starting without approval or compressing seven working days into
fewer — and that compression lands on testing, which this plan will not trade.

**P0 keeps all seven working days.** Only its position moves.

**The rule:** P0 day 1 = the **first Saudi working day after all five entry criteria are recorded**
(Sun–Thu; Fri and Sat non-working, per D31).

| Entry criteria recorded | P0 day 1 | P0 day 7 | Gate 0 |
|---|---|---|---|
| **Wed 2 Dec — what happened** | **Thu 3 Dec** | **Sun 13 Dec** | **Thu 17 Dec 2026**, 4 days of float |
| Thu 3 Dec | Sun 6 Dec | Mon 14 Dec | Thu 17 Dec 2026 |
| Sun 6 Dec | Mon 7 Dec | Tue 15 Dec | Thu 17 Dec 2026 |
| Mon 7 Dec | Tue 8 Dec | Wed 16 Dec | Thu 17 Dec 2026 |
| **Tue 8 Dec — the deadline** | **Wed 9 Dec** | **Thu 17 Dec 2026** | **Thu 17 Dec 2026**, zero float |
| Wed 9 Dec | Thu 10 Dec | Sun 20 Dec | would have slipped a week |
| Thu 10 Dec | Sun 13 Dec | Mon 21 Dec | would have slipped a week |

**Recommended, and approved: Gate 0 on Thu 17 Dec 2026.** Three reasons:

1. **It is the only date in the table that satisfies the project's own calendar rules.** D31 requires
   every milestone to fall on a Thursday, and every downstream phase must start on a Sunday. No
   other Gate 0 candidate does both.
2. **Approval earlier than Tue 8 Dec buys float, not an earlier gate.** Gate 0's email criterion
   waits on **A2** (registrar access, SPF/DKIM/DMARC published, then Resend domain verification) and
   **A5**; its token criterion waits on **A8**, now two complete theme sets under **D47**. All three
   were due Thu 3 Dec, all three are still open, and DNS propagation and domain verification are
   external lead times engineering cannot compress. **What actually happened:** the Wed 2 Dec
   approval gives a Thu 3 Dec start and **11 working days of window for 7 working days of work** —
   **4 working days of float**, sitting precisely where the risk is (**R16**).
3. **It preserves the capacity the plan was costed on.** Wed 9 Dec → R1 is **42 working days**,
   identical to the original Dec 2 → Thu 28 Jan figure.

**Tue 8 Dec was a hard decision deadline, and it was met with six days to spare.** Approval after
it would have moved every date below by a further working week; it did not.

#### The cascade

Every phase keeps its original duration. No test layer was removed and no gate criterion was
weakened to recover the date.

| Phase | Working days | Was | **Rebaselined** | Gate |
|---|---|---|---|---|
| **P0** Foundations and contracts | 7 | Wed 2 Dec → Thu 10 Dec | **Thu 3 Dec → Sun 13 Dec 2026**; Gate 0 **Thu 17 Dec 2026** | Gate 0 |
| **P1** Foundation vertical | 10 | Sun 13 Dec → Thu 24 Dec | **Sun 20 Dec → Thu 31 Dec 2026** | Gate 1 |
| **P2** Data core vertical | 15 | Sun 27 Dec → Thu 14 Jan | **Sun 3 Jan → Thu 21 Jan 2027** | Gate 2 |
| **P3** Intelligence and release | 10 | Sun 17 Jan → Thu 28 Jan | **Sun 24 Jan → Thu 4 Feb 2027** | **Gate 3 — R1** |
| **P4** MVP completion | 30 | Sun 31 Jan → Thu 11 Mar | **Sun 7 Feb → Thu 18 Mar 2027** | **Gate 4 — R2** |

| Milestone | Was | **Rebaselined** |
|---|---|---|
| Internal pilot on staging | Sun 17 Jan | **Sun 24 Jan 2027** |
| **R1 — Pilot Core live** | Thu 28 Jan | **Thu 4 Feb 2027** |
| Customer pilot on production | Sun 31 Jan | **Sun 7 Feb 2027** |
| **R2 — MVP Complete** | Thu 11 Mar | **Thu 18 Mar 2027** |

**R1 and R2 each move by exactly seven calendar days.** Every gate still falls on a Thursday, every
phase still starts on a Sunday, and the 42 working days to R1 are unchanged.

**This buys no scope relief.** Risk **R2** — scope versus 42 working days — is exactly as it was;
the rebaseline only states honestly when the clock started. It **supersedes the dates inside D32**
(R1 Thu 28 Jan, R2 Thu 11 Mar), which assumed a Wed 2 Dec start that did not happen. D32's two-tier
*structure* is unchanged. The date change was tracked separately as **C11** so that approving C6
could not be mistaken for approving a January 28 R1 — and on 2 Dec the product owner approved
**both**, separately and explicitly.

## 10. Exact conditions for Gate 0 exit — Thu 17 Dec 2026

Engineering criteria (`roadmap.md` §3, evidence mapped in `design/p0-monorepo-and-ci.md` §11):

1. Migrations apply clean on dev from scratch.
2. pgTAP green, including cross-tenant, composite-FK, `anon`-has-no-grants and `api_user`-shape
   tests.
3. Supabase advisors report zero errors.
4. A test invitation received **in the recipient's language**, and magic-link and password-reset
   emails received through Resend **as the bilingual template** (D42). *(Depends on A2 and A5.)*
5. Foundation OpenAPI frozen into `contracts/`, `contract` job green.
6. Design tokens approved, **both themes** (D47). *(Depends on A8 and A21.)*
7. `api_user` created in dev (P0.9).
8. First `platform_admins` row created in dev (P0.10).
9. Initial commit pushed **and branch protection active** with the required status checks (P0.11,
   A13 and A17).

Decision criteria: ~~**A18** (D41, D42, D43) · **A19** (D40) · **A20** (D46) · **A21** (D47)~~ —
**all four CLEARED on Wed 2 Dec 2026.**

**Being ready to start is not having completed Gate 0.** The project is now past the start: the
five entry approvals are given, **P0 Day 1 is Thu 3 Dec 2026**, and Gate 0 is seven working days of
engineering plus four days of float beyond that. Of the nine engineering criteria above, criterion 4
waits on **A2** and **A5** and criterion 6 on **A8** — the product owner's three open external
actions, and the only remaining risk to the Thu 17 Dec date.
